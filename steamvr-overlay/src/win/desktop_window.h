// 盖在 VRChat 窗口上、显示页面的透明窗口。
#pragma once

#include "common.h"

#include <winrt/Windows.UI.Composition.Desktop.h>
#include <winrt/Windows.UI.Composition.h>

#include <optional>

#include "core/desktop_overlay.h"
#include "page_host.h"

namespace ksub {

// 它是组件自己的独立窗口，和 VRChat 窗口没有父子或从属关系：VRChat 有反作弊，不能去改动它的窗口。
class DesktopWindow {
public:
    // 开始时隐藏。出错时抛出 Failure(overlay_failed)。
    DesktopWindow(const winrt::Windows::UI::Composition::Compositor& compositor,
                  const winrt::Windows::UI::Composition::Visual& content);

    // 盖住 area，并排在 VRChat 窗口的正上方。没有 area 时隐藏。
    void update(HWND game, const std::optional<ScreenArea>& area);

private:
    // 有窗口挡在 VRChat 前面，字幕却不能排到它下面时，返回 false。
    bool put_above(HWND game, const ScreenArea& area) const;

    Window window_;
    winrt::Windows::UI::Composition::Desktop::DesktopWindowTarget target_{nullptr};
};

}  // namespace ksub
