// 用 WebView2 显示的页面。它画在一个 composition visual 上，而不是普通窗口里：头显要截取它的画面，桌面
// 字幕要透明，都用同一种方式。
#pragma once

#include "common.h"

#include <WebView2.h>
#include <winrt/Windows.UI.Composition.h>

#include <functional>
#include <memory>
#include <optional>
#include <string>

#include "core/frame_pacer.h"
#include "core/input_mapper.h"
#include "core/overlay_layout.h"
#include "core/page_messages.h"
#include "core/retry_delay.h"
#include "page_host.h"

namespace ksub {

struct PageSettings {
    std::string url;  // 页面不能离开这个地址所在的来源
    PageLayout layout;
    bool transparent = false;
    // 接收输入框的焦点消息。没有设置时，页面不能发送任何消息。
    std::function<void(const PageMessage&)> on_message;
};

// 只能在创建它的线程里使用，这个线程要运行消息循环。
class WebSurface {
public:
    // 立即开始载入。
    WebSurface(const PageHost& host, PageSettings settings);
    ~WebSurface();
    WebSurface(const WebSurface&) = delete;
    WebSurface& operator=(const WebSurface&) = delete;

    // 每轮调用一次，到了时间就重试。第一次载入前，WebView2 或页面太久没有准备好时抛出 Failure，让控制台
    // 知道。载入过一次后，出错只会重试。
    void update(SteadyClock::time_point now);

    bool loaded() const { return loaded_; }

    // 隐藏的页面不绘制。
    void set_visible(bool visible);

    void set_layout(const PageLayout& layout);

    // 显示页面的 visual，和 layout 一样大。浏览器重新启动后仍是同一个，使用它的窗口或截取不用重建。
    const winrt::Windows::UI::Composition::ContainerVisual& visual() const { return visual_; }

    void send(const PointerEvent& event);
    void send(const DevToolsCall& call);

private:
    enum class Retry { none, load, restart };

    void start();
    void close() noexcept;
    void create_controller(ICoreWebView2Environment* environment);
    void set_up(ICoreWebView2CompositionController* controller);
    void restrict_page();
    void watch_page();
    void attach_visual();
    void apply_layout();
    void load();
    void retry(Retry kind);
    void start_failed(Status status, const std::string& detail);
    void apply_visibility();

    const PageHost& host_;
    PageSettings settings_;
    winrt::Windows::UI::Composition::ContainerVisual visual_{nullptr};

    // 建立页面的回调只持有弱引用。重新启动后，上一次启动迟到的回调就什么也不做。
    std::shared_ptr<int> current_start_;
    winrt::com_ptr<ICoreWebView2CompositionController> composition_;
    winrt::com_ptr<ICoreWebView2Controller3> controller_;
    winrt::com_ptr<ICoreWebView2> webview_;

    std::optional<Failure> failure_;
    UINT64 refused_navigation_ = 0;
    Retry retry_ = Retry::none;
    SteadyClock::time_point retry_at_{};
    RetryDelay retry_delay_;
    const SteadyClock::time_point created_ = SteadyClock::now();
    SteadyClock::time_point started_{};  // 浏览器这一次启动的时间
    bool loaded_ = false;
    bool visible_ = false;
};

}  // namespace ksub
