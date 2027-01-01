// 告诉控制台组件运行得怎样。
#pragma once

#include <filesystem>
#include <string>
#include <string_view>

namespace ksub {

// 数值也是进程的退出代码。修改这里或下面的状态名时，同步修改 kanshasai_subtitle_renderer/steamvr_overlay.py。
enum class Status : int {
    ok = 0,
    invalid_arguments = 2,
    openvr_unavailable = 10,    // 不能载入 openvr_api.dll，或 SteamVR 没有运行
    webview2_unavailable = 11,  // 没有安装 WebView2 Runtime，或它没有启动
    overlay_failed = 12,        // SteamVR 不接受面板，或页面不能载入或显示
    already_running = 13,       // 另一个组件进程已经在显示面板或桌面字幕
    autolaunch_failed = 14,
};

// Status::ok 时的状态名。
inline constexpr std::string_view state_ready = "ready";      // 面板或窗口已经建立，页面已经载入
inline constexpr std::string_view state_stopped = "stopped";  // 正常退出
inline constexpr std::string_view state_autolaunch_on = "autolaunch_on";
inline constexpr std::string_view state_autolaunch_off = "autolaunch_off";

// 其他情况的状态名，就是枚举项的名字，例如 "overlay_failed"。
std::string_view state_name(Status status);

struct StatusReport {
    std::string state;
    Status status = Status::ok;
    std::string detail;  // 英文，用来排查问题
};

// 格式：{"state":"ready","code":0,"detail":""}，最后有换行。
std::string status_json(const StatusReport& report);

// 先写到旁边的临时文件，再改名覆盖 path。控制台随时会读这个文件，直接写入时它可能读到一半的内容。
// 失败时返回 false。
bool write_status_file(const std::filesystem::path& path, std::string_view json);

}  // namespace ksub
