// Real hidden Win32 window, subclass and raw-registration APIs. Only physical
// packets/device discovery/focus/all-up are synthetic. No game/visible window.
#include "host_memory.hpp"
#include "input_core.hpp"
#include "retail_profile.hpp"
#include <commctrl.h>
#include <vector>
#include <cwchar>
#include <cstring>
#include <iostream>
using namespace sf;
namespace {
namespace device_spec {const wchar_t* paths[]={L"\\\\?\\fixture-k1",L"\\\\?\\fixture-m1",L"\\\\?\\fixture-k2",L"\\\\?\\fixture-m2"};}
HWND fixture_window=nullptr;
unsigned raw_cleanup=0,original_keys=0,original_mouse=0,checks=0;
bool fixture_focused=true,fixture_held=false;
HWND WINAPI foreground(){return fixture_focused?fixture_window:nullptr;}
SHORT WINAPI async_key(int key){return fixture_held && key=='W'?SHORT(-32768):0;}
UINT WINAPI device_list(PRAWINPUTDEVICELIST list,PUINT count,UINT){
    if(!list){*count=4;return 0;}if(*count<4)return UINT_MAX;
    for(unsigned i=0;i<4;++i)list[i]={reinterpret_cast<HANDLE>(static_cast<std::uintptr_t>(i)+10),DWORD(i&1?RIM_TYPEMOUSE:RIM_TYPEKEYBOARD)};
    *count=4;return 4;
}
UINT WINAPI device_info(HANDLE handle,UINT,LPVOID out,PUINT size){
    auto index=reinterpret_cast<std::uintptr_t>(handle)-10;if(index>=4)return UINT_MAX;
    auto path=device_spec::paths[index];auto length=static_cast<UINT>(std::wcslen(path)+1);
    if(!out){*size=length;return 0;}if(*size<length)return UINT_MAX;
    std::memcpy(out,path,length*sizeof(wchar_t));*size=length;return length;
}
UINT WINAPI raw_data(HRAWINPUT handle,UINT command,LPVOID out,PUINT size,UINT){
    auto raw=reinterpret_cast<RAWINPUT*>(handle);auto bytes=command==RID_HEADER?UINT(sizeof(RAWINPUTHEADER)):raw->header.dwSize;
    if(*size<bytes)return UINT_MAX;
    std::memcpy(out,raw,bytes);*size=bytes;return bytes;
}
LRESULT WINAPI default_proc(HWND h,UINT m,WPARAM w,LPARAM l){
    if(m==WM_INPUT){++raw_cleanup;return 0;}return DefWindowProcW(h,m,w,l);
}
LRESULT CALLBACK original(HWND h,UINT m,WPARAM w,LPARAM l){
    if(m==WM_KEYDOWN || m==WM_KEYUP)++original_keys;
    if(m==WM_MOUSEMOVE)++original_mouse;
    return DefWindowProcW(h,m,w,l);
}
void check(bool ok){require(ok,"capture check");++checks;}
}
#define GetForegroundWindow foreground
#define GetAsyncKeyState async_key
#define GetRawInputDeviceList device_list
#define GetRawInputDeviceInfoW device_info
#define GetRawInputData raw_data
#define DefWindowProcW default_proc
#include "dual_capture.hpp"
#undef GetForegroundWindow
#undef GetAsyncKeyState
#undef GetRawInputDeviceList
#undef GetRawInputDeviceInfoW
#undef GetRawInputData
#undef DefWindowProcW
int main(){
    DeviceBindingPacket packet;
    for(unsigned i=0;i<4;++i){auto s=device_spec::paths[i];for(unsigned j=0;s[j];++j)packet.paths[i][j]=static_cast<char16_t>(s[j]);}
    auto paths=decode_bindings(packet);check(paths[2]==device_spec::paths[2]);
    auto rejects=[&](DeviceBindingPacket bad){bool caught=false;try{decode_bindings(bad);}catch(...){caught=true;}check(caught);};
    auto bad=packet;bad.version=2;rejects(bad);bad=packet;bad.count=3;rejects(bad);
    bad=packet;std::copy(std::begin(bad.paths[0]),std::end(bad.paths[0]),std::begin(bad.paths[2]));rejects(bad);
    bad=packet;bad.paths[0][5]=1;rejects(bad);bad=packet;bad.paths[0][0]='x';rejects(bad);
    bad=packet;for(auto& c:bad.paths[0])c='a';rejects(bad);
    bad=packet;bad.paths[0][6]=0xd800;rejects(bad);
    auto wrong_type=paths;std::swap(wrong_type[0],wrong_type[1]);
    bool rejected=false;try{resolve_devices(wrong_type);}catch(...){rejected=true;}check(rejected);
    auto absent=paths;absent[0]=L"\\\\?\\absent";rejected=false;try{resolve_devices(absent);}catch(...){rejected=true;}check(rejected);
    WNDCLASSW wc{};wc.hInstance=GetModuleHandleW(nullptr);wc.lpfnWndProc=original;wc.lpszClassName=L"ViewportDualCaptureFixture";
    check(RegisterClassW(&wc)!=0);
    fixture_window=CreateWindowExW(0,wc.lpszClassName,L"",0,0,0,0,0,HWND_MESSAGE,nullptr,wc.hInstance,nullptr);check(fixture_window!=nullptr);
    RAWINPUTDEVICE old{1,2,0,fixture_window};check(RegisterRawInputDevices(&old,1,sizeof(old))!=FALSE);
    void* raw_slot=reinterpret_cast<void*>(&RegisterRawInputDevices);
    InputQueue q;uint64_t frame=0;
    auto events_for=[&](unsigned role){return q.frame(role,++frame).events;};
    DualCapture c(q);c.configure({device_spec::paths[0],device_spec::paths[1],device_spec::paths[2],device_spec::paths[3]});
    rejected=false;try{c.configure(paths);}catch(...){rejected=true;}check(rejected);
    c.install_guard(reinterpret_cast<std::uintptr_t>(&raw_slot)-profile::raw_register_iat);
    auto game_register=reinterpret_cast<decltype(&RegisterRawInputDevices)>(raw_slot);
    fixture_held=true;bool refused=false;try{c.begin();q.start();}catch(...){refused=true;}fixture_held=false;
    check(refused && !c.pending());
    try{c.begin();q.start();}catch(const std::exception& e){
        std::cerr<<"capture begin: "<<e.what()<<"\n";
        UINT n=0;GetRegisteredRawInputDevices(nullptr,&n,sizeof(old));std::vector<RAWINPUTDEVICE> ds(n);
        GetRegisteredRawInputDevices(ds.data(),&n,sizeof(old));for(auto d:ds)std::cerr<<d.usUsage<<" flags="<<std::hex<<d.dwFlags<<" target="<<d.hwndTarget<<"\n";
        throw;
    }check(c.pending() && c.quiescent());
    RAWINPUTDEVICE stock_remove{1,2,RIDEV_REMOVE,nullptr};
    check(game_register(&stock_remove,1,sizeof(stock_remove))!=FALSE);c.check();
    check(!c.fault() && c.deferred_registrations()==1);
    check(game_register(&old,1,sizeof(old))!=FALSE);c.check();
    check(!c.fault() && c.deferred_registrations()==2);
    SendMessageW(fixture_window,WM_KEYDOWN,'W',0);SendMessageW(fixture_window,WM_MOUSEMOVE,0,0);
    check(!original_keys && !original_mouse);
    RAWINPUT key{};key.header={RIM_TYPEKEYBOARD,offsetof(RAWINPUT,data)+sizeof(RAWKEYBOARD),reinterpret_cast<HANDLE>(12),RIM_INPUT};
    key.data.keyboard.VKey='W';key.data.keyboard.MakeCode=0x11;
    SendMessageW(fixture_window,WM_INPUT,RIM_INPUT,reinterpret_cast<LPARAM>(&key));auto events=events_for(1);
    check(events.size()==1 && events[0].token=='W' && events[0].down && events_for(0).empty() && raw_cleanup==1);
    key.data.keyboard.Flags=RI_KEY_BREAK;SendMessageW(fixture_window,WM_INPUT,RIM_INPUT,reinterpret_cast<LPARAM>(&key));
    check(!events_for(1)[0].down && raw_cleanup==2);
    key.header.hDevice=reinterpret_cast<HANDLE>(999);SendMessageW(fixture_window,WM_INPUT,RIM_INPUT,reinterpret_cast<LPARAM>(&key));
    check(events_for(1).empty() && !c.fault() && raw_cleanup==3);
    RAWINPUT motion{};motion.header={RIM_TYPEMOUSE,offsetof(RAWINPUT,data)+sizeof(RAWMOUSE),reinterpret_cast<HANDLE>(11),RIM_INPUT};
    motion.data.mouse.lLastX=3;motion.data.mouse.lLastY=-4;
    SendMessageW(fixture_window,WM_INPUT,RIM_INPUT,reinterpret_cast<LPARAM>(&motion));events=events_for(0);
    check(events.size()==2 && events[0].delta==3 && events[1].delta==4 && events[0].samples==1);
    // A replacement registration is not overwritten, and retained subclass can
    // be removed once the exact prior registration is reinstated.
    RAWINPUTDEVICE foreign{1,2,RIDEV_INPUTSINK,fixture_window};check(RegisterRawInputDevices(&foreign,1,sizeof(foreign))!=FALSE);
    check(!c.restore() && c.pending());check(RegisterRawInputDevices(&old,1,sizeof(old))!=FALSE);
    PostMessageW(fixture_window,WM_INPUT,RIM_INPUT,reinterpret_cast<LPARAM>(&motion));
    PostMessageW(fixture_window,WM_KEYDOWN,'W',0);
    check(c.restore() && !c.pending() && c.quiescent() && raw_cleanup==5);
    SendMessageW(fixture_window,WM_KEYDOWN,'W',0);SendMessageW(fixture_window,WM_MOUSEMOVE,0,0);
    check(original_keys==1 && original_mouse==1);
    UINT count=0;GetRegisteredRawInputDevices(nullptr,&count,sizeof(old));std::vector<RAWINPUTDEVICE> registrations(count);
    GetRegisteredRawInputDevices(registrations.data(),&count,sizeof(old));
    check(count==1 && registrations[0].dwFlags==old.dwFlags && registrations[0].hwndTarget==old.hwndTarget);
    c.begin();q.start();check(game_register(&stock_remove,1,sizeof(stock_remove))!=FALSE);check(c.restore());
    count=0;GetRegisteredRawInputDevices(nullptr,&count,sizeof(old));check(count==0);
    check(RegisterRawInputDevices(&old,1,sizeof(old))!=FALSE);
    c.begin();q.start();check(RegisterRawInputDevices(&stock_remove,1,sizeof(stock_remove))!=FALSE);check(c.restore());
    count=0;GetRegisteredRawInputDevices(nullptr,&count,sizeof(old));check(count==1);
    c.begin();q.start();key.header.hDevice=reinterpret_cast<HANDLE>(12);key.data.keyboard.VKey=VK_F8;key.data.keyboard.Flags=0;
    SendMessageW(fixture_window,WM_INPUT,RIM_INPUT,reinterpret_cast<LPARAM>(&key));check(c.fault() && events_for(1).empty());check(c.restore());
    c.begin();q.start();key.data.keyboard.VKey=VK_F9;
    SendMessageW(fixture_window,WM_INPUT,RIM_INPUT,reinterpret_cast<LPARAM>(&key));
    key.data.keyboard.Flags=RI_KEY_BREAK;SendMessageW(fixture_window,WM_INPUT,RIM_INPUT,reinterpret_cast<LPARAM>(&key));
    check(!c.fault() && events_for(1).empty());check(c.restore());
    c.begin();q.start();fixture_focused=false;c.check();check(c.fault());check(c.restore());fixture_focused=true;
    c.begin();q.start();key.data.keyboard.VKey='W';key.data.keyboard.MakeCode=0x11;key.data.keyboard.Flags=0;
    SendMessageW(fixture_window,WM_INPUT,RIM_INPUT,reinterpret_cast<LPARAM>(&key));check(events_for(1).size()==1);
    auto prior_packets=c.packets[1];fixture_focused=false;c.check();check(c.restore());fixture_focused=true;
    fixture_held=true;check(!c.can_begin());check(std::string(c.begin_wait_reason())=="waiting_for_key_release");
    fixture_held=false;fixture_focused=false;check(std::string(c.begin_wait_reason())=="waiting_for_foreground");
    fixture_focused=true;check(c.can_begin());
    PostMessageW(fixture_window,WM_MOUSEMOVE,0,0);check(std::string(c.begin_wait_reason())=="waiting_for_input_queue");
    MSG pending_mouse{};check(PeekMessageW(&pending_mouse,fixture_window,WM_MOUSEMOVE,WM_MOUSEMOVE,PM_REMOVE));
    check(c.begin_wait_reason()==nullptr);
    c.begin();q.start();check(events_for(1).empty() && c.packets[1]==prior_packets);
    SendMessageW(fixture_window,WM_INPUT,RIM_INPUT,reinterpret_cast<LPARAM>(&key));check(events_for(1).size()==1 && c.packets[1]==prior_packets+1);
    check(c.restore());
    c.begin();q.start();c.fail("bound device removed");fixture_focused=false;c.check();
    check(c.reason()=="bound device removed");check(c.restore());fixture_focused=true;
    c.begin();q.start();c.fail("reserved UI key stop");fixture_focused=false;c.check();
    check(c.reason()=="reserved UI key stop");check(c.restore());fixture_focused=true;
    c.begin();q.start();c.fail("focus lost");c.fail("registration replaced");
    check(c.reason()=="registration replaced");check(c.restore());
    unsigned service_calls=0;c.service([&]{++service_calls;c.restore();});
    c.begin();q.start();SendMessageW(fixture_window,WM_TIMER,0x53464b42,0);
    check(service_calls==1 && !c.pending());
    RAWINPUTDEVICE remove{1,2,RIDEV_REMOVE,nullptr};check(RegisterRawInputDevices(&remove,1,sizeof(remove))!=FALSE);
    DestroyWindow(fixture_window);
    check(c.seal_guard() && c.quiescent() && c.release_guard() && raw_slot==reinterpret_cast<void*>(&RegisterRawInputDevices));
    c.release_helpers();check(subclass_api().module==nullptr);
    std::cout<<"{\"passed\":"<<checks<<",\"scope\":\"hidden real Win32 subclass/registration with synthetic device packets and focus\"}\n";
}
