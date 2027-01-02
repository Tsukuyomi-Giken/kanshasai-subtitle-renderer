// 桌面字幕显示在哪里、排在哪一层，以及什么时候结束。
#pragma once

#include <optional>

#include "frame_pacer.h"

namespace ksub {

// 单位是像素。坐标属于整个桌面，主屏左边或上边的显示器上是负数。
struct ScreenArea {
    int left = 0;
    int top = 0;
    int width = 0;
    int height = 0;
    bool operator==(const ScreenArea&) const = default;
};

bool overlap(const ScreenArea& left, const ScreenArea& right);

struct GameWindowState {
    bool shown = false;
    bool minimized = false;
    bool cloaked = false;  // 没有隐藏但屏幕上看不到，例如在另一个虚拟桌面
    ScreenArea client;     // 窗口里的画面部分，不含标题栏和边框
};

// 字幕要盖住的区域。屏幕上看不到 VRChat 时没有。
std::optional<ScreenArea> subtitle_area(const GameWindowState& game);

// VRChat 窗口上方的一个窗口。
enum class WindowAbove { none, subtitles, normal, topmost };

// 字幕窗口下一步放到哪里。
enum class OrderStep {
    done,
    below_window,  // 紧贴在 above 的下面
    next_window,   // 跳过 above，再看它上方的窗口
    top,           // 所有普通窗口的上面
    not_topmost,   // 同上，并取消字幕窗口的置顶
    topmost,       // 所有窗口的上面
};

// 字幕保持在 VRChat 的正上方，而不是一直置顶，这样切换到其他程序时，字幕不会留在它上面。
// above 是 VRChat 上方还没有跳过的最近一个窗口。refused 表示 Windows 不让字幕插到它下面。
OrderStep order_step(WindowAbove above, bool refused, bool game_topmost, bool subtitles_topmost);

class DesktopSession {
public:
    explicit DesktopSession(SteadyClock::time_point start) : game_seen_(start) {}

    // SteamVR 运行后由头显显示字幕，桌面这边结束。VRChat 关闭后等一会儿才结束，这样它很快重新打开时，
    // 字幕不用重新载入。
    bool over(bool steamvr_running, bool game_running, SteadyClock::time_point now);

private:
    SteadyClock::time_point game_seen_;
};

}  // namespace ksub
