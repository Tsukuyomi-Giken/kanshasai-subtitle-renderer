#include "common.h"

#include <cstdint>
#include <format>

namespace ksub {

std::string to_utf8(std::wstring_view text) {
    const int length = static_cast<int>(text.size());
    if (length == 0) {
        return {};
    }
    std::string result(WideCharToMultiByte(CP_UTF8, 0, text.data(), length, nullptr, 0, nullptr, nullptr), '\0');
    WideCharToMultiByte(CP_UTF8, 0, text.data(), length, result.data(), static_cast<int>(result.size()), nullptr,
                        nullptr);
    return result;
}

std::wstring to_wide(std::string_view utf8) {
    const int length = static_cast<int>(utf8.size());
    if (length == 0) {
        return {};
    }
    std::wstring result(MultiByteToWideChar(CP_UTF8, 0, utf8.data(), length, nullptr, 0), L'\0');
    MultiByteToWideChar(CP_UTF8, 0, utf8.data(), length, result.data(), static_cast<int>(result.size()));
    return result;
}

std::string path_to_utf8(const std::filesystem::path& path) {
    return to_utf8(path.wstring());
}

std::string failure_text(std::string_view step, HRESULT result) {
    return std::format("{} failed: 0x{:08X}", step, static_cast<std::uint32_t>(result));
}

void check(HRESULT result, Status status, std::string_view step) {
    if (FAILED(result)) {
        throw Failure(status, failure_text(step, result));
    }
}

std::string current_exception_text() {
    try {
        throw;
    } catch (const winrt::hresult_error& error) {
        const std::wstring message(error.message());
        return std::format("0x{:08X} {}", static_cast<std::uint32_t>(error.code().value), to_utf8(message));
    } catch (const std::exception& error) {
        return error.what();
    } catch (...) {
        return "unknown error";
    }
}

void log_debug(std::string_view message) noexcept {
    try {
        OutputDebugStringW((L"kanshasai-subtitle-renderer-overlay: " + to_wide(message) + L"\n").c_str());
    } catch (...) {
    }
}

std::filesystem::path beside_program(std::wstring_view name) {
    std::wstring path(32768, L'\0');  // Windows 路径的长度上限
    const DWORD length = GetModuleFileNameW(nullptr, path.data(), static_cast<DWORD>(path.size()));
    if (length == 0) {
        throw std::runtime_error(failure_text("GetModuleFileNameW", HRESULT_FROM_WIN32(GetLastError())));
    }
    path.resize(length);
    return std::filesystem::path(path).replace_filename(name);
}

}  // namespace ksub
