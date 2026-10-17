#pragma once
#include "host_memory.hpp"
#include "input_core.hpp"
#include "retail_profile.hpp"
#include "device_bindings.hpp"
#include "raw_registration_guard.hpp"
#include <commctrl.h>
#include <vector>
#include <string>
#include <cwchar>
#include <atomic>
#include <cstring>
#include <functional>
namespace sf {
// comctl32 v5 exports subclass helpers by ordinal, whereas v6 also exposes
// their names. Resolve both without requiring the host's activation manifest.
struct SubclassApi {
    HMODULE module=nullptr;
    decltype(&SetWindowSubclass) set=nullptr;
    decltype(&RemoveWindowSubclass) remove=nullptr;
    decltype(&DefSubclassProc) next=nullptr;
    template<class T>void resolve(T& target,const char* name,unsigned ordinal){
        auto address=GetProcAddress(module,name);
        if(!address)address=GetProcAddress(module,MAKEINTRESOURCEA(ordinal));
        require(address!=nullptr,"subclass API unavailable");std::memcpy(&target,&address,sizeof(target));
    }
    void initialize(){
        if(module)return;
        module=LoadLibraryExW(L"comctl32.dll",nullptr,LOAD_LIBRARY_SEARCH_SYSTEM32);require(module!=nullptr,"system comctl32");
        try{resolve(set,"SetWindowSubclass",410);resolve(remove,"RemoveWindowSubclass",412);resolve(next,"DefSubclassProc",413);}
        catch(...){FreeLibrary(module);module=nullptr;throw;}
    }
    void release(){if(module){FreeLibrary(module);module=nullptr;set=nullptr;remove=nullptr;next=nullptr;}}
};
inline SubclassApi& subclass_api(){static SubclassApi api;return api;}
struct BoundDevice {HANDLE handle=nullptr;DWORD type=0;std::wstring path;};
inline std::vector<BoundDevice> raw_devices(){
    UINT count=0;require(GetRawInputDeviceList(nullptr,&count,sizeof(RAWINPUTDEVICELIST))==0 && count<=1024,"device list size");
    std::vector<RAWINPUTDEVICELIST> devices(count);auto n=GetRawInputDeviceList(devices.data(),&count,sizeof(RAWINPUTDEVICELIST));
    require(n!=UINT_MAX && n<=devices.size(),"device list");
    std::vector<BoundDevice> out;
    for(UINT i=0;i<n;++i){
        UINT length=0;
        if(GetRawInputDeviceInfoW(devices[i].hDevice,RIDI_DEVICENAME,nullptr,&length)==UINT_MAX || !length || length>8192)continue;
        std::vector<wchar_t> path(length+1);
        if(GetRawInputDeviceInfoW(devices[i].hDevice,RIDI_DEVICENAME,path.data(),&length)==UINT_MAX)continue;
        out.push_back({devices[i].hDevice,devices[i].dwType,path.data()});
    }
    return out;
}
inline std::array<HANDLE,4> resolve_devices(const DevicePaths& paths){
    std::array<HANDLE,4> found{};std::array<unsigned,4> counts{};
    for(auto& d:raw_devices())for(unsigned i=0;i<4;++i){
        DWORD type=(i&1)?RIM_TYPEMOUSE:RIM_TYPEKEYBOARD;
        if(d.type==type && _wcsicmp(d.path.c_str(),paths[i].c_str())==0){found[i]=d.handle;++counts[i];}
    }
    for(unsigned i=0;i<4;++i){require(counts[i]==1,"four configured devices must be present and unique");
        for(unsigned j=0;j<i;++j)require(found[i]!=found[j],"duplicate device handle");}
    return found;
}
class DualCapture {
    DevicePaths paths_{};
    bool configured_=false;
    RawRegistrationGuard registration_guard_;
    HWND window_=nullptr;
    DWORD thread_=0;
    bool subclass_=false,registered_=false;
    std::array<HANDLE,4> devices_{};
    std::array<RAWINPUTDEVICE,2> previous_{};
    std::array<bool,2> existed_{};
    std::array<RAWINPUTDEVICE,2> installed_{};
    InputQueue& queue_;
    bool fault_=false,active_=false;
    UINT_PTR timer_=0;
    std::function<void()> service_;
    std::string reason_;
    std::atomic<unsigned> in_flight_{0};
    static constexpr UINT_PTR subclass_id=0x53464b42;
    static bool same(const RAWINPUTDEVICE& a,const RAWINPUTDEVICE& b){
        // Windows omits DEVNOTIFY on readback. Every routing/NOLEGACY flag and
        // the target window must still match; notification intent is separate.
        return a.usUsagePage==b.usUsagePage && a.usUsage==b.usUsage &&
            (a.dwFlags&~RIDEV_DEVNOTIFY)==(b.dwFlags&~RIDEV_DEVNOTIFY) && a.hwndTarget==b.hwndTarget;
    }
    static std::vector<RAWINPUTDEVICE> registrations(){
        UINT count=0;require(GetRegisteredRawInputDevices(nullptr,&count,sizeof(RAWINPUTDEVICE))==0 && count<=128,"registration count");
        std::vector<RAWINPUTDEVICE> devices(count);auto n=GetRegisteredRawInputDevices(devices.data(),&count,sizeof(RAWINPUTDEVICE));
        require(n!=UINT_MAX && n<=devices.size(),"registration list");devices.resize(n);return devices;
    }
    bool fingerprint() const {
        auto actual=registrations();
        for(auto want:installed_){unsigned matches=0;
            for(auto d:actual)if(d.usUsagePage==1 && d.usUsage==want.usUsage){if(!same(d,want))return false;++matches;}
            if(matches!=1)return false;
        }
        return true;
    }
    static bool legacy(UINT msg){
        return (msg>=WM_KEYFIRST && msg<=WM_KEYLAST) || (msg>=WM_MOUSEFIRST && msg<=WM_MOUSELAST) ||
            (msg>=WM_NCMOUSEMOVE && msg<=WM_NCXBUTTONDBLCLK) || msg==WM_INPUTLANGCHANGE;
    }
    void input(HRAWINPUT h){
        RAWINPUTHEADER header{};UINT header_size=sizeof(header);
        if(GetRawInputData(h,RID_HEADER,&header,&header_size,sizeof(header))!=sizeof(header)){fail("raw header");return;}
        unsigned device=4;
        for(unsigned i=0;i<4;++i)if(header.hDevice==devices_[i])device=i;
        if(device==4)return;
        RAWINPUT raw{};UINT size=sizeof(raw);
        auto got=GetRawInputData(h,RID_INPUT,&raw,&size,sizeof(RAWINPUTHEADER));
        if(got==UINT_MAX || got<sizeof(RAWINPUTHEADER) || raw.header.dwSize!=got ||
           raw.header.hDevice!=header.hDevice || raw.header.dwType!=header.dwType){fail("raw packet read");return;}
        if(!focused()){fail("focus lost");return;}
        ++packets[device/2];
        if(!(device&1) && raw.header.dwType==RIM_TYPEKEYBOARD && got>=offsetof(RAWINPUT,data)+sizeof(RAWKEYBOARD)){
            auto& key=raw.data.keyboard;
            // F9 is a host-level Continue hotkey. Never leak it into either
            // player's gameplay stream while capture is active.
            if(key.VKey==VK_F9)return;
            // Reserved keys request complete release, not a synthetic menu action.
            if(!(key.Flags&RI_KEY_BREAK) && (key.VKey==VK_ESCAPE || key.VKey==VK_F8 || key.VKey==VK_OEM_3 || key.VKey==VK_TAB || key.VKey==VK_LWIN || key.VKey==VK_RWIN)){fail("reserved UI key stop");return;}
            if(!queue_.keyboard(device/2,queue_.generation(),key.VKey,key.MakeCode,key.Flags))fail("keyboard queue/packet");
        }else if((device&1) && raw.header.dwType==RIM_TYPEMOUSE && got>=offsetof(RAWINPUT,data)+sizeof(RAWMOUSE)){
            if(!queue_.mouse(device/2,queue_.generation(),raw.data.mouse.usFlags,raw.data.mouse.usButtonFlags,static_cast<short>(raw.data.mouse.usButtonData),raw.data.mouse.lLastX,raw.data.mouse.lLastY))fail("mouse queue/packet");
        }else fail("bound device type changed");
    }
    static LRESULT CALLBACK proc(HWND window,UINT msg,WPARAM wp,LPARAM lp,UINT_PTR,DWORD_PTR ref){
        auto& self=*reinterpret_cast<DualCapture*>(ref);
        struct CallScope {std::atomic<unsigned>& count;explicit CallScope(std::atomic<unsigned>& c):count(c){++count;}~CallScope(){--count;}} scope(self.in_flight_);
        try{
            if(msg==WM_TIMER && wp==self.timer_ && self.service_){self.service_();return 0;}
            if(msg==WM_NCDESTROY){self.fail("window destroyed");subclass_api().remove(window,proc,subclass_id);self.subclass_=false;self.timer_=0;}
            if(msg==WM_INPUT_DEVICE_CHANGE && wp==GIDC_REMOVAL){
                for(auto handle:self.devices_)if(reinterpret_cast<HANDLE>(lp)==handle)self.fail("bound device removed");
            }
            if(msg==WM_KILLFOCUS || (msg==WM_ACTIVATEAPP && !wp))self.fail("focus lost");
            if(self.registered_){
                if(msg==WM_INPUT){
                    try{if(self.active_)self.input(reinterpret_cast<HRAWINPUT>(lp));}
                    catch(const std::exception& e){self.fail(e.what());}
                    catch(...){self.fail("raw input exception");}
                    return DefWindowProcW(window,msg,wp,lp);
                }
                if(legacy(msg))return 0;
            }
        }catch(const std::exception& e){self.fail(e.what());}
         catch(...){self.fail("capture exception");}
        return subclass_api().next(window,msg,wp,lp);
    }
public:
    explicit DualCapture(InputQueue& queue):queue_(queue) {}
    void service(std::function<void()> callback){service_=std::move(callback);}
    void configure(const DevicePaths& paths){require(!pending() && !configured_,"device bindings already initialized");resolve_devices(paths);paths_=paths;configured_=true;}
    std::array<std::uint64_t,2> packets{};
    static const char* begin_wait_reason(){
        auto window=GetForegroundWindow();DWORD pid=0;
        if(!window || IsIconic(window) || GetWindowThreadProcessId(window,&pid)!=GetCurrentThreadId() || pid!=GetCurrentProcessId())return "waiting_for_foreground";
        for(unsigned vk=1;vk<256;++vk)if(GetAsyncKeyState(vk)&0x8000)return "waiting_for_key_release";
        MSG queued{};
        if(PeekMessageW(&queued,window,WM_INPUT,WM_INPUT,PM_NOREMOVE) ||
            PeekMessageW(&queued,window,WM_KEYFIRST,WM_KEYLAST,PM_NOREMOVE) ||
            PeekMessageW(&queued,window,WM_MOUSEFIRST,WM_MOUSELAST,PM_NOREMOVE))return "waiting_for_input_queue";
        return nullptr;
    }
    static bool can_begin(){return begin_wait_reason()==nullptr;}
    bool focused() const {return window_ && GetForegroundWindow()==window_ && !IsIconic(window_);}
    void install_guard(std::uintptr_t game){registration_guard_.install(reinterpret_cast<void**>(game+profile::raw_register_iat));}
    bool pending() const{return registered_ || subclass_;}
    bool guard_pending() const{return registration_guard_.pending();}
    bool quiescent() const{return in_flight_.load()==0 && registration_guard_.quiescent();}
    unsigned gate_bytes() const{return registration_guard_.published()?8192:0;}
    bool seal_guard(){return registration_guard_.seal();}
    bool release_guard(){return registration_guard_.published() || registration_guard_.release_unpublished();}
    std::uint64_t deferred_registrations() const{return registration_guard_.count();}
    void release_helpers(){require(!pending() && quiescent(),"subclass still in use");subclass_api().release();}
    bool fault() const{return fault_;}
    const std::string& reason() const{return reason_;}
    void fail(const std::string& reason){
        // Focus is recoverable; a later focus notification must never disguise
        // an explicit hotkey pause or a device/registration/packet fault.
        bool replace=!fault_ || (reason_=="focus lost" && reason!="focus lost") ||
            (reason_=="Esc/F8 stop" && reason!="focus lost" && reason!="Esc/F8 stop");
        fault_=true;active_=false;queue_.stop();if(replace)reason_=reason;
    }
    void begin(){
        require(!pending(),"capture already installed");fault_=false;reason_.clear();
        window_=GetForegroundWindow();DWORD pid=0;thread_=GetWindowThreadProcessId(window_,&pid);
        require(pid==GetCurrentProcessId() && thread_==GetCurrentThreadId(),"window and Tick must share game thread");
        require(focused(),"game must be foreground");
        for(unsigned vk=1;vk<256;++vk)require(!(GetAsyncKeyState(vk)&0x8000),"release keys/buttons before takeover");
        MSG queued{};
        require(!PeekMessageW(&queued,window_,WM_INPUT,WM_INPUT,PM_NOREMOVE) &&
            !PeekMessageW(&queued,window_,WM_KEYFIRST,WM_KEYLAST,PM_NOREMOVE) &&
            !PeekMessageW(&queued,window_,WM_MOUSEFIRST,WM_MOUSELAST,PM_NOREMOVE),"input messages pending; retry after idle");
        require(configured_,"device bindings not configured");
        devices_=resolve_devices(paths_);auto before=registrations();existed_={};
        for(unsigned i=0;i<2;++i){
            auto usage=static_cast<USHORT>(i?2:6);
            for(auto d:before)if(d.usUsagePage==1 && d.usUsage==usage){require(!existed_[i],"ambiguous registration");existed_[i]=true;previous_[i]=d;}
            // Page-wide registrations would compete with this transaction.
            for(auto d:before)require(d.usUsagePage!=1 || d.usUsage!=0 || !(d.dwFlags&RIDEV_PAGEONLY),"page-wide raw registration");
            installed_[i]={1,usage,RIDEV_NOLEGACY|RIDEV_DEVNOTIFY,window_};
        }
        // This build's stock registration routine 02EA99B0 requests only mouse
        // flags=0 and no DEVNOTIFY (which cannot be recovered from readback).
        // Do not take over arbitrary third-party keyboard/raw configurations.
        require(!existed_[0] && (!existed_[1] ||
            (previous_[1].dwFlags==0 && previous_[1].hwndTarget==window_)),"unsupported prior raw registration");
        subclass_api().initialize();
        require(subclass_api().set(window_,proc,subclass_id,reinterpret_cast<DWORD_PTR>(this))!=FALSE,"window subclass");subclass_=true;
        registered_=true; // failed registration may still need rollback
        try{
            registration_guard_.activate(window_);
            require(RegisterRawInputDevices(installed_.data(),2,sizeof(RAWINPUTDEVICE))!=FALSE,"raw takeover");
            require(fingerprint(),"raw takeover verification");
            queue_.forget_physical();active_=true;
            if(service_){timer_=SetTimer(window_,subclass_id,50,nullptr);require(timer_!=0,"window service timer");}
        }catch(...){fail("capture installation failed");restore();throw;}
    }
    void check(){if(!focused())fail("focus lost");if(!fingerprint())fail("registration replaced");}
    void stop(){active_=false;queue_.stop();}
    bool restore(){
        if(!pending())return true;
        if(GetCurrentThreadId()!=thread_)return false;
        stop();
        if(registered_){
            RAWINPUTDEVICE deferred{};
            if(registration_guard_.deferred(deferred)){
                existed_[1]=!(deferred.dwFlags&RIDEV_REMOVE);
                if(existed_[1])previous_[1]=deferred;
            }
            auto actual=registrations();std::vector<RAWINPUTDEVICE> replacements;
            for(unsigned i=0;i<2;++i){
                bool ours=false,old=!existed_[i];unsigned matches=0;
                for(auto d:actual)if(d.usUsagePage==1 && d.usUsage==installed_[i].usUsage){
                    ++matches;ours=same(d,installed_[i]);old=existed_[i] && same(d,previous_[i]);
                }
                if(matches>1 || (!ours && !old && matches))return false; // never overwrite another owner
                // A missing registration has no competing target; restore the
                // captured original/last stock intent rather than deadlocking.
                if(!matches && existed_[i])replacements.push_back(previous_[i]);
                if(ours)replacements.push_back(existed_[i]?previous_[i]:RAWINPUTDEVICE{1,installed_[i].usUsage,RIDEV_REMOVE,nullptr});
            }
            if(!replacements.empty() && !RegisterRawInputDevices(replacements.data(),static_cast<UINT>(replacements.size()),sizeof(RAWINPUTDEVICE)))return false;
            actual=registrations();
            for(unsigned i=0;i<2;++i){unsigned count=0;
                for(auto d:actual)if(d.usUsagePage==1 && d.usUsage==installed_[i].usUsage){if(!existed_[i] || !same(d,previous_[i]))return false;++count;}
                if(count!=(existed_[i]?1u:0u))return false;
            }
            // Consume pre-restoration raw/legacy messages while the subclass
            // still suppresses them. Queued P2 packets must not fall through
            // to the resumed native P1 route after removing the subclass.
            MSG message{};unsigned drained=0;
            auto drain=[&](UINT first,UINT last){
                while(PeekMessageW(&message,window_,first,last,PM_REMOVE)){
                    if(++drained>8192)return false;
                    if(message.message==WM_INPUT)DefWindowProcW(window_,message.message,message.wParam,message.lParam);
                }
                return true;
            };
            if(!drain(WM_INPUT,WM_INPUT) || !drain(WM_KEYFIRST,WM_KEYLAST) || !drain(WM_MOUSEFIRST,WM_MOUSELAST))return false;
            registered_=false;
            registration_guard_.deactivate();
        }
        if(timer_){KillTimer(window_,timer_);timer_=0;}
        if(subclass_){if(!subclass_api().remove(window_,proc,subclass_id))return false;subclass_=false;}
        window_=nullptr;return true;
    }
};
}
