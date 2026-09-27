#define NOMINMAX
#include <windows.h>
#include "native_adapter.hpp"
namespace sf {
NativeCalls NativeCalls::at(Address b) {
    return {reinterpret_cast<Assign>(b+profile::key_assign),reinterpret_cast<Codes>(b+profile::key_from_codes),
        reinterpret_cast<Details>(b+profile::key_details),reinterpret_cast<Details>(b+profile::key_destroy),
        reinterpret_cast<Key>(b+profile::input_key),reinterpret_cast<Axis>(b+profile::input_axis),
        reinterpret_cast<Reset>(b+profile::reset)};
}
NativeAdapter::NativeAdapter(Address base,Host host,std::array<Lease,2> leases,NativeCalls calls):
    base_(base),host_(std::move(host)),calls_(calls),leases_(leases) {}
bool NativeAdapter::validate_profile(Address expected_tick) {
    profile_valid_=false;
    if(!game_thread()) return false;
    IMAGE_DOS_HEADER dos{};IMAGE_NT_HEADERS64 nt{};
    if(!read(base_,dos) || dos.e_magic!=IMAGE_DOS_SIGNATURE || dos.e_lfanew<0x40 || dos.e_lfanew>4096 ||
       !read(base_+static_cast<unsigned>(dos.e_lfanew),nt) || nt.Signature!=IMAGE_NT_SIGNATURE ||
       nt.FileHeader.Machine!=IMAGE_FILE_MACHINE_AMD64 || nt.OptionalHeader.Magic!=IMAGE_NT_OPTIONAL_HDR64_MAGIC ||
       nt.FileHeader.TimeDateStamp!=profile::timestamp || nt.OptionalHeader.SizeOfImage!=profile::image_size) return false;
    for(auto& s:profile::signatures) {
        unsigned char bytes[16]{};
        if(!host_.read(base_+s.rva,bytes,sizeof bytes) || std::memcmp(bytes,s.bytes,sizeof bytes)) return false;
    }
    Address tick=0;
    if(!read(base_+profile::tick_slot,tick) || tick!=(expected_tick?expected_tick:base_+profile::tick)) return false;
    profile_valid_=calls_.assign && calls_.codes && calls_.details && calls_.destroy && calls_.key && calls_.axis && calls_.reset;
    return profile_valid_;
}
bool NativeAdapter::game_thread() const {return host_.game_thread && host_.game_thread();}
bool NativeAdapter::links(unsigned role) const {
    const auto& l=leases_[role];Address p=0,vt=0;unsigned char r=255;
    if(!l.world || !l.gi || !l.lobby || !l.player || !l.component || !l.identity || l.role!=role) return false;
    if(!read(l.player+0x3d0,r) || r!=role || !read(l.player+0x428,p) || p!=l.component) return false;
    if(!read(l.component+0xe0,p) || p!=l.player || !read(l.component+0x118,p) || p!=l.player ||
       !read(l.component,p) || p!=base_+profile::component_vtable) return false;
    if(!read(l.gi+0x330,p) || p!=l.lobby || !read(l.lobby+0x28+role*8,p) || p!=l.identity) return false;
    return read(l.identity,vt) && vt==base_+profile::identity_vtable;
}
Life NativeAdapter::life(unsigned role) {
    if(role>=2 || !game_thread() || !profile_valid_ || !host_.lifetime) return Life::Unknown;
    auto result=host_.lifetime(leases_[role]);
    if(result==Life::Retired) {for(auto& key:held_[role]) key.reset();return result;}
    if(result!=Life::Valid) return result;
    return links(role)?Life::Valid:Life::Unknown;
}
bool NativeAdapter::ready() {
    if(!game_thread() || !profile_valid_ || !host_.gameplay || !host_.gameplay()) return false;
    if(leases_[0].player==leases_[1].player || leases_[0].component==leases_[1].component ||
       leases_[0].identity==leases_[1].identity || leases_[0].world!=leases_[1].world ||
       leases_[0].gi!=leases_[1].gi || leases_[0].lobby!=leases_[1].lobby) return false;
    for(unsigned r=0;r<2;++r) {
        unsigned char resetting=1,active=0;Address saved=0;
        if(life(r)!=Life::Valid || !host_.locally_controlled || !host_.locally_controlled(leases_[r].player) ||
           !host_.locally_controlled(leases_[r].component) || !read(leases_[r].identity+0x30,active) || !active ||
           !read(leases_[r].identity+0x32,resetting) || resetting ||
           !read(leases_[r].component+0x350,saved) || saved!=leases_[r].identity) return false;
    }
    return true;
}
bool NativeAdapter::neutral(unsigned r) {
    return life(r)==Life::Valid && host_.neutral && host_.neutral(leases_[r]);
}
bool NativeAdapter::save(unsigned r,TypeState& out) {
    if(life(r)!=Life::Valid) return false;
    auto c=leases_[r].component;
    return read(c+0x120,out.current) && read(c+0x121,out.synchronized) && read(c+0x124,out.countdown) &&
        out.current<=4 && out.synchronized<=4 && std::isfinite(out.countdown);
}
bool NativeAdapter::keyboard_type(unsigned r) {
    if(life(r)!=Life::Valid) return false;
    // Preserve sync byte/countdown so the ORIGINAL Tick can perform type sync.
    // Do not masquerade a P2 identity as device 0; identity routing is separate.
    return write<std::uint8_t>(leases_[r].component+0x120,1);
}
bool NativeAdapter::key(unsigned token,OwnedKey& out) {
    if(token>0 && token<256) {
        Address manager=0;
        if(!read(base_+profile::key_manager_global,manager) || !manager) return false;
        auto character=MapVirtualKeyW(token,MAPVK_VK_TO_CHAR);
        if(character&0x80000000u) character=0; // dead keys are not text composition
        calls_.codes(reinterpret_cast<void*>(manager),out.out(),static_cast<int>(token),static_cast<int>(character));
    } else {
        constexpr Address globals[]={profile::mouse_left,profile::mouse_right,profile::mouse_middle,
            profile::mouse_thumb1,profile::mouse_thumb2,profile::mouse_x,profile::mouse_y,
            profile::wheel_axis,profile::scroll_up,profile::scroll_down};
        if(token<MouseLeft || token>=TokenCount) return false;
        FKey borrowed{};
        if(!read(base_+globals[token-MouseLeft],borrowed) || !borrowed.name) return false;
        calls_.assign(out.out(),&borrowed);
    }
    calls_.details(out.out());
    return out.get().name && out.get().details && out.get().reference;
}
bool NativeAdapter::deliver(unsigned r,const Event& e) {
    if(r>=2 || !ready() || e.token==0 || e.token>=TokenCount ||
       (e.kind!=Event::Key && e.kind!=Event::Axis)) return false;
    bool axis=e.kind==Event::Axis;
    if(axis!=(e.token==MouseX || e.token==MouseY || e.token==WheelAxis)) return false;
    if(axis && (!std::isfinite(e.delta) || std::abs(e.delta)>1048576 || !e.samples || e.samples>8192)) return false;
    OwnedKey owning(calls_);
    if(axis) {if(!key(e.token,owning)) return false;}
    else {
        auto& held=held_[r][e.token];
        if(e.down) {
            if(held) return true; // Ignore duplicate press while retaining the original key.
            auto cached=std::make_unique<OwnedKey>(calls_);
            if(!key(e.token,*cached)) return false;
            held=std::move(cached);
        } else if(!held) return true; // No matching press in this session.
        calls_.assign(owning.out(),&held->get());
    }
    // Both updaters consume one owning FKey argument even on "unbound" exits.
    // The fourth axis register is unused on verified paths; sample count is fifth.
    if(axis) calls_.axis(reinterpret_cast<void*>(leases_[r].component),owning.transfer(),e.delta,0,static_cast<int>(e.samples));
    else {
        calls_.key(reinterpret_cast<void*>(leases_[r].component),owning.transfer(),e.down?0:1,0);
        if(!e.down) held_[r][e.token].reset();
    }
    return true;
}
bool NativeAdapter::reset(unsigned r) {
    if(life(r)!=Life::Valid) return false;
    calls_.reset(reinterpret_cast<void*>(leases_[r].component));
    for(auto& key:held_[r]) key.reset();return true;
}
bool NativeAdapter::restore(unsigned r,const TypeState& saved) {
    if(life(r)!=Life::Valid) return false;
    auto c=leases_[r].component;
    // Preserve the current native sync acknowledgement. If the game has already
    // synchronized Keyboard, restoring the old ack would suppress the inverse RPC.
    if(!write(c+0x120,saved.current) || !write(c+0x124,saved.countdown)) return false;
    TypeState now{};
    return save(r,now) && now.current==saved.current && now.countdown==saved.countdown;
}
}
