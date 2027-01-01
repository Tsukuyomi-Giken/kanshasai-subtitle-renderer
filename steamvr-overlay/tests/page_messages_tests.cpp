#include "../src/core/page_messages.h"

#include "check.h"

namespace {

using ksub::DevToolsCall;
using ksub::json_string;
using ksub::keyboard_calls;
using ksub::PageMessage;
using ksub::parse_page_message;
using Calls = std::vector<DevToolsCall>;

// “中文”两个字。
const std::string chinese = "\xE4\xB8\xAD\xE6\x96\x87";
const std::string replacement = "\xEF\xBF\xBD";

std::string quoted(const std::string& text) {
    return "\"" + text + "\"";
}

void test_accepted_messages() {
    const auto blur = parse_page_message("ksub:blur");
    CHECK(blur && blur->kind == PageMessage::Kind::blur && blur->value.empty());

    const auto text = parse_page_message("ksub:focus:text:a:b " + chinese);
    CHECK(text && text->kind == PageMessage::Kind::focus && text->value == "a:b " + chinese);
    CHECK(text && !text->multiline && !text->password && !text->key_events);

    const auto empty = parse_page_message("ksub:focus:text:");
    CHECK(empty && empty->value.empty());

    const auto multiline = parse_page_message("ksub:focus:multiline:a\nb");
    CHECK(multiline && multiline->multiline && multiline->value == "a\nb");

    const auto keys = parse_page_message("ksub:focus:keys:2026-01-02T03:04:05");
    CHECK(keys && keys->key_events && !keys->multiline && keys->value == "2026-01-02T03:04:05");

    const auto password = parse_page_message("ksub:focus:password");
    CHECK(password && password->password && password->value.empty());

    CHECK(parse_page_message("ksub:focus:text:" + std::string(256, 'a')));
}

void test_refused_messages() {
    for (const char* message : {
             "", "ksub", "ksub:", "ksub:blur ", "ksub:blur:", "KSUB:BLUR", " ksub:blur", "ksub:focus", "ksub:focus:",
             "ksub:focus:text", "ksub:focus:other:a", "ksub:focus:password:", "ksub:focus:password:secret", "blur",
             "{\"kind\":\"focus\"}", "ksub:focus:text:a\nb", "ksub:focus:text:a\tb", "ksub:focus:multiline:a\rb",
             "ksub:focus:keys:\x7F",
         }) {
        CHECK(!parse_page_message(message));
    }
    CHECK(!parse_page_message("ksub:focus:text:" + std::string(257, 'a')));
    CHECK(!parse_page_message(std::string_view("ksub:blur\0", 10)));
    CHECK(!parse_page_message(std::string_view("ksub:focus:text:\0", 17)));
}

// key 是说明按键的 JSON 成员，typed 是它打出的文字，写成 JSON 字符串。
Calls key_press(const std::string& key, const std::string& typed) {
    const std::string method = "Input.dispatchKeyEvent";
    const std::string down = typed.empty() ? R"({"type":"rawKeyDown",)" + key + "}"
                                           : R"({"type":"keyDown",)" + key + R"(,"text":)" + typed +
                                                 R"(,"unmodifiedText":)" + typed + "}";
    return Calls{DevToolsCall{method, down}, DevToolsCall{method, R"({"type":"keyUp",)" + key + "}"}};
}

Calls insertion(const std::string& typed) {
    return Calls{DevToolsCall{"Input.insertText", R"({"text":)" + typed + "}"}};
}

Calls joined(const std::vector<Calls>& parts) {
    Calls all;
    for (const Calls& part : parts) {
        all.insert(all.end(), part.begin(), part.end());
    }
    return all;
}

void test_keyboard_calls() {
    const Calls backspace = key_press(R"("key":"Backspace","code":"Backspace","windowsVirtualKeyCode":8)", "");
    const Calls enter = key_press(R"("key":"Enter","code":"Enter","windowsVirtualKeyCode":13)", quoted("\\u000d"));
    CHECK(backspace.size() == 2 && enter.size() == 2);

    CHECK(keyboard_calls("").empty());
    CHECK(keyboard_calls("a" + chinese) == insertion(quoted("a" + chinese)));
    CHECK(keyboard_calls("say \"\\\"") == insertion(quoted("say \\\"\\\\\\\"")));
    CHECK(keyboard_calls("ab\b\bc\n") ==
          joined({insertion(quoted("ab")), backspace, backspace, insertion(quoted("c")), enter}));
    CHECK(keyboard_calls("\r\n") == enter);
    CHECK(keyboard_calls("\n\n") == joined({enter, enter}));
    CHECK(keyboard_calls("a\t\x1B\x7F" "b") == insertion(quoted("ab")));
    CHECK(keyboard_calls("\xE4\xB8") == insertion(quoted(replacement)));

    const Calls five = key_press(R"("key":"5","code":"Digit5","windowsVirtualKeyCode":53)", quoted("5"));
    const Calls small_p = key_press(R"("key":"p","code":"KeyP","windowsVirtualKeyCode":80)", quoted("p"));
    const Calls big_p = key_press(R"("key":"P","code":"KeyP","windowsVirtualKeyCode":80)", quoted("P"));
    CHECK(keyboard_calls("5: p\bP" + chinese + "\n", true) == joined({five, small_p, backspace, big_p, enter}));
}

void test_json_string() {
    CHECK(json_string("") == "\"\"");
    CHECK(json_string("a/b " + chinese) == quoted("a/b " + chinese));
    CHECK(json_string("\"\\") == quoted("\\\"\\\\"));
    CHECK(json_string(std::string_view("\0\x01\n\x1F\x7F", 5)) == quoted("\\u0000\\u0001\\n\\u001f\\u007f"));
    CHECK(json_string("\xF0\x9F\x8E\xAE") == quoted("\xF0\x9F\x8E\xAE"));
    // 依次是：多余的后续字节、被截断、过长编码、代理项、超出范围。
    CHECK(json_string("a\x80z") == quoted("a" + replacement + "z"));
    CHECK(json_string("\xE4\xB8z") == quoted(replacement + "z"));
    CHECK(json_string("\xF0\x9F\x8E") == quoted(replacement));
    CHECK(json_string("\xC0\xAF") == quoted(replacement + replacement));
    CHECK(json_string("\xED\xA0\x80") == quoted(replacement + replacement + replacement));
    CHECK(json_string("\xF4\x90\x80\x80") == quoted(replacement + replacement + replacement + replacement));
    CHECK(json_string("\xFF") == quoted(replacement));
}

}  // namespace

void test_page_messages() {
    // 脚本本身由 focus_script.test.js 运行。
    CHECK(ksub::focus_script().find("window.chrome?.webview") != std::string_view::npos);
    test_accepted_messages();
    test_refused_messages();
    test_keyboard_calls();
    test_json_string();
}
