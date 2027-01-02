// 在 SteamVR 面板里显示控制台，在视野里显示字幕页面。两样可以只要一样。
#pragma once

#include "common.h"

#include <functional>
#include <memory>
#include <optional>
#include <vector>

#include "core/frame_pacer.h"
#include "core/input_mapper.h"
#include "core/options.h"
#include "core/overlay_layout.h"
#include "core/retry_delay.h"
#include "core/status_report.h"
#include "graphics.h"
#include "openvr_runtime.h"
#include "overlay_target.h"
#include "page_capture.h"
#include "page_host.h"
#include "process_watch.h"
#include "web_surface.h"

namespace ksub {

// 一个页面，和显示它的 SteamVR 面板。
class Panel {
public:
    Panel(std::unique_ptr<OverlayTarget> target, const Graphics& graphics, const PageHost& host,
          std::shared_ptr<winrt::handle> image_event, PageSettings settings);

    // 跟随面板的显示和隐藏，并把最新的画面交给它。
    void update(SteadyClock::time_point now);
    bool visible() const { return pacer_.visible(); }
    SteadyClock::duration poll_interval() const { return pacer_.poll_interval(); }

    OverlayTarget& target() { return *target_; }
    WebSurface& page() { return page_; }

private:
    std::unique_ptr<OverlayTarget> target_;
    WebSurface page_;
    PageCapture capture_;
    FramePacer pacer_;
};

class App {
public:
    // SteamVR 没有运行，或不接受面板时抛出 Failure。
    explicit App(const Options& options);
    App(const App&) = delete;
    App& operator=(const App&) = delete;

    // 控制台或 SteamVR 结束后返回。面板已经建立、页面已经载入时调用一次 ready：有控制台面板时看它的页面，
    // 否则看字幕页面。出错时抛出 Failure。
    void run(const std::function<void()>& ready);

private:
    bool steamvr_is_quitting();
    void update_console(SteadyClock::time_point now);
    void handle_console_event(const vr::VREvent_t& event);
    void update_keyboard();
    void close_keyboard();
    void send(const std::vector<PointerEvent>& events);
    void update_subtitles(SteadyClock::time_point now);
    void wait();

    // 顺序很重要：后面的成员直到销毁都在使用前面的成员。
    Options options_;
    PageHost host_;
    OpenVrSession session_;
    ProcessWatch console_process_;
    std::optional<ProcessWatch> steamvr_process_;
    std::shared_ptr<winrt::handle> image_event_;
    std::optional<Graphics> graphics_;
    InputMapper input_;
    std::optional<PageMessage> focus_change_;    // 由 console_ 的页面回调写入
    std::optional<PageMessage> keyboard_field_;  // SteamVR 键盘正在为它输入
    std::optional<Panel> console_;  // 没有 --url 时为空

    std::optional<Panel> subtitles_;
    SteadyClock::time_point subtitles_at_{};  // 下次建立字幕面板的时间；已经建立时是建立的时间
    RetryDelay subtitle_delay_;
};

}  // namespace ksub
