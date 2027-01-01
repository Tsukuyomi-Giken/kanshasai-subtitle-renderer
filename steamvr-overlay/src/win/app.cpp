#include "app.h"

#include <algorithm>
#include <array>
#include <cstring>
#include <string_view>
#include <utility>

namespace ksub {

namespace {

// 字幕正常显示了这么久再出错，就当作新的问题，重新从最短的等待时间开始。经验值。
constexpr SteadyClock::duration settled_after = std::chrono::minutes(5);

PointerButton pointer_button(uint32_t button) {
    switch (button) {
        case vr::VRMouseButton_Left:
            return PointerButton::left;
        case vr::VRMouseButton_Right:
            return PointerButton::right;
        case vr::VRMouseButton_Middle:
            return PointerButton::middle;
        default:
            return PointerButton::none;
    }
}

}  // namespace

Panel::Panel(std::unique_ptr<OverlayTarget> target, const Graphics& graphics, const PageHost& host,
             std::shared_ptr<winrt::handle> image_event, PageSettings settings)
    : target_(std::move(target)),
      page_(host, settings),
      capture_(graphics, page_.visual(), settings.layout.surface(), std::move(image_event)),
      pacer_(settings.on_message != nullptr) {}  // 只有可以点的页面才报告输入框

void Panel::update(SteadyClock::time_point now) {
    const bool visible = target_->visible();
    if (visible != pacer_.visible()) {
        pacer_.set_visible(visible);
        page_.set_visible(visible);
    }
    page_.update(now);
    if (!visible) {
        capture_.discard_images();
    } else if (capture_.take_image()) {
        pacer_.frame_arrived();
    }
    if (capture_.image() != nullptr && pacer_.take_submission(now)) {
        target_->submit(capture_.image());
    }
}

App::App(const Options& options)
    : options_(options),
      session_(OpenVrSession::for_overlay()),
      console_process_(options.parent_pid),
      image_event_(std::make_shared<winrt::handle>(CreateEventW(nullptr, FALSE, FALSE, nullptr))),
      input_(console_layout().surface()) {
    if (!*image_event_) {
        throw Failure(Status::overlay_failed, failure_text("CreateEventW", HRESULT_FROM_WIN32(GetLastError())));
    }
    // 退出通知见 steamvr_is_quitting()，进程用来发现 SteamVR 崩溃。
    if (const auto server = find_process(L"vrserver.exe")) {
        steamvr_process_.emplace(*server);
    }
    // 没有控制台地址时不建立面板，SteamVR 底部栏也就没有图标。
    std::unique_ptr<OverlayTarget> tab;
    if (!options_.url.empty()) {
        tab = OverlayTarget::dashboard(options_.icon, console_layout());
    }
    graphics_.emplace();
    if (tab) {
        console_.emplace(std::move(tab), *graphics_, host_, image_event_,
                         PageSettings{options_.url, console_layout(), false,
                                      [this](const PageMessage& message) { focus_change_ = message; }});
    }
}

void App::run(const std::function<void()>& ready) {
    bool reported = false;
    while (pump_messages()) {
        const auto now = SteadyClock::now();
        if (steamvr_is_quitting() || console_process_.ended(now) ||
            (steamvr_process_ && steamvr_process_->ended(now))) {
            return;
        }
        // 面板没有打开时不提交画面，也就不会遇到显卡错误，所以每轮都检查。显卡驱动重启后，两个面板都要
        // 重建，所以不放进字幕的 try，而是结束程序，由控制台重新启动组件。
        graphics_->check_device();
        // 没有控制台面板时，字幕就是全部内容：update_subtitles() 返回后字幕面板一定存在，出错会抛出异常。
        if (console_) {
            update_console(now);
        } else {
            update_subtitles(now);
        }
        if (!reported && (console_ ? *console_ : *subtitles_).page().loaded()) {
            reported = true;
            ready();
        }
        // 有控制台面板时，它的页面载入后才建立字幕面板。
        if (reported && console_) {
            update_subtitles(now);
        }
        wait();
    }
}

void App::update_console(SteadyClock::time_point now) {
    while (const auto event = console_->target().next_event()) {
        handle_console_event(*event);
    }
    console_->update(now);
    if (!console_->visible()) {
        send(input_.leave());
    }
    update_keyboard();
}

bool App::steamvr_is_quitting() {
    vr::IVRSystem* const system = vr::VRSystem();
    vr::VREvent_t event{};
    while (system != nullptr && system->PollNextEvent(&event, sizeof(event))) {
        if (event.eventType == vr::VREvent_Quit) {
            system->AcknowledgeQuit_Exiting();
            return true;
        }
    }
    return false;
}

void App::handle_console_event(const vr::VREvent_t& event) {
    switch (event.eventType) {
        case vr::VREvent_MouseMove:
            send(input_.move(event.data.mouse.x, event.data.mouse.y));
            break;
        case vr::VREvent_MouseButtonDown:
        case vr::VREvent_MouseButtonUp:
            send(input_.button(pointer_button(event.data.mouse.button), event.eventType == vr::VREvent_MouseButtonDown,
                               event.data.mouse.x, event.data.mouse.y));
            break;
        case vr::VREvent_ScrollSmooth:
            send(input_.scroll(event.data.scroll.xdelta, event.data.scroll.ydelta));
            break;
        case vr::VREvent_FocusLeave:
            send(input_.leave());
            break;
        case vr::VREvent_KeyboardCharInput: {
            const char* const text = event.data.keyboard.cNewInput;
            const std::string_view input(text, strnlen(text, sizeof(event.data.keyboard.cNewInput)));
            if (keyboard_field_) {
                for (const DevToolsCall& call : keyboard_calls(input, keyboard_field_->key_events)) {
                    console_->page().send(call);
                }
            }
            break;
        }
        default:
            break;
    }
}

// 每轮只处理最后一次变化。从一个输入框移到另一个时，键盘不会先关闭再打开。
void App::update_keyboard() {
    const auto change = std::exchange(focus_change_, std::nullopt);
    if (!console_->visible() || (change && change->kind == PageMessage::Kind::blur)) {
        close_keyboard();
        return;
    }
    if (!change) {
        return;
    }
    if (keyboard_field_ &&
        (change->password != keyboard_field_->password || change->multiline != keyboard_field_->multiline)) {
        close_keyboard();
    }
    // 键盘开着时没有影响；用户关掉了键盘时，会重新打开。
    keyboard_field_ = change;
    console_->target().show_keyboard(*change);
}

void App::close_keyboard() {
    if (keyboard_field_) {
        console_->target().hide_keyboard();
        keyboard_field_.reset();
    }
}

void App::send(const std::vector<PointerEvent>& events) {
    for (const PointerEvent& event : events) {
        console_->page().send(event);
    }
}

// 有控制台面板时，字幕是可选的：出错时面板照常使用，过一会儿再重新建立字幕面板。没有控制台面板时，
// 字幕出错就结束程序，由控制台重新启动组件，和桌面字幕一样。
void App::update_subtitles(SteadyClock::time_point now) {
    if (options_.subtitles_url.empty() || now < subtitles_at_) {
        return;
    }
    try {
        if (!subtitles_) {
            subtitles_at_ = now;
            subtitles_.emplace(OverlayTarget::headset(subtitle_layout()), *graphics_, host_, image_event_,
                               PageSettings{options_.subtitles_url, subtitle_layout(), true, {}});
        }
        subtitles_->update(now);
    } catch (...) {
        if (!console_) {
            throw;
        }
        log_debug("no subtitles: " + current_exception_text());
        subtitles_.reset();
        if (now - subtitles_at_ > settled_after) {
            subtitle_delay_.reset();
        }
        subtitles_at_ = now + subtitle_delay_.next();
    }
}

void App::wait() {
    std::array<HANDLE, 3> handles{};
    std::size_t count = 0;
    if (const HANDLE process = console_process_.wait_handle()) {
        handles[count++] = process;
    }
    if (steamvr_process_ && steamvr_process_->wait_handle() != nullptr) {
        handles[count++] = steamvr_process_->wait_handle();
    }
    handles[count++] = image_event_->get();

    // 没有控制台面板时一定有字幕面板，见 run()。
    auto interval = (console_ ? *console_ : *subtitles_).poll_interval();
    if (subtitles_) {
        interval = std::min(interval, subtitles_->poll_interval());
    }
    wait_for_events({handles.data(), count}, interval);
}

}  // namespace ksub
