#pragma once
#include "tick_gate.hpp"
#include <atomic>
namespace sf {
// The retail EXE reconfigures mouse raw input when its input mode changes.
// Hook only its IAT, not user32 or other modules. Defer its stock game-thread
// single-mouse registration while we own both usages; preserve the last intent.
class RawRegistrationGuard {
    inline static RawRegistrationGuard* instance_=nullptr;
    TickGate gate_;
    std::atomic<bool> active_{false};
    HWND window_=nullptr;
    std::atomic<DWORD> thread_{0};
    bool has_deferred_=false;
    RAWINPUTDEVICE deferred_{};
    std::uint64_t deferred_count_=0;
    using Fn=BOOL(WINAPI*)(PCRAWINPUTDEVICE,UINT,UINT);
    static BOOL WINAPI callback(PCRAWINPUTDEVICE devices,UINT count,UINT size){
        auto& self=*instance_;
        if(self.active_.load() && GetCurrentThreadId()==self.thread_.load() && count==1 && size==sizeof(RAWINPUTDEVICE) && devices){
            RAWINPUTDEVICE d{};SIZE_T got=0;
            if(ReadProcessMemory(GetCurrentProcess(),devices,&d,sizeof(d),&got) && got==sizeof(d) &&
                d.usUsagePage==1 && d.usUsage==2 &&
                ((d.dwFlags==0 && d.hwndTarget==self.window_) || (d.dwFlags==RIDEV_REMOVE && !d.hwndTarget))){
                self.deferred_=d;self.has_deferred_=true;++self.deferred_count_;return TRUE;
            }
        }
        return reinterpret_cast<Fn>(self.gate_.original())(devices,count,size);
    }
public:
    void install(void** slot){
        require(!instance_,"raw registration guard already used");instance_=this;
        // Own EXE import entry only. TickGate is ABI-compatible with this
        // three-register Win64 call and retains the same late-call protection.
        gate_.install(slot,reinterpret_cast<void*>(&RegisterRawInputDevices),reinterpret_cast<void*>(&callback));
    }
    void activate(HWND window){window_=window;thread_=GetCurrentThreadId();has_deferred_=false;active_=true;}
    void deactivate(){active_=false;}
    bool deferred(RAWINPUTDEVICE& out) const {if(!has_deferred_)return false;out=deferred_;return true;}
    std::uint64_t count() const{return deferred_count_;}
    bool seal(){deactivate();return gate_.seal_restore();}
    bool quiescent() const{return gate_.quiescent();}
    bool pending() const{return gate_.pending();}
    bool published() const{return gate_.published();}
    bool release_unpublished(){return gate_.abandon_unpublished();}
};
}
