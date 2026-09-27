#pragma once
#include "host_memory.hpp"
#include <array>
#include <string>
#include <cstring>
#include <cwchar>
namespace sf {
inline constexpr unsigned binding_path_capacity=1024;
struct DeviceBindingPacket {
    std::uint32_t version=1,count=4;
    char16_t paths[4][binding_path_capacity]{};
};
static_assert(sizeof(DeviceBindingPacket)==8200);
using DevicePaths=std::array<std::wstring,4>;
inline DevicePaths decode_bindings(const DeviceBindingPacket& packet){
    require(packet.version==1 && packet.count==4,"invalid device binding format");
    DevicePaths out;
    for(unsigned i=0;i<4;++i){
        unsigned n=0;while(n<binding_path_capacity && packet.paths[i][n])++n;
        require(n>=5 && n<binding_path_capacity,"invalid device path length");
        for(unsigned j=0;j<n;++j){auto c=packet.paths[i][j];require(c>=32 && !(c>=0xd800 && c<=0xdfff),"invalid device path character");out[i]+=static_cast<wchar_t>(c);}
        require(out[i].compare(0,4,L"\\\\?\\")==0,"expected Raw Input device path");
        for(unsigned j=0;j<i;++j)require(_wcsicmp(out[i].c_str(),out[j].c_str())!=0,"duplicate device binding");
    }
    return out;
}
}
