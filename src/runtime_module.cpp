#define SF_HOST_EXPORTS
#include "runtime_api.h"
#include "host_memory.hpp"
#include "host_topology.hpp"
#include "aim_2d_support.hpp"
#include "dual_capture.hpp"
#include "host_commands.hpp"
#include "menu_native.hpp"
#include "menu_hook.hpp"
#include <memory>
#include <mutex>
#include <atomic>
#include <cstdio>
#include <cstring>
namespace {
using namespace sf;
std::mutex control;
TickGate tick_gate;
// Process-resident ownership: no native destructor calls during CRT shutdown,
// when the game's allocator/object system may already be gone. Explicit idle
// replacement below releases them on the game thread.
std::unique_ptr<HostTopology>& topology=*new std::unique_ptr<HostTopology>;
std::unique_ptr<NativeAdapter>& adapter=*new std::unique_ptr<NativeAdapter>;
std::unique_ptr<Session>& session=*new std::unique_ptr<Session>;
Aim2DSupport aim_2d;
InputQueue queue;
DualCapture capture(queue);
FrameClock frame_clock;
Address base=0;
DWORD game_thread=0;
HWND game_window=nullptr;
HMODULE resident=nullptr;
bool attached=false,detached=false;
HostCommands commands;
unsigned stable_ticks=0;
std::uint64_t stable_frame=0;unsigned seen_roles=0;bool have_stable_frame=false;
std::array<Address,2> last_components{};
SessionIdentity active_identity{};
struct ResumeIntent {bool pending=false,wait_for_foreground=false;std::uint64_t deadline=0;SessionIdentity identity{};char reason[48]{};} resume_intent;
constexpr std::uint64_t resume_timeout_ms=120000;
std::atomic<bool> observed_focus_loss{false};
SFHStatus status{sizeof(SFHStatus),2,0,0,0,0,{0,0},{0,0},{},0,{}};
std::unique_ptr<NativeMenu> menu_native;
std::unique_ptr<MenuWorkflow> menu;
MenuHookOwner menu_hook;
UINT_PTR menu_timer=0;
constexpr UINT_PTR menu_timer_id=0x53464d4e;
thread_local bool inside_tick=false;
using Tick=void(*)(void*,float);
void message(const char* detail,unsigned error=0) {
    status.error=error;std::snprintf(status.detail,sizeof status.detail,"%s",detail);
}
void reset_stability() {stable_ticks=0;seen_roles=0;have_stable_frame=false;}
void cancel_resume() {resume_intent={};}
bool resumable_reason(const char* reason) {
    return reason && (!std::strcmp(reason,"special_ui") || !std::strcmp(reason,"lobby_state") ||
        !std::strcmp(reason,"object_links") || !std::strcmp(reason,"player_lifetime") ||
        !std::strcmp(reason,"viewport_lifetime") || !std::strcmp(reason,"native_readiness") ||
        !std::strcmp(reason,"paused") || !std::strcmp(reason,"focus_lost"));
}
void arm_resume(const char* reason) {
    const bool hard_fault=capture.fault() && capture.reason()!="focus lost";
    if(!active_identity.valid() || !resumable_reason(reason) || commands.stop || commands.detach || hard_fault) {
        cancel_resume();return;
    }
    if(!resume_intent.pending) {
        resume_intent.pending=true;resume_intent.deadline=GetTickCount64()+resume_timeout_ms;
        resume_intent.identity=active_identity;reset_stability();
    }
    if(!std::strcmp(reason,"focus_lost"))resume_intent.wait_for_foreground=true;
    std::snprintf(resume_intent.reason,sizeof resume_intent.reason,"%s",reason);
}
bool request_continue(const char* source) {
    const bool hard_fault=capture.fault() && capture.reason()!="focus lost" &&
        capture.reason()!="reserved UI key stop";
    if(!attached || detached || status.state!=1 || commands.detach || commands.stop || (menu && menu->pending()) ||
       hard_fault || capture.pending() || (session && session->state()!=Session::State::Idle))return false;
    cancel_resume();commands.request_start(GetTickCount64());status.state=2;message(source);return true;
}
Host make_host() {
    Host h;
    h.game_thread=[] {return game_thread && GetCurrentThreadId()==game_thread;};
    h.read=read_memory;h.write=write_memory;
    h.lifetime=[](const Lease& l){return topology?topology->life(l):Life::Unknown;};
    h.gameplay=[] {return topology && topology->gameplay() && capture.focused() && !capture.fault();};
    h.neutral=[](const Lease& l){return topology && topology->neutral(l);};
    h.locally_controlled=[](Address a) {
        Address vt=read<Address>(a),fn=read<Address>(vt+0x2a0);
        if(fn<base || fn>=base+profile::image_size || !executable(fn))return false;
        // Called only for objects protected by the topology lease.
        int value=reinterpret_cast<int(*)(void*)>(fn)(reinterpret_cast<void*>(a));
        return value==0 || value==1;
    };
    return h;
}
void menu_status() {
    status.menu_pending=menu && menu->pending();
    std::snprintf(status.menu_detail,sizeof status.menu_detail,"%s%s%s",menu?menu->detail.c_str():"menu_idle",
        menu_native && *menu_native->diagnostic()?"; ":"",menu_native?menu_native->diagnostic():"");
}
void menu_cancel() {if(menu && menu->pending())menu->cancel();menu_status();}
bool menu_unhook() {
    if(menu_timer){if(!KillTimer(game_window,menu_timer))return false;menu_timer=0;}
    if(!menu_hook.seal())return false;
    return true;
}
LRESULT CALLBACK menu_dispatch(int code,WPARAM wp,LPARAM lp) {
    if(code>=0 && wp==PM_REMOVE && !inside_tick && GetCurrentThreadId()==game_thread) {
        std::unique_lock<std::mutex> lock(control,std::try_to_lock);
        if(lock.owns_lock()) {
            auto msg=reinterpret_cast<MSG*>(lp);
            const bool first_press=!(static_cast<std::uint64_t>(msg->lParam)&(1ull<<30));
            if(GetForegroundWindow()==game_window && msg->message==WM_KEYDOWN && first_press &&
               (msg->wParam==VK_F8 || msg->wParam==VK_ESCAPE) && (resume_intent.pending || commands.start)) {
                cancel_resume();commands.request_stop();
                if(!session || session->state()==Session::State::Idle) {
                    commands.acknowledge_stop();status.state=1;
                    message("Hotkey stop; automatic resume cancelled",2);
                } else {
                    status.state=4;message("Hotkey stop; cleanup pending",2);
                }
                msg->message=WM_NULL;
            }
            if(GetForegroundWindow()==game_window && msg->wParam==VK_F9 &&
               (msg->message==WM_KEYDOWN || msg->message==WM_KEYUP)) {
                if(msg->message==WM_KEYDOWN && first_press)
                    request_continue("F9 Continue requested; release all keys");
                msg->message=WM_NULL;
            }
            if(msg->hwnd==game_window && msg->message==WM_TIMER && msg->wParam==menu_timer_id)msg->message=WM_NULL;
            if(menu && menu->pending()) {
                struct Scope{Scope(){inside_tick=true;}~Scope(){inside_tick=false;}} scope;
                try {
                    if(!menu_timer){menu_timer=SetTimer(game_window,menu_timer_id,100,nullptr);require(menu_timer!=0,"menu timer failed");}
                    menu->step(GetTickCount64(),GetForegroundWindow()==game_window);
                }catch(const std::exception& e){menu->fail(e.what());}
                catch(...){menu->fail("menu native exception");}
            }
            if(menu && !menu->pending() && menu_timer){KillTimer(game_window,menu_timer);menu_timer=0;}
            menu_status();
        }
    }
    return CallNextHookEx(nullptr,code,wp,lp);
}
LRESULT CALLBACK focus_dispatch(int code,WPARAM wp,LPARAM lp) {
    if(code>=0) {
        auto msg=reinterpret_cast<CWPSTRUCT*>(lp);
        if(msg && msg->hwnd==game_window &&
           ((msg->message==WM_ACTIVATEAPP && !msg->wParam) || msg->message==WM_KILLFOCUS))
            observed_focus_loss=true;
    }
    return CallNextHookEx(nullptr,code,wp,lp);
}
uint32_t menu_request(unsigned op) {
    if(!attached || detached || resume_intent.pending || commands.detach || commands.start || commands.stop || capture.pending() ||
       (session && session->state()!=Session::State::Idle) || (menu && menu->pending()))return 0;
    menu.reset();menu_native=std::make_unique<NativeMenu>(base,make_host());menu=std::make_unique<MenuWorkflow>(menu_native->ops());
    menu_hook.install(resident,game_thread,menu_dispatch,focus_dispatch);
    if(!menu->begin(op,GetTickCount64()))return 0;
    if(!PostMessageW(game_window,WM_NULL,0,0)){menu->fail("menu wake message failed");menu_status();return 0;}
    menu_status();return 1;
}
void cleanup() {
    if(session && session->state()==Session::State::Stopping) {
        // Poll retirement even if one old component no longer receives Tick.
        session->cleanup_before(0);session->cleanup_before(1);
    }
    if(session && session->state()!=Session::State::Idle)return;
    aim_2d.restore(base);
    if(capture.pending() && !capture.restore()) {message("Waiting for Raw Input ownership restoration",3);return;}
    if(commands.detach) {
        if(!menu_unhook() || !capture.seal_guard() || !tick_gate.seal_restore()) {message("Waiting for hook restoration",3);return;}
        detached=true;attached=false;status.state=5;message("Detached; library retained until process exit");
    } else {status.state=(commands.start || resume_intent.pending)?2u:1u;}
}
void window_service() {
    if(inside_tick || GetCurrentThreadId()!=game_thread)return;
    std::unique_lock<std::mutex> lock(control,std::try_to_lock);
    if(!lock.owns_lock())return;
    struct ServiceScope {ServiceScope(){inside_tick=true;}~ServiceScope(){inside_tick=false;}} service_scope;
    try {
        if(!capture.pending())return;
        capture.check();
        const char* unavailable=topology?topology->gameplay_reason():"object_links";
        const bool session_stopping=session && session->state()==Session::State::Stopping;
        const auto stop_reason=session_stopping?session->stop_reason():Session::StopReason::None;
        const bool explicit_stop=commands.stop || commands.detach || stop_reason==Session::StopReason::Explicit;
        const bool focus_loss=capture.fault() && capture.reason()=="focus lost";
        const bool input_failure=(capture.fault() && !focus_loss) || stop_reason==Session::StopReason::InputFailure;
        const bool transient_unavailable=unavailable || focus_loss || stop_reason==Session::StopReason::Unavailable;
        const bool stop=explicit_stop || input_failure || transient_unavailable;
        if(!stop)return;
        commands.start=false;
        const char* resume_reason=focus_loss?"focus_lost":unavailable?unavailable:
            (resume_intent.pending?resume_intent.reason:"native_readiness");
        if(!explicit_stop && !input_failure && transient_unavailable && resumable_reason(resume_reason))
            arm_resume(resume_reason);
        else cancel_resume();
        if(session)session->stop(explicit_stop?Session::StopReason::Explicit:
            input_failure?Session::StopReason::InputFailure:Session::StopReason::Unavailable);
        capture.stop();
        // Paused components may not Tick. Restore OS input now, but do not
        // claim native reset/frame-history settlement until Tick resumes.
        if(!capture.restore()) {status.state=4;message("Waiting for Raw Input owner restoration",3);return;}
        commands.acknowledge_stop();
        status.state=4;message("Window input restored; native cleanup waits for component Tick");
        if(!session || session->state()==Session::State::Idle)cleanup();
    }catch(const std::exception& e) {cancel_resume();commands.request_stop();capture.stop();status.state=6;message(e.what(),1);}
    catch(...) {cancel_resume();commands.request_stop();capture.stop();status.state=6;message("Window service exception",1);}
}
int before(Address c) {
    if(detached)return -1;
    ++status.ticks;
    if(commands.expire(GetTickCount64()))message("Start request expired; issue Start again when ready",2);
    auto now_ms=GetTickCount64();
    if(resume_intent.pending && observed_focus_loss.exchange(false))
        resume_intent.wait_for_foreground=true;
    if(resume_intent.pending && resume_intent.wait_for_foreground && GetForegroundWindow()==game_window) {
        resume_intent.wait_for_foreground=false;resume_intent.deadline=now_ms+resume_timeout_ms;
    }
    if(resume_intent.pending && !resume_intent.wait_for_foreground &&
       static_cast<std::int64_t>(now_ms-resume_intent.deadline)>=0) {
        cancel_resume();status.state=1;message("Automatic resume expired; press F9 or use GUI Continue",2);
    }
    std::uint64_t frame=0;
    if(!frame_clock.sample(read<std::uint32_t>(base+profile::frame_number),frame)) {
        commands.stop=true;message("Engine frame counter regressed",2);
    }
    status.frame=frame;
    if(commands.stop || commands.detach) {
        menu_cancel();
        commands.start=false;
        cancel_resume();if(session)session->stop(Session::StopReason::Explicit);
        capture.stop();commands.stop=false;
    }
    if(session && session->state()!=Session::State::Idle) {
        if(capture.pending())capture.check();
        if(capture.fault()) {
            if(capture.reason()=="focus lost") {message("Automatic resume waiting: foreground");arm_resume("focus_lost");session->stop(Session::StopReason::Unavailable);}
            else {cancel_resume();message(capture.reason().c_str(),2);session->stop(Session::StopReason::InputFailure);}
        }
        if(session->state()==Session::State::Stopping)status.state=4;
        cleanup();
        if(detached)return -1;
        const auto& leases=topology->leases();
        if(session->state()==Session::State::Running)aim_2d.tick(base,make_host(),topology->registry(),leases);
        for(unsigned r=0;r<2;++r)if(leases[r].component==c) {
            auto prior=session->state();session->before(r,frame);
            if(prior==Session::State::Running && session->state()==Session::State::Stopping &&
               session->stop_reason()==Session::StopReason::Unavailable) {
                auto reason=capture.reason()=="focus lost" || !capture.focused()?"focus_lost":topology->gameplay_reason();
                arm_resume(reason?reason:"native_readiness");
            }
            return static_cast<int>(r);
        }
        return -1;
    }
    cleanup();if(detached || capture.pending())return -1;
    if(!topology->discover(c)) {
        reset_stability();status.components[0]=status.components[1]=0;
        status.state=(commands.start || resume_intent.pending)?2u:1u;
        message(resume_intent.pending?"Automatic resume waiting for local players and object links":
            "Waiting for two ready local players, gameplay, unpaused viewport and valid object links");return -1;
    }
    if(resume_intent.pending && !resume_intent.identity.same_local_session(topology->session_identity())) {
        cancel_resume();reset_stability();status.state=1;
        message("Automatic resume cancelled: local lobby identities changed",2);return -1;
    }
    if(auto reason=topology->gameplay_reason()) {
        reset_stability();status.components[0]=status.components[1]=0;
        status.state=(commands.start || resume_intent.pending)?2u:1u;
        if(resume_intent.pending) {char detail[128]{};std::snprintf(detail,sizeof detail,"Automatic resume waiting: %s",reason);message(detail);}
        else message("Waiting for two ready local players, gameplay, unpaused viewport and valid object links");
        return -1;
    }
    auto leases=topology->leases();
    std::array<Address,2> now{leases[0].component,leases[1].component};
    if(now!=last_components) {last_components=now;stable_ticks=0;seen_roles=0;have_stable_frame=false;}
    if(!have_stable_frame || frame!=stable_frame) {
        stable_ticks=(have_stable_frame && seen_roles==3)?stable_ticks+1:0;
        stable_frame=frame;seen_roles=0;have_stable_frame=true;
    }
    for(unsigned r=0;r<2;++r)if(now[r]==c)seen_roles|=1u<<r;
    for(unsigned r=0;r<2;++r)status.components[r]=now[r];
    const bool automatic=resume_intent.pending;
    if(!commands.start && !automatic)return -1;
    if(stable_ticks<2){message("Waiting for two complete frames from both players");return -1;}
    status.state=2;
    if(GetForegroundWindow()!=game_window){
        message(automatic?"Automatic resume waiting: foreground":"waiting_for_foreground");
        return -1;
    }
    if(auto reason=DualCapture::begin_wait_reason()){message(reason);return -1;}
    if(!topology->neutral(leases[0]) || !topology->neutral(leases[1])) {
        message("Waiting for native input/actions and smoothing to become neutral");return -1;
    }
    // Rebuild the adapter before capture; failed readiness never retains native
    // key ownership. Existing idle adapter has no held-key references.
    session.reset();adapter.reset();
    adapter=std::make_unique<NativeAdapter>(base,make_host(),leases,NativeCalls::at(base));
    require(adapter->validate_profile(tick_gate.entry()),"module profile changed");
    capture.begin();
    session=std::make_unique<Session>(*adapter,queue);
    if(!session->start()) {
        if(automatic)cancel_resume();
        session->stop(Session::StopReason::InputFailure);capture.stop();cleanup();
        message("Session could not acquire neutral local players",2);commands.start=false;return -1;
    }
    commands.start=false;cancel_resume();observed_focus_loss=false;active_identity=topology->session_identity();status.state=3;
    aim_2d.activate(base,make_host(),topology->registry(),leases);
    message(automatic?"Dual keyboard/mouse automatically resumed; F8/Esc stops":"Dual keyboard/mouse running; Esc/F8 stops");
    for(unsigned r=0;r<2;++r)if(leases[r].component==c) {session->before(r,frame);return static_cast<int>(r);}
    return -1;
}
void tick(void* component,float seconds) {
    auto original=reinterpret_cast<Tick>(tick_gate.original());
    if(!original)return;
    if(inside_tick || GetCurrentThreadId()!=game_thread) {original(component,seconds);return;}
    struct ReentryScope {ReentryScope(){inside_tick=true;}~ReentryScope(){inside_tick=false;}} reentry_scope;
    int role=-1;std::uint64_t frame=0;
    try {
        std::lock_guard<std::mutex> lock(control);
        role=before(reinterpret_cast<Address>(component));frame=status.frame;
    }catch(const std::exception& e) {
        std::lock_guard<std::mutex> lock(control);
        cancel_resume();commands.start=false;if(session)session->stop();capture.stop();status.state=6;message(e.what(),1);
    }catch(...) {
        std::lock_guard<std::mutex> lock(control);
        cancel_resume();commands.start=false;if(session)session->stop();capture.stop();status.state=6;message("Host callback exception",1);
    }
    // Original Tick executes exactly once, outside the command lock.
    original(component,seconds);
    try {
        std::lock_guard<std::mutex> lock(control);
        if(role>=0 && session)session->after(static_cast<unsigned>(role),frame);
        if(session && session->state()==Session::State::Running && topology)
            aim_2d.tick(base,make_host(),topology->registry(),topology->leases());
        cleanup();
        status.packets[0]=capture.packets[0];status.packets[1]=capture.packets[1];
        if(session && session->state()==Session::State::Running)status.state=3;
    }catch(const std::exception& e) {
        std::lock_guard<std::mutex> lock(control);
        cancel_resume();if(session)session->stop();capture.stop();status.state=6;message(e.what(),1);
    }catch(...) {
        std::lock_guard<std::mutex> lock(control);
        cancel_resume();if(session)session->stop();capture.stop();status.state=6;message("Host after-Tick exception",1);
    }
}
}
extern "C" {
uint32_t __stdcall SFH_Install(const SFHConfig* config) {
    if(inside_tick)return 0; // Do not reenter the command mutex from native callbacks.
    std::lock_guard<std::mutex> lock(control);
    try {
        if(attached || detached || tick_gate.pending())return 0;
        SFHConfig copy{};
        require(read_memory(reinterpret_cast<Address>(config),&copy,sizeof copy) && copy.size==sizeof copy && copy.version==1,"invalid host config");
        HWND window=reinterpret_cast<HWND>(copy.window);DWORD pid=0;
        DWORD thread=GetWindowThreadProcessId(window,&pid);
        require(thread && pid==GetCurrentProcessId() && IsWindow(window),"window not owned by this process");
        DeviceBindingPacket bindings;
        std::memcpy(bindings.paths,copy.paths,sizeof copy.paths);
        auto paths=decode_bindings(bindings);
        base=reinterpret_cast<Address>(GetModuleHandleW(nullptr));game_window=window;game_thread=thread;
        wchar_t filename[32768]{};DWORD n=GetModuleFileNameW(nullptr,filename,32768);
        require(n && n<32768 && file_sha256(filename)==profile::sha256,"unsupported game executable");
        // Verify complete profile on this control thread before publishing hooks.
        auto validation_host=make_host();validation_host.game_thread=[] {return true;};
        NativeAdapter validation(base,validation_host,{},NativeCalls::at(base));
        require(validation.validate_profile(),"unsupported or modified native module");
        require(GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS,
            reinterpret_cast<LPCWSTR>(&SFH_Install),&resident)!=FALSE,"retain host DLL");
        // Retain one module reference for process lifetime. Cached calls and
        // window callbacks can never jump into an unloaded host.
        capture.configure(paths);capture.service(window_service);
        topology=std::make_unique<HostTopology>(base,make_host());
        capture.install_guard(base);
        tick_gate.install(reinterpret_cast<void**>(base+profile::tick_slot),reinterpret_cast<void*>(base+profile::tick),reinterpret_cast<void*>(&tick));
        menu_hook.install(resident,game_thread,menu_dispatch,focus_dispatch);
        attached=true;status.state=1;message("Observing local input components; Start is explicit");return 1;
    }catch(const std::exception& e) {
        menu_unhook();capture.seal_guard();tick_gate.seal_restore();status.state=6;message(e.what(),1);return 0;
    }
}
uint32_t __stdcall SFH_Start(void*) {
    if(inside_tick)return 0; // Do not reenter the command mutex from native callbacks.
    std::lock_guard<std::mutex> lock(control);
    if(!attached || detached || commands.detach || (menu && menu->pending()) || (session && session->state()!=Session::State::Idle))return 0;
    if(commands.stop)return 0;
    cancel_resume();commands.request_start(GetTickCount64());status.state=2;message("Start requested; return to the game and release all keys");return 1;
}
uint32_t __stdcall SFH_Stop(void*) {
    if(inside_tick)return 0; // Do not reenter the command mutex from native callbacks.
    std::lock_guard<std::mutex> lock(control);
    if(!attached || detached)return 0;
    menu_cancel();cancel_resume();commands.request_stop();
    if((!session || session->state()==Session::State::Idle) && !capture.pending()) {
        commands.acknowledge_stop();status.state=1;message("Stopped; window input is native");
    }
    return 1;
}
uint32_t __stdcall SFH_Detach(void*) {
    if(inside_tick)return 0; // Do not reenter the command mutex from native callbacks.
    std::lock_guard<std::mutex> lock(control);
    if(detached)return tick_gate.quiescent() && capture.quiescent()?1u:0u;
    if(!attached)return 0;
    menu_cancel();cancel_resume();commands.request_detach();
    if((!session || session->state()==Session::State::Idle) && !capture.pending()) {
        if(menu_unhook() && capture.seal_guard() && tick_gate.seal_restore()){
            detached=true;attached=false;status.state=5;message("Detached; library retained until process exit");
            return tick_gate.quiescent() && capture.quiescent()?1u:0u;
        }
    }
    return 0; // pending until game thread cleanup
}
uint32_t __stdcall SFH_Join(void*) {
    if(inside_tick)return 0;std::lock_guard<std::mutex> lock(control);
    try{return menu_request(1);}catch(const std::exception& e){message(e.what(),1);return 0;}
}
uint32_t __stdcall SFH_Ready(void*) {
    if(inside_tick)return 0;std::lock_guard<std::mutex> lock(control);
    try{return menu_request(2);}catch(const std::exception& e){message(e.what(),1);return 0;}
}
uint32_t __stdcall SFH_Status(SFHStatus* out) {
    if(inside_tick)return 0; // Do not reenter the command mutex from native callbacks.
    std::lock_guard<std::mutex> lock(control);
    // Historical ABI returns only its original prefix, with original size/version.
    auto legacy=status;legacy.size=static_cast<uint32_t>(offsetof(SFHStatus,menu_pending));legacy.version=1;
    return write_memory(reinterpret_cast<Address>(out),&legacy,legacy.size)?1u:0u;
}
uint32_t __stdcall SFH_Status2(SFHStatus* out) {
    if(inside_tick)return 0;std::lock_guard<std::mutex> lock(control);
    return write_memory(reinterpret_cast<Address>(out),&status,sizeof status)?1u:0u;
}
}
