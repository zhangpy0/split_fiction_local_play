#pragma once
#include "input_core.hpp"
#include "retail_profile.hpp"
#include <cstddef>
#include <cstring>
#include <functional>
#include <string>
#include <memory>
namespace sf {
using Address=std::uintptr_t;
struct FKey {std::uint64_t name=0;Address details=0,reference=0;};
static_assert(sizeof(FKey)==24);
struct Lease {Address world=0,gi=0,lobby=0,player=0,component=0,identity=0;unsigned role=0;};
// Host must establish an actual engine lifetime lease and a game-thread/UI gate.
// Readability or address equality alone is NEVER accepted as proof of lifetime.
struct Host {
    std::function<bool()> game_thread, gameplay;
    std::function<Life(const Lease&)> lifetime;
    std::function<bool(Address,void*,std::size_t)> read;
    std::function<bool(Address,const void*,std::size_t)> write;
    std::function<bool(Address)> locally_controlled;
    std::function<bool(const Lease&)> neutral;
};
struct NativeCalls {
    using Assign=FKey*(*)(FKey*,const FKey*);
    using Codes=FKey*(*)(void*,FKey*,int,int);
    using Details=void(*)(FKey*);
    using Key=bool(*)(void*,FKey*,int,unsigned char);
    using Axis=bool(*)(void*,FKey*,float,std::uint64_t,int);
    using Reset=void(*)(void*);
    Assign assign=nullptr;Codes codes=nullptr;Details details=nullptr,destroy=nullptr;
    Key key=nullptr;Axis axis=nullptr;Reset reset=nullptr;
    static NativeCalls at(Address base);
};
class OwnedKey {
    FKey key_{};
    NativeCalls calls_;
    bool owns_=true;
public:
    explicit OwnedKey(NativeCalls calls):calls_(calls) {}
    ~OwnedKey() {if(owns_ && calls_.destroy && key_.reference) calls_.destroy(&key_);}
    OwnedKey(const OwnedKey&)=delete;OwnedKey& operator=(const OwnedKey&)=delete;
    FKey* out() {return &key_;}
    const FKey& get() const {return key_;}
    FKey* transfer() {owns_=false;return &key_;}
};
class NativeAdapter final:public Backend {
    Address base_;
    Host host_;
    NativeCalls calls_;
    std::array<Lease,2> leases_;
    bool profile_valid_=false;
    std::array<std::array<std::unique_ptr<OwnedKey>,TokenCount>,2> held_{};
    template<class T> bool read(Address a,T& out) const {return host_.read && host_.read(a,&out,sizeof out);}
    template<class T> bool write(Address a,const T& v) const {return host_.write && host_.write(a,&v,sizeof v);}
    bool key(unsigned token,OwnedKey&);
    bool links(unsigned role) const;
public:
    NativeAdapter(Address base,Host host,std::array<Lease,2> leases,NativeCalls calls);
    bool validate_profile(Address expected_tick=0); // Signatures + PE metadata; disk hash gate is host responsibility.
    bool game_thread() const override;
    bool ready() override;
    Life life(unsigned role) override;
    bool neutral(unsigned role) override;
    bool save(unsigned role,TypeState&) override;
    bool keyboard_type(unsigned role) override;
    bool deliver(unsigned role,const Event&) override;
    bool reset(unsigned role) override;
    bool restore(unsigned role,const TypeState&) override;
};
}
