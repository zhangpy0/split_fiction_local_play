#pragma once
#include "host_memory.hpp"
namespace sf {
// Resident gate outlives DLL unload: late/cached virtual calls enter this page,
// observe callback=null and invoke original. Only this 8-KiB allocation remains.
class TickGate {
    void* memory_=nullptr;
    void** slot_=nullptr;
    void* original_=nullptr;
    DWORD protection_=0;
    bool published_=false,registered_=false;
    bool restored_=false,protection_dirty_=false;
public:
    void install(void** slot,void* original,void* callback);
    bool seal_restore();
    bool quiescent() const;
    std::uintptr_t entry() const { return reinterpret_cast<std::uintptr_t>(memory_); }
    bool restored() const { return restored_; }
    bool published() const { return published_; }
    bool pending() const { return published_ || protection_dirty_ || memory_; }
    void* original() const { return original_; }
    bool abandon_unpublished();
};
}
