#include "tick_gate.hpp"
// Adapted from it_takes_two_local_play, commit 3530d023; no game-specific addresses.
namespace sf {
namespace {
// +1000 callback, +1008 original, +1010 in-flight, +1020 RUNTIME_FUNCTION.
void* volatile* callback(void* m){return reinterpret_cast<void* volatile*>(static_cast<char*>(m)+0x1000);}
volatile LONG64* count(void* m){return reinterpret_cast<volatile LONG64*>(static_cast<char*>(m)+0x1010);}
}
void TickGate::install(void** slot,void* original,void* cb) {
    require(!memory_ && slot && (reinterpret_cast<std::uintptr_t>(slot)&7)==0,"invalid gate slot");
    require(read<void*>(reinterpret_cast<std::uintptr_t>(slot))==original && executable(reinterpret_cast<std::uintptr_t>(original)) && executable(reinterpret_cast<std::uintptr_t>(cb)),"gate targets");
    slot_=slot;original_=original;
    memory_=VirtualAlloc(nullptr,0x2000,MEM_RESERVE|MEM_COMMIT,PAGE_READWRITE);
    require(memory_!=nullptr,"gate allocate");
    // sub rsp,28; lock inc [count]; load callback; fallback original; call;
    // lock dec [count]; add rsp,28; ret. RCX/XMM1 are untouched before call.
    unsigned char code[]={0x48,0x83,0xec,0x28,0xf0,0x48,0xff,0x05,0,0,0,0,
        0x48,0x8b,0x05,0,0,0,0,0x48,0x85,0xc0,0x75,0x07,
        0x48,0x8b,0x05,0,0,0,0,0xff,0xd0,
        0xf0,0x48,0xff,0x0d,0,0,0,0,0x48,0x83,0xc4,0x28,0xc3};
    auto disp=[&](unsigned field,unsigned next,unsigned target){auto d=static_cast<std::int32_t>(target-next);std::memcpy(code+field,&d,4);};
    disp(8,12,0x1010);disp(15,19,0x1000);disp(27,31,0x1008);disp(37,41,0x1010);
    std::memcpy(memory_,code,sizeof(code));
    const unsigned char unwind[]={1,4,1,0,4,0x42,0,0};
    std::memcpy(static_cast<char*>(memory_)+0x100,unwind,sizeof(unwind));
    *reinterpret_cast<void**>(static_cast<char*>(memory_)+0x1000)=cb;
    *reinterpret_cast<void**>(static_cast<char*>(memory_)+0x1008)=original;
    auto* rf=reinterpret_cast<RUNTIME_FUNCTION*>(static_cast<char*>(memory_)+0x1020);
    *rf={0,sizeof(code),0x100};
    DWORD old=0;
    try {
        require(VirtualProtect(memory_,0x1000,PAGE_EXECUTE_READ,&old)!=FALSE,"gate RX");
        require(FlushInstructionCache(GetCurrentProcess(),memory_,0x1000)!=FALSE,"gate cache");
        require(RtlAddFunctionTable(rf,1,entry())!=FALSE,"gate unwind");registered_=true;
        require(VirtualProtect(slot_,8,PAGE_READWRITE,&protection_)!=FALSE,"slot writable");
        protection_dirty_=true;
        auto previous=InterlockedCompareExchangePointer(reinterpret_cast<void* volatile*>(slot_),memory_,original_);
        published_=previous==original_;
        bool protected_ok=VirtualProtect(slot_,8,protection_,&old)!=FALSE;
        protection_dirty_=!protected_ok;
        require(published_ && protected_ok,"slot publish/protection");
    } catch(...) { if(published_ || protection_dirty_)seal_restore();if(!published_)abandon_unpublished();throw; }
}
bool TickGate::seal_restore() {
    if(!memory_)return true;
    InterlockedExchangePointer(callback(memory_),nullptr);
    if(!published_){
        if(protection_dirty_){DWORD unused=0;if(!VirtualProtect(slot_,8,protection_,&unused))return false;protection_dirty_=false;}
        restored_=true;return true;
    }
    if(restored_)return true;
    DWORD old=0,unused=0;
    if(!VirtualProtect(slot_,8,PAGE_READWRITE,&old))return false;
    protection_dirty_=true;
    auto prior=InterlockedCompareExchangePointer(reinterpret_cast<void* volatile*>(slot_),original_,memory_);
    bool protection_ok=VirtualProtect(slot_,8,protection_,&unused)!=FALSE;
    protection_dirty_=!protection_ok;
    restored_=(prior==memory_ || prior==original_) && protection_ok && read<void*>(reinterpret_cast<std::uintptr_t>(slot_))==original_;
    return restored_;
}
bool TickGate::quiescent() const { return !memory_ || InterlockedCompareExchange64(count(memory_),0,0)==0; }
bool TickGate::abandon_unpublished() {
    if(published_ || protection_dirty_)return false;
    if(registered_){if(!RtlDeleteFunctionTable(reinterpret_cast<RUNTIME_FUNCTION*>(static_cast<char*>(memory_)+0x1020)))return false;registered_=false;}
    if(memory_ && !VirtualFree(memory_,0,MEM_RELEASE))return false;
    memory_=nullptr;return true;
}
}
