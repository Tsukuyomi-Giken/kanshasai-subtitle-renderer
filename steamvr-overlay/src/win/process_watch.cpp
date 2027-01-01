#include "process_watch.h"

#include <tlhelp32.h>

namespace ksub {

namespace {

constexpr SteadyClock::duration look_interval = std::chrono::seconds(2);

// 对每个进程调用 accept，直到它返回 true。不能读取进程列表时返回 false。
template <typename Function>
bool for_each_process(Function&& accept) {
    const winrt::file_handle snapshot(CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0));
    PROCESSENTRY32W entry{};
    entry.dwSize = sizeof(entry);
    if (!snapshot || !Process32FirstW(snapshot.get(), &entry)) {
        return false;
    }
    while (!accept(entry) && Process32NextW(snapshot.get(), &entry)) {
    }
    return true;
}

bool same_name(std::wstring_view left, std::wstring_view right) {
    return CompareStringOrdinal(left.data(), static_cast<int>(left.size()), right.data(),
                                static_cast<int>(right.size()), TRUE) == CSTR_EQUAL;
}

struct Lookup {
    bool complete = false;
    std::optional<std::wstring> name;
};

Lookup look_up(DWORD process_id) {
    Lookup result;
    result.complete = for_each_process([&](const PROCESSENTRY32W& entry) {
        if (entry.th32ProcessID != process_id) {
            return false;
        }
        result.name = entry.szExeFile;
        return true;
    });
    return result;
}

}  // namespace

std::optional<DWORD> find_process(std::wstring_view executable_name) {
    std::optional<DWORD> result;
    for_each_process([&](const PROCESSENTRY32W& entry) {
        const bool same = same_name(entry.szExeFile, executable_name);
        if (same) {
            result = entry.th32ProcessID;
        }
        return same;
    });
    return result;
}

bool is_process(DWORD process_id, std::wstring_view executable_name) {
    const Lookup process = look_up(process_id);
    return process.name && same_name(*process.name, executable_name);
}

// SYNCHRONIZE 只能用来等待进程结束，是需要的最小权限。
ProcessWatch::ProcessWatch(DWORD process_id)
    : process_id_(process_id), process_(OpenProcess(SYNCHRONIZE, FALSE, process_id)) {
    if (!process_) {
        const Lookup now = look_up(process_id_);
        name_ = now.name;
        ended_ = now.complete && !now.name;
    }
}

bool ProcessWatch::ended(SteadyClock::time_point now) {
    if (ended_) {
        return true;
    }
    if (process_) {
        ended_ = WaitForSingleObject(process_.get(), 0) == WAIT_OBJECT_0;
    } else if (now >= next_look_) {
        next_look_ = now + look_interval;
        const Lookup current = look_up(process_id_);
        if (!name_) {
            name_ = current.name;
        }
        ended_ = current.complete && (!current.name || current.name != name_);
    }
    return ended_;
}

}  // namespace ksub
