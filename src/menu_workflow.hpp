#pragma once
#include <array>
#include <cstdint>
#include <string>
#include <functional>
namespace sf {
struct MenuSnapshot {
    std::uintptr_t gi=0,lobby=0,owner=0;
    unsigned state=255; // LobbyPlayers=0, CharacterSelect=3
    std::array<std::uintptr_t,2> identities{};
    std::array<unsigned,2> selected{2,2};
    std::array<bool,2> ready{};
};
struct MenuOps {
    std::function<bool(MenuSnapshot&)> snapshot;
    std::function<std::uintptr_t()> identity;
    std::function<bool(std::uintptr_t)> local,signed_in,loaded,engaged;
    std::function<void(std::uintptr_t)> sign_in,load,join;
    std::function<void(std::uintptr_t)> take_input;
    std::function<void(std::uintptr_t,unsigned)> select;
    std::function<void(std::uintptr_t,bool)> ready;
};
// Serial game-thread state machine. Never writes lobby/member fields itself.
// At most one native mutation per service, with fresh root/member validation.
class MenuWorkflow {
    MenuOps ops_;
    MenuSnapshot initial_{};
    unsigned op_=0,phase_=0;unsigned waiting_slot_=0,waiting_value_=0;std::uint64_t deadline_=0;
    std::uintptr_t candidate_=0,primary_=0;unsigned primary_slot_=0;
    bool owner_joining_=false;
    bool signing_=false,loading_=false,joining_=false,taken_=false;
public:
    std::string detail="menu_idle";
    explicit MenuWorkflow(MenuOps ops):ops_(std::move(ops)){}
    bool pending() const{return op_!=0;}
    void cancel(){op_=0;detail="menu_cancelled";}
    void fail(const char* why){op_=0;detail=why;}
    bool begin(unsigned op,std::uint64_t now) {
        if(pending() || (op!=1 && op!=2))return false;
        op_=op;phase_=0;initial_={};candidate_=0;signing_=loading_=joining_=taken_=false;
        primary_=0;primary_slot_=0;owner_joining_=false;
        deadline_=now+60000;detail="menu_waiting_for_foreground";return true;
    }
    void step(std::uint64_t now,bool foreground) {
        if(!op_)return;
        if(now>=deadline_){fail("menu_timeout; inspect lobby/dialog and retry explicitly");return;}
        if(!foreground){detail="menu_waiting_for_foreground";return;}
        MenuSnapshot s{};
        if(!ops_.snapshot(s)){fail("menu_invalid_local_lobby_or_object_links");return;}
        if(!initial_.gi)initial_=s;
        if(s.gi!=initial_.gi || s.lobby!=initial_.lobby || s.owner!=initial_.owner){fail("menu_lobby_replaced");return;}
        auto occupied=[&](){return unsigned(bool(s.identities[0]))+unsigned(bool(s.identities[1]));};
        if(op_==1) {
            if(s.state!=0){fail("menu_join_requires_LobbyPlayers");return;}
            // The menu owner need not occupy either player seat. For an empty
            // local lobby, seat that already signed-in owner through the same
            // native API used by the menu, then read back before requesting P2.
            if(!primary_) {
                if(occupied()==0) {
                    if(owner_joining_){detail="menu_waiting_for_owner_join_readback";return;}
                    if(!ops_.local(s.owner) || !ops_.signed_in(s.owner) ||
                       !ops_.loaded(s.owner) || !ops_.engaged(s.owner)) {
                        fail("menu_owner_not_ready_to_join");return;
                    }
                    owner_joining_=true;
                    detail="menu_waiting_for_owner_join_readback";
                    ops_.join(s.owner);return;
                }
                if(occupied()!=1){fail("menu_join_requires_empty_or_single_player");return;}
                primary_slot_=s.identities[0]?0u:1u;
                primary_=s.identities[primary_slot_];
                if(owner_joining_ && primary_!=s.owner){fail("menu_owner_join_readback_conflict");return;}
            }
            if(s.identities[primary_slot_]!=primary_){fail("menu_primary_member_replaced");return;}
            if(!ops_.local(primary_) || !ops_.engaged(primary_)){fail("menu_primary_member_not_engaged");return;}
            if(candidate_ && joining_ && occupied()==2 &&
               s.identities[1-primary_slot_]==candidate_) {
                if(!ops_.local(candidate_) || !ops_.engaged(candidate_)){fail("menu_joined_but_identity_not_engaged");return;}
                op_=0;detail="menu_joined_verified; continue using the normal keyboard";return;
            }
            if(occupied()!=1){fail("menu_join_requires_single_player_before_P2");return;}
            if(!candidate_)candidate_=ops_.identity();
            if(!candidate_ || candidate_==primary_ || !ops_.local(candidate_)){
                fail("menu_no_distinct_local_identity_for_device_1");return;
            }
            if(!taken_){taken_=true;ops_.take_input(candidate_);detail="menu_device_identity_activated";return;}
            if(!ops_.signed_in(candidate_)) {
                detail="menu_waiting_for_native_sign_in";
                if(!signing_){signing_=true;ops_.sign_in(candidate_);}return;
            }
            if(!ops_.loaded(candidate_)) {
                detail="menu_waiting_for_native_profile";
                if(!loading_){loading_=true;ops_.load(candidate_);}return;
            }
            if(!ops_.engaged(candidate_)){fail("menu_identity_not_engaged; provider requires investigation");return;}
            detail="menu_waiting_for_join_readback";
            if(!joining_){joining_=true;ops_.join(candidate_);}return;
        }
        if(s.state!=3 && !(s.state==4 && phase_==2)){fail("menu_ready_requires_CharacterSelect");return;}
        if(occupied()!=2 || s.identities[0]==s.identities[1]){fail("menu_ready_requires_two_distinct_members");return;}
        if(s.identities!=initial_.identities){fail("menu_members_replaced");return;}
        unsigned owner_slot=s.identities[1]==s.owner?1u:0u; // If owner is unseated, preserve seat order.
        for(auto id:s.identities)if(!ops_.local(id) || !ops_.engaged(id) || !ops_.loaded(id)){fail("menu_member_not_ready");return;}
        // Explicit ready command chooses owner=Mio, second identity=Zoe.
        // Refuse to replace selections the user already made.
        for(unsigned i=0;i<2;++i)if(s.selected[i]!=2 && s.selected[i]!=(i==owner_slot?0u:1u)){
            fail("menu_selection_conflict; clear existing selections first");return;
        }
        if(phase_==1 && s.selected[waiting_slot_]!=waiting_value_){detail="menu_waiting_for_selection_readback";return;}
        if(phase_==2 && !s.ready[waiting_slot_]){detail="menu_waiting_for_ready_readback";return;}
        phase_=0;
        for(unsigned i=0;i<2;++i)if(s.selected[i]==2){
            detail="menu_selecting_characters";phase_=1;waiting_slot_=i;waiting_value_=i==owner_slot?0u:1u;
            ops_.select(s.identities[i],waiting_value_);return;
        }
        for(unsigned i=0;i<2;++i)if(!s.ready[i]){
            detail="menu_setting_ready";phase_=2;waiting_slot_=i;ops_.ready(s.identities[i],true);return;
        }
        op_=0;detail="menu_both_ready_verified; confirm start in game";
    }
};
}
