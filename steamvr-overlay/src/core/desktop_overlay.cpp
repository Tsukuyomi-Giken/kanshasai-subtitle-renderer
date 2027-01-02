#include "desktop_overlay.h"

namespace ksub {

namespace {

// 经验值。
constexpr SteadyClock::duration longest_absence = std::chrono::seconds(10);

}  // namespace

bool overlap(const ScreenArea& left, const ScreenArea& right) {
    return left.left < right.left + right.width && right.left < left.left + left.width &&
           left.top < right.top + right.height && right.top < left.top + left.height;
}

std::optional<ScreenArea> subtitle_area(const GameWindowState& game) {
    if (!game.shown || game.minimized || game.cloaked || game.client.width <= 0 || game.client.height <= 0) {
        return std::nullopt;
    }
    return game.client;
}

OrderStep order_step(WindowAbove above, bool refused, bool game_topmost, bool subtitles_topmost) {
    const bool leave_topmost = subtitles_topmost && !game_topmost;
    switch (above) {
        case WindowAbove::subtitles:
            return leave_topmost ? OrderStep::not_topmost : OrderStep::done;
        case WindowAbove::normal:
            return refused ? OrderStep::next_window : OrderStep::below_window;
        case WindowAbove::topmost:
            if (!refused) {
                return OrderStep::below_window;
            }
            if (game_topmost) {
                return OrderStep::next_window;
            }
            break;  // 上方只剩置顶窗口，VRChat 已经是普通窗口里最高的
        case WindowAbove::none:
            if (game_topmost) {
                return OrderStep::topmost;
            }
            break;
    }
    return leave_topmost ? OrderStep::not_topmost : OrderStep::top;
}

bool DesktopSession::over(bool steamvr_running, bool game_running, SteadyClock::time_point now) {
    if (game_running) {
        game_seen_ = now;
    }
    return steamvr_running || now - game_seen_ >= longest_absence;
}

}  // namespace ksub
