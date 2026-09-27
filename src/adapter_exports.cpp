#define SF_EXPORTS
#include "adapter_api.h"
#include "native_adapter.hpp"
#include <memory>
namespace {
sf::Lease from(const SFLease& l) {return {l.world,l.gi,l.lobby,l.player,l.component,l.identity,l.role};}
SFLease to(const sf::Lease& l) {return {l.world,l.gi,l.lobby,l.player,l.component,l.identity,l.role};}
sf::Host bridge(SFHost h) {
    return {[h]{return h.game_thread(h.user)!=0;},[h]{return h.gameplay(h.user)!=0;},
        [h](const sf::Lease& l){auto v=to(l);int life=h.lifetime(h.user,&v);return life==0?sf::Life::Valid:life==1?sf::Life::Retired:sf::Life::Unknown;},
        [h](sf::Address a,void* p,size_t n){return h.read(h.user,a,p,n)!=0;},
        [h](sf::Address a,const void* p,size_t n){return h.write(h.user,a,p,n)!=0;},
        [h](sf::Address a){return h.locally_controlled(h.user,a)!=0;},
        [h](const sf::Lease& l){auto v=to(l);return h.neutral(h.user,&v)!=0;}};
}
struct Context {
    sf::NativeAdapter adapter;
    sf::InputQueue queue;
    sf::Session session;
    Context(uintptr_t b,SFHost h,const SFLease* l):
      adapter(b,bridge(h),{from(l[0]),from(l[1])},sf::NativeCalls::at(b)),session(adapter,queue) {}
};
Context* ctx(SFHandle h) {return static_cast<Context*>(h);}
}
extern "C" {
uint32_t SF_Version() {return 1;}
SFHandle SF_Create(uintptr_t b,const char* hash,const SFHost* h,const SFLease* l) {
    try {
        if(!b || !hash || std::strcmp(hash,sf::profile::sha256) || !h || !l ||
           h->size!=sizeof(SFHost) || h->version!=1 || !h->game_thread || !h->gameplay ||
           !h->lifetime || !h->read || !h->write || !h->locally_controlled || !h->neutral ||
           !h->game_thread(h->user)) return nullptr;
        auto c=std::make_unique<Context>(b,*h,l);
        if(!c->adapter.validate_profile()) return nullptr;
        return c.release();
    } catch(...) {return nullptr;}
}
int SF_Start(SFHandle h) {try{return h && ctx(h)->session.start();}catch(...){if(h)ctx(h)->session.stop();return 0;}}
int SF_Stop(SFHandle h) {
    try {if(!h || !ctx(h)->adapter.game_thread()) return 0;ctx(h)->session.stop();return 1;} catch(...){return 0;}
}
int SF_BeforeTick(SFHandle h,uint32_t r,uint64_t frame) {
    try{return h && ctx(h)->session.before(r,frame);}catch(...){if(h)ctx(h)->session.stop();return 0;}
}
int SF_AfterTick(SFHandle h,uint32_t r,uint64_t frame) {
    try {if(!h || r>=2 || !ctx(h)->adapter.game_thread()) return 0;ctx(h)->session.after(r,frame);return 1;}catch(...){return 0;}
}
int SF_State(SFHandle h) {
    try {return h && ctx(h)->adapter.game_thread()?static_cast<int>(ctx(h)->session.state()):-1;}catch(...){return -1;}
}
uint64_t SF_Generation(SFHandle h) {try{return h?ctx(h)->queue.generation():0;}catch(...){return 0;}}
int SF_Keyboard(SFHandle h,uint32_t r,uint64_t g,uint32_t vk,uint32_t scan,uint32_t flags) {
    try{return h && ctx(h)->queue.keyboard(r,g,vk,scan,flags);}catch(...){if(h)ctx(h)->queue.stop();return 0;}
}
int SF_Mouse(SFHandle h,uint32_t r,uint64_t g,uint32_t flags,uint32_t buttons,int wheel,int x,int y) {
    try{return h && ctx(h)->queue.mouse(r,g,flags,buttons,wheel,x,y);}catch(...){if(h)ctx(h)->queue.stop();return 0;}
}
int SF_DeviceRemoved(SFHandle h,uint32_t r) {
    try {if(!h || r>=2) return 0;ctx(h)->queue.device_removed(r);return 1;}catch(...){return 0;}
}
int SF_Destroy(SFHandle h) {
    try {if(!h || !ctx(h)->adapter.game_thread() || ctx(h)->session.state()!=sf::Session::State::Idle) return 0;
      delete ctx(h);return 1;}catch(...){return 0;}
}
}
