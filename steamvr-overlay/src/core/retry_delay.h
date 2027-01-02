// 出错后等多久再试。
#pragma once

#include <algorithm>
#include <chrono>
#include <utility>

#include "frame_pacer.h"

namespace ksub {

// 连续出错时，等待时间每次加倍，直到上限：偶尔出错能很快恢复，一直出错也不会不停地重启浏览器。
class RetryDelay {
public:
    static constexpr SteadyClock::duration first = std::chrono::seconds(1);
    static constexpr SteadyClock::duration longest = std::chrono::seconds(30);

    SteadyClock::duration next() { return std::exchange(delay_, std::min(delay_ * 2, longest)); }
    void reset() { delay_ = first; }

private:
    SteadyClock::duration delay_ = first;
};

}  // namespace ksub
