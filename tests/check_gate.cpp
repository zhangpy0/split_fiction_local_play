#include "tick_gate.hpp"
#include <atomic>
#include <thread>
#include <iostream>
#include <stdexcept>
using namespace sf;
std::atomic<unsigned> original_calls{0},callback_calls{0};
std::atomic<bool> hold{false},entered{false};
void original(void*,float) {++original_calls;}
void callback(void* value,float dt) {++callback_calls;entered=true;while(hold.load())SwitchToThread();original(value,dt);}
int main() {
 unsigned checks=0;auto check=[&](bool b){if(!b)throw std::runtime_error("gate check failed");++checks;};
 auto slot=static_cast<void**>(VirtualAlloc(nullptr,4096,MEM_COMMIT|MEM_RESERVE,PAGE_READWRITE));
 try {
  check(slot!=nullptr);*slot=reinterpret_cast<void*>(&original);
  DWORD old=0;check(VirtualProtect(slot,4096,PAGE_READONLY,&old)!=FALSE);
  TickGate gate;gate.install(slot,reinterpret_cast<void*>(&original),reinterpret_cast<void*>(&callback));
  auto cached=reinterpret_cast<void(*)(void*,float)>(*slot);
  cached(nullptr,0.25f);check(original_calls==1 && callback_calls==1 && gate.quiescent());
  hold=true;entered=false;std::thread caller([&]{cached(nullptr,0.5f);});
  while(!entered.load())SwitchToThread();
  check(!gate.quiescent());check(gate.seal_restore());check(*slot==reinterpret_cast<void*>(&original));
  check(!gate.quiescent());hold=false;caller.join();check(gate.quiescent());
  cached(nullptr,0.5f);check(original_calls==3 && callback_calls==2);
  check(gate.seal_restore());check(!gate.abandon_unpublished());
  DWORD64 image=0;check(RtlLookupFunctionEntry(gate.entry(),&image,nullptr)!=nullptr);
  MEMORY_BASIC_INFORMATION m{};VirtualQuery(slot,&m,sizeof m);check((m.Protect&0xff)==PAGE_READONLY);
  // A third party replacing the slot is preserved, never overwritten on restore.
  TickGate competing;void** second=static_cast<void**>(VirtualAlloc(nullptr,4096,MEM_COMMIT|MEM_RESERVE,PAGE_READWRITE));
  *second=reinterpret_cast<void*>(&original);competing.install(second,reinterpret_cast<void*>(&original),reinterpret_cast<void*>(&callback));
  *second=reinterpret_cast<void*>(&callback);check(!competing.seal_restore() && *second==reinterpret_cast<void*>(&callback));
  // Gates intentionally remain resident; only fixture slots are freed.
  VirtualFree(second,0,MEM_RELEASE);VirtualFree(slot,0,MEM_RELEASE);
  std::cout<<"{\"passed\":"<<checks<<"}\n";return 0;
 }catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}
}
