#include "desktop_app.h"

namespace ksub {

namespace {

// 读一次进程列表要几毫秒，所以不每轮都看。经验值。
constexpr SteadyClock::duration steamvr_look_interval = std::chrono::seconds(5);

}  // namespace

DesktopApp::DesktopApp(const Options& options, const GameProgram& game)
    : console_process_(options.parent_pid),
      game_(game),
      page_(host_, PageSettings{options.subtitles_url, subtitle_layout(), true, {}}),
      window_(host_.compositor, page_.visual()) {}

void DesktopApp::run(const std::function<void()>& ready) {
    bool reported = false;
    while (pump_messages()) {
        const auto now = SteadyClock::now();
        game_.update(now);
        if (over(now)) {
            return;
        }
        follow_game();
        page_.update(now);
        if (!reported && page_.loaded()) {
            reported = true;
            ready();
        }
        const HANDLE console = console_process_.wait_handle();
        wait_for_events({&console, console != nullptr ? 1U : 0U}, game_.poll_interval());
    }
}

bool DesktopApp::over(SteadyClock::time_point now) {
    if (now >= next_look_) {
        next_look_ = now + steamvr_look_interval;
        steamvr_running_ = find_process(L"vrserver.exe").has_value();
    }
    return console_process_.ended(now) || session_.over(steamvr_running_, game_.running(), now);
}

void DesktopApp::follow_game() {
    const auto area = game_.handle() != nullptr ? subtitle_area(game_.state()) : std::nullopt;
    if (area && area != area_) {
        // 不用缩放：缩放时，有些窗口大小的变化不会改变页面的 CSS 尺寸，字幕就不会重画。
        page_.set_layout({area->width, area->height, 1.0, 0.0F});
    }
    if (area.has_value() != area_.has_value()) {
        page_.set_visible(area.has_value());
    }
    area_ = area;
    window_.update(game_.handle(), area);
}

}  // namespace ksub
