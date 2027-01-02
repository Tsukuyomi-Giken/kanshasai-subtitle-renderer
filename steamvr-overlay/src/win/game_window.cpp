#include "game_window.h"

#include <dwmapi.h>

#include "process_watch.h"

namespace ksub {

namespace {

// 都是经验值。
constexpr SteadyClock::duration look_interval = std::chrono::seconds(2);
constexpr SteadyClock::duration poll_with_window = std::chrono::milliseconds(100);
constexpr SteadyClock::duration poll_without_window = std::chrono::milliseconds(500);

DWORD process_of(HWND window) {
    DWORD process = 0;
    GetWindowThreadProcessId(window, &process);
    return process;
}

}  // namespace

bool is_cloaked(HWND window) {
    DWORD cloaked = 0;
    return SUCCEEDED(DwmGetWindowAttribute(window, DWMWA_CLOAKED, &cloaked, sizeof(cloaked))) && cloaked != 0;
}

// 事件只用来唤醒消息循环，再由它读取窗口的状态，所以回调是空的。
// 必须用 WINEVENT_OUTOFCONTEXT：事件送到本程序处理。用 INCONTEXT 会把 DLL 载入 VRChat 的进程。
GameWindow::EventHook GameWindow::listen(DWORD first_event, DWORD last_event, DWORD process, DWORD thread) {
    return EventHook(SetWinEventHook(
        first_event, last_event, nullptr, [](HWINEVENTHOOK, DWORD, HWND, LONG, LONG, DWORD, DWORD) {}, process, thread,
        WINEVENT_OUTOFCONTEXT | WINEVENT_SKIPOWNPROCESS));
}

void GameWindow::update(SteadyClock::time_point now) {
    // 窗口关闭后，它的句柄可能分给其他程序的窗口，所以要核对进程。
    if (window_ != nullptr && process_of(window_) != process_) {
        window_ = nullptr;
        window_events_ = {};
        next_look_ = now;
    }
    if (window_ != nullptr || now < next_look_) {
        return;
    }
    next_look_ = now + look_interval;
    process_running_ = find_process(program_.executable).has_value();
    if (!process_running_) {
        return;
    }
    window_ = find();
    if (window_ != nullptr) {
        const DWORD thread = GetWindowThreadProcessId(window_, &process_);
        window_events_[0] = listen(EVENT_SYSTEM_MINIMIZESTART, EVENT_SYSTEM_MINIMIZEEND, process_, thread);
        window_events_[1] = listen(EVENT_OBJECT_DESTROY, EVENT_OBJECT_UNCLOAKED, process_, thread);
    }
}

HWND GameWindow::find() const {
    HWND window = nullptr;
    while ((window = FindWindowExW(nullptr, window, program_.window_class, nullptr)) != nullptr) {
        if (is_process(process_of(window), program_.executable)) {
            return window;
        }
    }
    return nullptr;
}

GameWindowState GameWindow::state() const {
    RECT client{};
    POINT corner{};
    if (!GetClientRect(window_, &client) || !ClientToScreen(window_, &corner)) {
        return {};
    }
    return {IsWindowVisible(window_) != FALSE,
            IsIconic(window_) != FALSE,
            is_cloaked(window_),
            {static_cast<int>(corner.x), static_cast<int>(corner.y), static_cast<int>(client.right),
             static_cast<int>(client.bottom)}};
}

SteadyClock::duration GameWindow::poll_interval() const {
    return window_ != nullptr ? poll_with_window : poll_without_window;
}

}  // namespace ksub
