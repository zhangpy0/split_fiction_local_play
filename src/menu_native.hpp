#pragma once
#include "object_registry.hpp"
#include "host_memory.hpp"
#include "menu_workflow.hpp"
#include <map>
#include <cstdio>
namespace sf {
class NativeMenu {
    Address base_;Host host_;ObjectRegistry registry_;
    ObjectStamp gi_{},lobby_{},online_{},profile_{},world_{};
    std::map<Address,ObjectStamp> identities_;
    bool have_gi_=false;
    char diagnostic_[128]{},provider_diagnostic_[128]{};
    void note(const char* step){std::snprintf(diagnostic_,sizeof diagnostic_,"%s",step);}
    bool reject(const char* step,Address address) {
        Address vt=0;int index=-1;
        if(address>=0x10000) {host_.read(address,&vt,sizeof vt);host_.read(address+0xc,&index,sizeof index);}
        const bool in_image=vt>=base_ && vt<base_+profile::image_size;
        std::snprintf(diagnostic_,sizeof diagnostic_,
            "snapshot=%s null=%u index=%d vt_in_image=%u vt_rva=0x%llx",
            step,unsigned(!address),index,unsigned(in_image),
            static_cast<unsigned long long>(in_image?vt-base_:0));
        return false;
    }
    template<class T>T get(Address a) const {T v{};require(host_.read(a,&v,sizeof v),"menu read failed");return v;}
    bool stamp(Address a,ObjectStamp& s){return registry_.acquire(a,s);}
    bool valid(const ObjectStamp& s) const{return registry_.life(s)==Life::Valid;}
    Address function(Address object,unsigned slot) const {
        auto vt=get<Address>(object);
        require(vt>=base_ && vt<base_+profile::image_size-0x800,"menu vtable outside image");
        auto f=get<Address>(vt+slot);
        require(f>=base_ && f<base_+profile::image_size && executable(f),"menu virtual outside executable image");return f;
    }
    void roots() const {
        require(host_.game_thread() && valid(gi_) && valid(lobby_) && valid(online_) && valid(profile_) && valid(world_),"menu object lifetime");
        require(get<Address>(gi_.address+0x330)==lobby_.address && get<Address>(gi_.address+0x340)==online_.address &&
            get<Address>(gi_.address+0x2a0)==profile_.address && get<Address>(world_.address+0x1d8)==gi_.address,"menu roots replaced");
        require(get<uint8_t>(lobby_.address+0x51)==0 && get<uint8_t>(lobby_.address+0x50)<=4,"menu local lobby required");
    }
    void identity_valid(Address id) const {
        roots();auto it=identities_.find(id);
        require(it!=identities_.end() && valid(it->second),"menu identity expired");
    }
    struct EmptyDelegate {int index=-1,serial=0;uint64_t name=0;};
public:
    explicit NativeMenu(Address b,Host h):base_(b),host_(std::move(h)),registry_(base_,host_){}
    bool snapshot(MenuSnapshot& s) {
        note("snapshot=thread");
        require(host_.game_thread(),"menu wrong thread");
        // The exact same gates still apply; annotate every false-return path
        // instead of collapsing all discovery/lease failures into one diagnosis.
        if(have_gi_) {
            note("snapshot=gi_revalidate");
            if(!valid(gi_) || get<Address>(gi_.address)!=base_+profile::gi_vtable)
                return reject("gi_revalidate",gi_.address);
        }
        if(!have_gi_) {
            gi_={};Address found=0;
            note("snapshot=object_table");
            auto count=get<int>(base_+profile::objects_count);
            require(count>=0 && count<=16000000,"menu object count");
            auto chunks=get<Address>(base_+profile::objects_chunks);
            unsigned matched=0,templates=0,unstamped=0,unlinked=0;
            for(int first=0;first<count;first+=65536) {
                auto chunk=get<Address>(chunks+static_cast<unsigned>(first>>16)*8);
                if(!chunk)continue;
                for(int j=0;j<65536 && first+j<count;++j) {
                    Address a=get<Address>(chunk+static_cast<unsigned>(j)*24);if(!a)continue;
                    Address vt=0;if(!host_.read(a,&vt,8) || vt!=base_+profile::gi_vtable)continue;
                    ++matched;
                    auto flags=get<unsigned>(a+8);
                    if(flags&0x30){++templates;continue;} // CDO / archetype
                    ObjectStamp candidate;
                    if(!stamp(a,candidate)){++unstamped;continue;}
                    if(!get<Address>(a+0x330) || !get<Address>(a+0x340)){++unlinked;continue;}
                    note("snapshot=gi_multiple");
                    require(!found,"multiple live game instances");found=a;gi_=candidate;
                }
            }
            if(!found) {
                std::snprintf(diagnostic_,sizeof diagnostic_,
                    "snapshot=gi_not_found objects=%d vt_matches=%u templates=%u stamp_failed=%u missing_links=%u",
                    count,matched,templates,unstamped,unlinked);
                return false;
            }
            have_gi_=true;
        }
        struct RootField {unsigned offset;ObjectStamp* value;const char* name;};
        for(auto field:{RootField{0x330,&lobby_,"lobby"},RootField{0x340,&online_,"online"},
                        RootField{0x2a0,&profile_,"profile"}}) {
            std::snprintf(diagnostic_,sizeof diagnostic_,"snapshot=%s_read",field.name);
            auto pointer=get<Address>(gi_.address+field.offset);
            if(field.value->address && (!valid(*field.value) || pointer!=field.value->address)) {
                std::snprintf(diagnostic_,sizeof diagnostic_,"snapshot=%s_replaced",field.name);
                return false;
            }
            std::snprintf(diagnostic_,sizeof diagnostic_,"snapshot=%s_stamp",field.name);
            if(!stamp(pointer,*field.value)) {
                char step[48]{};
                std::snprintf(step,sizeof step,"%s_stamp",field.name);
                return reject(step,pointer);
            }
        }
        note("snapshot=world_getter");
        auto world=reinterpret_cast<Address(*)(void*)>(function(gi_.address,0x188))(reinterpret_cast<void*>(gi_.address));
        if(world_.address && (!valid(world_) || world!=world_.address))return reject("world_replaced",world);
        if(!stamp(world,world_))return reject("world_stamp",world);
        note("snapshot=root_validation");
        roots();
        s.gi=gi_.address;s.lobby=lobby_.address;s.owner=get<Address>(s.lobby+0x38);
        s.state=get<uint8_t>(s.lobby+0x50);
        auto data=get<Address>(s.lobby+0x40);auto num=get<int>(s.lobby+0x48),cap=get<int>(s.lobby+0x4c);
        if(num!=2 || cap<2 || cap>64 || !data || !s.owner) {
            std::snprintf(diagnostic_,sizeof diagnostic_,
                "snapshot=members_shape state=%u network=%u num=%d cap=%d data=%u owner=%u",
                s.state,unsigned(get<uint8_t>(s.lobby+0x51)),num,cap,unsigned(bool(data)),unsigned(bool(s.owner)));
            return false;
        }
        for(unsigned i=0;i<2;++i){
            std::snprintf(diagnostic_,sizeof diagnostic_,"snapshot=member_%u_read",i);
            auto id=get<Address>(data+i*16);s.identities[i]=id;
            s.selected[i]=get<uint8_t>(data+i*16+8);s.ready[i]=get<uint8_t>(data+i*16+9)!=0;
            if(id){
                auto prior=identities_.find(id);
                if(prior!=identities_.end() && !valid(prior->second))return reject("member_replaced",id);
                ObjectStamp st;if(!stamp(id,st))return reject("member_stamp",id);
                identities_[id]=st;
            }
        }
        // LobbyOwner controls the menu and is independent of occupied seats.
        // Original Menu_CreateLocalLobby stores it while leaving both slots null.
        auto prior_owner=identities_.find(s.owner);
        if(prior_owner!=identities_.end() && !valid(prior_owner->second))
            return reject("owner_replaced",s.owner);
        ObjectStamp owner_stamp;
        if(!stamp(s.owner,owner_stamp))return reject("owner_stamp",s.owner);
        identities_[s.owner]=owner_stamp;
        note("snapshot=owner_local");
        if(!local(s.owner))return reject("owner_not_local",s.owner);
        if(*provider_diagnostic_)note(provider_diagnostic_);
        else std::snprintf(diagnostic_,sizeof diagnostic_,"snapshot=ok members=%u owner_seated=%u online_vt=0x%llx",
            unsigned(bool(s.identities[0]))+unsigned(bool(s.identities[1])),
            unsigned(s.owner==s.identities[0] || s.owner==s.identities[1]),
            static_cast<unsigned long long>(get<Address>(online_.address)-base_));
        return true;
    }
    Address identity(){
        roots();
        auto id=reinterpret_cast<Address(*)(void*,int)>(base_+profile::menu_identity)(reinterpret_cast<void*>(gi_.address),1);
        ObjectStamp st;if(!id || !stamp(id,st))return 0;
        identities_[id]=st;
        std::snprintf(diagnostic_,sizeof diagnostic_,"online_vt=0x%llx identity_vt=0x%llx getter=0x%llx",
            static_cast<unsigned long long>(get<Address>(online_.address)-base_),
            static_cast<unsigned long long>(get<Address>(id)-base_),
            static_cast<unsigned long long>(function(online_.address,0x2f0)-base_));
        std::snprintf(provider_diagnostic_,sizeof provider_diagnostic_,"%s",diagnostic_);return id;
    }
    bool local(Address id){
        identity_valid(id);return reinterpret_cast<bool(*)(void*)>(function(id,0x2d8))(reinterpret_cast<void*>(id));
    }
    bool engaged(Address id){
        identity_valid(id);return reinterpret_cast<uint8_t(*)(void*)>(function(id,0x330))(reinterpret_cast<void*>(id))==0;
    }
    bool signed_in(Address id){
        identity_valid(id);return reinterpret_cast<bool(*)(void*,void*)>(base_+profile::menu_signed_in)(
            reinterpret_cast<void*>(gi_.address),reinterpret_cast<void*>(id));
    }
    bool loaded(Address id){
        identity_valid(id);return reinterpret_cast<bool(*)(void*,void*)>(base_+profile::menu_profile_loaded)(
            reinterpret_cast<void*>(gi_.address),reinterpret_cast<void*>(id));
    }
    void take_input(Address id){
        identity_valid(id);reinterpret_cast<void(*)(void*,int,bool)>(function(id,0x328))(reinterpret_cast<void*>(id),1,true);
    }
    void sign_in(Address id){
        identity_valid(id);EmptyDelegate empty{};
        reinterpret_cast<void(*)(void*,void*,bool,const EmptyDelegate*)>(base_+profile::menu_sign_in)(
            reinterpret_cast<void*>(gi_.address),reinterpret_cast<void*>(id),false,&empty);
    }
    void load(Address id){
        identity_valid(id);EmptyDelegate empty{};
        reinterpret_cast<void(*)(void*,void*,const EmptyDelegate*)>(base_+profile::menu_load_profile)(
            reinterpret_cast<void*>(profile_.address),reinterpret_cast<void*>(id),&empty);
    }
    void join(Address id){
        identity_valid(id);reinterpret_cast<void(*)(void*,void*)>(base_+profile::menu_join)(
            reinterpret_cast<void*>(gi_.address),reinterpret_cast<void*>(id));
    }
    void select(Address id,unsigned role){
        identity_valid(id);require(role<2,"menu role");
        reinterpret_cast<void(*)(void*,void*,uint8_t)>(base_+profile::menu_select)(
            reinterpret_cast<void*>(gi_.address),reinterpret_cast<void*>(id),static_cast<uint8_t>(role));
    }
    void ready(Address id,bool value){
        identity_valid(id);reinterpret_cast<void(*)(void*,void*,bool)>(base_+profile::menu_ready)(
            reinterpret_cast<void*>(gi_.address),reinterpret_cast<void*>(id),value);
    }
    const char* diagnostic()const{return diagnostic_;}
    MenuOps ops(){return {
        [this](MenuSnapshot& s){return snapshot(s);},[this]{return identity();},
        [this](Address id){return local(id);},[this](Address id){return signed_in(id);},
        [this](Address id){return loaded(id);},[this](Address id){return engaged(id);},
        [this](Address id){sign_in(id);},[this](Address id){load(id);},[this](Address id){join(id);},
        [this](Address id){take_input(id);},
        [this](Address id,unsigned r){select(id,r);},[this](Address id,bool v){ready(id,v);}};}
};
}
