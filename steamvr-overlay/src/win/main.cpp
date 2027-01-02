// kanshasai-subtitle-renderer-steamvr-overlay.exe 的入口。它是控制台和 VRChat 之外的独立进程，
// 浏览器或 SteamVR 在这里出错时，控制台和游戏照常运行。
#include "common.h"

#include <shellapi.h>

#include <chrono>
#include <memory>
#include <string>
#include <thread>
#include <utility>
#include <vector>

#include "app.h"
#include "autolaunch.h"
#include "core/options.h"
#include "core/status_report.h"
#include "desktop_app.h"
#include "single_instance.h"

namespace {

using ksub::Status;
using ksub::StatusReport;

// 和 steamvr_overlay.py 的 AUTOLAUNCH_TIMEOUT 相同，要一起改。控制台不再等待后，程序也不该继续运行。
constexpr std::chrono::seconds longest_autolaunch{10};

struct LocalDeleter {
    void operator()(LPWSTR* memory) const { LocalFree(memory); }
};

// UTF-8 的启动参数，不含程序名。
std::vector<std::string> command_line_arguments() {
    int count = 0;
    const std::unique_ptr<LPWSTR, LocalDeleter> arguments(CommandLineToArgvW(GetCommandLineW(), &count));
    std::vector<std::string> result;
    for (int index = 1; arguments && index < count; ++index) {
        result.push_back(ksub::to_utf8(arguments.get()[index]));
    }
    return result;
}

void publish(const std::filesystem::path& status_file, const StatusReport& report) {
    const std::string json = ksub::status_json(report);
    ksub::log_debug(json);
    if (!status_file.empty() && !ksub::write_status_file(status_file, json)) {
        ksub::log_debug("the status file cannot be written");
    }
}

StatusReport failed(Status status, std::string detail) {
    StatusReport report;
    report.state = ksub::state_name(status);
    report.status = status;
    report.detail = std::move(detail);
    return report;
}

StatusReport succeeded(std::string_view state) {
    StatusReport report;
    report.state = state;
    return report;
}

// 两种用途的互斥名不同：SteamVR 启动或退出时，两种组件会短时间同时存在，不能互相挡住。
StatusReport show_in_steamvr(const ksub::Options& options) {
    const ksub::SingleInstance instance(L"Local\\tsukuyomi.kanshasai_subtitles.overlay");
    winrt::init_apartment(winrt::apartment_type::single_threaded);
    ksub::App app(options);
    app.run([&] { publish(options.status_file, succeeded(ksub::state_ready)); });
    return succeeded(ksub::state_stopped);
}

StatusReport show_desktop_subtitles(const ksub::Options& options) {
    const ksub::SingleInstance instance(L"Local\\tsukuyomi.kanshasai_subtitles.desktop");
    winrt::init_apartment(winrt::apartment_type::single_threaded);
    ksub::DesktopApp app(options, ksub::vrchat);
    app.run([&] { publish(options.status_file, succeeded(ksub::state_ready)); });
    return succeeded(ksub::state_stopped);
}

bool stays_open(ksub::Command command) {
    return command == ksub::Command::run || command == ksub::Command::desktop;
}

// SteamVR 没有响应时，调用会一直不返回。控制台这时可能已经关闭，不能替它结束，所以由程序自己限时。
void end_program_after(std::chrono::seconds time) {
    std::thread([time] {
        std::this_thread::sleep_for(time);
        TerminateProcess(GetCurrentProcess(), static_cast<UINT>(Status::autolaunch_failed));
    }).detach();
}

StatusReport execute(const ksub::Options& options) {
    try {
        switch (options.command) {
            case ksub::Command::run:
                return show_in_steamvr(options);
            case ksub::Command::desktop:
                return show_desktop_subtitles(options);
            default:
                return ksub::run_autolaunch(options.command, options.manifest);
        }
    } catch (const ksub::Failure& failure) {
        return failed(failure.status(), failure.what());
    } catch (...) {
        return failed(stays_open(options.command) ? Status::overlay_failed : Status::autolaunch_failed,
                      ksub::current_exception_text());
    }
}

}  // namespace

int WINAPI wWinMain(HINSTANCE, HINSTANCE, PWSTR, int) {
    // 按名字载入的 DLL 只从 System32 找，不会用到当前文件夹或程序文件夹里的同名文件。DLL 不能载入时
    // 报告给控制台，不弹出系统对话框。
    SetDefaultDllDirectories(LOAD_LIBRARY_SEARCH_SYSTEM32);
    SetErrorMode(SEM_FAILCRITICALERRORS | SEM_NOOPENFILEERRORBOX);
    try {
        const ksub::ParseResult parsed = ksub::parse_options(command_line_arguments());
        if (!parsed.options) {
            ksub::log_debug(parsed.error);
            return static_cast<int>(Status::invalid_arguments);
        }
        if (!stays_open(parsed.options->command)) {
            end_program_after(longest_autolaunch);
        }
        const StatusReport report = execute(*parsed.options);
        publish(parsed.options->status_file, report);
        return static_cast<int>(report.status);
    } catch (...) {
        return static_cast<int>(Status::overlay_failed);
    }
}
