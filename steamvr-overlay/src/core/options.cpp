#include "options.h"

#include <algorithm>
#include <charconv>
#include <cstddef>
#include <iterator>
#include <system_error>
#include <utility>

namespace ksub {

namespace {

char lower(char character) {
    return character >= 'A' && character <= 'Z' ? static_cast<char>(character - 'A' + 'a') : character;
}

bool equal_ignoring_case(std::string_view left, std::string_view right) {
    return std::equal(left.begin(), left.end(), right.begin(), right.end(),
                      [](char a, char b) { return lower(a) == lower(b); });
}

template <typename Integer>
std::optional<Integer> parse_positive(std::string_view text) {
    Integer value = 0;
    const char* const end = text.data() + text.size();
    const auto [stop, error] = std::from_chars(text.data(), end, value);
    // 首位必须是 1 到 9，这样就排除了符号、0 和前导 0。
    if (error != std::errc{} || stop != end || text.front() < '1' || text.front() > '9') {
        return std::nullopt;
    }
    return value;
}

struct Origin {
    std::string_view host;  // loopback_hosts 里的一项
    std::uint16_t port = 80;
    bool operator==(const Origin&) const = default;
};

constexpr std::string_view loopback_hosts[] = {"localhost", "127.0.0.1", "[::1]"};

// 不做通用的 URL 解析，只接受下面几种固定写法。自己写的解析和浏览器的理解只要有一处不同，外部地址
// 就可能混进来，例如带用户信息、反斜杠或控制字符的地址。
std::optional<Origin> loopback_origin(std::string_view url) {
    constexpr std::string_view scheme = "http://";
    const bool plain = std::none_of(url.begin(), url.end(), [](char character) {
        const auto byte = static_cast<unsigned char>(character);
        return byte <= 0x20 || byte == 0x7F || byte == '\\';
    });
    if (!plain || !equal_ignoring_case(url.substr(0, scheme.size()), scheme)) {
        return std::nullopt;
    }
    std::string_view authority = url.substr(scheme.size());
    authority = authority.substr(0, authority.find_first_of("/?#"));
    for (const std::string_view host : loopback_hosts) {
        if (!equal_ignoring_case(authority.substr(0, host.size()), host)) {
            continue;
        }
        const std::string_view rest = authority.substr(host.size());
        if (rest.empty()) {
            return Origin{host};
        }
        const auto port = rest.front() == ':' ? parse_positive<std::uint16_t>(rest.substr(1)) : std::nullopt;
        return port ? std::optional(Origin{host, *port}) : std::nullopt;
    }
    return std::nullopt;
}

// 下面的函数返回这个值哪里不对，没有问题时返回空。
std::string_view set_url(std::string& target, const std::string& value) {
    if (!is_loopback_url(value)) {
        return "must be an http URL on localhost";
    }
    target = value;
    return {};
}

std::string_view set_path(std::filesystem::path& target, const std::string& value) {
    target = std::filesystem::path(std::u8string(value.begin(), value.end()));
    return target.is_absolute() && target.has_filename() ? "" : "must be an absolute file path";
}

std::string_view set_process(std::uint32_t& target, const std::string& value) {
    const auto process = parse_positive<std::uint32_t>(value);
    target = process.value_or(0);
    return process ? "" : "must be a process id";
}

std::string_view set_autolaunch(Command& target, const std::string& value) {
    if (value == "on") {
        target = Command::autolaunch_enable;
    } else if (value == "off") {
        target = Command::autolaunch_disable;
    } else if (value == "query") {
        target = Command::autolaunch_query;
    } else {
        return "must be on, off or query";
    }
    return {};
}

using Value = const std::string&;

struct Rule {
    std::string_view name;
    std::string_view (*set)(Options& options, Value value);  // 没有值的选项为空
    bool with_desktop = false;                               // 可以和 --desktop 一起使用
};

constexpr Rule rules[] = {
    {"--url", [](Options& options, Value value) { return set_url(options.url, value); }},
    {"--subtitles-url", [](Options& options, Value value) { return set_url(options.subtitles_url, value); }, true},
    {"--icon", [](Options& options, Value value) { return set_path(options.icon, value); }},
    {"--manifest", [](Options& options, Value value) { return set_path(options.manifest, value); }},
    {"--status-file", [](Options& options, Value value) { return set_path(options.status_file, value); }, true},
    {"--parent-pid", [](Options& options, Value value) { return set_process(options.parent_pid, value); }, true},
    {"--autolaunch", [](Options& options, Value value) { return set_autolaunch(options.command, value); }},
    {"--desktop", nullptr, true},
};

std::string_view missing_option(const Options& options) {
    switch (options.command) {
        case Command::run:
            // 面板和字幕至少要有一个。两个都没写时，报告缺少 --url。
            if (options.url.empty() && options.subtitles_url.empty()) {
                return "--url";
            }
            if (!options.url.empty() && options.icon.empty()) {
                return "--icon";
            }
            break;
        case Command::desktop:
            if (options.subtitles_url.empty()) {
                return "--subtitles-url";
            }
            break;
        case Command::autolaunch_enable:
        case Command::autolaunch_disable:
        case Command::autolaunch_query:
            return options.manifest.empty() ? "--manifest" : "";
    }
    return options.parent_pid == 0 ? "--parent-pid" : "";
}

ParseResult failure(std::string error) {
    return {std::nullopt, std::move(error)};
}

}  // namespace

ParseResult parse_options(const std::vector<std::string>& arguments) {
    Options options;
    std::vector<const Rule*> used;
    bool desktop = false;
    for (std::size_t index = 0; index < arguments.size(); ++index) {
        const std::string& argument = arguments[index];
        const std::size_t equals = argument.find('=');
        const std::string name = argument.substr(0, equals);
        const Rule* const rule = std::find_if(std::begin(rules), std::end(rules),
                                              [&](const Rule& candidate) { return candidate.name == name; });
        if (rule == std::end(rules)) {
            return failure("unknown option: " + name);
        }
        if (std::find(used.begin(), used.end(), rule) != used.end()) {
            return failure("repeated option: " + name);
        }
        used.push_back(rule);
        if (rule->set == nullptr) {
            if (equals != std::string::npos) {
                return failure(name + " has no value");
            }
            desktop = true;
            continue;
        }

        std::string value;
        if (equals != std::string::npos) {
            value = argument.substr(equals + 1);
        } else if (index + 1 < arguments.size() && !arguments[index + 1].starts_with("--")) {
            value = arguments[++index];
        }
        if (value.empty()) {
            return failure("missing value for " + name);
        }
        if (const std::string_view problem = rule->set(options, value); !problem.empty()) {
            return failure(name + " " + std::string(problem));
        }
    }
    if (desktop) {
        const auto other = std::find_if(used.begin(), used.end(), [](const Rule* rule) { return !rule->with_desktop; });
        if (other != used.end()) {
            return failure(std::string((*other)->name) + " cannot be used with --desktop");
        }
        options.command = Command::desktop;
    }
    if (const std::string_view name = missing_option(options); !name.empty()) {
        return failure("missing option: " + std::string(name));
    }
    if (!options.url.empty() && !options.subtitles_url.empty() && !same_origin(options.url, options.subtitles_url)) {
        return failure("--subtitles-url must have the same origin as --url");
    }
    return {std::move(options), {}};
}

bool is_loopback_url(std::string_view url) {
    return loopback_origin(url).has_value();
}

bool same_origin(std::string_view left, std::string_view right) {
    const auto origin = loopback_origin(left);
    return origin && origin == loopback_origin(right);
}

}  // namespace ksub
