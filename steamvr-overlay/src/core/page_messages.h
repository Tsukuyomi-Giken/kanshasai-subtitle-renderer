// 页面和 SteamVR 键盘之间的消息。页面报告哪个输入框得到了焦点，组件打开 SteamVR 的键盘，再把打出的字
// 送回页面。
#pragma once

#include <optional>
#include <string>
#include <string_view>
#include <vector>

namespace ksub {

// 加进每个控制台页面的脚本，用 window.chrome.webview.postMessage(string) 报告输入框的焦点。脚本由
// WebView2 注入，控制台的页面和它的 CSP 都不用为头显修改。
std::string_view focus_script();

struct PageMessage {
    enum class Kind { focus, blur };
    Kind kind = Kind::blur;
    bool multiline = false;
    bool password = false;
    std::string value;  // 现有的文字，最多 256 字节，不会从字符中间截断
    bool key_events = false;  // 日期或时间框：只认按键，不接受直接插入的文字
};

// 页面不可信：页面里的任何脚本都能发消息。所以只接受 focus_script() 能发出的格式，长度和字符也要
// 符合，其他的一律返回空。
// message 由 to_utf8() 换算而来，总是有效的 UTF-8。
std::optional<PageMessage> parse_page_message(std::string_view message);

// 一次 Chrome DevTools Protocol 调用，交给 ICoreWebView2::CallDevToolsProtocolMethod。
struct DevToolsCall {
    std::string method;
    std::string parameters_json;
    bool operator==(const DevToolsCall&) const = default;
};

// input 是 VREvent_KeyboardCharInput 的 UTF-8 文字，其中 "\b" 是退格，"\n" 是回车，其他控制字符忽略。
// 文字整段插入，中文也能输入。key_events 取自得到焦点的输入框，为 true 时字母和数字改用按键发送，
// 其他文字忽略。
std::vector<DevToolsCall> keyboard_calls(std::string_view input, bool key_events = false);

// 把 UTF-8 文字写成带引号的 JSON 字符串，无效字节换成 U+FFFD。
std::string json_string(std::string_view text);

}  // namespace ksub
