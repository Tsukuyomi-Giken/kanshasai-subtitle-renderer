#include "desktop_window.h"

#include <dwmapi.h>
#include <windows.ui.composition.interop.h>

#include "game_window.h"

namespace ksub {

namespace {

// 查看时窗口顺序可能正在变化，限制步数，免得一直找下去。
constexpr int most_steps = 1000;

bool is_topmost(HWND window) {
    return (GetWindowLongPtrW(window, GWL_EXSTYLE) & WS_EX_TOPMOST) != 0;
}

ScreenArea to_area(const RECT& area) {
    return {static_cast<int>(area.left), static_cast<int>(area.top), static_cast<int>(area.right - area.left),
            static_cast<int>(area.bottom - area.top)};
}

ScreenArea area_of(HWND window) {
    RECT area{};
    GetWindowRect(window, &area);
    return to_area(area);
}

// GetWindowRect 包含看不见的边框。窗口在旁边的显示器上最大化时，这圈边框会伸进 VRChat 所在的显示器，
// 字幕就会误以为被挡住而隐藏。
ScreenArea seen_area_of(HWND window) {
    RECT area{};
    if (FAILED(DwmGetWindowAttribute(window, DWMWA_EXTENDED_FRAME_BOUNDS, &area, sizeof(area)))) {
        return area_of(window);
    }
    return to_area(area);
}

}  // namespace

DesktopWindow::DesktopWindow(const winrt::Windows::UI::Composition::Compositor& compositor,
                             const winrt::Windows::UI::Composition::Visual& content)
    // LAYERED 和 TRANSPARENT 要一起用，鼠标才会穿到其他程序的窗口。NOREDIRECTIONBITMAP 去掉窗口自己的
    // 不透明底色。
    : window_(create_window(WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_NOREDIRECTIONBITMAP)) {
    namespace desktop = ABI::Windows::UI::Composition::Desktop;
    try {
        // LAYERED 窗口设置不透明度之前不会显示。
        winrt::check_bool(SetLayeredWindowAttributes(window_.get(), 0, 255, LWA_ALPHA));
        winrt::check_hresult(compositor.as<desktop::ICompositorDesktopInterop>()->CreateDesktopWindowTarget(
            window_.get(), FALSE, reinterpret_cast<desktop::IDesktopWindowTarget**>(winrt::put_abi(target_))));
        target_.Root(content);
    } catch (const winrt::hresult_error&) {
        throw Failure(Status::overlay_failed, "creating the subtitle window failed: " + current_exception_text());
    }
}

void DesktopWindow::update(HWND game, const std::optional<ScreenArea>& area) {
    const HWND window = window_.get();
    const bool shown = IsWindowVisible(window) != FALSE;
    if (!area || !put_above(game, *area)) {
        if (shown) {
            ShowWindow(window, SW_HIDE);
        }
        return;
    }
    // 和窗口的实际位置比较，不和上次设置的位置比较：拔掉显示器等情况下，Windows 会自己移动窗口。
    if (!shown || area_of(window) != *area) {
        SetWindowPos(window, nullptr, area->left, area->top, area->width, area->height,
                     SWP_NOACTIVATE | SWP_NOOWNERZORDER | SWP_NOZORDER | SWP_SHOWWINDOW);
    }
}

bool DesktopWindow::put_above(HWND game, const ScreenArea& area) const {
    const HWND window = window_.get();
    const auto insert_after = [&](HWND position) {
        return SetWindowPos(window, position, 0, 0, 0, 0,
                            SWP_NOACTIVATE | SWP_NOMOVE | SWP_NOOWNERZORDER | SWP_NOSIZE) != FALSE;
    };
    HWND above = GetWindow(game, GW_HWNDPREV);
    bool refused = false;
    for (int steps = 0; steps < most_steps; ++steps) {
        const WindowAbove kind = above == nullptr     ? WindowAbove::none
                                 : above == window    ? WindowAbove::subtitles
                                 : is_topmost(above) ? WindowAbove::topmost
                                                      : WindowAbove::normal;
        switch (order_step(kind, refused, is_topmost(game), is_topmost(window))) {
            case OrderStep::done:
                return true;
            case OrderStep::below_window:
                if (insert_after(above)) {
                    return true;
                }
                refused = true;  // 那个窗口的程序权限更高，例如以管理员身份运行
                break;
            case OrderStep::next_window:
                // 它挡住了 VRChat，字幕却会浮在它上面，所以先隐藏字幕。看不见或没有重叠的窗口可以跳过。
                if (IsWindowVisible(above) && !is_cloaked(above) && overlap(seen_area_of(above), area)) {
                    return false;
                }
                above = GetWindow(above, GW_HWNDPREV);
                refused = false;
                break;
            case OrderStep::top:
                return insert_after(HWND_TOP);
            case OrderStep::not_topmost:
                return insert_after(HWND_NOTOPMOST);
            case OrderStep::topmost:
                return insert_after(HWND_TOPMOST);
        }
    }
    return false;
}

}  // namespace ksub
