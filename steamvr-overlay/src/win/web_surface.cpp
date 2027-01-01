#include "web_surface.h"

#include <shlobj_core.h>
#include <wrl.h>

#include <algorithm>
#include <utility>

#include "core/options.h"

namespace ksub {

namespace {

using Microsoft::WRL::Callback;

// 控制台靠它认出组件的请求，和 steamvr_overlay.py 的 OVERLAY_USER_AGENT 一起改。
constexpr std::wstring_view user_agent_suffix = L" Kanshasai-Subtitle-Renderer-Overlay";
// 两个时间限制。没有它们，WebView2 或页面一直没有回应时，控制台得不到结果，也就不会重试。
constexpr SteadyClock::duration longest_start = std::chrono::seconds(60);
// 从开始到第一次成功载入页面。经验值，要宽松一些，因为控制台可能还在启动。
constexpr SteadyClock::duration longest_first_load = std::chrono::minutes(2);

void require(HRESULT result, std::string_view step) {
    check(result, Status::webview2_unavailable, step);
}

// WebView2 分配、由调用者释放的字符串。
class CoString {
public:
    CoString() = default;
    ~CoString() { CoTaskMemFree(text_); }
    CoString(const CoString&) = delete;
    CoString& operator=(const CoString&) = delete;

    LPWSTR* put() { return &text_; }
    std::wstring_view view() const { return text_ == nullptr ? std::wstring_view() : std::wstring_view(text_); }

private:
    LPWSTR text_ = nullptr;
};

std::filesystem::path user_data_folder() {
    CoString folder;
    require(SHGetKnownFolderPath(FOLDERID_LocalAppData, KF_FLAG_DEFAULT, nullptr, folder.put()),
            "finding the local application data folder");
    const std::filesystem::path path =
        std::filesystem::path(folder.view()) / L"Kanshasai-Subtitle-Renderer" / L"overlay-webview";
    std::error_code error;
    std::filesystem::create_directories(path, error);
    if (error) {
        throw Failure(Status::webview2_unavailable, "creating the browser data folder failed: " + error.message());
    }
    return path;
}

COREWEBVIEW2_MOUSE_EVENT_KIND mouse_event_kind(const PointerEvent& event) {
    const bool down = event.kind == PointerKind::button_down;
    switch (event.kind) {
        case PointerKind::leave:
            return COREWEBVIEW2_MOUSE_EVENT_KIND_LEAVE;
        case PointerKind::wheel:
            return COREWEBVIEW2_MOUSE_EVENT_KIND_WHEEL;
        case PointerKind::horizontal_wheel:
            return COREWEBVIEW2_MOUSE_EVENT_KIND_HORIZONTAL_WHEEL;
        case PointerKind::button_down:
        case PointerKind::button_up:
            switch (event.button) {
                case PointerButton::left:
                    return down ? COREWEBVIEW2_MOUSE_EVENT_KIND_LEFT_BUTTON_DOWN
                                : COREWEBVIEW2_MOUSE_EVENT_KIND_LEFT_BUTTON_UP;
                case PointerButton::right:
                    return down ? COREWEBVIEW2_MOUSE_EVENT_KIND_RIGHT_BUTTON_DOWN
                                : COREWEBVIEW2_MOUSE_EVENT_KIND_RIGHT_BUTTON_UP;
                case PointerButton::middle:
                    return down ? COREWEBVIEW2_MOUSE_EVENT_KIND_MIDDLE_BUTTON_DOWN
                                : COREWEBVIEW2_MOUSE_EVENT_KIND_MIDDLE_BUTTON_UP;
                case PointerButton::none:
                    break;
            }
            break;
        case PointerKind::move:
            break;
    }
    return COREWEBVIEW2_MOUSE_EVENT_KIND_MOVE;
}

COREWEBVIEW2_MOUSE_EVENT_VIRTUAL_KEYS held_buttons(const PointerEvent& event) {
    int keys = COREWEBVIEW2_MOUSE_EVENT_VIRTUAL_KEYS_NONE;
    if (event.left_held) {
        keys |= COREWEBVIEW2_MOUSE_EVENT_VIRTUAL_KEYS_LEFT_BUTTON;
    }
    if (event.right_held) {
        keys |= COREWEBVIEW2_MOUSE_EVENT_VIRTUAL_KEYS_RIGHT_BUTTON;
    }
    if (event.middle_held) {
        keys |= COREWEBVIEW2_MOUSE_EVENT_VIRTUAL_KEYS_MIDDLE_BUTTON;
    }
    return static_cast<COREWEBVIEW2_MOUSE_EVENT_VIRTUAL_KEYS>(keys);
}

}  // namespace

WebSurface::WebSurface(const PageHost& host, PageSettings settings)
    : host_(host),
      settings_(std::move(settings)),
      visual_(host.compositor.CreateContainerVisual()) {
    apply_layout();
    start();
}

WebSurface::~WebSurface() {
    close();
}

void WebSurface::update(SteadyClock::time_point now) {
    if (!webview_ && retry_ == Retry::none && now - started_ > longest_start) {
        start_failed(Status::webview2_unavailable, "WebView2 did not start in time");
    }
    if (!loaded_ && !failure_ && now - created_ > longest_first_load) {
        start_failed(Status::overlay_failed, "the page did not load in time");
    }
    if (failure_) {
        throw Failure(*failure_);
    }
    if (retry_ == Retry::none || now < retry_at_) {
        return;
    }
    if (std::exchange(retry_, Retry::none) == Retry::restart) {
        start();
    } else {
        load();
    }
}

void WebSurface::set_visible(bool visible) {
    visible_ = visible;
    if (webview_) {
        apply_visibility();
    }
}

void WebSurface::set_layout(const PageLayout& layout) {
    settings_.layout = layout;
    // 浏览器正在重新启动时会失败，没有关系：set_up() 会再设置一次。
    guarded([&] { apply_layout(); });
}

void WebSurface::start() {
    close();
    started_ = SteadyClock::now();
    std::filesystem::path folder;
    try {
        folder = user_data_folder();
    } catch (const Failure& failure) {
        start_failed(failure.status(), failure.what());
        return;
    }
    current_start_ = std::make_shared<int>();
    // 文件夹和选项相同的页面共用一个浏览器进程，控制台和字幕不用各开一个。
    const HRESULT result = CreateCoreWebView2EnvironmentWithOptions(
        nullptr, folder.c_str(), nullptr,
        Callback<ICoreWebView2CreateCoreWebView2EnvironmentCompletedHandler>(
            [this, current = std::weak_ptr<int>(current_start_)](HRESULT error,
                                                               ICoreWebView2Environment* environment) -> HRESULT {
                if (current.expired()) {
                    return S_OK;
                }
                return guarded([&] {
                    if (FAILED(error) || environment == nullptr) {
                        start_failed(Status::webview2_unavailable, failure_text("starting WebView2", error));
                        return;
                    }
                    create_controller(environment);
                });
            })
            .Get());
    if (FAILED(result)) {
        start_failed(Status::webview2_unavailable, failure_text("starting WebView2", result));
    }
}

void WebSurface::close() noexcept {
    current_start_.reset();
    if (controller_) {
        controller_->Close();
    }
    webview_ = nullptr;
    controller_ = nullptr;
    composition_ = nullptr;
}

void WebSurface::create_controller(ICoreWebView2Environment* environment) {
    winrt::com_ptr<ICoreWebView2Environment3> environment3;
    require(environment->QueryInterface(IID_PPV_ARGS(environment3.put())), "ICoreWebView2Environment3");
    const HRESULT result = environment3->CreateCoreWebView2CompositionController(
        host_.window.get(), Callback<ICoreWebView2CreateCoreWebView2CompositionControllerCompletedHandler>(
                   [this, current = std::weak_ptr<int>(current_start_)](
                       HRESULT error, ICoreWebView2CompositionController* controller) -> HRESULT {
                       if (current.expired()) {
                           return S_OK;
                       }
                       return guarded([&] {
                           if (FAILED(error) || controller == nullptr) {
                               start_failed(Status::webview2_unavailable, failure_text("creating the page", error));
                               return;
                           }
                           try {
                               set_up(controller);
                           } catch (const Failure& failure) {
                               start_failed(failure.status(), failure.what());
                           } catch (...) {
                               start_failed(Status::webview2_unavailable, current_exception_text());
                           }
                       });
                   })
                   .Get());
    if (FAILED(result)) {
        start_failed(Status::webview2_unavailable, failure_text("creating the page", result));
    }
}

void WebSurface::set_up(ICoreWebView2CompositionController* controller) {
    composition_.copy_from(controller);
    require(composition_->QueryInterface(IID_PPV_ARGS(controller_.put())), "ICoreWebView2Controller3");
    require(controller_->get_CoreWebView2(webview_.put()), "get_CoreWebView2");

    // 大小以像素为单位，由 layout 决定，不跟随显示器的缩放比例。
    require(controller_->put_ShouldDetectMonitorScaleChanges(FALSE), "put_ShouldDetectMonitorScaleChanges");
    require(controller_->put_BoundsMode(COREWEBVIEW2_BOUNDS_MODE_USE_RAW_PIXELS), "put_BoundsMode");
    apply_layout();
    if (settings_.transparent) {
        require(controller_->put_DefaultBackgroundColor(COREWEBVIEW2_COLOR{0, 0, 0, 0}), "put_DefaultBackgroundColor");
    }

    restrict_page();
    watch_page();
    attach_visual();
    apply_visibility();

    if (!settings_.on_message) {
        load();
        return;
    }
    require(webview_->AddScriptToExecuteOnDocumentCreated(
                to_wide(focus_script()).c_str(),
                Callback<ICoreWebView2AddScriptToExecuteOnDocumentCreatedCompletedHandler>(
                    [this, current = std::weak_ptr<int>(current_start_)](HRESULT error, LPCWSTR) -> HRESULT {
                        if (current.expired()) {
                            return S_OK;
                        }
                        return guarded([&] {
                            if (FAILED(error)) {
                                log_debug(failure_text("adding the keyboard script", error));
                            }
                            load();
                        });
                    })
                    .Get()),
            "AddScriptToExecuteOnDocumentCreated");
}

void WebSurface::restrict_page() {
    winrt::com_ptr<ICoreWebView2Settings> settings;
    require(webview_->get_Settings(settings.put()), "get_Settings");
    winrt::com_ptr<ICoreWebView2Settings4> settings4;
    require(settings->QueryInterface(IID_PPV_ARGS(settings4.put())), "ICoreWebView2Settings4");

    require(settings4->put_AreDevToolsEnabled(FALSE), "put_AreDevToolsEnabled");
    require(settings4->put_AreDefaultContextMenusEnabled(FALSE), "put_AreDefaultContextMenusEnabled");
    require(settings4->put_AreHostObjectsAllowed(FALSE), "put_AreHostObjectsAllowed");
    require(settings4->put_IsWebMessageEnabled(settings_.on_message ? TRUE : FALSE), "put_IsWebMessageEnabled");
    require(settings4->put_IsStatusBarEnabled(FALSE), "put_IsStatusBarEnabled");
    require(settings4->put_IsZoomControlEnabled(FALSE), "put_IsZoomControlEnabled");
    // 页面崩溃或载入失败时，Edge 自带的错误页不透明，会盖住整个 VRChat 窗口，直到重试成功。
    require(settings4->put_IsBuiltInErrorPageEnabled(FALSE), "put_IsBuiltInErrorPageEnabled");
    // 脚本的对话框会另开窗口，在头显里看不到，也没法回答。
    require(settings4->put_AreDefaultScriptDialogsEnabled(FALSE), "put_AreDefaultScriptDialogsEnabled");
    require(settings4->put_AreBrowserAcceleratorKeysEnabled(FALSE), "put_AreBrowserAcceleratorKeysEnabled");
    require(settings4->put_IsPasswordAutosaveEnabled(FALSE), "put_IsPasswordAutosaveEnabled");
    require(settings4->put_IsGeneralAutofillEnabled(FALSE), "put_IsGeneralAutofillEnabled");

    CoString user_agent;
    require(settings4->get_UserAgent(user_agent.put()), "get_UserAgent");
    const std::wstring extended = std::wstring(user_agent.view()).append(user_agent_suffix);
    require(settings4->put_UserAgent(extended.c_str()), "put_UserAgent");
}

// 这些回调在 controller 关闭时停止，不用单独取消。
void WebSurface::watch_page() {
    EventRegistrationToken token{};

    const auto refuse_other_origins = Callback<ICoreWebView2NavigationStartingEventHandler>(
        [this](ICoreWebView2*, ICoreWebView2NavigationStartingEventArgs* args) -> HRESULT {
            return guarded([&] {
                CoString uri;
                require(args->get_Uri(uri.put()), "get_Uri");
                if (!same_origin(settings_.url, to_utf8(uri.view()))) {
                    require(args->put_Cancel(TRUE), "put_Cancel");
                    require(args->get_NavigationId(&refused_navigation_), "get_NavigationId");
                }
            });
        });
    require(webview_->add_NavigationStarting(refuse_other_origins.Get(), &token), "add_NavigationStarting");
    require(webview_->add_FrameNavigationStarting(refuse_other_origins.Get(), &token), "add_FrameNavigationStarting");

    require(webview_->add_NavigationCompleted(
                Callback<ICoreWebView2NavigationCompletedEventHandler>(
                    [this](ICoreWebView2*, ICoreWebView2NavigationCompletedEventArgs* args) -> HRESULT {
                        return guarded([&] {
                            BOOL success = FALSE;
                            require(args->get_IsSuccess(&success), "get_IsSuccess");
                            if (success) {
                                loaded_ = true;
                                retry_ = Retry::none;
                                retry_delay_.reset();
                                apply_visibility();
                                return;
                            }
                            UINT64 navigation = 0;
                            COREWEBVIEW2_WEB_ERROR_STATUS error = COREWEBVIEW2_WEB_ERROR_STATUS_UNKNOWN;
                            require(args->get_NavigationId(&navigation), "get_NavigationId");
                            require(args->get_WebErrorStatus(&error), "get_WebErrorStatus");
                            // 这两种情况不用重试：离开控制台的跳转被拒绝，页面还在；或已经有新的跳转。
                            if (navigation == refused_navigation_ ||
                                error == COREWEBVIEW2_WEB_ERROR_STATUS_OPERATION_CANCELED) {
                                return;
                            }
                            log_debug("loading the page failed: web error " + std::to_string(static_cast<int>(error)));
                            retry(Retry::load);
                        });
                    })
                    .Get(),
                &token),
            "add_NavigationCompleted");

    require(webview_->add_ProcessFailed(
                Callback<ICoreWebView2ProcessFailedEventHandler>(
                    [this](ICoreWebView2*, ICoreWebView2ProcessFailedEventArgs* args) -> HRESULT {
                        return guarded([&] {
                            COREWEBVIEW2_PROCESS_FAILED_KIND kind{};
                            require(args->get_ProcessFailedKind(&kind), "get_ProcessFailedKind");
                            log_debug("a browser process failed: kind " + std::to_string(static_cast<int>(kind)));
                            if (kind == COREWEBVIEW2_PROCESS_FAILED_KIND_BROWSER_PROCESS_EXITED) {
                                retry(Retry::restart);
                            } else if (kind == COREWEBVIEW2_PROCESS_FAILED_KIND_RENDER_PROCESS_EXITED ||
                                       kind == COREWEBVIEW2_PROCESS_FAILED_KIND_RENDER_PROCESS_UNRESPONSIVE) {
                                retry(Retry::load);
                            }
                            // 其他进程由 WebView2 自己重新启动。
                        });
                    })
                    .Get(),
                &token),
            "add_ProcessFailed");

    require(webview_->add_NewWindowRequested(
                Callback<ICoreWebView2NewWindowRequestedEventHandler>(
                    [](ICoreWebView2*, ICoreWebView2NewWindowRequestedEventArgs* args) -> HRESULT {
                        return args->put_Handled(TRUE);  // 标记为已处理但不给窗口，就什么也不会打开
                    })
                    .Get(),
                &token),
            "add_NewWindowRequested");

    require(webview_->add_PermissionRequested(
                Callback<ICoreWebView2PermissionRequestedEventHandler>(
                    [](ICoreWebView2*, ICoreWebView2PermissionRequestedEventArgs* args) -> HRESULT {
                        return args->put_State(COREWEBVIEW2_PERMISSION_STATE_DENY);
                    })
                    .Get(),
                &token),
            "add_PermissionRequested");

    winrt::com_ptr<ICoreWebView2_4> webview4;
    require(webview_->QueryInterface(IID_PPV_ARGS(webview4.put())), "ICoreWebView2_4");
    require(webview4->add_DownloadStarting(
                Callback<ICoreWebView2DownloadStartingEventHandler>(
                    [](ICoreWebView2*, ICoreWebView2DownloadStartingEventArgs* args) -> HRESULT {
                        args->put_Handled(TRUE);  // 不显示下载窗口
                        return args->put_Cancel(TRUE);
                    })
                    .Get(),
                &token),
            "add_DownloadStarting");

    if (!settings_.on_message) {
        return;
    }
    require(webview_->add_WebMessageReceived(
                Callback<ICoreWebView2WebMessageReceivedEventHandler>(
                    [this](ICoreWebView2*, ICoreWebView2WebMessageReceivedEventArgs* args) -> HRESULT {
                        return guarded([&] {
                            CoString source;
                            CoString text;
                            require(args->get_Source(source.put()), "get_Source");
                            // 只接受控制台页面发出的字符串。focus_script() 只发送字符串，其他类型会读取失败。
                            if (!same_origin(settings_.url, to_utf8(source.view())) ||
                                FAILED(args->TryGetWebMessageAsString(text.put()))) {
                                return;
                            }
                            if (const auto message = parse_page_message(to_utf8(text.view()))) {
                                settings_.on_message(*message);
                            }
                        });
                    })
                    .Get(),
                &token),
            "add_WebMessageReceived");
}

void WebSurface::attach_visual() {
    try {
        // WebView2 会改动交给它的 visual，所以在 visual_ 里单独放一个给它用。
        const auto page = host_.compositor.CreateContainerVisual();
        page.RelativeSizeAdjustment({1.0F, 1.0F});
        visual_.Children().RemoveAll();
        visual_.Children().InsertAtTop(page);
        winrt::check_hresult(composition_->put_RootVisualTarget(page.as<::IUnknown>().get()));
    } catch (const winrt::hresult_error&) {
        throw Failure(Status::overlay_failed, "showing the page failed: " + current_exception_text());
    }
}

void WebSurface::apply_layout() {
    const SurfaceSize size = settings_.layout.surface();
    visual_.Size({static_cast<float>(size.width), static_cast<float>(size.height)});
    if (controller_) {
        require(controller_->put_RasterizationScale(settings_.layout.scale), "put_RasterizationScale");
        require(controller_->put_Bounds(RECT{0, 0, size.width, size.height}), "put_Bounds");
    }
}

void WebSurface::load() {
    if (!webview_ || FAILED(webview_->Navigate(to_wide(settings_.url).c_str()))) {
        retry(Retry::restart);
    }
}

void WebSurface::retry(Retry kind) {
    if (retry_ == Retry::none) {
        retry_at_ = SteadyClock::now() + retry_delay_.next();
    }
    retry_ = std::max(retry_, kind);
}

void WebSurface::start_failed(Status status, const std::string& detail) {
    log_debug(detail);
    if (loaded_) {
        retry(Retry::restart);
    } else {
        failure_.emplace(status, detail);
    }
}

void WebSurface::apply_visibility() {
    if (!visible_) {
        // 让输入框失去焦点，否则下次打开面板时，键盘会立即弹出来。
        webview_->ExecuteScript(L"document.activeElement?.blur()", nullptr);
    }
    controller_->put_IsVisible(visible_ ? TRUE : FALSE);
    // 没有窗口得到键盘焦点，打开这项后页面才显示光标和焦点样式。它也会让页面一直绘制，所以面板关闭时
    // 要关掉。
    send(DevToolsCall{"Emulation.setFocusEmulationEnabled", visible_ ? R"({"enabled":true})" : R"({"enabled":false})"});
}

void WebSurface::send(const PointerEvent& event) {
    if (!composition_) {
        return;
    }
    const POINT point = event.kind == PointerKind::leave ? POINT{} : POINT{event.x, event.y};
    composition_->SendMouseInput(mouse_event_kind(event), held_buttons(event), static_cast<UINT32>(event.wheel_delta),
                                 point);
}

void WebSurface::send(const DevToolsCall& call) {
    if (webview_) {
        webview_->CallDevToolsProtocolMethod(to_wide(call.method).c_str(), to_wide(call.parameters_json).c_str(), nullptr);
    }
}

}  // namespace ksub
