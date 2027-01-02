// 查找其他进程，并判断它们是否已经结束。
#pragma once

#include <optional>
#include <string>
#include <string_view>

#include "common.h"
#include "core/frame_pacer.h"

namespace ksub {

// 这两个函数只读系统的进程列表，不打开目标进程，所以也能用于有反作弊的 VRChat。
std::optional<DWORD> find_process(std::wstring_view executable_name);
bool is_process(DWORD process_id, std::wstring_view executable_name);

// 控制台和 SteamVR 可能被直接关掉或崩溃，来不及通知组件，所以组件自己看着它们的进程。没有控制台，页面
// 就无法使用，组件也要退出。
class ProcessWatch {
public:
    explicit ProcessWatch(DWORD process_id);

    // 进程结束时变为有信号。没有权限打开它时为空，例如它以管理员身份运行；这时只能靠 ended() 定时查看
    // 进程列表。
    HANDLE wait_handle() const { return process_.get(); }
    bool ended(SteadyClock::time_point now);

private:
    DWORD process_id_;
    winrt::handle process_;
    std::optional<std::wstring> name_;  // 用来认出得到同一编号的新进程
    SteadyClock::time_point next_look_{};
    bool ended_ = false;
};

}  // namespace ksub
