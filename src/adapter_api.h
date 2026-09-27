#pragma once
#include <stdint.h>
#include <stddef.h>
#ifdef SF_EXPORTS
#define SF_API __declspec(dllexport)
#else
#define SF_API __declspec(dllimport)
#endif
#ifdef __cplusplus
extern "C" {
#endif
// Versioned, caller-owned C ABI. All callbacks are synchronous and must not throw.
typedef struct SFLease {uintptr_t world,gi,lobby,player,component,identity;uint32_t role;} SFLease;
typedef struct SFHost {
    uint32_t size,version;
    void* user;
    int (*game_thread)(void*);
    int (*gameplay)(void*);
    int (*lifetime)(void*,const SFLease*); // 0 valid, 1 definitively retired, 2 unknown
    int (*read)(void*,uintptr_t,void*,size_t);
    int (*write)(void*,uintptr_t,const void*,size_t);
    int (*locally_controlled)(void*,uintptr_t);
    int (*neutral)(void*,const SFLease*);
} SFHost;
typedef void* SFHandle;
SF_API uint32_t SF_Version(void);
// Host must verify file SHA256, module ownership, true game thread, GC stamps,
// local gameplay/UI state and hook quiescence BEFORE creating/using this library.
SF_API SFHandle SF_Create(uintptr_t image,const char* verified_sha256,const SFHost*,const SFLease*);
SF_API int SF_Start(SFHandle);
SF_API int SF_Stop(SFHandle); // request on game thread; needs later Tick to clean
SF_API int SF_BeforeTick(SFHandle,uint32_t role,uint64_t frame);
SF_API int SF_AfterTick(SFHandle,uint32_t role,uint64_t frame);
SF_API int SF_State(SFHandle); // game thread only: 0 idle, 1 running, 2 stopping; -1 error
SF_API uint64_t SF_Generation(SFHandle);
SF_API int SF_Keyboard(SFHandle,uint32_t role,uint64_t epoch,uint32_t vk,uint32_t scan,uint32_t flags);
SF_API int SF_Mouse(SFHandle,uint32_t role,uint64_t epoch,uint32_t flags,uint32_t buttons,int wheel,int x,int y);
SF_API int SF_DeviceRemoved(SFHandle,uint32_t role);
SF_API int SF_Destroy(SFHandle); // idle + game thread + producer callbacks drained by host
#ifdef __cplusplus
}
#endif
