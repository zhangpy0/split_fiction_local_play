#pragma once
#include "object_registry.hpp"
#include <array>
#include <cstdint>
#include <cstdio>

namespace sf {

// Native runtime support for Split Fiction's 2D cursor aiming (e.g., Island
// Tower Sidescroller and other HasAiming2DConstraint sections).
//
// Two built-in single-mouse assumptions block dual-mouse 2D aiming:
// 1. Haze.2DAim.UseSystemSensitivity defaults to 1 (with ECVF_SetByCode
//    0x0E000000), causing UAimingMouseInputCapability2D::TickActive to read
//    the single OS cursor instead of each player's RightStickRaw (MouseX/Y).
// 2. UAimingMouseInputCapability2D::ShouldActivate rejects activation when
//    OtherPlayerAimComp.bIsUsingMouseAiming is true.
//
// Verified exact-build layout for UPlayerAimingComponent (PropertiesSize 0x178):
//   +0x118 : AHazePlayerCharacter* Player
//   +0x168 : UCrosshairContainer*  CrosshairContainer
//   +0x170 : bool                  bIsUsingMouseAiming
// Each player actor holds its UActorComponent* list at player + 0x308
// (TArray<UActorComponent*>), so discovery inspects ~100 pointers once per
// player instance with zero GUObjectArray scan.
class Aim2DSupport {
    struct SavedCVar {
        Address object = 0;
        std::int32_t original_int = 0;
        std::uint32_t original_flags = 0;
        std::uint32_t applied_priority = 0;
        bool active = false;
    };

    struct CachedAimComp {
        Address checked_player = 0;
        ObjectStamp comp{};
        bool found = false;
    };

    static constexpr std::uint32_t kPriorityMask = 0xFF000000u;
    static constexpr std::uint32_t kSetByCode = 0x0E000000u;
    static constexpr Address kActorComponentsArrayOffset = 0x308;
    static constexpr std::int32_t kAimCompPropertiesSize = 0x178;
    static constexpr Address kAimCompPlayerOffset = 0x118;
    static constexpr Address kAimCompMouseFlagOffset = 0x170;

    std::array<SavedCVar, 2> cvars_{};
    std::array<CachedAimComp, 2> comps_{};
    std::uint64_t fname_aim_comp_ = 0;
    std::uint64_t fname_aim_comp_alt_ = 0;
    bool names_resolved_ = false;
    bool active_ = false;

    static bool valid_code(Address base, Address fn) {
        return fn >= base && fn < base + profile::image_size && executable(fn);
    }

    static Address find_cvar(Address base, const wchar_t* name) {
        Address mgr = 0;
        if (!read_memory(base + profile::console_manager_singleton, &mgr, sizeof mgr) || mgr < 0x10000)
            return 0;
        Address vt = 0, fn = 0;
        if (!read_memory(mgr, &vt, sizeof vt) || vt < 0x10000 ||
            !read_memory(vt + 0xb8, &fn, sizeof fn) || !valid_code(base, fn))
            return 0;
        using FindFn = void* (*)(void*, const wchar_t*, bool);
        void* obj = reinterpret_cast<FindFn>(fn)(reinterpret_cast<void*>(mgr), name, false);
        return reinterpret_cast<Address>(obj);
    }

    static bool set_cvar_zero(Address base, const wchar_t* name, SavedCVar& slot) {
        slot = {};
        Address obj = find_cvar(base, name);
        if (obj < 0x10000) return false;
        Address vt = 0, fn_get_flags = 0, fn_get_int = 0, fn_set_str = 0;
        if (!read_memory(obj, &vt, sizeof vt) || vt < 0x10000 ||
            !read_memory(vt + 0x18, &fn_get_flags, sizeof fn_get_flags) || !valid_code(base, fn_get_flags) ||
            !read_memory(vt + 0x88, &fn_set_str, sizeof fn_set_str) || !valid_code(base, fn_set_str) ||
            !read_memory(vt + 0x98, &fn_get_int, sizeof fn_get_int) || !valid_code(base, fn_get_int))
            return false;
        using GetFlagsFn = std::uint32_t (*)(void*);
        using GetIntFn = std::int32_t (*)(void*);
        using SetStrFn = void (*)(void*, const wchar_t*, std::uint32_t);
        slot.object = obj;
        slot.original_flags = reinterpret_cast<GetFlagsFn>(fn_get_flags)(reinterpret_cast<void*>(obj));
        slot.original_int = reinterpret_cast<GetIntFn>(fn_get_int)(reinterpret_cast<void*>(obj));
        const std::uint32_t existing_prio = slot.original_flags & kPriorityMask;
        slot.applied_priority = existing_prio > kSetByCode ? existing_prio : kSetByCode;
        reinterpret_cast<SetStrFn>(fn_set_str)(reinterpret_cast<void*>(obj), L"0", slot.applied_priority);
        slot.active = true;
        return true;
    }

    static void restore_cvar(Address base, SavedCVar& slot) {
        if (!slot.active || slot.object < 0x10000) { slot = {}; return; }
        Address vt = 0, fn_set_flags = 0, fn_set_str = 0;
        if (read_memory(slot.object, &vt, sizeof vt) && vt >= 0x10000 &&
            read_memory(vt + 0x20, &fn_set_flags, sizeof fn_set_flags) && valid_code(base, fn_set_flags) &&
            read_memory(vt + 0x88, &fn_set_str, sizeof fn_set_str) && valid_code(base, fn_set_str)) {
            wchar_t buf[24]{};
            std::swprintf(buf, sizeof(buf) / sizeof(buf[0]), L"%d", slot.original_int);
            using SetStrFn = void (*)(void*, const wchar_t*, std::uint32_t);
            using SetFlagsFn = void (*)(void*, std::uint32_t);
            reinterpret_cast<SetStrFn>(fn_set_str)(reinterpret_cast<void*>(slot.object), buf, slot.applied_priority);
            reinterpret_cast<SetFlagsFn>(fn_set_flags)(reinterpret_cast<void*>(slot.object), slot.original_flags);
        }
        slot = {};
    }

    static std::uint64_t find_fname(Address base, const wchar_t* name) {
        Address fn = base + profile::fname_from_wide;
        if (!valid_code(base, fn)) return 0;
        using FNameFn = std::uint64_t* (*)(std::uint64_t*, const wchar_t*, int);
        std::uint64_t out = 0;
        reinterpret_cast<FNameFn>(fn)(&out, name, 0 /* FNAME_Find */);
        return out;
    }

    void resolve_names(Address base) {
        if (names_resolved_) return;
        fname_aim_comp_ = find_fname(base, L"PlayerAimingComponent");
        fname_aim_comp_alt_ = find_fname(base, L"UPlayerAimingComponent");
        names_resolved_ = true;
    }

    void discover_role(const Host& host, const ObjectRegistry& registry, Address player, CachedAimComp& slot) const {
        slot = {};
        slot.checked_player = player;
        if (player < 0x10000 || (!fname_aim_comp_ && !fname_aim_comp_alt_)) return;
        struct ArrayHeader { Address data; std::int32_t num, max; };
        ArrayHeader comps{};
        if (!host.read(player + kActorComponentsArrayOffset, &comps, sizeof comps) ||
            comps.num <= 0 || comps.num > 1024 || comps.max < comps.num || comps.data < 0x10000)
            return;
        for (std::int32_t i = 0; i < comps.num; ++i) {
            Address obj = 0;
            if (!host.read(comps.data + static_cast<Address>(i) * 8, &obj, sizeof obj) || obj < 0x10000)
                continue;
            Address uclass = 0, owner_player = 0;
            std::uint64_t cls_name = 0;
            std::int32_t prop_size = 0;
            if (!host.read(obj + 0x10, &uclass, sizeof uclass) || uclass < 0x10000 ||
                !host.read(uclass + 0x18, &cls_name, sizeof cls_name))
                continue;
            if ((fname_aim_comp_ && cls_name == fname_aim_comp_) ||
                (fname_aim_comp_alt_ && cls_name == fname_aim_comp_alt_)) {
                if (!host.read(uclass + 0x58, &prop_size, sizeof prop_size) || prop_size != kAimCompPropertiesSize ||
                    !host.read(obj + kAimCompPlayerOffset, &owner_player, sizeof owner_player) || owner_player != player)
                    continue;
                ObjectStamp stamp{};
                if (registry.acquire(obj, stamp)) {
                    slot.comp = stamp;
                    slot.found = true;
                    return;
                }
            }
        }
    }

public:
    void activate(Address base, const Host& host, const ObjectRegistry& registry,
                  const std::array<Lease, 2>& leases) {
        if (!active_) {
            set_cvar_zero(base, L"Haze.2DAim.UseSystemSensitivity", cvars_[0]);
            set_cvar_zero(base, L"Haze.2DAim.UseSystemCursor", cvars_[1]);
            active_ = true;
        }
        tick(base, host, registry, leases);
    }

    void tick(Address base, const Host& host, const ObjectRegistry& registry,
              const std::array<Lease, 2>& leases) {
        if (!active_ || !host.read || !host.write) return;
        resolve_names(base);
        const std::uint8_t zero = 0;
        for (unsigned r = 0; r < 2; ++r) {
            auto& slot = comps_[r];
            const bool player_changed = slot.checked_player != leases[r].player;
            const bool stale_comp = slot.found && registry.life(slot.comp) != Life::Valid;
            if (player_changed || stale_comp)
                discover_role(host, registry, leases[r].player, slot);
            if (slot.found && registry.life(slot.comp) == Life::Valid) {
                std::uint8_t current = 0;
                const Address flag_addr = slot.comp.address + kAimCompMouseFlagOffset;
                if (host.read(flag_addr, &current, sizeof current) && current != 0)
                    host.write(flag_addr, &zero, sizeof zero);
            }
        }
    }

    void restore(Address base) {
        if (!active_) return;
        restore_cvar(base, cvars_[0]);
        restore_cvar(base, cvars_[1]);
        comps_ = {};
        active_ = false;
    }
};

} // namespace sf
