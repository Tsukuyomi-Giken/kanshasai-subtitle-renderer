#include "status_report.h"

#include <chrono>
#include <exception>
#include <fstream>
#include <random>
#include <system_error>
#include <thread>

#include "page_messages.h"

namespace ksub {

namespace {

bool write_file(const std::filesystem::path& path, std::string_view content) {
    std::ofstream file(path, std::ios::binary | std::ios::trunc);
    file.write(content.data(), static_cast<std::streamsize>(content.size()));
    file.close();
    return file.good();
}

// 控制台正在读状态文件时，Windows 不允许替换它。读取很快就结束，所以稍等再试。
bool replace_file(const std::filesystem::path& source, const std::filesystem::path& target) {
    for (int attempt = 0; attempt < 10; ++attempt) {
        std::error_code error;
        std::filesystem::rename(source, target, error);
        if (!error) {
            return true;
        }
        std::this_thread::sleep_for(std::chrono::milliseconds(10));
    }
    return false;
}

}  // namespace

std::string_view state_name(Status status) {
    switch (status) {
        case Status::ok: return "ok";
        case Status::invalid_arguments: return "invalid_arguments";
        case Status::openvr_unavailable: return "openvr_unavailable";
        case Status::webview2_unavailable: return "webview2_unavailable";
        case Status::overlay_failed: return "overlay_failed";
        case Status::already_running: return "already_running";
        case Status::autolaunch_failed: return "autolaunch_failed";
    }
    return "unknown";
}

std::string status_json(const StatusReport& report) {
    return "{\"state\":" + json_string(report.state) +
           ",\"code\":" + std::to_string(static_cast<int>(report.status)) +
           ",\"detail\":" + json_string(report.detail) + "}\n";
}

bool write_status_file(const std::filesystem::path& path, std::string_view json) {
    try {
        // 每次用不同的临时文件名，两个组件进程就不会写进同一个文件。
        std::filesystem::path temporary = path;
        temporary += "." + std::to_string(std::random_device{}()) + ".tmp";
        if (write_file(temporary, json) && replace_file(temporary, path)) {
            return true;
        }
        std::error_code ignored;
        std::filesystem::remove(temporary, ignored);
        return false;
    } catch (const std::exception&) {
        return false;
    }
}

}  // namespace ksub
