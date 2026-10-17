#pragma once
#include <array>
#include <bitset>
#include <cstdint>
#include <deque>
#include <vector>
#include <mutex>
#include <cmath>
#include <algorithm>

namespace sf {
// Values 1..255 are normalized Windows VK; mouse tokens are separate.
enum Token : unsigned { MouseLeft=256, MouseRight, MouseMiddle, MouseThumb1,
    MouseThumb2, MouseX, MouseY, WheelAxis, ScrollUp, ScrollDown, TokenCount };
struct Event {
    enum Kind { Key, Axis } kind=Key;
    unsigned token=0;
    bool down=false;
    float delta=0;
    unsigned samples=0;
};
struct Batch {std::uint64_t generation=0, frame=0; std::vector<Event> events;};
class InputQueue {
    struct Player {
        std::array<unsigned,1024> physical{};
        std::array<unsigned,TokenCount> refs{};
        std::array<bool,5> buttons{};
        std::deque<Event> queue;
        std::uint64_t frame=0;
        bool has_frame=false;
    };
    mutable std::mutex mutex_;
    std::array<Player,2> players_{};
    bool active_=false, fault_=false;
    std::uint64_t epoch_=1;
    static constexpr unsigned capacity=512;
    bool push(Player& p,Event e) {
        if(!active_) return true;
        if(e.kind==Event::Axis && !p.queue.empty()) {
            auto& last=p.queue.back();
            if(last.kind==e.kind && last.token==e.token) {
                if(std::abs(last.delta+e.delta)>1048576 || last.samples+e.samples>8192) {
                    fault_=true;active_=false;return false;
                }
                last.delta+=e.delta;last.samples+=e.samples;return true;
            }
        }
        if(p.queue.size()>=capacity) {fault_=true; active_=false; return false;}
        p.queue.push_back(e);return true;
    }
    bool neutral_locked() const {
        for(auto& p:players_) {
            for(auto k:p.physical) if(k) return false;
            for(bool b:p.buttons) if(b) return false;
        }
        return true;
    }
public:
    void forget_physical() {
        std::lock_guard<std::mutex> lock(mutex_);
        if(active_)return;
        players_={};++epoch_;fault_=false;
    }
    bool start() {
        std::lock_guard<std::mutex> lock(mutex_);
        if(active_ || !neutral_locked()) return false;
        for(auto& p:players_) {p.queue.clear();p.has_frame=false;}
        fault_=false;active_=true;++epoch_;return true;
    }
    std::uint64_t generation() const {std::lock_guard<std::mutex> lock(mutex_);return epoch_;}
    bool active() const {std::lock_guard<std::mutex> lock(mutex_);return active_;}
    bool fault() const {std::lock_guard<std::mutex> lock(mutex_);return fault_;}
    void stop() {
        std::lock_guard<std::mutex> lock(mutex_);
        active_=false;++epoch_;
        for(auto& p:players_) {p.queue.clear();p.has_frame=false;}
        // Physical state survives focus loss. Require breaks before re-arming.
    }
    void device_removed(unsigned role) {
        std::lock_guard<std::mutex> lock(mutex_);
        active_=false;fault_=true;++epoch_;
        for(auto& p:players_) {p.queue.clear();p.has_frame=false;}
        if(role<2) players_[role]=Player{};
    }
    bool keyboard(unsigned role,std::uint64_t epoch,unsigned vk,unsigned scan,unsigned flags) {
        std::lock_guard<std::mutex> lock(mutex_);
        if(role>=2 || epoch!=epoch_) return false;
        if(vk>255 || scan>255 || (flags&~7u) || (flags&6u)==6u) {fault_=true;active_=false;return false;}
        auto& p=players_[role];bool down=!(flags&1),e0=(flags&2)!=0;
        if(e0 && (scan==0x2a || scan==0x36)) return true;
        unsigned id=scan?scan+(e0?256u:0u)+((flags&4)?512u:0u):768+vk;
        if(!down) {
            unsigned token=p.physical[id];p.physical[id]=0;
            return !token || --p.refs[token]!=0 || push(p,{Event::Key,token,false});
        }
        if(vk==255 || !vk) return true;
        if(vk==0x10) vk=scan==0x36?0xa1:0xa0;
        if(vk==0x11) vk=e0?0xa3:0xa2;
        if(vk==0x12) vk=e0?0xa5:0xa4;
        if(vk==0x13) return push(p,{Event::Key,vk,true}) && push(p,{Event::Key,vk,false});
        if(p.physical[id]) return true;
        p.physical[id]=vk;
        return p.refs[vk]++!=0 || push(p,{Event::Key,vk,true});
    }
    bool mouse(unsigned role,std::uint64_t epoch,unsigned motion_flags,unsigned buttons,
               int wheel,int x,int y) {
        std::lock_guard<std::mutex> lock(mutex_);
        if(role>=2 || epoch!=epoch_) return false;
        if(buttons&~0xfffu) {fault_=true;active_=false;return false;}
        auto& p=players_[role];
        for(unsigned i=0;i<5;++i) {
            if((buttons&(1u<<(i*2))) && !p.buttons[i]) {
                p.buttons[i]=true;if(!push(p,{Event::Key,MouseLeft+i,true})) return false;
            }
            if((buttons&(2u<<(i*2))) && p.buttons[i]) {
                p.buttons[i]=false;if(!push(p,{Event::Key,MouseLeft+i,false})) return false;
            }
        }
        // Reject unsupported absolute motion/horizontal wheel; never reinterpret it.
        if((motion_flags&~12u) || (buttons&0x800u) ||
            std::abs(static_cast<std::int64_t>(x))>65536 || std::abs(static_cast<std::int64_t>(y))>65536) {
            fault_=true;active_=false;return false;
        }
        { // Coalesce complete adjacent XY pairs, preserving sample count and key order.
            bool merged=false;
            if(active_ && p.queue.size()>=2) {
                auto& ex=p.queue[p.queue.size()-2];auto& ey=p.queue.back();
                if(ex.kind==Event::Axis && ey.kind==Event::Axis && ex.token==MouseX && ey.token==MouseY) {
                    float dx=ex.delta+static_cast<float>(x),dy=ey.delta-static_cast<float>(y);
                    if(std::abs(dx)>1048576 || std::abs(dy)>1048576 || ex.samples>=8192 || ey.samples>=8192) {
                        fault_=true;active_=false;return false;
                    }
                    ex.delta=dx;ey.delta=dy;++ex.samples;++ey.samples;merged=true;
                }
            }
            // Zero relative packets also contribute a sample on each axis.
            if(!merged && (!push(p,{Event::Axis,MouseX,false,static_cast<float>(x),1}) ||
               !push(p,{Event::Axis,MouseY,false,-static_cast<float>(y),1}))) return false;
        }
        if((buttons&0x400u) && wheel) {
            auto token=wheel>0?ScrollUp:ScrollDown;
            // Keep high-resolution wheel fraction. Digital pulse is one packet,
            // its release is delivered in a later consumer frame.
            return push(p,{Event::Axis,WheelAxis,false,static_cast<float>(wheel)/120.0f,1}) &&
                push(p,{Event::Key,token,true}) && push(p,{Event::Key,token,false});
        }
        return true;
    }
    Batch frame(unsigned role,std::uint64_t frame) {
        std::lock_guard<std::mutex> lock(mutex_);
        Batch out{epoch_,frame,{}};
        if(role>=2 || !active_ || fault_) return out;
        auto& p=players_[role];
        if(p.has_frame && frame<=p.frame) return out;
        p.frame=frame;p.has_frame=true;
        std::bitset<TokenCount> touched;
        // One physical key edge per consumed frame; preserve event ordering.
        while(!p.queue.empty() && out.events.size()<128) {
            auto e=p.queue.front();
            if(e.kind==Event::Axis && e.token==MouseX && p.queue.size()>1 &&
               p.queue[1].kind==Event::Axis && p.queue[1].token==MouseY && out.events.size()+2>128)break;
            if(e.kind==Event::Key) {if(touched[e.token]) break;touched.set(e.token);}
            p.queue.pop_front();out.events.push_back(e);
        }
        return out;
    }
};
struct TypeState {std::uint8_t current=0,synchronized=0;float countdown=0;};
enum class Life { Valid, Retired, Unknown };
class Backend {
public:
    virtual ~Backend()=default;
    virtual bool game_thread() const=0;
    virtual bool ready()=0; // Both local roles, gameplay UI gate, current topology.
    virtual Life life(unsigned role)=0;
    virtual bool neutral(unsigned role)=0;
    virtual bool save(unsigned role,TypeState&)=0;
    virtual bool keyboard_type(unsigned role)=0;
    virtual bool deliver(unsigned role,const Event&)=0; // false = failure, not "unbound"
    virtual bool reset(unsigned role)=0;
    virtual bool restore(unsigned role,const TypeState&)=0;
};
class Session {
public:
    enum class State {Idle,Running,Stopping};
    enum class StopReason {None,Explicit,Unavailable,InputFailure};
private:
    Backend& backend_;
    InputQueue& queue_;
    State state_=State::Idle;
    StopReason stop_reason_=StopReason::None;
    std::array<TypeState,2> saved_{};
    std::array<bool,2> owned_{},reset_{},done_{};
    std::array<unsigned,2> settled_{};
    std::array<std::uint64_t,2> last_after_{};
    std::array<bool,2> has_after_{};
    void clear_cleanup() {reset_={};done_={};settled_={};has_after_={};}
public:
    Session(Backend& backend,InputQueue& queue):backend_(backend),queue_(queue) {}
    State state() const {return state_;}
    StopReason stop_reason() const {return stop_reason_;}
    bool start() {
        if(!backend_.game_thread() || state_!=State::Idle || !backend_.ready()) return false;
        stop_reason_=StopReason::None;
        for(unsigned r=0;r<2;++r)
            if(backend_.life(r)!=Life::Valid || !backend_.neutral(r) || !backend_.save(r,saved_[r])) return false;
        if(!queue_.start()) return false;
        owned_={true,true};clear_cleanup();state_=State::Running;
        for(unsigned r=0;r<2;++r) if(!backend_.keyboard_type(r)) {stop(StopReason::InputFailure);return false;}
        return true;
    }
    void stop(StopReason reason=StopReason::Explicit) {
        if(!backend_.game_thread() || state_==State::Idle) return;
        if(state_==State::Stopping) {
            if(stop_reason_==StopReason::Unavailable && reason!=StopReason::Unavailable)stop_reason_=reason;
            return;
        }
        stop_reason_=reason;state_=State::Stopping;queue_.stop();clear_cleanup();
    }
    // Called before the ORIGINAL component Tick, never from WM_INPUT.
    bool before(unsigned role,std::uint64_t frame) {
        if(role>=2 || !backend_.game_thread()) return false;
        if(state_==State::Running && (!queue_.active() || queue_.fault()))stop(StopReason::InputFailure);
        if(state_==State::Running && !backend_.ready())stop(StopReason::Unavailable);
        if(state_==State::Stopping) {cleanup_before(role);return false;}
        if(state_!=State::Running) return false;
        if(backend_.life(role)!=Life::Valid || !backend_.keyboard_type(role)) {stop(StopReason::Unavailable);cleanup_before(role);return false;}
        auto batch=queue_.frame(role,frame);
        for(auto& e:batch.events) {
            if(!queue_.active() || queue_.generation()!=batch.generation || queue_.fault() ||
                backend_.life(role)!=Life::Valid || !backend_.deliver(role,e)) {
                stop(StopReason::InputFailure);cleanup_before(role);return false;
            }
        }
        return true;
    }
    void cleanup_before(unsigned role) {
        if(role>=2 || !backend_.game_thread() || state_!=State::Stopping || done_[role]) return;
        const auto life=backend_.life(role);
        if(life==Life::Retired) {done_[role]=true;owned_[role]=false;finish();return;}
        if(life!=Life::Valid) return; // Unknown is not proof of destruction.
        if(!reset_[role] && backend_.reset(role)) reset_[role]=true;
    }
    // Host must call after original Tick with an actual engine frame counter.
    void after(unsigned role,std::uint64_t frame) {
        if(role>=2 || !backend_.game_thread() || state_!=State::Stopping || done_[role] || !reset_[role]) return;
        if(has_after_[role] && frame<=last_after_[role]) return;
        has_after_[role]=true;last_after_[role]=frame;
        if(backend_.life(role)!=Life::Valid) {cleanup_before(role);return;}
        if(!backend_.neutral(role)) {settled_[role]=0;return;}
        if(++settled_[role]<2) return;
        if(backend_.restore(role,saved_[role])) {owned_[role]=false;done_[role]=true;finish();}
    }
    void finish() {if(done_[0] && done_[1]) state_=State::Idle;}
};
} // namespace sf
