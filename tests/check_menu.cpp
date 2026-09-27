#include "menu_workflow.hpp"
#include <iostream>
#include <stdexcept>
#include <vector>
using namespace sf;
int main(){
 unsigned n=0;auto check=[&](bool v){if(!v)throw std::runtime_error("menu assertion");++n;};
 try{
  MenuSnapshot s{10,20,30,0,{30,0},{2,2},{false,false}};
  bool valid=true,local=true,signed_in=false,loaded=false,engaged=true;
  unsigned signin_calls=0,load_calls=0,join_calls=0,select_calls=0,ready_calls=0;
  std::uintptr_t id=40;
  MenuOps ops{[&](MenuSnapshot& out){out=s;return valid;},[&]{return id;},
   [&](uintptr_t){return local;},[&](uintptr_t){return signed_in;},[&](uintptr_t){return loaded;},[&](uintptr_t){return engaged;},
   [&](uintptr_t){++signin_calls;},[&](uintptr_t){++load_calls;},[&](uintptr_t){++join_calls;s.identities[1]=id;},
   [](uintptr_t){},
   [&](uintptr_t who,unsigned r){++select_calls;s.selected[who==s.identities[0]?0:1]=r;},
   [&](uintptr_t who,bool v){++ready_calls;s.ready[who==s.identities[0]?0:1]=v;}};
  MenuWorkflow w(ops);check(w.begin(1,0));check(!w.begin(2,0));
  w.step(1,false);check(w.pending() && signin_calls==0);
  w.step(2,true);w.step(2,true);w.step(3,true);check(signin_calls==1 && load_calls==0);
  signed_in=true;w.step(4,true);w.step(5,true);check(load_calls==1 && join_calls==0);
  loaded=true;w.step(6,true);check(join_calls==1 && w.pending());
  w.step(7,true);check(!w.pending() && w.detail.find("joined_verified")!=std::string::npos);
  check(w.begin(1,8));w.step(9,true);check(!w.pending() && join_calls==1);
  s.state=3;check(w.begin(2,10));w.step(11,true);check(select_calls==1 && s.selected[0]==0);
  w.step(12,true);check(s.selected[1]==1 && ready_calls==0);
  w.step(13,true);w.step(14,true);check(ready_calls==2);
  w.step(15,true);check(!w.pending() && s.ready[0] && s.ready[1]);
  s.selected={1,0};check(w.begin(2,20));w.step(21,true);check(!w.pending() && select_calls==2);
  s.state=0;s.identities={30,0};s.selected={2,2};s.ready={false,false};
  check(w.begin(1,30));w.step(31,false);w.step(60030,true);check(!w.pending() && join_calls==1);
  check(w.begin(1,70000));w.step(70001,false);w.cancel();check(!w.pending());
  check(w.begin(1,80000));valid=false;w.step(80001,true);check(!w.pending());valid=true;
  check(w.begin(1,90000));signed_in=false;w.step(90001,true);w.step(90001,true);s.lobby=21;w.step(90002,true);check(!w.pending());s.lobby=20;
  signed_in=true;id=30;check(w.begin(1,100000));w.step(100001,true);check(!w.pending() && join_calls==1);id=40;
  engaged=false;check(w.begin(1,110000));w.step(110001,true);w.step(110001,true);check(!w.pending() && join_calls==1);engaged=true;
  s.state=3;s.identities={40,30};s.selected={2,2};s.ready={false,false};
  check(w.begin(2,120000));for(unsigned i=1;i<6;++i)w.step(120000+i,true);
  check(!w.pending() && s.selected[0]==1 && s.selected[1]==0);
  s.ready={false,false};check(w.begin(2,130000));w.step(130001,true);s.identities[0]=50;w.step(130002,true);check(!w.pending());
  // An asynchronous RPC must not be resubmitted while awaiting readback.
  s.identities={30,40};s.selected={2,2};s.ready={false,false};
  unsigned delayed=0;ops.select=[&](uintptr_t,unsigned){++delayed;};
  MenuWorkflow waiting(ops);check(waiting.begin(2,140000));
  waiting.step(140001,true);waiting.step(140002,true);waiting.step(140003,true);
  check(delayed==1 && waiting.pending());waiting.step(200000,true);check(!waiting.pending());
  // Local lobby owner is a menu identity, not necessarily an occupied seat.
  {
   MenuSnapshot lobby{10,20,30,0,{0,0},{2,2},{false,false}};
   std::vector<uintptr_t> joins;unsigned lookups=0;
   bool delay_owner=true;
   MenuOps local_ops{[&](MenuSnapshot& out){out=lobby;return true;},
    [&]{++lookups;return uintptr_t(40);},
    [](uintptr_t){return true;},[](uintptr_t){return true;},
    [](uintptr_t){return true;},[](uintptr_t){return true;},
    [](uintptr_t){},[](uintptr_t){},
    [&](uintptr_t who){joins.push_back(who);if(who==30 && delay_owner)return;
        for(auto& slot:lobby.identities)if(!slot){slot=who;break;}},
    [](uintptr_t){},
    [&](uintptr_t who,unsigned role){lobby.selected[who==lobby.identities[0]?0:1]=role;},
    [&](uintptr_t who,bool ready){lobby.ready[who==lobby.identities[0]?0:1]=ready;}};
   MenuWorkflow empty(local_ops);check(empty.begin(1,0));empty.step(1,true);empty.step(2,true);
   check(joins==std::vector<uintptr_t>{30} && lookups==0 && empty.pending());
   check(empty.detail=="menu_waiting_for_owner_join_readback");
   lobby.identities[0]=30;
   empty.step(3,true);empty.step(4,true);empty.step(5,true);
   check(!empty.pending() && empty.detail.find("menu_joined_verified")==0 &&
         joins==std::vector<uintptr_t>({30,40}) && lobby.identities[0]==30 && lobby.identities[1]==40);
   // The sole seated player may differ from the menu owner.
   lobby.identities={50,0};joins.clear();lookups=0;
   MenuWorkflow separate(local_ops);check(separate.begin(1,10));
   separate.step(11,true);separate.step(12,true);separate.step(13,true);
   check(!separate.pending() && joins==std::vector<uintptr_t>{40} &&
         lobby.identities[0]==50 && lobby.identities[1]==40 && lobby.owner==30);
   lobby.state=3;lobby.selected={2,2};lobby.ready={false,false};
   MenuWorkflow seat_ready(local_ops);check(seat_ready.begin(2,20));
   for(unsigned i=21;i<26;++i)seat_ready.step(i,true);
   check(!seat_ready.pending() && lobby.selected==std::array<unsigned,2>{0,1} &&
         lobby.ready[0] && lobby.ready[1]);
   lobby.state=0;lobby.identities={0,0};joins.clear();
   MenuWorkflow cancelled(local_ops);check(cancelled.begin(1,30));cancelled.step(31,true);
   cancelled.cancel();cancelled.step(32,true);
   check(!cancelled.pending() && joins==std::vector<uintptr_t>{30});
   MenuWorkflow owner_timeout(local_ops);check(owner_timeout.begin(1,40));joins.clear();
   owner_timeout.step(41,true);owner_timeout.step(42,true);owner_timeout.step(60040,true);
   check(!owner_timeout.pending() && joins==std::vector<uintptr_t>{30} &&
         owner_timeout.detail.find("menu_timeout")==0);
   local_ops.signed_in=[](uintptr_t who){return who!=30;};
   MenuWorkflow unloaded_owner(local_ops);check(unloaded_owner.begin(1,70));joins.clear();
   unloaded_owner.step(71,true);
   check(!unloaded_owner.pending() && joins.empty() && unloaded_owner.detail=="menu_owner_not_ready_to_join");
   local_ops.signed_in=[](uintptr_t){return true;};
   lobby.identities={50,0};
   MenuWorkflow changed_primary(local_ops);check(changed_primary.begin(1,80));joins.clear();
   changed_primary.step(81,true);lobby.identities[0]=60;changed_primary.step(82,true);
   check(!changed_primary.pending() && joins.empty() && changed_primary.detail=="menu_primary_member_replaced");
   lobby.identities={50,0};local_ops.identity=[] {return uintptr_t(50);};
   MenuWorkflow same_candidate(local_ops);check(same_candidate.begin(1,90));
   same_candidate.step(91,true);
   check(!same_candidate.pending() && same_candidate.detail=="menu_no_distinct_local_identity_for_device_1");
   lobby.identities={0,50};local_ops.identity=[] {return uintptr_t(40);};
   MenuWorkflow reversed(local_ops);check(reversed.begin(1,100));joins.clear();
   reversed.step(101,true);reversed.step(102,true);reversed.step(103,true);
   check(!reversed.pending() && joins==std::vector<uintptr_t>{40} && lobby.identities[1]==50);
  }
  std::cout<<"{\"passed\":"<<n<<"}\n";return 0;
 }catch(const std::exception& e){std::cerr<<n+1<<": "<<e.what()<<"\n";return 1;}
}
