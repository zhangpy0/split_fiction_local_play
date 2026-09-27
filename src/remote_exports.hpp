#pragma once
#include "host_memory.hpp"
#include <functional>
namespace sf {
// Parse exports from the actual target image. Disk DLL may have been replaced
// since loading; local GetProcAddress offsets are not reliable for that image.
inline std::uintptr_t remote_export(std::uintptr_t base,const char* wanted,
    const std::function<bool(std::uintptr_t,void*,std::size_t)>& memory) {
    IMAGE_DOS_HEADER dos{};IMAGE_NT_HEADERS64 nt{};
    require(memory(base,&dos,sizeof dos) && dos.e_magic==IMAGE_DOS_SIGNATURE && dos.e_lfanew>=64 && dos.e_lfanew<4096,"remote DOS");
    require(memory(base+static_cast<unsigned>(dos.e_lfanew),&nt,sizeof nt) && nt.Signature==IMAGE_NT_SIGNATURE &&
        nt.FileHeader.Machine==IMAGE_FILE_MACHINE_AMD64 && nt.OptionalHeader.Magic==IMAGE_NT_OPTIONAL_HDR64_MAGIC,"remote PE");
    auto size=nt.OptionalHeader.SizeOfImage;
    auto inside=[&](std::uint32_t rva,std::size_t n){return rva<size && n<=size-rva;};
    auto dir=nt.OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_EXPORT];
    IMAGE_EXPORT_DIRECTORY e{};
    require(dir.Size>=sizeof e && inside(dir.VirtualAddress,dir.Size) && memory(base+dir.VirtualAddress,&e,sizeof e),"remote export directory");
    require(e.NumberOfNames<=4096 && e.NumberOfFunctions<=4096 && inside(e.AddressOfNames,e.NumberOfNames*4ULL) &&
        inside(e.AddressOfNameOrdinals,e.NumberOfNames*2ULL) && inside(e.AddressOfFunctions,e.NumberOfFunctions*4ULL),"remote export bounds");
    for(DWORD i=0;i<e.NumberOfNames;++i) {
        DWORD name=0;WORD ordinal=0;
        require(memory(base+e.AddressOfNames+i*4,&name,4) && inside(name,1),"remote name RVA");
        char text[128]{};bool end=false;
        for(unsigned j=0;j<sizeof text-1;++j) {
            require(inside(name,j+1) && memory(base+name+j,text+j,1),"remote name");
            if(!text[j]){end=true;break;}
        }
        require(end,"remote name too long");
        if(std::strcmp(text,wanted))continue;
        require(memory(base+e.AddressOfNameOrdinals+i*2,&ordinal,2) && ordinal<e.NumberOfFunctions,"remote ordinal");
        DWORD function=0;require(memory(base+e.AddressOfFunctions+ordinal*4,&function,4) && inside(function,1),"remote function");
        require(function<dir.VirtualAddress || function>=dir.VirtualAddress+dir.Size,"forwarded host export rejected");
        return base+function;
    }
    throw std::runtime_error("target export missing");
}
}
