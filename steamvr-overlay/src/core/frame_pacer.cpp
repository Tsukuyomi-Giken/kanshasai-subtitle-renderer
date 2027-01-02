#include "frame_pacer.h"

namespace ksub {

namespace {

// 约每秒 60 张。
constexpr SteadyClock::duration minimum_interval = std::chrono::milliseconds(16);
constexpr SteadyClock::duration idle_poll = std::chrono::milliseconds(100);

}  // namespace

void FramePacer::set_visible(bool visible) {
    if (visible && !visible_) {
        pending_ = true;
    }
    visible_ = visible;
}

void FramePacer::frame_arrived() {
    pending_ = true;
}

bool FramePacer::take_submission(SteadyClock::time_point now) {
    if (!visible_ || !pending_) {
        return false;
    }
    if (submitted_once_ && now - last_submission_ < minimum_interval) {
        return false;
    }
    last_submission_ = now;
    submitted_once_ = true;
    pending_ = false;
    return true;
}

SteadyClock::duration FramePacer::poll_interval() const {
    if (!visible_ || (!takes_input_ && !pending_)) {
        return idle_poll;
    }
    // 每张画面的时间里看两次：手柄的输入赶得上下一张画面，来得太早、要再等一下的画面也不会拖太久。
    return minimum_interval / 2;
}

}  // namespace ksub
