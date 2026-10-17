#include "input_core.hpp"
#include <iostream>
#include <stdexcept>
#include <thread>
using namespace sf;
unsigned checks=0;
void check(bool b,const char* name) {if(!b) throw std::runtime_error(name);++checks;}
struct Fake:Backend {
    bool thread=true,available=true;
    std::array<Life,2> lives{Life::Valid,Life::Valid};
    std::array<TypeState,2> type{{{2,3,0.25f},{4,2,0.125f}}};
    std::array<bool,2> idle{true,true};
    std::array<unsigned,2> resets{},restores{};
    std::vector<std::pair<unsigned,Event>> delivered;
    unsigned fail_at=0,restore_fail=0;
    bool game_thread() const override{return thread;}
    bool ready() override{return available;}
    Life life(unsigned r) override{return lives[r];}
    bool neutral(unsigned r) override{return idle[r];}
    bool save(unsigned r,TypeState& out) override{out=type[r];return true;}
    bool keyboard_type(unsigned r) override{type[r].current=1;return true;}
    bool deliver(unsigned r,const Event& e) override {
        delivered.push_back({r,e});idle[r]=false;
        return !fail_at || delivered.size()!=fail_at;
    }
    bool reset(unsigned r) override{++resets[r];idle[r]=true;return true;}
    bool restore(unsigned r,const TypeState& saved) override{
        ++restores[r];if(restore_fail) {--restore_fail;return false;}type[r]=saved;return true;
    }
};
void queue_tests() {
    InputQueue q;check(q.start(),"queue start");auto g=q.generation();
    check(q.keyboard(0,g,'W',17,0),"press W");
    check(q.keyboard(0,g,'W',17,0),"repeat W");
    check(q.keyboard(0,g,'W',17,1),"release W");
    auto first=q.frame(0,7);check(first.events.size()==1 && first.events[0].down,"short tap press frame");
    check(q.frame(0,7).events.empty(),"same frame not repeated");
    auto second=q.frame(0,8);check(second.events.size()==1 && !second.events[0].down,"short tap release frame");
    check(q.frame(1,8).events.empty(),"player isolation");
    q.keyboard(1,g,0x11,29,2);q.keyboard(1,g,0x11,29,3);
    auto ctrl=q.frame(1,9);check(ctrl.events.size()==1 && ctrl.events[0].token==0xa3,"right control normalization");
    q.frame(1,10);
    q.keyboard(0,g,0x61,79,0);q.keyboard(0,g,0x23,79,1);
    auto number=q.frame(0,10);auto release=q.frame(0,11);
    check(number.events[0].token==0x61 && release.events[0].token==0x61,"NumLock change keeps original key release");
    q.keyboard(0,g,'A',30,0);q.stop();check(!q.start(),"held key prevents resume");
    auto next=q.generation();check(!q.keyboard(0,g,'A',30,1),"stale producer epoch rejected");
    q.keyboard(0,next,'A',30,1);check(q.start(),"break while inactive permits resume");
    g=q.generation();
    q.mouse(0,g,0,0,0,7,-3);q.mouse(1,g,0,0,0,-2,4);
    auto m0=q.frame(0,12),m1=q.frame(1,12);
    check(m0.events.size()==2 && m0.events[0].delta==7 && m0.events[1].delta==3,"mouse relative Y inverted");
    check(m1.events[0].delta==-2 && m1.events[1].delta==-4,"independent mouse vectors");
    for(unsigned i=0;i<1000;++i) q.mouse(1,g,0,0,0,1,0);
    auto fast=q.frame(1,13);check(fast.events.size()==2 && fast.events[0].samples==1000 && fast.events[0].delta==1000 && fast.events[1].samples==1000,"high rate mouse pair coalescing");
    q.mouse(0,g,0,0x400,60,0,0);
    auto wheel=q.frame(0,13),wheelrelease=q.frame(0,14);
    check(wheel.events.size()==4 && wheel.events[2].delta==0.5f && wheel.events[3].down,"fractional wheel with digital pulse");
    check(wheel.events[0].samples==1 && wheel.events[1].samples==1 && wheel.events[0].delta==0,"zero relative packet preserves samples");
    check(wheelrelease.events.size()==1 && !wheelrelease.events[0].down,"wheel release deferred");
    check(!q.mouse(0,g,1,0,0,0,0) && q.fault(),"absolute input stops pipeline");
    q.stop();check(q.start(),"restart after fault with no held inputs");
    g=q.generation();
    for(unsigned i=0;i<300;++i) {q.keyboard(0,g,'W',17,0);q.keyboard(0,g,'W',17,1);}
    check(q.fault() && q.frame(0,100).events.empty(),"overflow refuses partial pending batch");
    q.device_removed(0);check(q.start(),"removed device state cleared");
    check(!q.keyboard(0,q.generation(),'W',17,6) && q.fault() && !q.active(),"invalid physical packet forces stop");
}
void session_tests() {
    InputQueue q;Fake b;Session s(b,q);b.thread=false;
    check(!s.start(),"wrong thread rejected");b.thread=true;
    check(s.start(),"session start");
    check(s.stop_reason()==Session::StopReason::None,"new session has no stop reason");
    check(b.type[0].current==1 && b.type[0].synchronized==3 && b.type[1].synchronized==2,"keyboard type preserves native sync state");
    auto g=q.generation();q.keyboard(0,g,'W',17,0);q.keyboard(0,g,'W',17,1);
    s.before(0,1);s.before(0,1);
    check(b.delivered.size()==1 && b.delivered[0].second.down,"session short tap frame 1");
    s.before(0,2);check(b.delivered.size()==2 && !b.delivered[1].second.down,"session short tap frame 2");
    s.stop();s.stop();s.before(0,3);s.before(1,3);s.before(0,3);
    check(b.resets[0]==1 && b.resets[1]==1,"stop reset exactly once");
    s.after(0,3);s.after(0,3);s.after(1,3);
    check(s.state()==Session::State::Stopping,"same frame cannot fake cleanup progress");
    s.after(0,4);s.after(1,4);
    check(s.state()==Session::State::Idle,"cleanup requires both players");
    check(b.type[0].current==2 && b.type[0].synchronized==3 && b.type[0].countdown==0.25f,"distinct type values restored");
    check(s.start(),"second session starts");g=q.generation();b.fail_at=3;
    q.keyboard(1,g,'A',30,0);s.before(1,5);
    check(s.state()==Session::State::Stopping && b.resets[1]==2 &&
        s.stop_reason()==Session::StopReason::InputFailure,"partial failure records input failure and resets component");
    b.lives[0]=Life::Unknown;s.before(0,5);
    check(b.resets[0]==1,"unknown lifetime never dereferenced");
    b.lives[0]=Life::Retired;s.before(0,6);
    b.restore_fail=1;s.after(1,6);s.after(1,7);
    check(s.state()==Session::State::Stopping,"restore failure retained for retry");
    s.after(1,8);check(s.state()==Session::State::Idle,"retry finishes cleanup");
    check(b.restores[0]==1,"retired player not restored through stale pointer");
    b.lives={Life::Valid,Life::Valid};b.available=true;b.fail_at=0;b.idle={true,true};
    q.keyboard(1,q.generation(),'A',30,1);
    check(s.start(),"third session starts for transient gate test");b.available=false;s.before(0,9);
    check(s.state()==Session::State::Stopping && s.stop_reason()==Session::StopReason::Unavailable,
        "transient gameplay gate is distinguished from input failure");
}
void batch_pair_test() {
    InputQueue q;q.start();auto epoch=q.generation();
    for(unsigned i=1;i<=128;++i)if(i!=0x13)q.keyboard(0,epoch,i,i,0);
    q.mouse(0,epoch,0,0,0,1,2);
    auto first=q.frame(0,1),second=q.frame(0,2);
    check(first.events.size()==127 && second.events.size()==2 && second.events[0].token==MouseX && second.events[1].token==MouseY,"frame batch cannot split X/Y packet pair");
}
void concurrency_test() {
    InputQueue q;q.start();auto g=q.generation();
    auto producer=[&](unsigned r) {for(unsigned i=0;i<100;++i){q.keyboard(r,g,'W',17,0);q.keyboard(r,g,'W',17,1);}};
    std::thread a(producer,0),b(producer,1);a.join();b.join();
    unsigned counts[2]{};
    for(unsigned frame=0;frame<210;++frame) for(unsigned r=0;r<2;++r) counts[r]+=static_cast<unsigned>(q.frame(r,frame).events.size());
    check(counts[0]==200 && counts[1]==200 && !q.fault(),"concurrent producers preserve both role streams");
}
int main() {
    try {queue_tests();session_tests();batch_pair_test();concurrency_test();std::cout<<"{\"passed\":"<<checks<<"}\n";return 0;}
    catch(const std::exception& e) {std::cerr<<e.what()<<"\n";return 1;}
}
