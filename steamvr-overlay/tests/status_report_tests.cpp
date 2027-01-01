#include "../src/core/status_report.h"

#include <chrono>
#include <fstream>
#include <iterator>
#include <random>
#include <system_error>

#include "check.h"

namespace {

namespace fs = std::filesystem;
using ksub::state_name;
using ksub::Status;
using ksub::status_json;
using ksub::write_status_file;

std::string read(const fs::path& path) {
    std::ifstream file(path, std::ios::binary);
    return {std::istreambuf_iterator<char>(file), {}};
}

void test_json() {
    CHECK(status_json({std::string(ksub::state_ready), Status::ok, ""}) ==
          "{\"state\":\"ready\",\"code\":0,\"detail\":\"\"}\n");
    CHECK(status_json({std::string(state_name(Status::overlay_failed)), Status::overlay_failed,
                       "C:\\a \"b\"\r\n\xFF"}) ==
          "{\"state\":\"overlay_failed\",\"code\":12,"
          "\"detail\":\"C:\\\\a \\\"b\\\"\\u000d\\n\xEF\xBF\xBD\"}\n");
    CHECK(status_json({}) == "{\"state\":\"\",\"code\":0,\"detail\":\"\"}\n");
}

void test_state_names() {
    CHECK(state_name(Status::invalid_arguments) == "invalid_arguments");
    CHECK(state_name(Status::openvr_unavailable) == "openvr_unavailable");
    CHECK(state_name(Status::webview2_unavailable) == "webview2_unavailable");
    CHECK(state_name(Status::overlay_failed) == "overlay_failed");
    CHECK(state_name(Status::already_running) == "already_running");
    CHECK(state_name(Status::autolaunch_failed) == "autolaunch_failed");
}

void test_file() {
    const fs::path folder = fs::temp_directory_path() / ("ksub core tests " + std::to_string(std::random_device{}()));
    fs::create_directory(folder);
    // 文件名是“状态”两个字。
    const fs::path path = folder / fs::path(u8"\u72B6\u6001.json");

    CHECK(write_status_file(path, "first, and longer\n"));
    CHECK(read(path) == "first, and longer\n");
    CHECK(write_status_file(path, "second\n"));
    CHECK(read(path) == "second\n");

    CHECK(!write_status_file(folder / "missing" / "status.json", "x"));

    // 不能替换的文件会试 10 次，每次间隔 10 毫秒。只检查最短用时，电脑再慢也不会误报。
    const auto start = std::chrono::steady_clock::now();
    CHECK(!write_status_file(folder, "x"));
    CHECK(std::chrono::steady_clock::now() - start >= std::chrono::milliseconds(90));

    // 没有留下临时文件，不能替换的文件夹旁边也没有。
    CHECK(std::distance(fs::directory_iterator(folder), {}) == 1);
    fs::path prefix = folder.filename();
    prefix += ".";
    for (const auto& entry : fs::directory_iterator(folder.parent_path())) {
        CHECK(!entry.path().filename().native().starts_with(prefix.native()));
    }

    std::error_code ignored;
    fs::remove_all(folder, ignored);
}

}  // namespace

void test_status_report() {
    test_json();
    test_state_names();
    test_file();
}
