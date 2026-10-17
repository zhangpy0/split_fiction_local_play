#pragma once
#include "native_adapter.hpp"
namespace sf {
struct ObjectStamp {Address address=0;std::int32_t index=-1,serial=0;};
inline bool operator==(const ObjectStamp& a,const ObjectStamp& b) {
    return a.address==b.address && a.index==b.index && a.serial==b.serial;
}
struct SessionIdentity {
    ObjectStamp lobby{};std::array<ObjectStamp,2> players{},identities{};
    bool valid() const {
        return lobby.address && lobby.serial>0 && players[0].address && players[1].address &&
            identities[0].address && identities[1].address;
    }
    bool same_local_session(const SessionIdentity& other) const {
        return valid() && other.valid() && lobby==other.lobby && identities==other.identities;
    }
};
inline bool operator==(const SessionIdentity& a,const SessionIdentity& b) {
    return a.lobby==b.lobby && a.players==b.players && a.identities==b.identities;
}
class ObjectRegistry {
    Address base_;
    Host host_;
    struct Item {Address object=0;std::uint32_t flags=0,cluster=0;std::int32_t serial=0,reserved=0;};
    template<class T> bool read(Address a,T& value) const {return host_.read && host_.read(a,&value,sizeof value);}
    bool item(std::int32_t index,Item& out) const {
        std::int32_t count=0;Address chunks=0,chunk=0;
        if(index<0 || !read(base_+profile::objects_count,count) || count<0 || count>16000000 || index>=count ||
           !read(base_+profile::objects_chunks,chunks) || !chunks ||
           !read(chunks+static_cast<unsigned>(index>>16)*8,chunk) || !chunk) return false;
        return read(chunk+(static_cast<unsigned>(index)&0xffff)*24,out);
    }
    bool acceptable(const Item& i) const {
        std::uint32_t mask=0;
        return read(base_+profile::object_reject_mask,mask) && !(i.flags&(mask|0x200000u));
    }
public:
    ObjectRegistry(Address base,Host host):base_(base),host_(std::move(host)) {}
    // Read-only capture requires an already positive serial. A separate, game
    // thread operation may acquire one using the native allocator after validation.
    bool capture(Address object,ObjectStamp& out) const {
        if(!host_.game_thread || !host_.game_thread() || object<0x10000) return false;
        std::int32_t index=-1;Item i;
        if(!read(object+0xc,index) || !item(index,i) || i.object!=object || i.serial<=0 || !acceptable(i)) return false;
        out={object,index,i.serial};return true;
    }
    bool acquire(Address object,ObjectStamp& out) const {
        if(!host_.game_thread || !host_.game_thread() || object<0x10000) return false;
        std::int32_t index=-1;Item i;
        if(!read(object+0xc,index) || !item(index,i) || i.object!=object || i.serial<0 || !acceptable(i)) return false;
        if(!i.serial) {
            auto allocate=reinterpret_cast<std::int32_t(*)(void*,std::int32_t)>(base_+profile::object_serial_allocate);
            if(allocate(nullptr,index)<=0) return false;
        }
        return capture(object,out);
    }
    Life life(const ObjectStamp& s) const {
        if(!host_.game_thread || !host_.game_thread() || !s.address || s.index<0 || s.serial<=0) return Life::Unknown;
        Item i;
        if(!item(s.index,i)) return Life::Unknown;
        // Only table evidence proves replacement. Do not dereference old address.
        if(i.object!=s.address || i.serial!=s.serial) return Life::Retired;
        if(!acceptable(i)) return Life::Unknown;
        std::int32_t reverse=-1;
        if(!read(s.address+0xc,reverse) || reverse!=s.index) return Life::Unknown;
        return Life::Valid;
    }
};

class TopologyLease {
    ObjectRegistry& registry_;
    std::array<std::array<ObjectStamp,6>,2> stamps_{};
    std::array<Lease,2> leases_{};
    bool acquired_=false;
    static std::array<Address,6> addresses(const Lease& l) {return {l.world,l.gi,l.lobby,l.player,l.component,l.identity};}
public:
    explicit TopologyLease(ObjectRegistry& registry):registry_(registry) {}
    bool acquire(const std::array<Lease,2>& leases) {
        acquired_=false;
        for(unsigned r=0;r<2;++r) {
            auto a=addresses(leases[r]);
            for(unsigned i=0;i<6;++i) if(!registry_.acquire(a[i],stamps_[r][i])) return false;
        }
        leases_=leases;acquired_=true;return true;
    }
    Life life(const Lease& l) const {
        if(!acquired_ || l.role>=2 || addresses(l)!=addresses(leases_[l.role])) return Life::Unknown;
        // Only loss of the component itself permits skipping native cleanup.
        auto component=registry_.life(stamps_[l.role][4]);
        if(component!=Life::Valid) return component;
        bool unknown=false;
        for(auto& s:stamps_[l.role]) {
            auto result=registry_.life(s);
            unknown|=result!=Life::Valid;
        }
        return unknown?Life::Unknown:Life::Valid;
    }
};
}
