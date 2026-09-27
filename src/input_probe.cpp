#define NOMINMAX
#include <windows.h>
#include "input_core.hpp"
#include "json_text.hpp"
#include "input_identification.hpp"
#include <iostream>
#include <vector>
#include <string>
#include <array>
#include <chrono>
namespace {
struct Device {HANDLE handle;DWORD type;std::wstring name;};
std::vector<Device> devices() {
 UINT count=0;
 if(GetRawInputDeviceList(nullptr,&count,sizeof(RAWINPUTDEVICELIST))==UINT(-1))return {};
 std::vector<RAWINPUTDEVICELIST> rows(count);
 UINT got=GetRawInputDeviceList(rows.data(),&count,sizeof(RAWINPUTDEVICELIST));
 if(got==UINT(-1))return {};
 std::vector<Device> out;
 for(UINT i=0;i<got;++i) {
  auto d=rows[i];if(d.dwType!=RIM_TYPEKEYBOARD && d.dwType!=RIM_TYPEMOUSE)continue;
  UINT n=0;if(GetRawInputDeviceInfoW(d.hDevice,RIDI_DEVICENAME,nullptr,&n)==UINT(-1))continue;
  std::wstring name(n+1,L'\0');
  if(GetRawInputDeviceInfoW(d.hDevice,RIDI_DEVICENAME,name.data(),&n)==UINT(-1))continue;
  name.resize(wcslen(name.c_str()));out.push_back({d.hDevice,d.dwType,name});
 }
 return out;
}

std::string utf8(const std::wstring& text) {
 int n=WideCharToMultiByte(CP_UTF8,WC_ERR_INVALID_CHARS,text.data(),static_cast<int>(text.size()),nullptr,0,nullptr,nullptr);
 if(n<=0)throw std::runtime_error("device path encoding");
 std::string result(static_cast<size_t>(n),'\0');
 if(!WideCharToMultiByte(CP_UTF8,WC_ERR_INVALID_CHARS,text.data(),static_cast<int>(text.size()),result.data(),n,nullptr,nullptr))
  throw std::runtime_error("device path encoding");
 return result;
}
struct IdentifyContext {
 const std::vector<Device>& rows;
 sf::InputIdentification evidence;
 bool changed=false,failed=false;
 IdentifyContext(const std::vector<Device>& r,sf::IdentifyKind kind):rows(r),evidence(kind,r.size()){}
 void packet(const RAWINPUT& raw,UINT bytes) {
  for(size_t i=0;i<rows.size();++i) {
   if(!raw.header.hDevice || rows[i].handle!=raw.header.hDevice || rows[i].type!=raw.header.dwType)continue;
   if(raw.header.dwType==RIM_TYPEKEYBOARD && bytes>=offsetof(RAWINPUT,data)+sizeof(RAWKEYBOARD)) {
    auto& k=raw.data.keyboard;
    evidence.keyboard(i,k.VKey,(k.Flags&RI_KEY_BREAK)==0,(k.Flags&(RI_KEY_E0|RI_KEY_E1))!=0);
   } else if(raw.header.dwType==RIM_TYPEMOUSE && bytes>=offsetof(RAWINPUT,data)+sizeof(RAWMOUSE)) {
    auto& m=raw.data.mouse;
    evidence.mouse(i,(m.usFlags&MOUSE_MOVE_ABSOLUTE)!=0,m.lLastX,m.lLastY);
   }
  }
 }
};
LRESULT CALLBACK identify_proc(HWND hwnd,UINT msg,WPARAM wp,LPARAM lp) {
 if(msg==WM_NCCREATE) {
  auto cs=reinterpret_cast<CREATESTRUCTW*>(lp);
  SetWindowLongPtrW(hwnd,GWLP_USERDATA,reinterpret_cast<LONG_PTR>(cs->lpCreateParams));
 }
 auto ctx=reinterpret_cast<IdentifyContext*>(GetWindowLongPtrW(hwnd,GWLP_USERDATA));
 if(ctx) {
  if(msg==WM_INPUT_DEVICE_CHANGE)ctx->changed=true;
  if(msg==WM_INPUT)try {
   UINT n=0;
   if(GetRawInputData(reinterpret_cast<HRAWINPUT>(lp),RID_INPUT,nullptr,&n,sizeof(RAWINPUTHEADER))!=0 ||
      n<sizeof(RAWINPUTHEADER) || n>65536)throw std::runtime_error("raw input size");
   std::vector<unsigned char> bytes(n);UINT capacity=n;
   if(GetRawInputData(reinterpret_cast<HRAWINPUT>(lp),RID_INPUT,bytes.data(),&capacity,sizeof(RAWINPUTHEADER))!=n)
    throw std::runtime_error("raw input read");
   ctx->packet(*reinterpret_cast<const RAWINPUT*>(bytes.data()),n);
  }catch(...) {ctx->failed=true;} // Never unwind through a Windows callback.
 }
 return DefWindowProcW(hwnd,msg,wp,lp);
}
int identify(const std::string& kind,unsigned seconds,const std::vector<Device>& rows) {
 IdentifyContext context(rows,kind=="keyboard"?sf::IdentifyKind::Keyboard:sf::IdentifyKind::Mouse);
 struct Capture {
  WNDCLASSW wc{};
  HWND window=nullptr;
  bool registered=false,have_class=false;
  RAWINPUTDEVICE raw[2]={{1,6,0,nullptr},{1,2,0,nullptr}};
  bool close() {
   bool ok=true;
   if(registered) {
    for(auto& r:raw){r.dwFlags=RIDEV_REMOVE;r.hwndTarget=nullptr;}
    ok=RegisterRawInputDevices(raw,2,sizeof(RAWINPUTDEVICE))!=FALSE;registered=false;
   }
   if(window){ok=(DestroyWindow(window)!=FALSE) && ok;window=nullptr;}
   if(have_class){ok=(UnregisterClassW(wc.lpszClassName,wc.hInstance)!=FALSE) && ok;have_class=false;}
   return ok;
  }
  ~Capture(){close();}
 } capture;
 capture.wc.hInstance=GetModuleHandleW(nullptr);
 capture.wc.lpfnWndProc=identify_proc;capture.wc.lpszClassName=L"SFInputIdentification";
 if(!RegisterClassW(&capture.wc))throw std::runtime_error("identify window class");
 capture.have_class=true;
 capture.window=CreateWindowW(capture.wc.lpszClassName,L"",0,0,0,0,0,HWND_MESSAGE,nullptr,
     capture.wc.hInstance,&context);
 if(!capture.window)throw std::runtime_error("identify window");
 for(auto& r:capture.raw){r.dwFlags=RIDEV_INPUTSINK|RIDEV_DEVNOTIFY;r.hwndTarget=capture.window;}
 if(!RegisterRawInputDevices(capture.raw,2,sizeof(RAWINPUTDEVICE)))throw std::runtime_error("identify registration");
 capture.registered=true;
 // Registration notifications may cover existing devices. Drain setup messages
 // before beginning the measured interval; keyboard menu Enter is never counted.
 MSG msg{};
 while(PeekMessageW(&msg,nullptr,0,0,PM_REMOVE)){TranslateMessage(&msg);DispatchMessageW(&msg);}
 context.changed=false;
 auto until=GetTickCount64()+seconds*1000ULL;
 while(GetTickCount64()<until && !context.changed && !context.failed) {
  unsigned batch=0;
  while(batch++<256 && PeekMessageW(&msg,nullptr,0,0,PM_REMOVE)){TranslateMessage(&msg);DispatchMessageW(&msg);}
  MsgWaitForMultipleObjects(0,nullptr,FALSE,16,QS_ALLINPUT);
 }
 auto after=devices();
 if(after.size()!=rows.size())context.changed=true;
 for(const auto& row:rows) {
  if(std::none_of(after.begin(),after.end(),[&](const Device& d){
   return d.handle==row.handle && d.type==row.type && d.name==row.name;}))context.changed=true;
 }
 const bool removed=capture.close();
 const int selected=context.evidence.selected();
 const char* status=context.failed?"input_error":context.changed?"devices_changed":!removed?"cleanup_failed":
     selected==-2?"ambiguous":selected==-1?"timeout":"selected";
 std::cout<<"{\"version\":1,\"type\":"<<sf::json_string(kind)<<",\"status\":"<<sf::json_string(status)
     <<",\"registrations_removed\":"<<(removed?"true":"false")<<",\"devices\":[";
 bool comma=false;
 for(size_t i=0;i<rows.size();++i) {
  const auto& a=context.evidence.activity()[i];
  if(!a.taps && !a.motions)continue;
  if(comma)std::cout<<",";comma=true;
  std::cout<<"{\"path\":"<<sf::json_string(utf8(rows[i].name))<<",\"taps\":"<<a.taps
      <<",\"motions\":"<<a.motions<<",\"distance\":"<<a.distance
      <<",\"qualified\":"<<(context.evidence.qualified(i)?"true":"false")<<"}";
 }
 std::cout<<"]}\n";
 return context.failed || !removed?5:0;
}

sf::InputQueue queue;
std::array<HANDLE,4> bindings{};
unsigned key_edges[2]{},motions[2]{};
LRESULT CALLBACK proc(HWND hwnd,UINT msg,WPARAM wp,LPARAM lp) {
 if(msg==WM_INPUT) {
  UINT n=0;
  if(GetRawInputData(reinterpret_cast<HRAWINPUT>(lp),RID_INPUT,nullptr,&n,sizeof(RAWINPUTHEADER))==0 && n<=65536 && n>=sizeof(RAWINPUTHEADER)) {
   std::vector<unsigned char> bytes(n);
   if(GetRawInputData(reinterpret_cast<HRAWINPUT>(lp),RID_INPUT,bytes.data(),&n,sizeof(RAWINPUTHEADER))==n) {
    auto raw=reinterpret_cast<const RAWINPUT*>(bytes.data());
    for(unsigned role=0;role<2;++role) {
     if(raw->header.dwType==RIM_TYPEKEYBOARD && n>=offsetof(RAWINPUT,data)+sizeof(RAWKEYBOARD) && raw->header.hDevice==bindings[role*2])
       queue.keyboard(role,queue.generation(),raw->data.keyboard.VKey,raw->data.keyboard.MakeCode,raw->data.keyboard.Flags);
     if(raw->header.dwType==RIM_TYPEMOUSE && n>=offsetof(RAWINPUT,data)+sizeof(RAWMOUSE) && raw->header.hDevice==bindings[role*2+1]) {
       auto& m=raw->data.mouse;queue.mouse(role,queue.generation(),m.usFlags,m.usButtonFlags,static_cast<short>(m.usButtonData),m.lLastX,m.lLastY);
     }
    }
   }
  }
 }
 if(msg==WM_INPUT_DEVICE_CHANGE && wp==GIDC_REMOVAL) {
  for(unsigned i=0;i<4;++i)if(reinterpret_cast<HANDLE>(lp)==bindings[i])queue.device_removed(i/2);
 }
 return DefWindowProcW(hwnd,msg,wp,lp);
}
}
int main(int argc,char** argv) {
 auto rows=devices();
 if(argc==2 && std::string(argv[1])=="--json") {
  std::cout<<"[";bool comma=false;
  for(size_t i=0;i<rows.size();++i){auto& row=rows[i];
   int n=WideCharToMultiByte(CP_UTF8,WC_ERR_INVALID_CHARS,row.name.data(),static_cast<int>(row.name.size()),nullptr,0,nullptr,nullptr);
   if(n<=0)return 2;std::string name(static_cast<size_t>(n),'\0');
   if(!WideCharToMultiByte(CP_UTF8,WC_ERR_INVALID_CHARS,row.name.data(),static_cast<int>(row.name.size()),name.data(),n,nullptr,nullptr))return 2;
   if(comma)std::cout<<",";comma=true;
   std::cout<<"{\"index\":"<<i<<",\"type\":\""<<(row.type==RIM_TYPEKEYBOARD?"keyboard":"mouse")<<"\",\"path\":"<<sf::json_string(name)<<"}";
  }std::cout<<"]\n";return 0;
 }
 if(argc==1 || (argc==2 && std::string(argv[1])=="--list")) {
  for(size_t i=0;i<rows.size();++i)std::wcout<<i<<L" "<<(rows[i].type==RIM_TYPEKEYBOARD?L"keyboard ":L"mouse ")<<rows[i].name<<L"\n";
  std::cout<<"List only. No input registration, game launch or injection.\n";return 0;
 }
 if(argc>1 && std::string(argv[1])=="--identify") {
  try {
   if(argc!=4 || (std::string(argv[2])!="keyboard" && std::string(argv[2])!="mouse"))throw std::runtime_error("identify requires keyboard|mouse seconds");
   std::string duration=argv[3];
   if(duration.empty() || duration.find_first_not_of("0123456789")!=std::string::npos)throw std::runtime_error("invalid identify duration");
   auto seconds=std::stoul(duration);
   if(!seconds || seconds>15)throw std::runtime_error("identify duration must be 1..15");
   return identify(argv[2],static_cast<unsigned>(seconds),rows);
  }catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}
 }
 if(argc!=7 || std::string(argv[1])!="--watch") {
  std::cerr<<"Usage: sf_input_probe --list\n       sf_input_probe --identify keyboard|mouse seconds\n       sf_input_probe --watch K0 K1 M0 M1 seconds\n"
    <<"Watch selected devices in this standalone process; reports counts only.\n";return 1;
 }
 try {
  auto number=[](const char* text){size_t used=0;std::string s=text;auto n=std::stoul(s,&used);if(s.empty() || s.find_first_not_of("0123456789")!=std::string::npos || used!=s.size() || n>10000)throw std::runtime_error("invalid number");return n;};
  unsigned indexes[4]={static_cast<unsigned>(number(argv[2])),static_cast<unsigned>(number(argv[4])),
     static_cast<unsigned>(number(argv[3])),static_cast<unsigned>(number(argv[5]))};
  unsigned seconds=static_cast<unsigned>(number(argv[6]));
  if(!seconds || seconds>300)throw std::runtime_error("duration must be 1..300 seconds");
  for(unsigned i=0;i<4;++i) {
   if(indexes[i]>=rows.size() || rows[indexes[i]].type!=static_cast<DWORD>(i%2?RIM_TYPEMOUSE:RIM_TYPEKEYBOARD))throw std::runtime_error("device type/index mismatch");
   for(unsigned j=0;j<i;++j)if(indexes[i]==indexes[j])throw std::runtime_error("four distinct devices required");
   bindings[i]=rows[indexes[i]].handle;
  }
  WNDCLASSW wc{};wc.hInstance=GetModuleHandleW(nullptr);wc.lpfnWndProc=proc;wc.lpszClassName=L"SFOfflineInputProbe";
  if(!RegisterClassW(&wc))return 2;
  HWND window=CreateWindowW(wc.lpszClassName,L"",0,0,0,0,0,HWND_MESSAGE,nullptr,wc.hInstance,nullptr);
  if(!window)return 3;
  RAWINPUTDEVICE raw[2]={{1,6,RIDEV_INPUTSINK|RIDEV_DEVNOTIFY,window},{1,2,RIDEV_INPUTSINK|RIDEV_DEVNOTIFY,window}};
  if(!RegisterRawInputDevices(raw,2,sizeof(RAWINPUTDEVICE)))return 4;
  queue.start();auto until=GetTickCount64()+seconds*1000ULL;uint64_t frame=0;
  while(GetTickCount64()<until && !queue.fault()) {
   MSG msg{};while(PeekMessageW(&msg,nullptr,0,0,PM_REMOVE)){TranslateMessage(&msg);DispatchMessageW(&msg);}
   for(unsigned role=0;role<2;++role)for(auto& e:queue.frame(role,frame).events)
     if(e.kind==sf::Event::Key)++key_edges[role];else ++motions[role];
   ++frame;MsgWaitForMultipleObjects(0,nullptr,FALSE,16,QS_ALLINPUT);
  }
  queue.stop();for(auto& r:raw){r.dwFlags=RIDEV_REMOVE;r.hwndTarget=nullptr;}
  bool removed=RegisterRawInputDevices(raw,2,sizeof(RAWINPUTDEVICE))!=0;DestroyWindow(window);UnregisterClassW(wc.lpszClassName,wc.hInstance);
  std::cout<<"P1 edges="<<key_edges[0]<<" axes="<<motions[0]<<"; P2 edges="<<key_edges[1]<<" axes="<<motions[1]
    <<"; fault="<<queue.fault()<<"; registrations_removed="<<removed<<"\n";
  return queue.fault() || !removed?5:0;
 }catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}
}
