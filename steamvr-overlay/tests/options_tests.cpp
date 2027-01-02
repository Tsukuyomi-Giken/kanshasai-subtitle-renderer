#include "../src/core/options.h"

#include "check.h"

namespace {

using ksub::Command;
using ksub::is_loopback_url;
using ksub::parse_options;
using ksub::same_origin;
using Arguments = std::vector<std::string>;

#ifdef _WIN32
const std::string root = "C:\\";
#else
const std::string root = "/";
#endif
// 一个中文名的文件夹，和一个带空格的文件夹。
const std::string folder = root + "\xE6\x98\xA0\xE5\xB9\xBB/Kanshasai Subtitle Renderer/";
const std::string icon = folder + "icon.png";
const std::string manifest = folder + "kanshasai-subtitles.vrmanifest";

std::string utf8(const std::filesystem::path& path) {
    const std::u8string text = path.u8string();
    return {text.begin(), text.end()};
}

Arguments run_with(const Arguments& extra) {
    Arguments arguments = {"--url", "http://localhost:8765/", "--icon", icon, "--parent-pid", "4321"};
    arguments.insert(arguments.end(), extra.begin(), extra.end());
    return arguments;
}

bool refused(const Arguments& arguments, const std::string& expected_error) {
    const auto result = parse_options(arguments);
    return !result.options && result.error.find(expected_error) != std::string::npos;
}

void test_run() {
    const auto plain = parse_options(run_with({}));
    CHECK(plain.options && plain.error.empty());
    if (plain.options) {
        CHECK(plain.options->command == Command::run);
        CHECK(plain.options->url == "http://localhost:8765/");
        CHECK(utf8(plain.options->icon) == icon);
        CHECK(plain.options->parent_pid == 4321);
        CHECK(plain.options->status_file.empty() && plain.options->subtitles_url.empty());
    }

    const auto joined = parse_options({"--subtitles-url=http://LOCALHOST:8765/subtitles?a=b",
                                       "--parent-pid=4294967295", "--status-file=" + folder + "a=b.json",
                                       "--icon=" + icon, "--url=http://localhost:8765/"});
    CHECK(joined.options);
    if (joined.options) {
        CHECK(joined.options->subtitles_url == "http://LOCALHOST:8765/subtitles?a=b");
        CHECK(joined.options->parent_pid == 4294967295U);
        CHECK(utf8(joined.options->status_file) == folder + "a=b.json");
    }

    // 没有 --url 时没有面板，只显示字幕，也就不需要图标。
    const auto subtitles = parse_options({"--subtitles-url=http://localhost:8765/subtitles", "--parent-pid=4321"});
    CHECK(subtitles.options && subtitles.error.empty());
    if (subtitles.options) {
        CHECK(subtitles.options->command == Command::run);
        CHECK(subtitles.options->subtitles_url == "http://localhost:8765/subtitles");
        CHECK(subtitles.options->parent_pid == 4321);
        CHECK(subtitles.options->url.empty() && subtitles.options->icon.empty());
    }
}

void test_autolaunch() {
    const auto command = [](const std::string& value) -> std::optional<Command> {
        const auto result = parse_options({"--autolaunch", value, "--manifest", manifest});
        if (!result.options || utf8(result.options->manifest) != manifest) {
            return std::nullopt;
        }
        return result.options->command;
    };
    CHECK(command("on") == Command::autolaunch_enable);
    CHECK(command("off") == Command::autolaunch_disable);
    CHECK(command("query") == Command::autolaunch_query);
    CHECK(!command("ON"));
    CHECK(refused({"--autolaunch", "on"}, "missing option: --manifest"));
    CHECK(refused({"--autolaunch", "maybe", "--manifest", manifest}, "--autolaunch must be"));
    CHECK(refused({"--manifest", manifest}, "missing option: --url"));
}

void test_desktop() {
    const Arguments desktop = {"--desktop", "--subtitles-url", "http://localhost:8765/subtitles", "--parent-pid",
                               "4321"};
    const auto with = [&](const Arguments& extra) {
        Arguments arguments = desktop;
        arguments.insert(arguments.end(), extra.begin(), extra.end());
        return arguments;
    };

    const auto plain = parse_options(desktop);
    CHECK(plain.options && plain.error.empty());
    if (plain.options) {
        CHECK(plain.options->command == Command::desktop);
        CHECK(plain.options->subtitles_url == "http://localhost:8765/subtitles");
        CHECK(plain.options->parent_pid == 4321);
        CHECK(plain.options->url.empty() && plain.options->status_file.empty());
    }

    // --desktop 放在哪里都可以。
    const auto last = parse_options({"--subtitles-url=http://[::1]:8765/subtitles",
                                     "--status-file=" + folder + "status.json", "--parent-pid=1", "--desktop"});
    CHECK(last.options);
    if (last.options) {
        CHECK(last.options->command == Command::desktop);
        CHECK(utf8(last.options->status_file) == folder + "status.json");
    }

    CHECK(refused({"--desktop"}, "missing option: --subtitles-url"));
    CHECK(refused({"--desktop", "--parent-pid", "1"}, "missing option: --subtitles-url"));
    CHECK(refused({"--desktop", "--subtitles-url", "http://localhost/"}, "missing option: --parent-pid"));
    CHECK(refused({"--desktop", "--subtitles-url", "http://example.com/"}, "--subtitles-url must be"));

    CHECK(refused(with({"--url", "http://localhost:8765/"}), "--url cannot be used with --desktop"));
    CHECK(refused(with({"--icon", icon}), "--icon cannot be used with --desktop"));
    CHECK(refused(with({"--manifest", manifest}), "--manifest cannot be used with --desktop"));
    CHECK(refused(with({"--autolaunch", "on"}), "--autolaunch cannot be used with --desktop"));
    CHECK(refused({"--autolaunch", "on", "--manifest", manifest, "--desktop"}, "cannot be used with --desktop"));
    CHECK(refused(run_with({"--desktop"}), "cannot be used with --desktop"));

    CHECK(refused(with({"--desktop"}), "repeated option: --desktop"));
    CHECK(refused({"--desktop=on"}, "--desktop has no value"));
    CHECK(refused({"--desktop="}, "--desktop has no value"));
    CHECK(refused({"--desktop", "on"}, "unknown option: on"));
}

void test_refused_arguments() {
    CHECK(refused({}, "missing option: --url"));
    CHECK(refused({"--url", "http://localhost/", "--parent-pid", "1"}, "missing option: --icon"));
    CHECK(refused({"--url", "http://localhost/", "--icon", icon}, "missing option: --parent-pid"));
    CHECK(refused({"--icon", icon, "--parent-pid", "1"}, "missing option: --url"));
    CHECK(refused({"--subtitles-url", "http://localhost/"}, "missing option: --parent-pid"));

    CHECK(refused(run_with({"--verbose"}), "unknown option: --verbose"));
    CHECK(refused(run_with({"extra"}), "unknown option: extra"));
    CHECK(refused(run_with({""}), "unknown option"));
    CHECK(refused(run_with({"--URL=http://localhost/"}), "unknown option"));
    CHECK(refused(run_with({"--url", "http://localhost:8765/"}), "repeated option: --url"));
    CHECK(refused(run_with({"--parent-pid=1"}), "repeated option: --parent-pid"));

    CHECK(refused(run_with({"--status-file"}), "missing value for --status-file"));
    CHECK(refused(run_with({"--status-file", ""}), "missing value for --status-file"));
    CHECK(refused(run_with({"--status-file="}), "missing value for --status-file"));
    CHECK(refused({"--url", "--icon", icon}, "missing value for --url"));

    CHECK(refused(run_with({"--status-file", "status.json"}), "--status-file must be an absolute"));
    CHECK(refused(run_with({"--status-file", folder}), "--status-file must be an absolute"));
    CHECK(refused({"--icon", "steamvr-overlay/icon.png"}, "--icon must be an absolute"));
    CHECK(refused({"--autolaunch", "on", "--manifest", "a.vrmanifest"}, "--manifest must be an absolute"));

    for (const char* pid : {"0", "-1", "+1", " 1", "1 ", "0x10", "12a", "4294967296", "1.0"}) {
        CHECK(refused({"--parent-pid", pid}, "--parent-pid must be"));
    }

    CHECK(refused({"--url", "http://example.com/"}, "--url must be"));
    CHECK(refused(run_with({"--subtitles-url", "http://example.com/"}), "--subtitles-url must be"));
    CHECK(refused(run_with({"--subtitles-url", "http://localhost:8766/"}), "same origin"));
    CHECK(refused(run_with({"--subtitles-url", "http://127.0.0.1:8765/"}), "same origin"));
}

void test_loopback_urls() {
    for (const char* url : {
             "http://localhost", "http://localhost/", "http://localhost:8765", "http://localhost:8765/a/b?c=d#e",
             "http://LocalHost:80/", "HTTP://localhost/", "http://127.0.0.1", "http://127.0.0.1:1/",
             "http://[::1]", "http://[::1]:65535/", "http://localhost?next=http://evil.com/",
             "http://localhost#@evil.com", "http://localhost/@evil.com", "http://localhost/%E4%B8%AD",
         }) {
        CHECK(is_loopback_url(url));
        CHECK(same_origin(url, url));
    }
    for (const char* url : {
             // 其他协议和不完整的 URL
             "", "http", "http://", "http:///", "http:localhost", "http:/localhost", "//localhost/", "localhost:8765",
             "https://localhost/", "ws://localhost/", "file:///localhost", "javascript:alert(1)", "about:blank",
             "data:text/html,http://localhost/", "blob:http://localhost/1", "view-source:http://localhost/",
             // 带用户信息
             "http://localhost@evil.com", "http://localhost:80@evil.com/", "http://localhost:@evil.com/",
             "http://user@localhost/", "http://@localhost/", "http://a:b@127.0.0.1/", "http://[::1]@evil.com/",
             // 其他主机
             "http://evil.com/", "http://localhost.evil.com/", "http://127.0.0.1.evil.com/", "http://localhost./",
             "http://xlocalhost/", "http://localhostx/", "http://evil.com/localhost", "http://evil.com#localhost",
             "http://127.0.0.2/", "http://127.0.0.10/", "http://127.1/", "http://2130706433/", "http://0.0.0.0/",
             "http://0x7f.0.0.1/", "http://%6cocalhost/", "http://localhost%2eevil.com/", "http://localhost;evil.com/",
             "http://192.168.1.2/", "http://l\xC3\xB2" "calhost/",
             // IPv6
             "http://::1/", "http://[::1/", "http://[::1]x/", "http://[::]/", "http://[::1].evil.com/",
             "http://[::1%25eth0]/", "http://[::ffff:127.0.0.1]/", "http://[[::1]]/",
             // 端口
             "http://localhost:", "http://localhost:/", "http://localhost:0/", "http://localhost:65536/",
             "http://localhost:99999999999999999999/", "http://localhost:-1/", "http://localhost:+80/",
             "http://localhost:080/", "http://localhost:80a/", "http://localhost:80:80/", "http://localhost::80/",
             // 反斜杠、空格和控制字符
             "http:\\\\localhost\\", "http://localhost\\@evil.com/", "http://evil.com\\@localhost/",
             "http://localhost/\\evil.com", " http://localhost/", "http://localhost/ ", "http:// localhost/",
             "http://localhost\t/", "http://local\nhost/", "http://localhost/\r\nHost: evil.com",
             "http://localhost\x7F/",
         }) {
        CHECK(!is_loopback_url(url));
        CHECK(!same_origin(url, url));
    }
    CHECK(!is_loopback_url(std::string_view("http://localhost\0.evil.com/", 27)));
    CHECK(!is_loopback_url(std::string_view("http://localhost/\0", 18)));
}

void test_same_origin() {
    CHECK(same_origin("http://localhost:8765/", "http://localhost:8765/subtitles?x#y"));
    CHECK(same_origin("http://localhost:8765/", "HTTP://LOCALHOST:8765"));
    CHECK(same_origin("http://localhost", "http://localhost:80/"));
    CHECK(same_origin("http://[::1]:80", "http://[::1]"));
    CHECK(!same_origin("http://localhost:8765/", "http://localhost:8766/"));
    CHECK(!same_origin("http://localhost:8765/", "http://localhost/"));
    CHECK(!same_origin("http://localhost/", "http://127.0.0.1/"));
    CHECK(!same_origin("http://127.0.0.1/", "http://[::1]/"));
    CHECK(!same_origin("http://localhost:8765/", "http://localhost:8765@evil.com/"));
    CHECK(!same_origin("http://localhost:8765/", "https://localhost:8765/"));
    CHECK(!same_origin("http://localhost:8765/", "about:blank"));
}

}  // namespace

void test_options() {
    test_run();
    test_autolaunch();
    test_desktop();
    test_refused_arguments();
    test_loopback_urls();
    test_same_origin();
}
