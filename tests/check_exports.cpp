#include "remote_exports.hpp"
#include <iostream>
int main(int argc,char** argv) {
 if(argc!=2)return 1;
 HMODULE dll=LoadLibraryA(argv[1]);if(!dll)return 2;
 unsigned checks=0;
 try {
  for(auto name:{"SFH_Install","SFH_Start","SFH_Stop","SFH_Status","SFH_Detach","SFH_Status2","SFH_Join","SFH_Ready"}) {
   auto a=sf::remote_export(reinterpret_cast<std::uintptr_t>(dll),name,sf::read_memory);
   sf::require(a==reinterpret_cast<std::uintptr_t>(GetProcAddress(dll,name)),"loaded export mismatch");++checks;
  }
  bool rejected=false;try{sf::remote_export(reinterpret_cast<std::uintptr_t>(dll),"NoSuchExport",sf::read_memory);}catch(...){rejected=true;}
  sf::require(rejected,"missing export accepted");++checks;
  rejected=false;try{sf::remote_export(1,"SFH_Start",sf::read_memory);}catch(...){rejected=true;}
  sf::require(rejected,"invalid module accepted");++checks;
  FreeLibrary(dll);std::cout<<"{\"passed\":"<<checks<<"}\n";return 0;
 }catch(const std::exception& e){std::cerr<<e.what()<<"\n";FreeLibrary(dll);return 1;}
}
