#define NOMINMAX
#include <windows.h>
#include "adapter_api.h"
#include <iostream>
int main(int argc,char** argv) {
 if(argc!=2)return 1;
 auto dll=LoadLibraryA(argv[1]);if(!dll)return 2;
 auto version=reinterpret_cast<uint32_t(*)()>(GetProcAddress(dll,"SF_Version"));
 auto create=reinterpret_cast<SFHandle(*)(uintptr_t,const char*,const SFHost*,const SFLease*)>(GetProcAddress(dll,"SF_Create"));
 auto state=reinterpret_cast<int(*)(SFHandle)>(GetProcAddress(dll,"SF_State"));
 const char* names[]={"SF_Start","SF_Stop","SF_BeforeTick","SF_AfterTick","SF_Generation","SF_Keyboard","SF_Mouse","SF_DeviceRemoved","SF_Destroy"};
 for(auto name:names)if(!GetProcAddress(dll,name))return 3;
 if(!version || !create || !state || version()!=1 || create(0,nullptr,nullptr,nullptr)!=nullptr || state(nullptr)!=-1)return 4;
 FreeLibrary(dll);std::cout<<"{\"passed\":12}\n";return 0;
}
