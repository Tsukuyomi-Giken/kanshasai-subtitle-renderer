// 跟随 VRChat 的窗口。
#pragma once

#include "common.h"

#include <array>
#include <memory>
#include <string_view>
#include <type_traits>

#include "core/desktop_overlay.h"
#include "core/frame_pacer.h"

namespace ksub {

// 作为参数传入，测试时可以换成别的窗口。
struct GameProgram {
    std::wstring_view executable;
    const wchar_t* window_class;
};

inline constexpr GameProgram vrchat{L"VRChat.exe", L"UnityWndClass"};

bool is_cloaked(HWND window);

// VRChat 有反作弊（Easy Anti-Cheat），所以这里只读取 Windows 向所有程序公开的窗口信息：不打开它的进程，
// 不读内存，不注入代码。
class GameWindow {
public:
    explicit GameWindow(const GameProgram& program) : program_(program) {}

    void update(SteadyClock::time_point now);

    // 没有找到窗口时为空。
    HWND handle() const { return window_; }
    GameWindowState state() const;

    // VRChat 是否在运行，不管有没有窗口。
    bool running() const { return window_ != nullptr || process_running_; }

    // 消息循环最多可以等多久。有些变化没有事件，例如只调整窗口的上下顺序，要靠定时查看发现。
    SteadyClock::duration poll_interval() const;

private:
    struct HookDeleter {
        void operator()(HWINEVENTHOOK hook) const { UnhookWinEvent(hook); }
    };
    using EventHook = std::unique_ptr<std::remove_pointer_t<HWINEVENTHOOK>, HookDeleter>;

    static EventHook listen(DWORD first_event, DWORD last_event, DWORD process, DWORD thread);
    HWND find() const;

    GameProgram program_;
    EventHook foreground_events_ = listen(EVENT_SYSTEM_FOREGROUND, EVENT_SYSTEM_FOREGROUND, 0, 0);
    std::array<EventHook, 2> window_events_;
    HWND window_ = nullptr;
    DWORD process_ = 0;
    bool process_running_ = false;
    SteadyClock::time_point next_look_{};
};

}  // namespace ksub
