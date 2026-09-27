#pragma once
#include <stdint.h>
#ifdef SF_HOST_EXPORTS
#define SFH_API __declspec(dllexport)
#else
#define SFH_API __declspec(dllimport)
#endif
#ifdef __cplusplus
extern "C" {
#endif
typedef struct SFHConfig {
    uint32_t size,version;
    uintptr_t window;
    uint16_t paths[4][1024]; // keyboard0, mouse0, keyboard1, mouse1
} SFHConfig;
typedef struct SFHStatus {
    uint32_t size,version,state,error;
    uint64_t ticks,frame;
    uint64_t packets[2];
    uintptr_t components[2];
    char detail[256];
    uint32_t menu_pending;
    char menu_detail[256];
} SFHStatus;
// All exports return Win32-sized results. Install/commands can run on a control
// thread. State mutation/capture/delivery happens on the verified window thread.
SFH_API uint32_t __stdcall SFH_Install(const SFHConfig*);
SFH_API uint32_t __stdcall SFH_Start(void*);
SFH_API uint32_t __stdcall SFH_Stop(void*);
SFH_API uint32_t __stdcall SFH_Detach(void*);
SFH_API uint32_t __stdcall SFH_Join(void*);
SFH_API uint32_t __stdcall SFH_Ready(void*);
SFH_API uint32_t __stdcall SFH_Status(SFHStatus*);
// Versioned status avoids writing a larger struct into an older controller.
SFH_API uint32_t __stdcall SFH_Status2(SFHStatus*);
// States: 0 unattached; 1 observing; 2 waiting to start; 3 running;
// 4 cleaning/stopping; 5 detached; 6 fault. Fault retains required cleanup.
#ifdef __cplusplus
}
#endif
