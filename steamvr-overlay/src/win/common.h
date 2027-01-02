// src/win 共用的头文件和函数。Windows 头文件要按 C++/WinRT 需要的顺序引入。
#pragma once

#include <windows.h>
#include <unknwn.h>  // 放在 C++/WinRT 头文件之前，winrt::com_ptr 才支持传统的 COM 接口

#include <winrt/base.h>

#include <filesystem>
#include <stdexcept>
#include <string>
#include <string_view>

#include "core/status_report.h"

namespace ksub {

// 让程序结束并把状态告诉控制台的错误。文字用英文。
class Failure : public std::runtime_error {
public:
    Failure(Status status, const std::string& detail) : std::runtime_error(detail), status_(status) {}
    Status status() const { return status_; }

private:
    Status status_;
};

std::string to_utf8(std::wstring_view text);
std::wstring to_wide(std::string_view utf8);
std::string path_to_utf8(const std::filesystem::path& path);

// 例如 "<step> failed: 0x80070002"。
std::string failure_text(std::string_view step, HRESULT result);

void check(HRESULT result, Status status, std::string_view step);

// 正在处理的异常的文字。只能在 catch 里调用。
std::string current_exception_text();

// 用调试器或 DebugView 查看。
void log_debug(std::string_view message) noexcept;

std::filesystem::path beside_program(std::wstring_view name);

// 用来包住 COM 回调和清理代码：异常不能从那里传出去。
template <typename Function>
HRESULT guarded(Function&& function) noexcept {
    try {
        function();
        return S_OK;
    } catch (...) {
        try {
            log_debug(current_exception_text());
        } catch (...) {
        }
        return E_FAIL;
    }
}

}  // namespace ksub
