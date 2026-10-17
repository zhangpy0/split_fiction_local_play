#pragma once
#include "host_memory.hpp"
#include <atomic>
namespace sf {
// Windows hooks belong to their installing thread. A remote export thread exits
// immediately, so keep a resident owner thread until explicit detach.
class MenuHookOwner {
    HANDLE thread_=nullptr,ready_=nullptr,stop_=nullptr;
    std::atomic<HHOOK> hook_{nullptr},call_hook_{nullptr};
    std::atomic<bool> removed_{true};
    HMODULE module_=nullptr;DWORD target_=0;HOOKPROC callback_=nullptr,call_callback_=nullptr;
    static DWORD WINAPI run(void* value) {
        auto& s=*static_cast<MenuHookOwner*>(value);
        s.hook_=SetWindowsHookExW(WH_GETMESSAGE,s.callback_,s.module_,s.target_);
        if(s.hook_ && s.call_callback_)
            s.call_hook_=SetWindowsHookExW(WH_CALLWNDPROC,s.call_callback_,s.module_,s.target_);
        SetEvent(s.ready_);
        WaitForSingleObject(s.stop_,INFINITE);
        bool removed=true;
        if(auto hook=s.call_hook_.load()){removed&=UnhookWindowsHookEx(hook)!=FALSE;s.call_hook_=nullptr;}
        if(auto hook=s.hook_.load()){removed&=UnhookWindowsHookEx(hook)!=FALSE;s.hook_=nullptr;}
        s.removed_=removed;
        return 0;
    }
public:
    bool pending()const{return thread_!=nullptr;}
    void install(HMODULE module,DWORD target,HOOKPROC callback,HOOKPROC call_callback=nullptr) {
        if(thread_){require(hook_.load()!=nullptr && (!call_callback || call_hook_.load()!=nullptr),"menu hook owner not ready");return;}
        module_=module;target_=target;callback_=callback;call_callback_=call_callback;removed_=true;
        ready_=CreateEventW(nullptr,TRUE,FALSE,nullptr);
        stop_=CreateEventW(nullptr,TRUE,FALSE,nullptr);
        if(!ready_ || !stop_){seal();throw std::runtime_error("menu hook events");}
        thread_=CreateThread(nullptr,0,run,this,0,nullptr);
        if(!thread_){seal();throw std::runtime_error("menu hook owner thread");}
        if(WaitForSingleObject(ready_,5000)!=WAIT_OBJECT_0 || !hook_ || (call_callback_ && !call_hook_)){
            seal();throw std::runtime_error("menu game-thread hook failed");
        }
    }
    bool seal(){
        if(thread_){
            SetEvent(stop_);
            if(WaitForSingleObject(thread_,5000)!=WAIT_OBJECT_0)return false;
            CloseHandle(thread_);thread_=nullptr;
        }
        if(ready_){CloseHandle(ready_);ready_=nullptr;}
        if(stop_){CloseHandle(stop_);stop_=nullptr;}
        return removed_.load();
    }
};
}
