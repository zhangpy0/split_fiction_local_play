// Compile the exact production host in a standalone fixture. Only external
// boundaries (EXE identity, native input functions, devices/focus) are replaced.
// Production DLL has no test-mode flag, export or hash bypass.
#include "host_memory.hpp"
#include "native_adapter.hpp"
#include "host_topology.hpp"
#include "menu_native.hpp"
#include <iostream>
#include <thread>
namespace fixture {
using namespace sf;
Address image=0;
HWND window=nullptr;
bool focused=true,held=false;
unsigned originals=0,refs=0,reset_count[2]{},edges[2]{};
Address components[2]{};
const wchar_t* paths[]={L"\\\\?\\fixture-k0",L"\\\\?\\fixture-m0",L"\\\\?\\fixture-k1",L"\\\\?\\fixture-m1"};
HMODULE module(LPCWSTR name){return name?GetModuleHandleW(name):reinterpret_cast<HMODULE>(image);}
HWND WINAPI foreground(){return focused?window:nullptr;}
SHORT WINAPI async_key(int key){return held && key=='W'?SHORT(-32768):0;}
std::string hash(const std::wstring&){return profile::sha256;}
UINT WINAPI devices(PRAWINPUTDEVICELIST list,PUINT count,UINT){
 if(!list){*count=4;return 0;}if(*count<4)return UINT_MAX;
 for(unsigned i=0;i<4;++i)list[i]={reinterpret_cast<HANDLE>(uintptr_t(i)+10),DWORD(i&1?RIM_TYPEMOUSE:RIM_TYPEKEYBOARD)};
 *count=4;return 4;
}
UINT WINAPI info(HANDLE h,UINT,LPVOID out,PUINT size){
 auto i=reinterpret_cast<uintptr_t>(h)-10;if(i>=4)return UINT_MAX;
 auto n=static_cast<UINT>(wcslen(paths[i])+1);if(!out){*size=n;return 0;}
 if(*size<n)return UINT_MAX;memcpy(out,paths[i],n*sizeof(wchar_t));*size=n;return n;
}
UINT WINAPI data(HRAWINPUT h,UINT command,LPVOID out,PUINT size,UINT){
 auto raw=reinterpret_cast<RAWINPUT*>(h);UINT n=command==RID_HEADER?UINT(sizeof(RAWINPUTHEADER)):raw->header.dwSize;
 if(*size<n)return UINT_MAX;memcpy(out,raw,n);*size=n;return n;
}
LRESULT WINAPI default_proc(HWND h,UINT m,WPARAM w,LPARAM l){return m==WM_INPUT?0:DefWindowProcW(h,m,w,l);}
void original(void*,float){++originals;}
unsigned role(void* c){return reinterpret_cast<Address>(c)==components[0]?0:1;}
FKey* assign(FKey* o,const FKey* i){*o=*i;++refs;return o;}
FKey* codes(void*,FKey* o,int vk,int){*o={static_cast<uint64_t>(vk),1,1};++refs;return o;}
void details(FKey*){}
void destroy(FKey*){require(refs>0,"reference underflow");--refs;}
bool key(void* c,FKey* k,int,unsigned char){++edges[role(c)];destroy(k);return true;}
bool axis(void*,FKey* k,float,uint64_t,int){destroy(k);return true;}
void reset(void* c){++reset_count[role(c)];}
class Menu {
    sf::MenuSnapshot snapshot_{1,2,3,0,{3,0},{2,2},{false,false}};
public:
    Menu(sf::Address,sf::Host){}
    const char* diagnostic()const{return "fixture_provider";}
    sf::MenuOps ops(){return {
        [this](sf::MenuSnapshot& s){s=snapshot_;return true;},[]{return uintptr_t(4);},
        [](uintptr_t){return true;},[](uintptr_t){return true;},[](uintptr_t){return true;},[](uintptr_t){return true;},
        [](uintptr_t){},[](uintptr_t){},[this](uintptr_t id){snapshot_.identities[1]=id;},[](uintptr_t){},
        [this](uintptr_t id,unsigned r){snapshot_.selected[id==3?0:1]=r;},
        [this](uintptr_t id,bool r){snapshot_.ready[id==3?0:1]=r;}};}
};
class Adapter:public Backend {
 NativeAdapter native_;
public:
 Adapter(Address b,Host h,std::array<Lease,2> l,NativeCalls):native_(b,std::move(h),l,
     NativeCalls{assign,codes,details,destroy,fixture::key,axis,fixture::reset}){}
 bool validate_profile(Address tick=0){return native_.validate_profile(tick);}
 bool game_thread() const override{return native_.game_thread();}
 bool ready() override{return native_.ready();}
 Life life(unsigned r) override{return native_.life(r);}
 bool neutral(unsigned r) override{return native_.neutral(r);}
 bool save(unsigned r,TypeState& s) override{return native_.save(r,s);}
 bool keyboard_type(unsigned r) override{return native_.keyboard_type(r);}
 bool deliver(unsigned r,const Event& e) override{return native_.deliver(r,e);}
 bool reset(unsigned r) override{return native_.reset(r);}
 bool restore(unsigned r,const TypeState& s) override{return native_.restore(r,s);}
};
}
#include "tick_gate.hpp"
namespace fixture {
class Gate:public sf::TickGate {
public:
 void install(void** slot,void*,void* callback) {
  *slot=reinterpret_cast<void*>(&fixture::original);
  sf::TickGate::install(slot,reinterpret_cast<void*>(&fixture::original),callback);
 }
};
}
#define GetForegroundWindow fixture::foreground
#define GetAsyncKeyState fixture::async_key
#define GetRawInputDeviceList fixture::devices
#define GetRawInputDeviceInfoW fixture::info
#define GetRawInputData fixture::data
#define DefWindowProcW fixture::default_proc
#include "dual_capture.hpp"
#define GetModuleHandleW fixture::module
#define file_sha256 fixture::hash
#define NativeAdapter fixture::Adapter
#define TickGate fixture::Gate
#define NativeMenu fixture::Menu
#include "../src/runtime_module.cpp"
#undef NativeMenu
#undef TickGate
#undef NativeAdapter
#undef file_sha256
#undef GetModuleHandleW
#undef GetForegroundWindow
#undef GetAsyncKeyState
#undef GetRawInputDeviceList
#undef GetRawInputDeviceInfoW
#undef GetRawInputData
#undef DefWindowProcW
namespace fixture {
template<class T> void put(Address a,T value){memcpy(reinterpret_cast<void*>(a),&value,sizeof value);}
Address block(){auto p=VirtualAlloc(nullptr,0x10000,MEM_COMMIT|MEM_RESERVE,PAGE_READWRITE);require(p!=nullptr,"fixture allocation");return reinterpret_cast<Address>(p);}
}
int main(int argc,char** argv){
 using namespace fixture;
 unsigned checks=0;const char* stage="setup";auto check=[&](bool b){require(b,stage);++checks;};
 try {
  image=reinterpret_cast<Address>(VirtualAlloc(nullptr,profile::image_size,MEM_COMMIT|MEM_RESERVE,PAGE_READWRITE));check(image!=0);
  IMAGE_DOS_HEADER dos{};dos.e_magic=IMAGE_DOS_SIGNATURE;dos.e_lfanew=0x100;put(image,dos);
  IMAGE_NT_HEADERS64 nt{};nt.Signature=IMAGE_NT_SIGNATURE;nt.FileHeader.Machine=IMAGE_FILE_MACHINE_AMD64;
  nt.FileHeader.TimeDateStamp=profile::timestamp;nt.OptionalHeader.Magic=IMAGE_NT_OPTIONAL_HDR64_MAGIC;nt.OptionalHeader.SizeOfImage=profile::image_size;put(image+0x100,nt);
  for(auto s:profile::signatures)memcpy(reinterpret_cast<void*>(image+s.rva),s.bytes,16);
  put(image+profile::tick_slot,image+profile::tick);
  put(image+profile::raw_register_iat,reinterpret_cast<void*>(&RegisterRawInputDevices));
  Address control_fn=image+0x1000;const unsigned char ret_zero[]={0x31,0xc0,0xc3};memcpy(reinterpret_cast<void*>(control_fn),ret_zero,3);
  DWORD previous=0;check(VirtualProtect(reinterpret_cast<void*>(control_fn),0x1000,PAGE_EXECUTE_READ,&previous)!=FALSE);
  FlushInstructionCache(GetCurrentProcess(),reinterpret_cast<void*>(control_fn),3);
  put(image+profile::component_vtable+0x2a0,control_fn);
  Address profiles=block(),online=block();
  Address world=block(),gi=block(),lobby=block(),player[2]={block(),block()},id[2]={block(),block()},local=block(),view=block();
  components[0]=block();components[1]=block();
  Address objects=block(),chunk=block();put(image+profile::objects_chunks,objects);put(objects,chunk);put(image+profile::objects_count,20);
  put(image+profile::object_reject_mask,0u);
  unsigned index=0;for(Address a:{world,gi,lobby,player[0],player[1],id[0],id[1],local,view,components[0],components[1],profiles,online}) {
   put(a+12,index);put(chunk+index*24,a);put(chunk+index*24+16,index+100);++index;
  }
  Address players=block(),members=block(),locals=block(),player_vtable=block();
  // Locally-controlled virtual must point inside the verified module.
  put(player_vtable+0x2a0,control_fn);
  put(world+0x1d8,gi);put(gi+0x330,lobby);put(gi+0x300,players);put(gi+0x308,2);put(gi+0x30c,4);
  put(lobby+0x40,members);put(lobby+0x48,2);put(lobby+0x4c,4);put(lobby+0x50,uint8_t(4));
  put(gi+0x38,locals);put(gi+0x40,1);put(gi+0x44,1);put(locals,local);put(local+0x78,view);
  put(view,image+profile::viewport_vtable);put(view+0x80,gi);
  put(image+profile::key_manager_global,Address(1));
  for(unsigned r=0;r<2;++r){
   put(players+r*8,player[r]);put(player[r],player_vtable);put(player[r]+0x3d0,uint8_t(r));put(player[r]+0x428,components[r]);
   put(components[r],image+profile::component_vtable);put(components[r]+0xe0,player[r]);put(components[r]+0xe8,world);
   put(components[r]+0x118,player[r]);put(components[r]+0x350,id[r]);put(components[r]+0x120,uint8_t(2));put(components[r]+0x121,uint8_t(2));
   put(id[r],image+profile::identity_vtable);put(id[r]+0x30,uint8_t(1));
   put(lobby+0x28+r*8,id[r]);put(members+r*16,id[r]);put(members+r*16+8,uint8_t(r));put(members+r*16+9,uint8_t(1));
  }
  WNDCLASSW wc{};wc.hInstance=GetModuleHandleW(nullptr);wc.lpfnWndProc=DefWindowProcW;wc.lpszClassName=L"SFHostIntegration";
  check(RegisterClassW(&wc)!=0);window=CreateWindowW(wc.lpszClassName,L"",0,0,0,0,0,HWND_MESSAGE,nullptr,wc.hInstance,nullptr);check(window!=nullptr);
  RAWINPUTDEVICE prior{1,2,0,window};check(RegisterRawInputDevices(&prior,1,sizeof prior)!=FALSE);
  if(argc==2 && std::string(argv[1])=="native-menu") {
   put(gi,image+profile::gi_vtable);put(gi+0x2a0,profiles);put(gi+0x340,online);put(lobby+0x38,id[0]);
   put(lobby+0x50,uint8_t(0));
   DWORD protect=0;check(VirtualProtect(reinterpret_cast<void*>(control_fn),0x1000,PAGE_READWRITE,&protect)!=FALSE);
   auto getter=control_fn+0x20;const unsigned char load[]={0x48,0xb8};memcpy(reinterpret_cast<void*>(getter),load,2);
   put(getter+2,world);put(getter+10,uint8_t(0xc3));
   auto ret_one=control_fn+0x40;const unsigned char one[]={0xb8,1,0,0,0,0xc3};memcpy(reinterpret_cast<void*>(ret_one),one,6);
   check(VirtualProtect(reinterpret_cast<void*>(control_fn),0x1000,PAGE_EXECUTE_READ,&protect)!=FALSE);
   FlushInstructionCache(GetCurrentProcess(),reinterpret_cast<void*>(control_fn),0x1000);
   put(image+profile::gi_vtable+0x188,getter);put(image+profile::identity_vtable+0x2d8,ret_one);
   put(image+profile::identity_vtable+0x330,control_fn);
   Host h;h.game_thread=[] {return true;};h.read=read_memory;h.write=write_memory;
   sf::NativeMenu native_menu(image,h);MenuSnapshot m{};
   check(native_menu.snapshot(m) && m.gi==gi && m.owner==id[0]);
   // A valid owner with zero occupied seats is normal for local lobby creation.
   put(members,Address(0));put(members+16,Address(0));
   sf::NativeMenu empty_lobby(image,h);MenuSnapshot empty_snapshot{};
   check(empty_lobby.snapshot(empty_snapshot) && empty_snapshot.owner==id[0] &&
         !empty_snapshot.identities[0] && !empty_snapshot.identities[1]);
   check(empty_lobby.local(id[0]) && empty_lobby.engaged(id[0]));
   check(std::string(empty_lobby.diagnostic()).find("members=0 owner_seated=0")!=std::string::npos);
   put(members,id[1]);
   sf::NativeMenu separate_owner(image,h);MenuSnapshot separate_snapshot{};
   check(separate_owner.snapshot(separate_snapshot) && separate_snapshot.owner==id[0] &&
         separate_snapshot.identities[0]==id[1] && !separate_snapshot.identities[1]);
   check(separate_owner.local(id[0]) && separate_owner.local(id[1]));
   auto owner_index=read<unsigned>(id[0]+12);
   auto owner_serial=read<unsigned>(chunk+owner_index*24+16);
   put(chunk+owner_index*24+16,owner_serial+1);
   check(!separate_owner.snapshot(separate_snapshot) &&
         std::string(separate_owner.diagnostic()).find("snapshot=owner_replaced")==0);
   put(chunk+owner_index*24+16,owner_serial);
   put(members,id[0]);put(members+16,id[1]);

   check(std::string(native_menu.diagnostic()).find("snapshot=ok")==0);
   put(lobby+0x48,1);
   sf::NativeMenu bad_shape(image,h);
   check(!bad_shape.snapshot(m) && std::string(bad_shape.diagnostic()).find("snapshot=members_shape") == 0);
   check(std::string(bad_shape.diagnostic()).find("num=1")!=std::string::npos);
   put(lobby+0x48,2);
   put(gi+0x2a0,Address(0));
   sf::NativeMenu bad_profile(image,h);
   check(!bad_profile.snapshot(m) && std::string(bad_profile.diagnostic()).find("snapshot=profile_stamp null=1")==0);
   put(gi+0x2a0,profiles);
   put(gi,Address(0));
   sf::NativeMenu missing_gi(image,h);
   check(!missing_gi.snapshot(m) && std::string(missing_gi.diagnostic()).find("snapshot=gi_not_found")==0);
   check(std::string(missing_gi.diagnostic()).find("vt_matches=0")!=std::string::npos);
   put(gi,image+profile::gi_vtable);
   put(gi+8,0x10u);
   sf::NativeMenu template_gi(image,h);
   check(!template_gi.snapshot(m) && std::string(template_gi.diagnostic()).find("templates=1")!=std::string::npos);
   put(gi+8,0u);
   check(native_menu.local(id[0]) && native_menu.engaged(id[0]));
   put(gi+0x340,profiles);check(!native_menu.snapshot(m));put(gi+0x340,online);
   check(std::string(native_menu.diagnostic()).find("snapshot=online_replaced")==0);
   check(native_menu.snapshot(m));
   auto identity_index=read<unsigned>(id[0]+12);put(chunk+identity_index*24+16,999u);
   check(!native_menu.snapshot(m));
   check(std::string(native_menu.diagnostic()).find("snapshot=member_replaced")==0);
   RAWINPUTDEVICE remove{1,2,RIDEV_REMOVE,nullptr};check(RegisterRawInputDevices(&remove,1,sizeof remove)!=FALSE);
   DestroyWindow(window);UnregisterClassW(wc.lpszClassName,wc.hInstance);
   std::cout<<"{\"passed\":"<<checks<<"}\n";return 0;
  }
  SFHConfig config{};config.size=sizeof config;config.version=1;config.window=reinterpret_cast<uintptr_t>(window);
  for(unsigned r=0;r<4;++r)for(unsigned i=0;paths[r][i];++i)config.paths[r][i]=static_cast<uint16_t>(paths[r][i]);
  check(SFH_Install(&config)==1);
  SFHStatus s{};auto snapshot=[&](){check(SFH_Status2(&s)==1);return s.state;};
  check(snapshot()==1 && !capture.pending());
  using TickFn=void(*)(void*,float);
  auto cached=reinterpret_cast<TickFn>(read<Address>(image+profile::tick_slot));
  uint32_t frame=0;
  auto tick_frame=[&](){put(image+profile::frame_number,++frame);cached(reinterpret_cast<void*>(components[0]),0.016f);cached(reinterpret_cast<void*>(components[1]),0.016f);};
  tick_frame();tick_frame();check(originals==4 && snapshot()==1);
  if(argc==2 && std::string(argv[1])=="menu-pump") {
   uint32_t result=0;std::thread worker([&]{result=SFH_Join(nullptr);});worker.join();
   check(result==1 && snapshot()==1 && s.menu_pending==1);
   auto until=GetTickCount64()+2000;
   while(GetTickCount64()<until && s.menu_pending){
    MSG m{};while(PeekMessageW(&m,nullptr,0,0,PM_REMOVE)){TranslateMessage(&m);DispatchMessageW(&m);}
    SFH_Status2(&s);MsgWaitForMultipleObjects(0,nullptr,FALSE,10,QS_ALLINPUT);
   }
   check(!s.menu_pending && std::string(s.menu_detail).find("menu_joined_verified")==0);
   check(s.ticks==4 && !capture.pending());
   check(SFH_Stop(nullptr)==1);check(SFH_Join(nullptr)==1);check(SFH_Stop(nullptr)==1);
   check(!commands.stop && !menu->pending());
   std::thread detacher([&]{result=SFH_Detach(nullptr);});detacher.join();check(result==1 && snapshot()==5 && !menu_hook.pending() && !menu_timer);
  }else if(argc==2 && std::string(argv[1])=="observe-detach") {
   uint32_t result=0;std::thread worker([&]{result=SFH_Detach(nullptr);});worker.join();
   check(result==1 && snapshot()==5);tick_frame();check(originals==6 && s.ticks==4);
  }else{
   check(SFH_Start(nullptr)==1);
   put(lobby+0x50,uint8_t(3));tick_frame();check(snapshot()==2 && !capture.pending() && !s.components[0]);
   put(lobby+0x50,uint8_t(4));held=true;tick_frame();tick_frame();tick_frame();
   check(snapshot()==2 && std::string(s.detail)=="waiting_for_key_release");
   held=false;tick_frame();check(snapshot()==3 && capture.pending());
   check(read<uint8_t>(components[0]+0x120)==1 && read<uint8_t>(components[1]+0x120)==1);
   RAWINPUT raw{};raw.header={RIM_TYPEKEYBOARD,offsetof(RAWINPUT,data)+sizeof(RAWKEYBOARD),reinterpret_cast<HANDLE>(12),RIM_INPUT};
   raw.data.keyboard.VKey='W';raw.data.keyboard.MakeCode=0x11;
   SendMessageW(window,WM_INPUT,RIM_INPUT,reinterpret_cast<LPARAM>(&raw));tick_frame();
   check(edges[0]==0 && edges[1]==1 && refs==1);check(snapshot()==3 && s.packets[1]==1);
    // Death/respawn and special encounters temporarily raise the gameplay/UI
    // gate. Restore OS input, settle the old session, then resume only the same
    // local lobby identities after stable frames.
    put(gi+0x3bd,uint8_t(1));SendMessageW(window,WM_TIMER,0x53464b42,0);
    check(snapshot()==4 && resume_intent.pending && !capture.pending());
    put(gi+0x3bd,uint8_t(0));
    for(unsigned i=0;i<8 && s.state!=3;++i)tick_frame();
    check(snapshot()==3 && capture.pending() && !resume_intent.pending &&
        std::string(s.detail).find("automatically resumed")!=std::string::npos);
    // A new local identity must never inherit the old session's automatic intent.
    auto identity_index=read<unsigned>(id[1]+12);
    auto identity_serial=read<unsigned>(chunk+identity_index*24+16);
    put(gi+0x3bd,uint8_t(1));SendMessageW(window,WM_TIMER,0x53464b42,0);
    auto replacement_stop=snapshot();
    check(replacement_stop==4);check(resume_intent.pending);check(!capture.pending());
    check(SFH_Join(nullptr)==0 && SFH_Ready(nullptr)==0);
    for(unsigned i=0;i<5 && session->state()!=Session::State::Idle;++i)tick_frame();
    check(session->state()==Session::State::Idle && resume_intent.pending);
    put(gi+0x3bd,uint8_t(0));put(chunk+identity_index*24+16,identity_serial+1);tick_frame();
    check(snapshot()==1 && !resume_intent.pending && !capture.pending() &&
        std::string(s.detail).find("identities changed")!=std::string::npos);
    put(chunk+identity_index*24+16,identity_serial);
    check(SFH_Start(nullptr)==1);
    for(unsigned i=0;i<12 && snapshot()!=3;++i)tick_frame();check(snapshot()==3);
    stage="F8 resume cancellation";
    // F8 while an automatic resume is pending cancels it without a GUI trip.
    put(gi+0x3bd,uint8_t(1));SendMessageW(window,WM_TIMER,0x53464b42,0);
    auto hotkey_stop=snapshot();
    check(hotkey_stop==4);check(resume_intent.pending);check(!capture.pending());
    for(unsigned i=0;i<5 && session->state()!=Session::State::Idle;++i)tick_frame();
    check(session->state()==Session::State::Idle && resume_intent.pending);
    PostMessageW(window,WM_KEYDOWN,VK_F8,0);
    auto stop_until=GetTickCount64()+2000;MSG stop_message{};
    while(resume_intent.pending && GetTickCount64()<stop_until) {
     while(PeekMessageW(&stop_message,nullptr,0,0,PM_REMOVE)){TranslateMessage(&stop_message);DispatchMessageW(&stop_message);}
     if(resume_intent.pending)MsgWaitForMultipleObjects(0,nullptr,FALSE,10,QS_ALLINPUT);
    }
    check(!resume_intent.pending && !commands.start && snapshot()==1);
    put(gi+0x3bd,uint8_t(0));check(SFH_Start(nullptr)==1);
    for(unsigned i=0;i<12 && snapshot()!=3;++i)tick_frame();check(snapshot()==3);
    stage="special scene plus focus recovery";
    // If focus is lost while a special-scene resume is pending, keep waiting.
    // Returning foreground resumes only after the normal safety gates pass.
    put(gi+0x3bd,uint8_t(1));SendMessageW(window,WM_TIMER,0x53464b42,0);
    check(snapshot()==4 && resume_intent.pending && !capture.pending());
    SendMessageW(window,WM_KILLFOCUS,0,0);focused=false;
    check(observed_focus_loss.load());
    for(unsigned i=0;i<5 && session->state()!=Session::State::Idle;++i)tick_frame();
    put(gi+0x3bd,uint8_t(0));
    for(unsigned i=0;i<12 && std::string(status.detail).find("foreground")==std::string::npos;++i)tick_frame();
    check(snapshot()==2 && resume_intent.pending && !capture.pending() &&
        std::string(s.detail).find("foreground")!=std::string::npos);
    focused=true;for(unsigned i=0;i<12 && snapshot()!=3;++i)tick_frame();
    check(snapshot()==3 && !resume_intent.pending && capture.pending());
   stage="explicit stop while paused";
   // Stop while paused: real window timer restores OS capture without Tick.
   auto reset_before_pause=reset_count[0];check(reset_count[1]==reset_before_pause);
   put(gi+0x368,1);check(SFH_Stop(nullptr)==1);SendMessageW(window,WM_TIMER,0x53464b42,0);
    check(snapshot()==4 && !capture.pending() && reset_count[0]==reset_before_pause &&
        reset_count[1]==reset_before_pause && !resume_intent.pending);
   put(gi+0x368,0);tick_frame();tick_frame();tick_frame();
    check(snapshot()==1 && refs==0 && reset_count[0]==reset_before_pause+1 &&
        reset_count[1]==reset_before_pause+1);
   check(read<uint8_t>(components[0]+0x120)==2 && read<uint8_t>(components[1]+0x120)==2);
    check(SFH_Start(nullptr)==1);for(unsigned i=0;i<12 && snapshot()!=3;++i)tick_frame();check(snapshot()==3);
    stage="plain focus recovery";
    focused=false;SendMessageW(window,WM_TIMER,0x53464b42,0);
    auto focus_stop=snapshot();check(focus_stop==4);check(!capture.pending());check(resume_intent.pending);
    for(unsigned i=0;i<5 && session->state()!=Session::State::Idle;++i)tick_frame();
    check(snapshot()==2 && resume_intent.pending);
    focused=true;for(unsigned i=0;i<12 && snapshot()!=3;++i)tick_frame();
    check(snapshot()==3 && refs==0 && !resume_intent.pending);
    stage="F9 continue";
    check(SFH_Stop(nullptr)==1);SendMessageW(window,WM_TIMER,0x53464b42,0);
    for(unsigned i=0;i<8 && snapshot()!=1;++i)tick_frame();
    check(snapshot()==1 && !capture.pending() && !resume_intent.pending);
    capture.fail("bound device removed");
    PostMessageW(window,WM_KEYDOWN,VK_F9,0);
    MSG rejected_message{};auto reject_until=GetTickCount64()+250;
    while(GetTickCount64()<reject_until) {
     while(PeekMessageW(&rejected_message,nullptr,0,0,PM_REMOVE)){TranslateMessage(&rejected_message);DispatchMessageW(&rejected_message);}
     MsgWaitForMultipleObjects(0,nullptr,FALSE,10,QS_ALLINPUT);
    }
    check(!commands.start && snapshot()==1);
    // Test-only reset of the capture fault via a complete takeover/restore;
    // production requires correcting the device fault or restarting.
    capture.begin();check(capture.pending());check(capture.restore());
    // F9 reaches the permanent game-thread message hook while capture is idle.
    PostMessageW(window,WM_KEYDOWN,VK_F9,0);
    PostMessageW(window,WM_KEYUP,VK_F9,0);
    MSG continue_message{};auto f9_until=GetTickCount64()+2000;
    unsigned swallowed_f9=0;
    while(!commands.start && GetTickCount64()<f9_until) {
     while(PeekMessageW(&continue_message,nullptr,0,0,PM_REMOVE)){
      if(continue_message.message==WM_NULL && continue_message.wParam==VK_F9)++swallowed_f9;
      TranslateMessage(&continue_message);DispatchMessageW(&continue_message);
     }
     if(!commands.start)MsgWaitForMultipleObjects(0,nullptr,FALSE,10,QS_ALLINPUT);
    }
    while(PeekMessageW(&continue_message,nullptr,0,0,PM_REMOVE)){
     if(continue_message.message==WM_NULL && continue_message.wParam==VK_F9)++swallowed_f9;
     TranslateMessage(&continue_message);DispatchMessageW(&continue_message);
    }
    auto f9_state=snapshot();
    check(commands.start);check(f9_state==2);check(swallowed_f9==2);
    for(unsigned i=0;i<12 && snapshot()!=3;++i)tick_frame();check(snapshot()==3);
   stage="final detach";
   uint32_t result=0;std::thread worker([&]{result=SFH_Detach(nullptr);});worker.join();
    check(result==0 && snapshot()==3);
    for(unsigned i=0;i<5 && s.state!=5;++i)tick_frame();
    std::thread confirm([&]{result=SFH_Detach(nullptr);});confirm.join();
    check(result==1);check(snapshot()==5);auto n=originals;tick_frame();check(originals==n+2);
  }
  UINT count=0;GetRegisteredRawInputDevices(nullptr,&count,sizeof prior);std::vector<RAWINPUTDEVICE> rows(count);
  GetRegisteredRawInputDevices(rows.data(),&count,sizeof prior);
  check(count==1 && rows[0].dwFlags==0 && rows[0].hwndTarget==window);
  RAWINPUTDEVICE remove{1,2,RIDEV_REMOVE,nullptr};check(RegisterRawInputDevices(&remove,1,sizeof remove)!=FALSE);
  DestroyWindow(window);UnregisterClassW(wc.lpszClassName,wc.hInstance);
  std::cout<<"{\"passed\":"<<checks<<",\"scope\":\"production host with synthetic game memory/native calls/devices, real Win32 capture and gates\"}\n";return 0;
 }catch(const std::exception& e){std::cerr<<"integration check "<<checks+1<<": "<<e.what()<<"; "<<status.detail<<"; menu="<<status.menu_detail<<" pending="<<status.menu_pending<<"\n";return 1;}
}
