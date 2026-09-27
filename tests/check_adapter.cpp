#define NOMINMAX
#include <windows.h>
#include "native_adapter.hpp"
#include <map>
#include <iostream>
#include <stdexcept>
using namespace sf;
unsigned checks=0,refs=0,key_calls=0,axis_calls=0,resets=0;Address last_component=0;int last_event=-1,last_samples=0;unsigned layout_offset=0;uint64_t last_name=0;
void check(bool b,const char* n) {if(!b)throw std::runtime_error(n);++checks;}
FKey* assign(FKey* out,const FKey* in){*out=*in;++refs;return out;}
FKey* codes(void*,FKey* out,int vk,int){*out={static_cast<unsigned>(vk)+layout_offset,123,456};++refs;return out;}
void details(FKey*){}
void destroy(FKey*){check(refs>0,"no double release");--refs;}
bool keycall(void* c,FKey* k,int e,unsigned char){++key_calls;last_component=reinterpret_cast<Address>(c);last_event=e;last_name=k->name;destroy(k);return false;}
bool axiscall(void* c,FKey* k,float,std::uint64_t,int samples){++axis_calls;last_component=reinterpret_cast<Address>(c);last_samples=samples;destroy(k);return false;}
void resetcall(void*){++resets;}
struct Memory {
    std::map<Address,unsigned char> data;
    bool read(Address a,void* p,size_t n) {
        auto out=static_cast<unsigned char*>(p);
        for(size_t i=0;i<n;++i) {auto it=data.find(a+i);if(it==data.end())return false;out[i]=it->second;}return true;
    }
    bool write(Address a,const void* p,size_t n) {
        auto in=static_cast<const unsigned char*>(p);for(size_t i=0;i<n;++i)data[a+i]=in[i];return true;
    }
    template<class T> void put(Address a,T x){write(a,&x,sizeof x);}
    template<class T> T get(Address a){T out{};check(read(a,&out,sizeof out),"fixture read");return out;}
};
int main() {
 try {
    Memory m;Address base=0x140000000;
    IMAGE_DOS_HEADER dos{};dos.e_magic=IMAGE_DOS_SIGNATURE;dos.e_lfanew=0x100;m.put(base,dos);
    IMAGE_NT_HEADERS64 nt{};nt.Signature=IMAGE_NT_SIGNATURE;nt.FileHeader.Machine=IMAGE_FILE_MACHINE_AMD64;
    nt.OptionalHeader.Magic=IMAGE_NT_OPTIONAL_HDR64_MAGIC;nt.FileHeader.TimeDateStamp=profile::timestamp;
    nt.OptionalHeader.SizeOfImage=profile::image_size;m.put(base+0x100,nt);
    for(auto s:profile::signatures)m.write(base+s.rva,s.bytes,16);
    m.put(base+profile::tick_slot,base+profile::tick);
    std::array<Lease,2> ls{{{0x100000,0x110000,0x120000,0x130000,0x140000,0x150000,0},
                          {0x100000,0x110000,0x120000,0x230000,0x240000,0x250000,1}}};
    for(auto l:ls) {
        m.put(l.player+0x3d0,static_cast<unsigned char>(l.role));m.put(l.player+0x428,l.component);
        m.put(l.component+0xe0,l.player);m.put(l.component+0x118,l.player);
        m.put(l.component,base+profile::component_vtable);m.put(l.gi+0x330,l.lobby);
        m.put(l.lobby+0x28+l.role*8,l.identity);m.put(l.identity,base+profile::identity_vtable);
        m.put(l.identity+0x30,static_cast<unsigned char>(1));m.put(l.identity+0x32,static_cast<unsigned char>(0));
        m.put(l.component+0x350,l.identity);m.put(l.component+0x120,static_cast<unsigned char>(2));
        m.put(l.component+0x121,static_cast<unsigned char>(3));m.put(l.component+0x124,0.5f);
    }
    m.put(base+profile::key_manager_global,Address{0x900000});
    m.put(base+profile::mouse_x,FKey{100,123,456});m.put(base+profile::mouse_left,FKey{101,123,456});
    bool thread=true,gameplay=true;Life lifetime=Life::Valid;unsigned read_count=0;
    Host host{[&]{return thread;},[&]{return gameplay;},[&](const Lease&){return lifetime;},
        [&](Address a,void* p,size_t n){++read_count;return m.read(a,p,n);},
        [&](Address a,const void* p,size_t n){return m.write(a,p,n);},
        [](Address){return true;},[](const Lease&){return true;}};
    NativeCalls calls{assign,codes,details,destroy,keycall,axiscall,resetcall};
    NativeAdapter adapter(base,host,ls,calls);
    check(!adapter.ready(),"profile required before native use");
    check(adapter.validate_profile() && adapter.ready(),"profile and links validated");
    TypeState saved{};check(adapter.save(1,saved),"save native type");
    check(adapter.keyboard_type(1),"force keyboard type");
    check(m.get<unsigned char>(ls[1].component+0x120)==1 && m.get<unsigned char>(ls[1].component+0x121)==3,"sync state preserved");
    check(adapter.deliver(1,{Event::Key,'W',true}),"unbound is valid normal native call");
    check(key_calls==1 && last_component==ls[1].component && last_event==0 && refs==1,"P2 press ABI and single transfer");
    layout_offset=1000;
    check(adapter.deliver(1,{Event::Key,'W',false}) && last_event==1 && last_name=='W' && refs==0,"release retains original FKey after layout switch");
    check(adapter.deliver(0,{Event::Axis,MouseX,false,4.5f,3}) && axis_calls==1 && last_samples==3 && refs==0,"axis fifth parameter and ownership");
    check(adapter.deliver(0,{Event::Key,MouseLeft,true}) && refs==1,"global mouse FKey uses assignment");
    check(!adapter.deliver(0,{Event::Axis,'W',false,1,1}),"axis key mismatch rejected");
    check(!adapter.deliver(0,{Event::Axis,MouseX,false,1,0}),"zero samples rejected");
    gameplay=false;check(!adapter.deliver(0,{Event::Key,'W',true}),"UI gate prevents direct gameplay write");
    gameplay=true;thread=false;check(!adapter.deliver(0,{Event::Key,'W',true}),"native call wrong thread rejected");thread=true;
    lifetime=Life::Unknown;auto reads=read_count;check(adapter.life(0)==Life::Unknown && read_count==reads,"unknown lifetime checked before reading");
    lifetime=Life::Retired;check(adapter.life(0)==Life::Retired && read_count==reads,"retired never read");
    lifetime=Life::Valid;m.put(ls[0].component+0x118,ls[1].player);
    check(!adapter.ready(),"bad ownership rejected");m.put(ls[0].component+0x118,ls[0].player);
    m.put(ls[1].identity+0x32,static_cast<unsigned char>(1));check(!adapter.ready(),"identity reset blocks ingress");
    m.put(ls[1].identity+0x32,static_cast<unsigned char>(0));
    m.put(ls[1].identity+0x30,static_cast<unsigned char>(0));
    check(!adapter.ready() && adapter.reset(1) && resets==1,"inactive identity prevents ingress but permits cleanup");
    m.put(ls[1].identity+0x30,static_cast<unsigned char>(1));
    check(adapter.restore(1,saved) && m.get<unsigned char>(ls[1].component+0x120)==2 &&
        m.get<unsigned char>(ls[1].component+0x121)==3,"distinct type state restored");
    check(adapter.reset(0) && refs==0,"reset releases cached held keys");
    m.put(ls[1].component+0x121,static_cast<unsigned char>(1));
    check(adapter.restore(1,saved) && m.get<unsigned char>(ls[1].component+0x120)==2 && m.get<unsigned char>(ls[1].component+0x121)==1,"restore preserves actual sync acknowledgement for inverse native RPC");
    m.put(base+profile::input_key,static_cast<unsigned char>(0xcc));
    check(!adapter.validate_profile() && !adapter.ready(),"modified code profile rejects further use");
    check(refs==0,"all owned FKeys balanced");
    std::cout<<"{\"passed\":"<<checks<<"}\n";return 0;
 }catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}
}
