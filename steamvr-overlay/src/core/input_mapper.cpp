#include "input_mapper.h"

#include <algorithm>
#include <cmath>

namespace ksub {

namespace {

constexpr float wheel_notch = 120.0F;
// 限制一次事件的滚动量，否则可能超出 Windows 使用的 16 位整数。
constexpr float wheel_limit = 100.0F * wheel_notch;

int to_pixel(float position, int length) {
    const float last = static_cast<float>(length - 1);
    return static_cast<int>(std::clamp(std::floor(position), 0.0F, last));
}

// 累加滚动的格数，取出其中的整数部分，剩下的小数留到下次。
int accumulate(float& pending, float notches) {
    if (std::isfinite(notches)) {
        pending = std::clamp(pending + notches * wheel_notch, -wheel_limit, wheel_limit);
    }
    const float whole = std::trunc(pending);
    pending -= whole;
    return static_cast<int>(whole);
}

}  // namespace

std::vector<PointerEvent> InputMapper::move(float x, float y) {
    if (!std::isfinite(x) || !std::isfinite(y)) {
        return {};
    }
    const int old_x = x_;
    const int old_y = y_;
    x_ = to_pixel(x, size_.width);
    y_ = to_pixel(static_cast<float>(size_.height) - y, size_.height);
    if (inside_ && x_ == old_x && y_ == old_y) {
        return {};
    }
    inside_ = true;
    return {event(PointerKind::move)};
}

std::vector<PointerEvent> InputMapper::button(PointerButton which, bool down, float x, float y) {
    bool* held = nullptr;
    switch (which) {
        case PointerButton::left: held = &left_; break;
        case PointerButton::right: held = &right_; break;
        case PointerButton::middle: held = &middle_; break;
        case PointerButton::none: break;
    }
    // 没有按下就收到松开：leave() 已经替它松开过了。
    if (held == nullptr || (!down && !*held)) {
        return {};
    }
    std::vector<PointerEvent> events = move(x, y);
    // 位置无效时，按下没有目标，不发送；松开仍要发送，否则页面会一直处于拖动状态。
    if (!inside_ || *held == down) {
        return events;
    }
    *held = down;
    events.push_back(event(down ? PointerKind::button_down : PointerKind::button_up, which));
    return events;
}

std::vector<PointerEvent> InputMapper::scroll(float x_delta, float y_delta) {
    if (!inside_) {
        return {};
    }
    std::vector<PointerEvent> events;
    if (const int delta = accumulate(wheel_y_, y_delta); delta != 0) {
        events.push_back(event(PointerKind::wheel));
        events.back().wheel_delta = delta;
    }
    if (const int delta = accumulate(wheel_x_, x_delta); delta != 0) {
        events.push_back(event(PointerKind::horizontal_wheel));
        events.back().wheel_delta = delta;
    }
    return events;
}

std::vector<PointerEvent> InputMapper::leave() {
    if (!inside_) {
        return {};
    }
    std::vector<PointerEvent> events;
    const auto release = [&](bool& held, PointerButton which) {
        if (held) {
            held = false;
            events.push_back(event(PointerKind::button_up, which));
        }
    };
    release(left_, PointerButton::left);
    release(right_, PointerButton::right);
    release(middle_, PointerButton::middle);
    events.push_back(event(PointerKind::leave));
    inside_ = false;
    wheel_x_ = 0.0F;
    wheel_y_ = 0.0F;
    return events;
}

PointerEvent InputMapper::event(PointerKind kind, PointerButton which) const {
    return {kind, which, x_, y_, 0, left_, right_, middle_};
}

}  // namespace ksub
