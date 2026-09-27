#include "host_memory.hpp"
#include "remote_exports.hpp"
#include "json_text.hpp"
#include "runtime_api.h"
#include "device_bindings.hpp"
#include "retail_profile.hpp"
#include <tlhelp32.h>
#include <filesystem>
#include <fstream>
#include <iostream>
namespace {
using namespace sf;
using Address=std::uintptr_t;
struct Handle {HANDLE h=nullptr;~Handle(){if(h && h!=INVALID_HANDLE_VALUE)CloseHandle(h);}Handle(const Handle&)=delete;Handle& operator=(const Handle&)=delete;explicit Handle(HANDLE value):h(value){}};
struct Module {std::wstring path;Address base=0;};
std::vector<Module> modules(DWORD pid) {
 Handle snapshot(CreateToolhelp32Snapshot(TH32CS_SNAPMODULE|TH32CS_SNAPMODULE32,pid));
 require(snapshot.h!=INVALID_HANDLE_VALUE,"module snapshot");
 MODULEENTRY32W m{sizeof m};std::vector<Module> out;
 if(Module32FirstW(snapshot.h,&m))do{out.push_back({m.szExePath,reinterpret_cast<Address>(m.modBaseAddr)});}while(Module32NextW(snapshot.h,&m));
 return out;
}
Address find_module(DWORD pid,const std::filesystem::path& path) {
 for(auto& m:modules(pid))if(_wcsicmp(std::filesystem::path(m.path).lexically_normal().c_str(),path.lexically_normal().c_str())==0)return m.base;
 return 0;
}
Address export_rva(const std::filesystem::path& path,const char* name) {
 // Resolve exports with data-only mapping: never run another game process's DLL
 // locally and never derive remote module bases from LoadLibrary's DWORD result.
 HMODULE module=LoadLibraryExW(path.c_str(),nullptr,DONT_RESOLVE_DLL_REFERENCES);
 require(module!=nullptr,"map export image");
 auto symbol=GetProcAddress(module,name);
 Address offset=symbol?reinterpret_cast<Address>(symbol)-reinterpret_cast<Address>(module):0;
 FreeLibrary(module);require(offset!=0,"export not found");return offset;
}
struct Remote {
 HANDLE process;Address address=0;bool retain=false;
 Remote(HANDLE p,size_t n):process(p) {address=reinterpret_cast<Address>(VirtualAllocEx(p,nullptr,n,MEM_COMMIT|MEM_RESERVE,PAGE_READWRITE));require(address!=0,"remote allocation");}
 ~Remote(){if(address && !retain)VirtualFreeEx(process,reinterpret_cast<void*>(address),0,MEM_RELEASE);}
 void write(const void* data,size_t n){SIZE_T done=0;require(WriteProcessMemory(process,reinterpret_cast<void*>(address),data,n,&done) && done==n,"remote write");}
 void read(void* data,size_t n){SIZE_T done=0;require(ReadProcessMemory(process,reinterpret_cast<void*>(address),data,n,&done) && done==n,"remote read");}
};
DWORD invoke(HANDLE process,Address function,Remote* parameter=nullptr) {
 Handle thread(CreateRemoteThread(process,nullptr,0,reinterpret_cast<LPTHREAD_START_ROUTINE>(function),
    parameter?reinterpret_cast<void*>(parameter->address):nullptr,0,nullptr));
 require(thread.h!=nullptr,"remote call");
 DWORD wait=WaitForSingleObject(thread.h,10000);
 if(wait!=WAIT_OBJECT_0) {
  if(parameter)parameter->retain=true;
  throw std::runtime_error("remote call still pending; argument memory retained, do not repeat blindly");
 }
 DWORD code=0;require(GetExitCodeThread(thread.h,&code)!=FALSE,"remote result");return code;
}
Address remote_loader(DWORD pid) {
 auto local=GetProcAddress(GetModuleHandleW(L"kernel32.dll"),"LoadLibraryW");require(local!=nullptr,"LoadLibraryW");
 HMODULE owner=nullptr;
 require(GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS|GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
    reinterpret_cast<LPCWSTR>(local),&owner)!=FALSE,"loader owner");
 wchar_t path[32768]{};require(GetModuleFileNameW(owner,path,32768)!=0,"loader path");
 for(auto& m:modules(pid))if(_wcsicmp(std::filesystem::path(m.path).filename().c_str(),std::filesystem::path(path).filename().c_str())==0)
  return m.base+reinterpret_cast<Address>(local)-reinterpret_cast<Address>(owner);
 throw std::runtime_error("target loader module not found");
}
BOOL CALLBACK window_search(HWND w,LPARAM param) {
 auto pair=reinterpret_cast<std::pair<DWORD,HWND>*>(param);DWORD pid=0;GetWindowThreadProcessId(w,&pid);
 if(pid==pair->first && IsWindowVisible(w) && !GetWindow(w,GW_OWNER)) {
  if(pair->second) {pair->second=reinterpret_cast<HWND>(-1);return FALSE;}pair->second=w;
 }
 return TRUE;
}
void help() {
 std::cout<<"Explicit live controller, no action by default.\n"
 "sf_control --live PID ABSOLUTE_DLL install ABSOLUTE_BINDINGS\n"
 "sf_control --live PID ABSOLUTE_DLL start|stop|detach|status|status-json|join|ready\n"
 "Install observes only. Start waits for game focus and neutral local gameplay.\n"
 "Detach is asynchronous; read status until state=5. DLL remains resident.\n";
}
}
int wmain(int argc,wchar_t** argv) {
 try {
  if(argc==1 || (argc==2 && std::wstring(argv[1])==L"--help")) {help();return 0;}
  require((argc==5 || argc==6) && std::wstring(argv[1])==L"--live","explicit --live required");
  wchar_t* end=nullptr;unsigned long n=wcstoul(argv[2],&end,10);require(n && end && !*end,"invalid PID");DWORD pid=n;
  std::filesystem::path dll=argv[3];require(dll.is_absolute() && std::filesystem::is_regular_file(dll),"absolute DLL path required");
  dll=std::filesystem::canonical(dll);
  std::wstring op=argv[4];require(op==L"install" || op==L"start" || op==L"stop" || op==L"detach" || op==L"status" || op==L"status-json" || op==L"join" || op==L"ready","unknown command");
  require(argc==(op==L"install"?6:5),"command arguments");
  // Keep one process handle across identity validation and mutation to prevent PID reuse.
  Handle process(OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION|PROCESS_VM_READ|PROCESS_VM_WRITE|PROCESS_VM_OPERATION|PROCESS_CREATE_THREAD|SYNCHRONIZE,FALSE,pid));
  require(process.h!=nullptr,"open target");wchar_t exe[32768]{};DWORD size=32768;
  require(QueryFullProcessImageNameW(process.h,0,exe,&size)!=FALSE,"target image");
  require(_wcsicmp(std::filesystem::path(exe).filename().c_str(),L"SplitFiction.exe")==0 && file_sha256(exe)==profile::sha256,"target EXE mismatch");
  require(WaitForSingleObject(process.h,0)==WAIT_TIMEOUT,"target exited");
  USHORT machine=0,native=0;require(IsWow64Process2(process.h,&machine,&native) && machine==IMAGE_FILE_MACHINE_UNKNOWN && native==IMAGE_FILE_MACHINE_AMD64,"target must be x64");
  // Serialize controller operations on this PID; exports also serialize in process.
  auto mutex_name=L"Local\\SFPrototypeControl-"+std::to_wstring(pid);
  Handle mutex(CreateMutexW(nullptr,FALSE,mutex_name.c_str()));require(mutex.h!=nullptr,"control mutex");
  DWORD lock=WaitForSingleObject(mutex.h,0);require(lock==WAIT_OBJECT_0 || lock==WAIT_ABANDONED,"another controller operation is active");
  struct Unlock {HANDLE h;~Unlock(){ReleaseMutex(h);}} unlock{mutex.h};
  Address module=find_module(pid,dll);
  auto target_export=[&](const char* name){return remote_export(module,name,[&](Address a,void* out,size_t count){SIZE_T got=0;return ReadProcessMemory(process.h,reinterpret_cast<void*>(a),out,count,&got) && got==count;});};
  if(op==L"install") {
   SFHConfig config{};config.size=sizeof config;config.version=1;
   std::ifstream file(std::filesystem::path(argv[5]),std::ios::binary);DeviceBindingPacket packet;
   require(file && file.read(reinterpret_cast<char*>(&packet),sizeof packet) && file.peek()==std::char_traits<char>::eof(),"binding packet");
   decode_bindings(packet);std::memcpy(config.paths,packet.paths,sizeof config.paths);
   std::pair<DWORD,HWND> target{pid,nullptr};EnumWindows(window_search,reinterpret_cast<LPARAM>(&target));
   require(target.second && target.second!=reinterpret_cast<HWND>(-1),"exactly one visible target window required");
   config.window=reinterpret_cast<uintptr_t>(target.second);
   export_rva(dll,"SFH_Install"); // Confirm local artifact before optional load.
   if(!module) {
    auto path=dll.wstring();Remote arg(process.h,(path.size()+1)*sizeof(wchar_t));arg.write(path.c_str(),(path.size()+1)*sizeof(wchar_t));
    invoke(process.h,remote_loader(pid),&arg);module=find_module(pid,dll);require(module!=0,"DLL not loaded");
   }
   Remote arg(process.h,sizeof config);arg.write(&config,sizeof config);
   DWORD result=invoke(process.h,target_export("SFH_Install"),&arg);std::cout<<"install="<<result<<"\n";return result==1?0:2;
  }
  require(module!=0,"runtime not installed at requested path");
  if(op==L"status" || op==L"status-json") {
   SFHStatus value{};Remote arg(process.h,sizeof value);arg.write(&value,sizeof value);
   require(invoke(process.h,target_export("SFH_Status2"),&arg)==1,"status request");arg.read(&value,sizeof value);
   require(value.size==sizeof value && value.version==2,"status ABI mismatch");
   value.detail[sizeof value.detail-1]=0;value.menu_detail[sizeof value.menu_detail-1]=0;
   if(op==L"status-json") {
    std::cout<<"{\"version\":"<<value.version<<",\"state\":"<<value.state<<",\"error\":"<<value.error
      <<",\"frame\":"<<value.frame<<",\"ticks\":"<<value.ticks<<",\"packets\":["<<value.packets[0]<<","<<value.packets[1]
      <<"],\"detail\":"<<json_string(value.detail)<<",\"menu_pending\":"<<value.menu_pending<<",\"menu_detail\":"<<json_string(value.menu_detail)<<"}\n";return 0;
   }
   std::cout<<"state="<<value.state<<" error="<<value.error<<" frame="<<value.frame<<" ticks="<<value.ticks
    <<" packets="<<value.packets[0]<<","<<value.packets[1]<<"\n"<<value.detail<<"\nmenu_pending="<<value.menu_pending<<" "<<value.menu_detail<<"\n";return 0;
  }
  const char* name=op==L"start"?"SFH_Start":op==L"stop"?"SFH_Stop":op==L"join"?"SFH_Join":op==L"ready"?"SFH_Ready":"SFH_Detach";
  DWORD result=invoke(process.h,target_export(name));std::cout<<(op==L"detach"?"detach_pending_or_complete=":"accepted=")<<result<<"\n";
  return result==1 || op==L"detach"?0:2;
 }catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}
}
