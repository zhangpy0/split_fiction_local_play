#include "host_topology.hpp"
#include <map>
#include <iostream>
using namespace sf;
int main() {
 std::map<Address,unsigned char> memory;
 auto put=[&](Address a,const auto& value){auto p=reinterpret_cast<const unsigned char*>(&value);for(size_t i=0;i<sizeof value;++i)memory[a+i]=p[i];};
 auto fill=[&](Address a,unsigned n){for(unsigned i=0;i<n;++i)put(a+i,static_cast<unsigned char>(0));};
 Host h;h.game_thread=[] {return true;};h.read=[&](Address a,void* p,size_t n){auto b=static_cast<unsigned char*>(p);
  for(size_t i=0;i<n;++i){auto it=memory.find(a+i);if(it==memory.end())return false;b[i]=it->second;}return true;};
 Address base=0x140000000,chunks=0x100000,chunk=0x110000,world=0x200000,gi=0x210000,lobby=0x220000;
 Address players[2]={0x230000,0x240000},components[2]={0x250000,0x260000},ids[2]={0x270000,0x280000};
 put(base+profile::objects_chunks,chunks);put(chunks,chunk);put(base+profile::objects_count,20);put(base+profile::object_reject_mask,unsigned{0x10000000});
 unsigned index=0;
 for(Address a:{world,gi,lobby,players[0],players[1],components[0],components[1],ids[0],ids[1],Address{0x290000},Address{0x2a0000}}) {
  fill(a,0x700);put(a+12,index);fill(chunk+index*24,24);put(chunk+index*24,a);put(chunk+index*24+16,index+1001);++index;
 }
 put(gi+0x38,Address{0x320000});put(gi+0x40,1);put(gi+0x44,1);put(0x320000,Address{0x290000});
 put(0x290078,Address{0x2a0000});put(0x2a0000,base+profile::viewport_vtable);put(0x2a0080,gi);
 put(world+0x1d8,gi);put(gi+0x330,lobby);put(gi+0x300,Address{0x300000});put(gi+0x308,2);put(gi+0x30c,2);
 put(lobby+0x40,Address{0x310000});put(lobby+0x48,2);put(lobby+0x4c,2);
 put(lobby+0x50,static_cast<unsigned char>(4));put(lobby+0x51,static_cast<unsigned char>(0));
 for(unsigned r=0;r<2;++r) {
  put(0x300000+r*8,players[1-r]);put(players[r]+0x3d0,static_cast<unsigned char>(r));put(players[r]+0x428,components[r]);
  put(components[r],base+profile::component_vtable);put(components[r]+0xe8,world);
  put(lobby+0x28+r*8,ids[r]);put(ids[r],base+profile::identity_vtable);
  put(0x310000+r*16,ids[r]);put(0x310000+r*16+8,static_cast<unsigned char>(r));put(0x310000+r*16+9,static_cast<unsigned char>(1));
  for(unsigned offset:{0x238u,0x188u,0x1e8u,0x288u,0x2d8u})put(components[r]+offset+0x2c,128);
 }
 HostTopology topology(base,h);unsigned checks=0;
 auto check=[&](bool b){if(!b)throw 1;++checks;};
 try {
  put(gi+0x30c,4);put(lobby+0x4c,4);
  check(topology.discover(components[0]));check(topology.leases()[0].player==players[0] && topology.leases()[1].player==players[1]);
  check(topology.gameplay());check(topology.neutral(topology.leases()[0]));
  put(components[0]+0x340,10);put(components[0]+0x344,0.2f);
  check(topology.neutral(topology.leases()[0])); // smoothing settings are not residual velocity
  put(components[0]+0x338,0.3f);check(!topology.neutral(topology.leases()[0]));put(components[0]+0x338,0.0f);
  put(gi+0x368,1);check(!topology.gameplay() && std::string(topology.gameplay_reason())=="paused");put(gi+0x368,0);
  put(lobby+0x50,static_cast<unsigned char>(3));check(!topology.gameplay() && std::string(topology.gameplay_reason())=="lobby_state");put(lobby+0x50,static_cast<unsigned char>(4));
  put(lobby+0x51,static_cast<unsigned char>(1));check(!topology.gameplay() && std::string(topology.gameplay_reason())=="network_mode");put(lobby+0x51,static_cast<unsigned char>(0));
  put(0x310000+16+8,static_cast<unsigned char>(0));check(!topology.discover(components[0]));
  put(0x310000+16+8,static_cast<unsigned char>(1));
  put(0x2a0040,Address{0x440000});check(!topology.gameplay() && std::string(topology.gameplay_reason())=="console");put(0x2a0040,Address{0});
  put(gi+0x3bd,static_cast<unsigned char>(1));check(!topology.gameplay() && std::string(topology.gameplay_reason())=="special_ui");put(gi+0x3bd,static_cast<unsigned char>(0));
  put(0x300000,players[0]);check(!topology.gameplay());put(0x300000,players[1]);
  check(topology.gameplay());
  auto identity=topology.session_identity(),respawn=identity;respawn.players[0].address+=0x1000;
  check(identity.same_local_session(respawn));respawn.identities[1].serial++;
  check(!identity.same_local_session(respawn));
  FrameClock clock;uint64_t f=0;check(clock.sample(0xfffffffe,f) && f==0xfffffffe);
  check(clock.sample(1,f) && f==0x100000001ULL);check(clock.sample(1,f));
  check(!clock.sample(0,f));check(clock.sample(2,f) && f==0x100000002ULL);
  std::cout<<"{\"passed\":"<<checks<<"}\n";return 0;
 }catch(...){std::cerr<<"topology check "<<checks+1<<" failed\n";return 1;}
}
