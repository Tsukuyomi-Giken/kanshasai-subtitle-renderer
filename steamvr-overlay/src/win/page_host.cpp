#include "page_host.h"

namespace ksub {

namespace {

winrt::Windows::System::DispatcherQueueController create_dispatcher() {
    const DispatcherQueueOptions options{sizeof(DispatcherQueueOptions), DQTYPE_THREAD_CURRENT, DQTAT_COM_STA};
    winrt::Windows::System::DispatcherQueueController controller{nullptr};
    check(CreateDispatcherQueueController(options,
                                          reinterpret_cast<PDISPATCHERQUEUECONTROLLER*>(winrt::put_abi(controller))),
          Status::overlay_failed, "CreateDispatcherQueueController");
    return controller;
}

}  // namespace

Window create_window(DWORD more_extended_styles) {
    constexpr int far_away = -32000;
    Window window(CreateWindowExW(WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE | more_extended_styles, L"STATIC", L"", WS_POPUP,
                                  far_away, far_away, 1, 1, nullptr, nullptr, GetModuleHandleW(nullptr), nullptr));
    if (!window) {
        throw Failure(Status::overlay_failed, failure_text("creating a window", HRESULT_FROM_WIN32(GetLastError())));
    }
    return window;
}

PageHost::PageHost()
    : dispatcher(create_dispatcher()),
      window(create_window(0)),
      compositor(winrt::Windows::UI::Composition::Compositor()) {}

bool pump_messages() {
    MSG message{};
    while (PeekMessageW(&message, nullptr, 0, 0, PM_REMOVE)) {
        if (message.message == WM_QUIT) {
            return false;
        }
        TranslateMessage(&message);
        DispatchMessageW(&message);
    }
    return true;
}

void wait_for_events(std::span<const HANDLE> handles, SteadyClock::duration longest) {
    const auto milliseconds = std::chrono::ceil<std::chrono::milliseconds>(longest).count();
    if (MsgWaitForMultipleObjectsEx(static_cast<DWORD>(handles.size()), handles.data(),
                                    static_cast<DWORD>(milliseconds), QS_ALLINPUT,
                                    MWMO_INPUTAVAILABLE) == WAIT_FAILED) {
        throw Failure(Status::overlay_failed, failure_text("waiting for events", HRESULT_FROM_WIN32(GetLastError())));
    }
}

}  // namespace ksub
