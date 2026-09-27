#include "object_registry.hpp"
#include <map>
#include <iostream>
using namespace sf;
int main() {
 std::map<Address,unsigned char> memory;
 auto put=[&](Address a,const auto& v){auto b=reinterpret_cast<const unsigned char*>(&v);for(size_t i=0;i<sizeof v;++i)memory[a+i]=b[i];};
 unsigned reads=0;bool thread=true;Host h;
 h.game_thread=[&]{return thread;};
 h.read=[&](Address a,void* p,size_t n){
  ++reads;auto b=static_cast<unsigned char*>(p);
  for(size_t i=0;i<n;++i){auto it=memory.find(a+i);if(it==memory.end())return false;b[i]=it->second;}return true;
 };
 Address base=0x140000000,chunks=0x100000,chunk0=0x200000,chunk1=0x400000,object=0x600000;
 put(base+profile::objects_count,std::int32_t{0x10002});put(base+profile::objects_chunks,chunks);
 put(base+profile::object_reject_mask,std::uint32_t{0x10000000});
 put(chunks,chunk0);put(chunks+8,chunk1);
 auto at=chunk1+24;for(unsigned i=0;i<24;++i)put(at+i,static_cast<unsigned char>(0));
 put(at,object);put(at+16,std::int32_t{1234});put(object+12,std::int32_t{0x10001});
 ObjectRegistry registry(base,h);ObjectStamp stamp;unsigned checks=0;
 auto check=[&](bool b){if(!b)throw 1;++checks;};
 try {
  check(registry.capture(object,stamp) && stamp.index==0x10001 && stamp.serial==1234);
  check(registry.life(stamp)==Life::Valid);
  put(at+8,std::uint32_t{0x200000});check(registry.life(stamp)==Life::Unknown);
  put(at+8,std::uint32_t{0x10000000});check(registry.life(stamp)==Life::Unknown);
  put(at+8,std::uint32_t{0});put(at+16,std::int32_t{1235});memory.erase(object+12);
  check(registry.life(stamp)==Life::Retired); // succeeds without old object's memory
  put(at+16,std::int32_t{1234});put(at,Address{0x700000});
  check(registry.life(stamp)==Life::Retired);
  memory.erase(chunks+8);check(registry.life(stamp)==Life::Unknown);
  put(chunks+8,chunk1);put(at,object);put(at+16,std::int32_t{1234});put(object+12,std::int32_t{0x10001});
  Address root=object+0x1000;put(root+12,std::int32_t{0});
  for(unsigned i=0;i<24;++i)put(chunk0+i,static_cast<unsigned char>(0));
  put(chunk0,root);put(chunk0+16,std::int32_t{2222});
  std::array<Lease,2> leases{{{root,root,root,root,object,root,0},{root,root,root,root,object,root,1}}};
  TopologyLease topology(registry);check(topology.acquire(leases) && topology.life(leases[0])==Life::Valid);
  put(chunk0+16,std::int32_t{2223});
  check(topology.life(leases[0])==Life::Unknown); // parent retirement does not prove component destruction
  put(at+16,std::int32_t{1235});check(topology.life(leases[0])==Life::Retired);
  unsigned oldreads=reads;thread=false;check(registry.life(stamp)==Life::Unknown && reads==oldreads);
  check(!registry.capture(object,stamp));
  std::cout<<"{\"passed\":"<<checks<<"}\n";return 0;
 }catch(...){return 1;}
}
