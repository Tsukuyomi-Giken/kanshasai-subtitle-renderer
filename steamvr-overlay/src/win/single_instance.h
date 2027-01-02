// 同一个用户会话里，同一用途的组件只运行一个。否则会有两层重叠的字幕，或抢占同一个 SteamVR 面板。
#pragma once

#include "common.h"

namespace ksub {

class SingleInstance {
public:
    // 另一个进程一直占用 name 时，抛出 Failure(already_running)。
    explicit SingleInstance(const wchar_t* name) : mutex_(CreateMutexW(nullptr, FALSE, name)) {
        if (!mutex_) {
            // 以管理员身份运行的组件占用着它，本进程没有权限打开。
            const DWORD error = GetLastError();
            throw Failure(error == ERROR_ACCESS_DENIED ? Status::already_running : Status::overlay_failed,
                          failure_text("CreateMutexW", HRESULT_FROM_WIN32(error)));
        }
        // 控制台重新启动时，上一个组件可能还没有退完，稍等一下。
        const DWORD result = WaitForSingleObject(mutex_.get(), 2000);
        if (result != WAIT_OBJECT_0 && result != WAIT_ABANDONED) {
            throw Failure(Status::already_running, "another overlay process is running");
        }
    }
    ~SingleInstance() { ReleaseMutex(mutex_.get()); }
    SingleInstance(const SingleInstance&) = delete;
    SingleInstance& operator=(const SingleInstance&) = delete;

private:
    winrt::handle mutex_;
};

}  // namespace ksub
