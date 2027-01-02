// 从 src/core/page_messages.cpp 取出脚本，在模拟的页面里运行。
// 这里预期的消息和 page_messages_tests.cpp 读取的相同。
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const SOURCE = fs.readFileSync(path.join(__dirname, "..", "src", "core", "page_messages.cpp"), "utf8");
const SCRIPT = SOURCE.match(/R"js\(([\s\S]*?)\)js"/)[1];

class FakeElement {
  constructor(localName, properties = {}) {
    this.localName = localName;
    if (localName === "input") Object.assign(this, { type: "text", value: "" });
    if (localName === "textarea") this.value = "";
    Object.assign(this, { autocomplete: "", disabled: false, isContentEditable: false, readOnly: false }, properties);
  }

  matches(selector) {
    assert.equal(selector, ":disabled");
    return this.disabled;
  }

  contains(element) {
    return element === this;
  }
}

class FakeStyleSheet {
  replaceSync(text) {
    this.text = text;
  }
}

const input = (type, value = "", properties = {}) => new FakeElement("input", { type, value, ...properties });

// sendsFocusEvents 为 false 时，模拟窗口没有激活的页面：焦点会移动，但没有事件。
function openPage({ webview = true, sendsFocusEvents = true, focused = null } = {}) {
  const messages = [];
  const listeners = {};
  const document = {
    activeElement: focused,
    adoptedStyleSheets: [],
    addEventListener: (type, listener) => { (listeners[type] ??= []).push(listener); },
  };
  const window = webview ? { chrome: { webview: { postMessage: (message) => messages.push(message) } } } : {};
  vm.runInNewContext(SCRIPT, { CSSStyleSheet: FakeStyleSheet, document, window });

  const dispatch = (type, event) => (listeners[type] ?? []).forEach((listener) => listener(event));
  const body = new FakeElement("body");
  const focus = (element) => {
    const previous = document.activeElement;
    if (element === previous) return;
    document.activeElement = body;
    if (previous && sendsFocusEvents) dispatch("focusout", { target: previous, relatedTarget: element });
    document.activeElement = element ?? body;
    if (element && sendsFocusEvents) dispatch("focusin", { target: element, relatedTarget: previous });
  };
  return {
    focus,
    listeners,
    styles: document.adoptedStyleSheets.map((sheet) => sheet.text),
    press(element, focusTarget = element) {
      dispatch("pointerdown", { target: element });
      focus(focusTarget);
      dispatch("click", { target: element });
    },
    take: () => messages.splice(0),
  };
}

function openedPage(options) {
  const page = openPage(options);
  assert.deepEqual(page.take(), ["ksub:blur"]);
  return page;
}

test("the script does nothing in an ordinary browser", () => {
  const page = openPage({ webview: false });
  assert.deepEqual(page.listeners, {});
  assert.deepEqual(page.styles, []);
  assert.doesNotThrow(() => vm.runInNewContext(SCRIPT, { document: {}, window: { chrome: {} } }));
});

test("every document first clears the focus of the previous one", () => {
  openedPage();
  openedPage();
  assert.deepEqual(openPage({ focused: input("text", "a") }).take(), ["ksub:focus:text:a"]);
});

test("date fields have no button for a calendar the headset cannot show", () => {
  const { styles } = openedPage();
  assert.equal(styles.length, 1);
  assert.match(styles[0], /^::-webkit-calendar-picker-indicator \{ display: none/);
});

test("fields that take text are reported with their text", () => {
  const page = openedPage();
  for (const type of ["text", "search", "url", "tel", "email", "number"]) {
    page.focus(input(type, "1:2"));
    assert.deepEqual(page.take(), ["ksub:focus:text:1:2"], type);
  }
  for (const type of ["date", "datetime-local", "month", "time", "week"]) {
    page.focus(input(type, "2026"));
    assert.deepEqual(page.take(), ["ksub:focus:keys:2026"], type);
  }
  page.focus(new FakeElement("textarea", { value: "a\nb" }));
  assert.deepEqual(page.take(), ["ksub:focus:multiline:a\nb"]);
  page.focus(new FakeElement("div", { isContentEditable: true, innerText: "c" }));
  assert.deepEqual(page.take(), ["ksub:focus:multiline:c"]);
  page.focus(null);
  assert.deepEqual(page.take(), ["ksub:blur"]);
});

test("other elements are not reported", () => {
  const page = openedPage();
  const others = [
    ...["checkbox", "radio", "button", "submit", "file", "range", "color"].map((type) => input(type, "x")),
    input("text", "x", { readOnly: true }),
    input("text", "x", { disabled: true }),
    input("datetime-local", "x", { readOnly: true }),
    new FakeElement("textarea", { readOnly: true }),
    new FakeElement("button"),
    new FakeElement("select", { value: "x" }),
  ];
  for (const element of others) page.press(element);
  assert.deepEqual(page.take(), []);
  page.focus(input("text"));
  page.focus(others[0]);
  assert.deepEqual(page.take(), ["ksub:focus:text:", "ksub:blur"]);
});

test("passwords are never sent", () => {
  const page = openedPage();
  page.press(input("password", "secret"));
  page.focus(input("text", "secret", { autocomplete: "current-password" }));
  assert.deepEqual(page.take(), ["ksub:focus:password", "ksub:focus:password"]);
});

test("moving between fields does not close the keyboard", () => {
  const page = openedPage();
  page.press(input("text", "a"));
  page.press(input("text", "b"));
  assert.deepEqual(page.take(), ["ksub:focus:text:a", "ksub:focus:text:b"]);
});

test("pressing the focused field again asks for the keyboard again", () => {
  const page = openedPage();
  const field = input("text", "a");
  page.press(field);
  field.value = "ab";
  page.press(field);
  assert.deepEqual(page.take(), ["ksub:focus:text:a", "ksub:focus:text:ab"]);
  page.press(new FakeElement("button"), null);
  assert.deepEqual(page.take(), ["ksub:blur"]);
});

test("a page without focus events reports focus after a press", () => {
  const page = openedPage({ sendsFocusEvents: false });
  page.press(input("text", "a"));
  page.press(input("number", "2"));
  page.press(new FakeElement("button"), null);
  assert.deepEqual(page.take(), ["ksub:focus:text:a", "ksub:focus:text:2", "ksub:blur"]);
});

test("a field that became read-only is no longer reported", () => {
  const page = openedPage();
  const field = input("text", "a");
  page.press(field);
  field.readOnly = true;
  page.press(field);
  assert.deepEqual(page.take(), ["ksub:focus:text:a", "ksub:blur"]);
});

test("values are cut at 256 bytes between characters and lose control characters", () => {
  const sent = (value, properties) => {
    const page = openedPage();
    page.focus(input("text", value, properties));
    return page.take()[0].slice("ksub:focus:text:".length);
  };
  assert.equal(sent("a".repeat(300)), "a".repeat(256));
  assert.equal(sent("中".repeat(100)), "中".repeat(85));
  assert.equal(sent("a" + "🎮".repeat(100)), "a" + "🎮".repeat(63));
  assert.equal(sent("é".repeat(200)), "é".repeat(128));
  assert.equal(sent("a\tb\u0000c\u007fd"), "a b c d");
  assert.equal(sent("a\ud800b"), "a\ufffdb");
});
