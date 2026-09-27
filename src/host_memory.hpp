#pragma once
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <stdexcept>
#include <cstdint>
#include <cstring>
#include <string>
#include <vector>
#include <bcrypt.h>
namespace sf {
inline void require(bool value,const char* message) {if(!value) throw std::runtime_error(message);}
inline bool read_memory(std::uintptr_t at,void* out,std::size_t n) {
    if(at<0x10000 || n>0x100000 || at+n<at)return false;
    SIZE_T got=0;return ReadProcessMemory(GetCurrentProcess(),reinterpret_cast<void*>(at),out,n,&got) && got==n;
}
template<class T> T read(std::uintptr_t at) {T v{};require(read_memory(at,&v,sizeof v),"memory read failed");return v;}
inline bool executable(std::uintptr_t at) {
    MEMORY_BASIC_INFORMATION m{};if(!VirtualQuery(reinterpret_cast<void*>(at),&m,sizeof m))return false;
    return m.State==MEM_COMMIT && !(m.Protect&(PAGE_GUARD|PAGE_NOACCESS)) &&
        (m.Protect&(PAGE_EXECUTE|PAGE_EXECUTE_READ|PAGE_EXECUTE_READWRITE|PAGE_EXECUTE_WRITECOPY));
}
inline bool write_memory(std::uintptr_t at,const void* in,std::size_t n) {
    if(at<0x10000 || n>0x10000 || at+n<at)return false;
    SIZE_T done=0;return WriteProcessMemory(GetCurrentProcess(),reinterpret_cast<void*>(at),in,n,&done) && done==n;
}
std::string file_sha256(const std::wstring& path);
}
