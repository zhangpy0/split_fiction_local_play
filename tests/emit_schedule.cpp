#include "input_core.hpp"
#include <iostream>
using namespace sf;
int main() {
 InputQueue q;if(!q.start())return 1;auto g=q.generation();
 // W tap, held W on other player, two independent physical mouse packets.
 q.keyboard(0,g,'W',17,0);q.keyboard(0,g,'W',17,1);
 q.keyboard(1,g,'W',17,0);
 q.mouse(0,g,0,0,0,7,-3);q.mouse(1,g,0,0,0,-4,2);
 std::cout<<"{\"frames\":[";
 for(unsigned f=0;f<5;++f) {
  if(f)std::cout<<",";
  if(f==2)q.keyboard(1,g,'W',17,1);
  std::cout<<"[";
  for(unsigned r=0;r<2;++r) {
   if(r)std::cout<<",";
   auto batch=q.frame(r,f);std::cout<<"[";
   for(size_t i=0;i<batch.events.size();++i) {
    if(i)std::cout<<",";
    auto& e=batch.events[i];std::cout<<"{\"kind\":"<<e.kind<<",\"token\":"<<e.token<<",\"down\":"<<(e.down?"true":"false")
     <<",\"delta\":"<<e.delta<<",\"samples\":"<<e.samples<<"}";
   }
   std::cout<<"]";
  }
  std::cout<<"]";
 }
 std::cout<<"]}\n";return 0;
}
