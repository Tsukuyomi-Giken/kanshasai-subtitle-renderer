// kanshasai-subtitle-renderer-steamvr-overlay.exe 的启动参数。
#pragma once

#include <cstdint>
#include <filesystem>
#include <optional>
#include <string>
#include <string_view>
#include <vector>

namespace ksub {

enum class Command {
    run,                 // 连接 SteamVR：在面板里显示控制台，在视野里显示字幕
    desktop,             // --desktop：在 VRChat 窗口上显示字幕
    autolaunch_enable,   // --autolaunch on
    autolaunch_disable,  // --autolaunch off
    autolaunch_query,    // --autolaunch query
};

struct Options {
    Command command = Command::run;
    std::string url;                    // --url：控制台页面。run 时不写就没有面板，只显示字幕
    std::string subtitles_url;          // --subtitles-url：透明的字幕页面，desktop 和没有 --url 时必填
    std::filesystem::path icon;         // --icon：PNG 图标的绝对路径，有 --url 时必填
    std::filesystem::path manifest;     // --manifest：.vrmanifest 的绝对路径，autolaunch 必填
    std::filesystem::path status_file;  // --status-file：可选，见 status_report.h
    std::uint32_t parent_pid = 0;       // --parent-pid：控制台的进程编号，run 和 desktop 必填
};

struct ParseResult {
    std::optional<Options> options;
    std::string error;  // 英文，写入调试输出；成功时为空
};

// 参数是 UTF-8，不含程序名。"--name value" 和 "--name=value" 都可以，--desktop 没有值。
// 未知、重复或空的参数都算错误。
ParseResult parse_options(const std::vector<std::string>& arguments);

// 只接受 http://localhost、http://127.0.0.1 和 http://[::1]，可以带端口和路径。页面都由本机的控制台
// 提供；放行其他地址，外部网页就能显示在面板或 VRChat 窗口上。
bool is_loopback_url(std::string_view url);

// 协议、主机和端口都相同。页面只能停留在控制台里，就靠它判断。
bool same_origin(std::string_view left, std::string_view right);

}  // namespace ksub
