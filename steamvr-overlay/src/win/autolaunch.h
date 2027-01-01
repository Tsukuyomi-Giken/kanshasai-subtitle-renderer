// “随 SteamVR 自动启动 Kanshasai Subtitles”。这个设置由 SteamVR 保存。
#pragma once

#include <filesystem>

#include "core/options.h"
#include "core/status_report.h"

namespace ksub {

// 执行一个 autolaunch 命令。只在 SteamVR 运行时有效，否则抛出 Failure，不会把 SteamVR 启动起来。
StatusReport run_autolaunch(Command command, const std::filesystem::path& manifest);

}  // namespace ksub
