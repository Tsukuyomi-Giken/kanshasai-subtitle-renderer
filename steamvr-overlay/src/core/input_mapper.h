// 把 SteamVR 手柄射线的事件换算成页面的鼠标事件。
#pragma once

#include <vector>

namespace ksub {

struct SurfaceSize {
    int width = 0;  // 页面画面的实际像素
    int height = 0;
    bool operator==(const SurfaceSize&) const = default;
};

enum class PointerKind { move, leave, button_down, button_up, wheel, horizontal_wheel };
enum class PointerButton { none, left, right, middle };

struct PointerEvent {
    PointerKind kind = PointerKind::move;
    PointerButton button = PointerButton::none;  // 只用于 button_down 和 button_up
    int x = 0;                                   // 原点在左上角，不会超出画面
    int y = 0;
    int wheel_delta = 0;  // 每格 120，向上和向右为正
    bool left_held = false;  // 这次事件之后仍按住的键
    bool right_held = false;
    bool middle_held = false;
    bool operator==(const PointerEvent&) const = default;
};

// SteamVR 的坐标原点在左下角，范围由面板的 mouse scale 决定，调用者要把它设成画面的像素尺寸。
// 平滑滚动每次只有一格的一小部分，要累加起来，否则不足一个单位的滚动会丢失。
class InputMapper {
public:
    explicit InputMapper(SurfaceSize size) : size_(size) {}

    std::vector<PointerEvent> move(float x, float y);
    std::vector<PointerEvent> button(PointerButton button, bool down, float x, float y);
    std::vector<PointerEvent> scroll(float x_delta, float y_delta);
    // 射线离开面板或面板关闭时调用。先松开按住的键，否则页面会以为还在拖动。
    std::vector<PointerEvent> leave();

private:
    PointerEvent event(PointerKind kind, PointerButton button = PointerButton::none) const;

    SurfaceSize size_;
    int x_ = 0;
    int y_ = 0;
    float wheel_x_ = 0.0F;
    float wheel_y_ = 0.0F;
    bool left_ = false;
    bool right_ = false;
    bool middle_ = false;
    bool inside_ = false;
};

}  // namespace ksub
