#pragma once
#include <cstdint>
namespace sf {
// Caller serializes access. Stop/detach cannot be overwritten by Start.
struct HostCommands {
    bool start=false,stop=false,detach=false;
    std::uint64_t deadline=0;
    void request_start(std::uint64_t now=0) {if(!detach && !stop){start=true;deadline=now+15000;}}
    void request_stop() {start=false;stop=true;}
    void request_detach() {start=false;stop=true;detach=true;}
    void acknowledge_stop() {stop=false;}
    bool expire(std::uint64_t now) {if(start && now>=deadline){start=false;return true;}return false;}
};
}
