#include "host_memory.hpp"
#include "runtime_api.h"
#include "host_commands.hpp"
#include <iostream>
int main(int argc,char** argv) {
 if(argc!=2)return 1;
 unsigned checks=0;auto check=[&](bool b){if(!b)throw 1;++checks;};
 try {
  sf::HostCommands commands;commands.request_start();check(commands.start);
  commands.request_stop();commands.request_start();check(commands.stop && !commands.start);
  commands.acknowledge_stop();commands.request_start();check(commands.start && !commands.stop);
  commands.request_detach();commands.request_start();check(commands.detach && commands.stop && !commands.start);
  sf::HostCommands expiring;expiring.request_start(100);check(!expiring.expire(15099) && expiring.start);
  check(expiring.expire(15100) && !expiring.start);
  HMODULE dll=LoadLibraryA(argv[1]);check(dll!=nullptr);
  auto install=reinterpret_cast<uint32_t(__stdcall*)(const SFHConfig*)>(GetProcAddress(dll,"SFH_Install"));
  auto start=reinterpret_cast<uint32_t(__stdcall*)(void*)>(GetProcAddress(dll,"SFH_Start"));
  auto stop=reinterpret_cast<uint32_t(__stdcall*)(void*)>(GetProcAddress(dll,"SFH_Stop"));
  auto status=reinterpret_cast<uint32_t(__stdcall*)(SFHStatus*)>(GetProcAddress(dll,"SFH_Status2"));
  auto detach=reinterpret_cast<uint32_t(__stdcall*)(void*)>(GetProcAddress(dll,"SFH_Detach"));
  check(install && start && stop && status && detach);
  check(install(nullptr)==0);check(install(reinterpret_cast<const SFHConfig*>(1))==0);
  check(start(nullptr)==0 && stop(nullptr)==0 && detach(nullptr)==0);
  SFHStatus s{};check(status(&s)==1 && s.version==2 && s.error==1);check(status(nullptr)==0);
  auto old_status=reinterpret_cast<uint32_t(__stdcall*)(SFHStatus*)>(GetProcAddress(dll,"SFH_Status"));
  SFHStatus old{};old.menu_pending=0x12345678;check(old_status && old_status(&old)==1 && old.version==1 && old.menu_pending==0x12345678);
  FreeLibrary(dll);
  std::cout<<"{\"passed\":"<<checks<<"}\n";return 0;
 }catch(...){std::cerr<<"host test failed at "<<checks+1<<"\n";return 1;}
}
