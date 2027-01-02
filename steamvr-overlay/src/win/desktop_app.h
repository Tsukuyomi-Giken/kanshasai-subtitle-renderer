// 不用 SteamVR 时，在桌面的 VRChat 窗口上显示字幕。不载入 openvr_api.dll。
#pragma once

#include "common.h"

#include <functional>

#include "core/desktop_overlay.h"
#include "core/options.h"
#include "desktop_window.h"
#include "game_window.h"
#include "page_host.h"
#include "process_watch.h"
#include "web_surface.h"

namespace ksub {

class DesktopApp {
public:
    // 出错时抛出 Failure。
    DesktopApp(const Options& options, const GameProgram& game);

    // 控制台或 VRChat 结束，或 SteamVR 启动后返回。页面已经载入时调用一次 ready。出错时抛出 Failure。
    void run(const std::function<void()>& ready);

private:
    bool over(SteadyClock::time_point now);
    void follow_game();

    // 顺序很重要：后面的成员直到销毁都在使用前面的成员。
    PageHost host_;
    ProcessWatch console_process_;
    GameWindow game_;
    WebSurface page_;
    DesktopWindow window_;
    DesktopSession session_{SteadyClock::now()};

    std::optional<ScreenArea> area_;
    SteadyClock::time_point next_look_{};
    bool steamvr_running_ = false;
};

}  // namespace ksub
