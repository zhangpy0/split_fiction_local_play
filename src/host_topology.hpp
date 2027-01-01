#pragma once
#include "object_registry.hpp"
#include <vector>
namespace sf {
class HostTopology {
    Address base_;
    Host memory_;
    ObjectRegistry registry_;
    TopologyLease lifetime_;
    std::array<Lease,2> leases_{};
    SessionIdentity identity_{};
    std::vector<ObjectStamp> view_objects_;Address viewport_=0;
    template<class T> bool read(Address a,T& v) const {return memory_.read && memory_.read(a,&v,sizeof v);}
    bool object(Address a,ObjectStamp& s) {return registry_.acquire(a,s);}
    struct Array {Address data=0;int num=0,max=0;};
    bool array(Address a,Array& out,int min,int max) const {
        return read(a,out) && out.num>=min && out.max>=out.num && out.max<=max && (!out.num || out.data>=0x10000);
    }
    template<class F> bool sparse(Address map,unsigned stride,F predicate) const {
        Array a{};int bits_count=0,bits_cap=0;Address bits=0;
        if(!array(map,a,0,4096) || !read(map+0x28,bits_count) || bits_count!=a.num ||
            !read(map+0x2c,bits_cap) || bits_cap<bits_count || bits_cap>65536 || !read(map+0x20,bits))return false;
        if(!bits){if(a.num>128)return false;bits=map+0x10;}
        for(int i=0;i<a.num;++i) {
            unsigned word=0;if(!read(bits+static_cast<unsigned>(i/32)*4,word))return false;
            if((word&(1u<<(i%32))) && !predicate(a.data+static_cast<unsigned>(i)*stride))return false;
        }
        return true;
    }
public:
    HostTopology(Address base,Host memory):base_(base),memory_(std::move(memory)),registry_(base_,memory_),lifetime_(registry_) {}
    bool discover(Address component) {
        if(!memory_.game_thread || !memory_.game_thread())return false;
        ObjectStamp stamp;Address vt=0,world=0,gi=0,lobby=0,player=0;
        if(!object(component,stamp) || !read(component,vt) || vt!=base_+profile::component_vtable ||
           !read(component+0xe8,world) || !object(world,stamp) || !read(world+0x1d8,gi) || !object(gi,stamp) ||
           !read(gi+0x330,lobby) || !object(lobby,stamp))return false;
        Array players{},members{};
        if(!array(gi+0x300,players,2,64) || players.num!=2 || !array(lobby+0x40,members,2,64) || members.num!=2)return false;
        std::array<Lease,2> found{};bool seen[2]{};
        for(int i=0;i<2;++i) {
            unsigned char role=255;Address c=0,id=0,w=0;
            if(!read(players.data+i*8,player) || !object(player,stamp) || !read(player+0x3d0,role) || role>1 || seen[role] ||
               !read(player+0x428,c) || !object(c,stamp) || !read(c,vt) || vt!=base_+profile::component_vtable ||
               !read(c+0xe8,w) || w!=world || !read(lobby+0x28+role*8,id) || !object(id,stamp) ||
               !read(id,vt) || vt!=base_+profile::identity_vtable)return false;
            seen[role]=true;found[role]={world,gi,lobby,player,c,id,role};
        }
        if(found[0].identity==found[1].identity || found[0].component==found[1].component ||
           (component!=found[0].component && component!=found[1].component))return false;
        bool member_seen[2]{};
        for(unsigned i=0;i<2;++i) {
            Address id=0;unsigned char chosen=255,ready=0;
            if(!read(members.data+i*16,id) || !read(members.data+i*16+8,chosen) || chosen>1 || member_seen[chosen] ||
               !read(members.data+i*16+9,ready) || !ready || found[chosen].identity!=id)return false;
            member_seen[chosen]=true;
        }
        Array locals{};std::vector<ObjectStamp> views;Address viewport=0;
        if(!array(gi+0x38,locals,1,4))return false;
        for(int i=0;i<locals.num;++i) {
            Address local=0,v=0,owner=0;
            if(!read(locals.data+i*8,local) || !object(local,stamp))return false;
            views.push_back(stamp);
            if(!read(local+0x78,v) || !object(v,stamp) || !read(v,vt) || vt!=base_+profile::viewport_vtable ||
               !read(v+0x80,owner) || owner!=gi || (viewport && viewport!=v))return false;
            views.push_back(stamp);viewport=v;
        }
        SessionIdentity identity;
        if(!lifetime_.acquire(found) || !registry_.capture(lobby,identity.lobby))return false;
        for(unsigned r=0;r<2;++r)
            if(!registry_.capture(found[r].player,identity.players[r]) ||
               !registry_.capture(found[r].identity,identity.identities[r]))return false;
        view_objects_=std::move(views);viewport_=viewport;
        leases_=found;identity_=identity;return true;
    }
    const std::array<Lease,2>& leases() const {return leases_;}
    const ObjectRegistry& registry() const {return registry_;}
    const SessionIdentity& session_identity() const {return identity_;}
    Life life(const Lease& l) const {return lifetime_.life(l);}
    bool current_links() const {
        Address gi=0,lobby=0;
        if(!read(leases_[0].world+0x1d8,gi) || gi!=leases_[0].gi ||
           !read(gi+0x330,lobby) || lobby!=leases_[0].lobby)return false;
        Array players{},members{},locals{};
        if(!array(gi+0x300,players,2,64) || players.num!=2 || !array(lobby+0x40,members,2,64) || members.num!=2 ||
           !array(gi+0x38,locals,1,4) || static_cast<std::size_t>(locals.num)*2!=view_objects_.size())return false;
        bool seen_players[2]{},seen_members[2]{};
        for(unsigned i=0;i<2;++i) {
            Address player=0,identity=0;unsigned char role=255,ready=0;
            if(!read(players.data+i*8,player))return false;
            unsigned selected=player==leases_[0].player?0:player==leases_[1].player?1:2;
            if(selected>1 || seen_players[selected])return false;
            seen_players[selected]=true;
            if(!read(members.data+i*16,identity) || !read(members.data+i*16+8,role) || role>1 ||
               seen_members[role] || identity!=leases_[role].identity ||
               !read(members.data+i*16+9,ready) || !ready)return false;
            seen_members[role]=true;
        }
        for(int i=0;i<locals.num;++i) {
            Address local=0,view=0,owner=0;
            if(!read(locals.data+i*8,local) || local!=view_objects_[i*2].address ||
               !read(local+0x78,view) || view!=viewport_ || !read(view+0x80,owner) || owner!=gi)return false;
        }
        return true;
    }
    const char* gameplay_reason() const {
        if(life(leases_[0])!=Life::Valid || life(leases_[1])!=Life::Valid)return "player_lifetime";
        for(auto& s:view_objects_)if(registry_.life(s)!=Life::Valid)return "viewport_lifetime";
        if(!current_links())return "object_links";
        Address console=1;unsigned char special_ui=1;
        // Shipping builds normally have no UConsole. A present console object
        // is conservatively unsupported until its state machine is validated.
        if(!viewport_ || !read(viewport_+0x40,console) || console)return "console";
        if(!read(leases_[0].gi+0x3bd,special_ui) || special_ui)return "special_ui";
        unsigned char state=0,network=255;int pauses=-1;
        if(!read(leases_[0].lobby+0x50,state) || state!=4)return "lobby_state";
        if(!read(leases_[0].lobby+0x51,network) || network!=0)return "network_mode";
        if(!read(leases_[0].gi+0x368,pauses) || pauses!=0)return "paused";
        return nullptr;
    }
    bool gameplay() const {return gameplay_reason()==nullptr;}
    bool neutral(const Lease& l) const {
        if(life(l)!=Life::Valid)return false;
        auto c=l.component;std::uint64_t modifiers=1;int dirty=-1;float velocity_x=1,velocity_y=1;
        if(!read(c+0x328,modifiers) || modifiers || !read(c+0x1e0,dirty) || dirty ||
           !read(c+0x338,velocity_x) || velocity_x!=0 || !read(c+0x33c,velocity_y) || velocity_y!=0)return false;
        auto bytes_zero=[&](Address at,unsigned count) {
            for(unsigned i=0;i<count;++i){unsigned char b=1;if(!read(at+i,b) || b)return false;}return true;
        };
        return sparse(c+0x238,0x28,[&](Address e){return bytes_zero(e+0x18,1);}) &&
            sparse(c+0x188,0x1c,[&](Address e){return bytes_zero(e+8,3);}) &&
            sparse(c+0x1e8,0x68,[&](Address e){float delta=1;int samples=-1;return read(e+0x4c,delta) && delta==0 && read(e+0x50,samples) && samples==0;}) &&
            sparse(c+0x288,0x18,[&](Address e){float a=1,b=1;return read(e+8,a) && a==0 && read(e+12,b) && b==0;}) &&
            sparse(c+0x2d8,0x20,[&](Address e){double x=1,y=1;return read(e+8,x) && x==0 && read(e+16,y) && y==0;});
    }
};
// Extend unsigned engine frame counters monotonically; reject regressions that
// are not wraparound. The gate calls this only on its registered game thread.
class FrameClock {
    bool have_=false;std::uint32_t previous_=0;std::uint64_t extended_=0;
public:
    bool sample(std::uint32_t raw,std::uint64_t& out) {
        if(!have_) {have_=true;previous_=raw;extended_=raw;}
        else {std::uint32_t delta=raw-previous_;if(delta>0x7fffffffu)return false;extended_+=delta;previous_=raw;}
        out=extended_;return true;
    }
};
}
