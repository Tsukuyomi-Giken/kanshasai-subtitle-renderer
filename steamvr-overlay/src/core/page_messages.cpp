#include "page_messages.h"

#include <algorithm>
#include <cstddef>
#include <utility>

namespace ksub {

namespace {

// 脚本里也写着这个上限，要一起改。
constexpr std::size_t longest_value = 256;

// 脚本发出的消息，由 parse_page_message() 读取，两边要一起改：
//   "ksub:blur"                                    没有输入框得到焦点
//   "ksub:focus:password"                          密码框。格式里没有内容，密码不会离开页面
//   "ksub:focus:<text|multiline|keys>:<内容>"      单行、多行、只认按键的日期和时间框
// tests/focus_script.test.js 从本文件取出这段脚本来运行。
constexpr std::string_view script = R"js((() => {
  const webview = window.chrome?.webview;
  if (typeof webview?.postMessage !== "function") return;

  // 日历会另开一个窗口，在头显里看不到，所以隐藏它的按钮。
  const style = new CSSStyleSheet();
  style.replaceSync("::-webkit-calendar-picker-indicator { display: none !important; }");
  document.adoptedStyleSheets.push(style);

  const textTypes = new Set(["text", "search", "url", "tel", "email", "password", "number"]);
  const keyTypes = new Set(["date", "datetime-local", "month", "time", "week"]);

  const kindOf = (element) => {
    if (!element) return null;
    const isInput = element.localName === "input";
    if (!isInput && element.localName !== "textarea") return element.isContentEditable ? "multiline" : null;
    if (element.readOnly || element.matches(":disabled")) return null;
    if (!isInput) return "multiline";
    if (keyTypes.has(element.type)) return "keys";
    if (!textTypes.has(element.type)) return null;
    // 正在显示密码的输入框，type 是 "text"。
    return element.type === "password" || /password/i.test(element.autocomplete) ? "password" : "text";
  };

  // 最多 256 字节 UTF-8，除换行外不含控制字符。
  const textOf = (element) => {
    let text = "";
    let bytes = 0;
    for (const character of String(element.value ?? element.innerText ?? "")) {
      const code = character.codePointAt(0);
      bytes += code < 0x80 ? 1 : code < 0x800 ? 2 : code < 0x10000 ? 3 : 4;
      if (bytes > 256) break;
      if ((code < 0x20 && code !== 0x0a) || code === 0x7f) text += " ";
      else if (code >= 0xd800 && code <= 0xdfff) text += String.fromCharCode(0xfffd);
      else text += character;
    }
    return text;
  };

  let reported = null;
  let pressed = null;

  const report = (element, again = false) => {
    const kind = kindOf(element);
    const field = kind ? element : null;
    if (field === reported && !again) return;
    reported = field;
    if (!kind) webview.postMessage("ksub:blur");
    else if (kind === "password") webview.postMessage("ksub:focus:password");
    else webview.postMessage(`ksub:focus:${kind}:${textOf(element)}`);
  };

  document.addEventListener("focusin", (event) => report(event.target), true);
  document.addEventListener("focusout", (event) => {
    // 焦点移到另一个输入框时，随后会有它的 focusin。
    if (!kindOf(event.relatedTarget)) report(null);
  }, true);

  // 再次点按已有焦点的输入框时，重新打开被关掉的键盘。
  document.addEventListener("pointerdown", () => { pressed = reported; }, true);
  document.addEventListener("click", (event) => {
    const active = document.activeElement;
    report(active, pressed !== null && active === pressed && active.contains(event.target));
    pressed = null;
  }, true);

  // 清除上一个页面报告的状态。
  report(document.activeElement, true);
})();
)js";

constexpr std::string_view replacement_character = "\xEF\xBF\xBD";

struct Character {
    std::size_t length = 1;
    bool valid = false;
};

// 读取 UTF-8 文字的第一个字符，文字不能为空。遇到无效字节时，长度是解码器换成一个 U+FFFD 的那一段
//（Unicode 标准的表 3-7 和 "maximal subpart"）。
Character first_character(std::string_view text) {
    const auto byte = [&](std::size_t index) -> int { return static_cast<unsigned char>(text[index]); };
    const int lead = byte(0);
    if (lead < 0x80) {
        return {1, true};
    }
    if (lead < 0xC2 || lead > 0xF4) {
        return {1, false};
    }
    const std::size_t length = lead < 0xE0 ? 2 : lead < 0xF0 ? 3 : 4;
    int lowest = lead == 0xE0 ? 0xA0 : lead == 0xF0 ? 0x90 : 0x80;
    int highest = lead == 0xED ? 0x9F : lead == 0xF4 ? 0x8F : 0xBF;
    for (std::size_t index = 1; index < length; ++index) {
        if (index >= text.size() || byte(index) < lowest || byte(index) > highest) {
            return {index, false};
        }
        lowest = 0x80;
        highest = 0xBF;
    }
    return {length, true};
}

bool is_control(char character) {
    return static_cast<unsigned char>(character) < 0x20 || character == 0x7F;
}

bool is_possible_value(std::string_view text, bool multiline) {
    return text.size() <= longest_value && std::none_of(text.begin(), text.end(), [&](char character) {
        return is_control(character) && !(multiline && character == '\n');
    });
}

// text 是这个键打出的文字，不打字的键为空。
void press_key(std::vector<DevToolsCall>& calls, std::string_view key, std::string_view code, int virtual_key,
               std::string_view text) {
    std::string common = ",\"key\":" + json_string(key) + ",\"code\":" + json_string(code) +
                         ",\"windowsVirtualKeyCode\":" + std::to_string(virtual_key);
    std::string down = text.empty() ? "{\"type\":\"rawKeyDown\"" : "{\"type\":\"keyDown\"";
    down += common;
    if (!text.empty()) {
        down += ",\"text\":" + json_string(text) + ",\"unmodifiedText\":" + json_string(text);
    }
    calls.push_back({"Input.dispatchKeyEvent", down + "}"});
    calls.push_back({"Input.dispatchKeyEvent", "{\"type\":\"keyUp\"" + common + "}"});
}

// 数字和字母的虚拟键码就是大写形式的 ASCII 码。
void press_character(std::vector<DevToolsCall>& calls, char character) {
    const std::string_view key(&character, 1);
    if (character >= '0' && character <= '9') {
        press_key(calls, key, "Digit" + std::string(key), character, key);
    } else if ((character >= 'a' && character <= 'z') || (character >= 'A' && character <= 'Z')) {
        const char upper = character >= 'a' ? static_cast<char>(character - 'a' + 'A') : character;
        press_key(calls, key, std::string("Key") + upper, upper, key);
    }
}

}  // namespace

std::string_view focus_script() {
    return script;
}

std::optional<PageMessage> parse_page_message(std::string_view message) {
    PageMessage result;
    if (message == "ksub:blur") {
        return result;
    }
    result.kind = PageMessage::Kind::focus;
    if (message == "ksub:focus:password") {
        result.password = true;
        return result;
    }
    constexpr std::string_view text = "ksub:focus:text:";
    constexpr std::string_view multiline = "ksub:focus:multiline:";
    constexpr std::string_view keys = "ksub:focus:keys:";
    if (message.starts_with(text)) {
        message.remove_prefix(text.size());
    } else if (message.starts_with(multiline)) {
        message.remove_prefix(multiline.size());
        result.multiline = true;
    } else if (message.starts_with(keys)) {
        message.remove_prefix(keys.size());
        result.key_events = true;
    } else {
        return std::nullopt;
    }
    if (!is_possible_value(message, result.multiline)) {
        return std::nullopt;
    }
    result.value = message;
    return result;
}

std::vector<DevToolsCall> keyboard_calls(std::string_view input, bool key_events) {
    std::vector<DevToolsCall> calls;
    std::string text;
    const auto insert_text = [&] {
        if (!text.empty()) {
            calls.push_back({"Input.insertText", "{\"text\":" + json_string(text) + "}"});
            text.clear();
        }
    };
    char previous = '\0';
    for (const char character : input) {
        if (character == '\b') {
            insert_text();
            press_key(calls, "Backspace", "Backspace", 0x08, "");
        } else if (character == '\r' || (character == '\n' && previous != '\r')) {
            insert_text();
            press_key(calls, "Enter", "Enter", 0x0D, "\r");
        } else if (!is_control(character)) {
            if (key_events) {
                press_character(calls, character);
            } else {
                text += character;
            }
        }
        previous = character;
    }
    insert_text();
    return calls;
}

std::string json_string(std::string_view text) {
    constexpr std::string_view digits = "0123456789abcdef";
    std::string json = "\"";
    while (!text.empty()) {
        const Character character = first_character(text);
        const char first = text.front();
        if (!character.valid) {
            json += replacement_character;
        } else if (first == '"' || first == '\\') {
            json += '\\';
            json += first;
        } else if (first == '\n') {
            json += "\\n";
        } else if (is_control(first)) {
            const auto code = static_cast<unsigned char>(first);
            json += "\\u00";
            json += digits[code >> 4];
            json += digits[code & 0x0F];
        } else {
            json += text.substr(0, character.length);
        }
        text.remove_prefix(character.length);
    }
    json += '"';
    return json;
}

}  // namespace ksub
