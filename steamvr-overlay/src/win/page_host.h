// 显示页面的线程需要的东西，和这个线程的消息循环。
#pragma once

#include "common.h"

#include <DispatcherQueue.h>
#include <winrt/Windows.System.h>
#include <winrt/Windows.UI.Composition.h>

#include <memory>
#include <span>
#include <type_traits>

#include "core/frame_pacer.h"

namespace ksub {

struct WindowDeleter {
    void operator()(HWND window) const { DestroyWindow(window); }
};
using Window = std::unique_ptr<std::remove_pointer_t<HWND>, WindowDeleter>;

// 一个像素大的无边框窗口，在所有显示器之外，还没有显示。NOACTIVATE 让它不得到焦点，不会打断游戏的
// 操作；TOOLWINDOW 让它不出现在任务栏和 Alt+Tab 里。
Window create_window(DWORD more_extended_styles);

struct PageHost {
    PageHost();

    // Composition 要求所在线程有 dispatcher queue，它由消息循环驱动。
    winrt::Windows::System::DispatcherQueueController dispatcher{nullptr};
    // 从不显示。WebView2 会在同一位置放一个和页面一样大的窗口，它看不见却会接住鼠标。所以两个窗口都要
    // 放在所有显示器之外，否则桌面上会有一块点不动的地方。
    Window window;
    winrt::Windows::UI::Composition::Compositor compositor{nullptr};
};

// 收到 WM_QUIT 后返回 false。
bool pump_messages();

// 有消息、有句柄变为有信号，或时间到了就返回。不说明是哪一个，调用者每轮都检查全部状态。
void wait_for_events(std::span<const HANDLE> handles, SteadyClock::duration longest);

}  // namespace ksub
