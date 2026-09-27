#pragma once
#include <algorithm>
#include <cstdint>
#include <stdexcept>
#include <vector>

namespace sf {
enum class IdentifyKind { Keyboard, Mouse };
struct IdentifyActivity {
    unsigned taps=0, motions=0;
    std::uint64_t distance=0;
    bool down=false;
};
class InputIdentification {
    IdentifyKind kind_;
    std::vector<IdentifyActivity> activity_;
public:
    InputIdentification(IdentifyKind kind,std::size_t count):kind_(kind),activity_(count){}
    void keyboard(std::size_t index,unsigned key,bool down,bool extended=false) {
        if(kind_!=IdentifyKind::Keyboard || index>=activity_.size() || key!='W' || extended)return;
        auto& a=activity_[index];
        if(down)a.down=true; // Auto-repeat is not another complete tap.
        else if(a.down){a.taps=std::min(a.taps+1,1000u);a.down=false;}
    }
    void mouse(std::size_t index,bool absolute,std::int32_t x,std::int32_t y) {
        if(kind_!=IdentifyKind::Mouse || index>=activity_.size() || absolute || (!x && !y))return;
        auto magnitude=[](std::int32_t value) {
            auto wide=static_cast<std::int64_t>(value);
            return static_cast<std::uint64_t>(wide<0?-wide:wide);
        };
        auto& a=activity_[index];
        a.motions=std::min(a.motions+1,1000000u);
        a.distance=std::min(a.distance+magnitude(x)+magnitude(y),std::uint64_t{1000000});
    }
    const std::vector<IdentifyActivity>& activity() const {return activity_;}
    bool qualified(std::size_t index) const {
        const auto& a=activity_.at(index);
        return kind_==IdentifyKind::Keyboard?a.taps>=2:(a.motions>=4 && a.distance>=60);
    }
    // Return a unique, deliberately operated device; never rank ambiguous input.
    int selected() const {
        int result=-1;
        for(std::size_t i=0;i<activity_.size();++i) {
            if(!qualified(i))continue;
            if(result>=0)return -2;
            result=static_cast<int>(i);
        }
        return result;
    }
};
}
