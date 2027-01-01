const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const {
  formatDuration,
  formatEventTime,
  formatUtcOffset,
  messageParts,
} = require("../kanshasai_subtitle_renderer/static/ui-helpers.js");
const { createTranslator, interpolate } = require("../kanshasai_subtitle_renderer/static/client-i18n.js");

const STATIC_DIR = path.join(__dirname, "..", "kanshasai_subtitle_renderer", "static");
const PANEL_DIR = path.join(STATIC_DIR, "panel");

// 像浏览器里的普通脚本一样运行，读写的全局对象由测试提供。
const runScripts = (globals, ...filenames) => {
  const context = vm.createContext(globals);
  for (const filename of filenames) {
    vm.runInContext(fs.readFileSync(path.join(STATIC_DIR, filename), "utf8"), context, { filename });
  }
};

// 等脚本处理完已经有回答的请求。
const settle = () => new Promise(setImmediate);

test("createTranslator looks up page translations and falls back to the source text", () => {
  const { translate, t } = createTranslator({
    "大小 {0}": "Size {0}",
    "距开演还有 {0}（{1}）": "Starts in {0} ({1})",
  });
  assert.equal(translate("大小 {0}"), "Size {0}");
  assert.equal(translate("没有译文"), "没有译文");
  assert.equal(t("大小 {0}", "1.50 MB"), "Size 1.50 MB");
  assert.equal(
    t("距开演还有 {0}（{1}）", "5 分 3 秒", "2026/12/30 20:00:00"),
    "Starts in 5 分 3 秒 (2026/12/30 20:00:00)",
  );
  assert.equal(t("没有译文 {0}", "值"), "没有译文 值");
});

test("interpolate fills repeated numbered slots and leaves other braces alone", () => {
  assert.equal(interpolate("{0} + {1} = {0}", "a", "b"), "a + b = a");
  assert.equal(interpolate("plain"), "plain");
  assert.equal(interpolate("{name} and {0}", "x"), "{name} and x");
});

test("formatDuration formats days, hours, minutes, and seconds through the translator", () => {
  for (const [seconds, text] of [
    [-10, "0 秒"],
    [59.9, "59 秒"],
    [60, "1 分 0 秒"],
    [3599, "59 分 59 秒"],
    [3600, "1 小时 0 分"],
    [86399, "23 小时 59 分"],
    [3 * 86400 + 5 * 3600 + 59 * 60, "3 天 5 小时"],
  ]) {
    assert.equal(formatDuration(seconds, interpolate), text);
  }
  const { t } = createTranslator({ "{0} 分 {1} 秒": "{0} min {1} s" });
  assert.equal(formatDuration(125, t), "2 min 5 s");
});

test("formatEventTime keeps the local date and time padded and leaves out zero seconds", () => {
  assert.equal(formatEventTime(new Date(2026, 0, 2, 3, 4, 5)), "2026/01/02 03:04:05");
  assert.equal(formatEventTime(new Date(2026, 11, 26, 20, 0, 0)), "2026/12/26 20:00");
});

test("formatUtcOffset covers negative and part-hour offsets", () => {
  assert.equal(formatUtcOffset(480), "UTC+08:00");
  assert.equal(formatUtcOffset(0), "UTC+00:00");
  assert.equal(formatUtcOffset(-210), "UTC-03:30");
});

test("messageParts separates what happened from what to do", () => {
  assert.deepEqual(messageParts("甲\n乙\n丙"), { cause: "甲", next: "乙\n丙" });
  assert.deepEqual(messageParts("只有原因"), { cause: "只有原因", next: "" });
});

test("each page loads the helper scripts before its own script", () => {
  const template = (name) => (
    fs.readFileSync(path.join(__dirname, "..", "kanshasai_subtitle_renderer", "templates", `${name}.html`), "utf8")
  );
  const base = template("base");
  const helpers = base.indexOf("filename='ui-helpers.js'");
  const i18n = base.indexOf("filename='client-i18n.js'");
  const scripts = base.indexOf("{% block scripts %}");
  const preferences = base.indexOf("filename='preferences.js'");
  assert.ok(helpers !== -1 && helpers < i18n && i18n < preferences && preferences < scripts);
  for (const [page, script] of [["index", "app.js"], ["about", "about.js"]]) {
    const source = template(page);
    assert.ok(source.indexOf("{% block scripts %}") < source.indexOf(`filename='${script}'`), page);
  }
  // 控制台的脚本运行时，“字幕”一栏的元素已经定义好。
  const index = template("index");
  assert.ok(index.indexOf("filename='panel/panel.js'") < index.indexOf("filename='app.js'"));
});

const OFFLINE = Symbol("offline");

// 右上角的菜单：一组按钮，和它们下面的错误提示。
const openMenu = (preference, pressed, values) => {
  const page = { sent: [], reloads: 0, reply: { ok: true }, scheme: { content: "light dark" } };
  const root = { dataset: {} };
  const document = {
    documentElement: root,
    body: { dataset: { messages: "{}" } },
    querySelector: () => page.scheme,
    addEventListener: (type, listener) => { document[type] = listener; },
  };
  const window = { location: { reload: () => { page.reloads += 1; } } };
  const fetch = async (url, options) => {
    if (page.reply === OFFLINE) throw new TypeError("offline");
    page.sent.push([options.method, url, JSON.parse(options.body)]);
    return { ok: page.reply.ok, status: page.reply.ok ? 200 : 500, json: async () => page.reply };
  };
  runScripts({ document, window, fetch }, "client-i18n.js", "preferences.js");

  const lines = { span: { textContent: "" }, ".next": { textContent: "" } };
  const error = { hidden: true, querySelector: (selector) => lines[selector] };
  const group = {
    dataset: { preference },
    querySelectorAll: () => buttons,
    parentElement: { querySelector: () => error },
  };
  const buttons = values.map((value) => ({
    value,
    pressed: value === pressed,
    setAttribute(name, state) { this.pressed = state; },
    closest(selector) { return selector === "[data-preference]" ? group : this; },
  }));
  return Object.assign(page, {
    root,
    pick: async (value) => {
      document.click({ target: buttons.find((button) => button.value === value) });
      await settle();
    },
    pressed: () => buttons.filter((button) => button.pressed).map((button) => button.value),
    error: () => (error.hidden ? null : [lines.span.textContent, lines[".next"].textContent]),
  });
};

test("light and dark are saved, then applied without a reload", async () => {
  const page = openMenu("color_scheme", "system", ["system", "light", "dark"]);
  await page.pick("dark");
  assert.deepEqual(page.sent, [["POST", "/api/config", { color_scheme: "dark" }]]);
  assert.equal(page.root.dataset.colorScheme, "dark");
  assert.equal(page.scheme.content, "dark");
  assert.deepEqual(page.pressed(), ["dark"]);
  await page.pick("system");
  assert.equal("colorScheme" in page.root.dataset, false);
  assert.equal(page.scheme.content, "light dark");
  assert.equal(page.reloads, 0);
});

test("a new language or theme is saved before the page reloads", async () => {
  for (const [preference, before, after] of [["language", "zh-CN", "ja"], ["theme", "default", "film"]]) {
    const page = openMenu(preference, before, [before, after]);
    await page.pick(after);
    assert.deepEqual(page.sent, [["POST", "/api/config", { [preference]: after }]]);
    assert.equal(page.reloads, 1);
  }
});

test("a choice that could not be saved shows the error and changes nothing", async () => {
  for (const [reply, shown] of [
    [OFFLINE, ["无法连接控制台。", "请确认控制台命令行窗口仍在运行，然后重试。"]],
    [{ ok: false, error: "配置保存失败：权限不足。" }, ["配置保存失败：权限不足。", ""]],
  ]) {
    const language = openMenu("language", "zh-CN", ["zh-CN", "ja"]);
    language.reply = reply;
    await language.pick("ja");
    assert.deepEqual(language.error(), shown);
    assert.equal(language.reloads, 0);

    const scheme = openMenu("color_scheme", "light", ["light", "dark"]);
    scheme.reply = reply;
    await scheme.pick("dark");
    assert.deepEqual(scheme.error(), shown);
    assert.deepEqual(scheme.pressed(), ["light"]);
    scheme.reply = { ok: true };
    await scheme.pick("dark");
    assert.equal(scheme.error(), null);
    assert.deepEqual(scheme.pressed(), ["dark"]);

    const theme = openMenu("theme", "default", ["default", "film"]);
    theme.reply = reply;
    await theme.pick("film");
    assert.deepEqual(theme.error(), shown);
    assert.equal(theme.reloads, 0);
    assert.deepEqual(theme.pressed(), ["default"]);
    theme.reply = { ok: true };
    await theme.pick("film");
    assert.equal(theme.error(), null);
    assert.equal(theme.reloads, 1);
  }
});

test("the about page counts down to a show and follows it to the end", () => {
  const rows = [new Date(2026, 11, 26, 20, 0, 0), new Date(2026, 11, 28, 21, 0, 30)].map((start) => {
    const state = { textContent: "" };
    const row = { className: "", querySelector: () => state };
    return { time: { dateTime: start.toISOString(), textContent: "", closest: () => row }, row, state };
  });
  let now = new Date(2026, 11, 26, 19, 58, 30).getTime();
  let tick;
  const messages = { "还有 {0}": "{0} from now", "进行中": "Live now", "已结束": "Ended" };
  const offset = { textContent: "" };
  const list = { dataset: { liveDuration: "3337.967" } };
  const document = {
    hidden: false,
    body: { dataset: { messages: JSON.stringify(messages) } },
    querySelector: (selector) => ({ ".events": list, "#events-offset": offset })[selector],
    querySelectorAll: () => rows.map((row) => row.time),
  };
  const window = { setInterval: (run) => { tick = run; } };
  class FakeDate extends Date {
    static now() { return now; }
  }
  runScripts({ window, document, Date: FakeDate }, "ui-helpers.js", "client-i18n.js", "about.js");
  assert.deepEqual(rows.map((row) => row.time.textContent), ["2026/12/26 20:00", "2026/12/28 21:00:30"]);
  assert.equal(offset.textContent, formatUtcOffset(-new Date(2026, 11, 26).getTimezoneOffset()));
  const shown = (after = 0) => {
    now += after * 1000;
    tick();
    return rows.map(({ row, state }) => [row.className, state.textContent]);
  };
  assert.deepEqual(shown(), [["is-upcoming", "1 分 30 秒 from now"], ["is-upcoming", "2 天 1 小时 from now"]]);
  assert.deepEqual(shown(90)[0], ["is-ongoing", "Live now"]);
  assert.deepEqual(shown(3337)[0], ["is-ongoing", "Live now"]);
  assert.deepEqual(shown(1)[0], ["is-ended", "Ended"]);
});

// 控制台脚本的行为测试：每个选择器对应一个假元素，请求由测试回答。
class FakeNode {
  constructor(tagName = "") {
    Object.assign(this, {
      tagName,
      hidden: false,
      disabled: false,
      checked: false,
      textContent: "",
      className: "",
      value: "",
      dataset: {},
      attributes: {},
      children: [],
      listeners: {},
      parentElement: null,
    });
    this.classList = { contains: (name) => this.className.split(" ").includes(name) };
  }

  addEventListener(type, listener) { (this.listeners[type] ??= []).push(listener); }

  // 事件从触发的元素一级一级传到外层。
  dispatchEvent({ type, ...details }) {
    for (let node = this; node; node = node.parentElement) {
      for (const listener of node.listeners[type] ?? []) listener({ target: this, preventDefault() {}, ...details });
    }
  }

  // 和浏览器一样，放到别处时从原来的地方移走。
  append(...nodes) {
    for (const node of nodes) {
      if (node.parentElement) node.parentElement.children = node.parentElement.children.filter((child) => child !== node);
      node.parentElement = this;
    }
    this.children.push(...nodes);
  }

  replaceChildren(...nodes) {
    this.children = [];
    this.append(...nodes);
  }

  setAttribute(name, value) { this.attributes[name] = String(value); }

  closest(tagName) {
    for (let node = this; node; node = node.parentElement) if (node.tagName === tagName) return node;
    return null;
  }

  contains(node) { return node === this; }

  get text() { return this.textContent + this.children.map((node) => node.text).join("\n"); }
}

// 页面上的脚本共用的 document 事件。
const eventTarget = () => {
  const listeners = {};
  return {
    addEventListener: (type, listener) => { (listeners[type] ??= []).push(listener); },
    dispatchEvent: ({ type }) => { for (const listener of listeners[type] ?? []) listener(); },
  };
};
class FakeEvent {
  constructor(type) { this.type = type; }
}

const savedConfig = (changes = {}) => ({ language: null, color_scheme: "system", theme: "default", ...changes });
const readyStatus = (changes = {}) => ({
  ok: true,
  config_revision: "1",
  vrchat_running: false,
  live_cache: { path: "D:/Cache-WindowsPlayer/x/__data", label: "官方原版" },
  cache_location: { mode: "auto", path: null },
  cache_location_error: null,
  detected_cache_root: "D:/Cache-WindowsPlayer",
  console_url: "http://127.0.0.1:17842/",
  ...changes,
});
const WAIT = Symbol("wait");

const PANEL = "kanshasai-subtitle-renderer-panel";

const openConsole = async (status = readyStatus(), { load, server, missing, messages = {} } = {}) => {
  const nodes = new Map();
  const find = (selector) => {
    if (selector === missing) return null;
    if (!nodes.has(selector)) nodes.set(selector, new FakeNode());
    return nodes.get(selector);
  };
  // “字幕”一栏的元素算出状态行的文字。
  find(PANEL).summary = ["ready", "等待进入 Live 地图"];
  find("#advanced-settings .more-body").append(find("#cache-location"));

  const calls = [];
  const replies = {
    "/api/config": { config: savedConfig(), revision: "1", ...load },
    "/api/status": status,
    "/api/cache-location": WAIT,
    "/api/steamvr": { ok: true, available: false, autolaunch: null },
    ...server,
  };
  const waiting = {};
  const fetch = async (url, options = {}) => {
    const body = options.body ? JSON.parse(options.body) : null;
    calls.push({ url, body });
    const reply = typeof replies[url] === "function" ? replies[url](body) : replies[url];
    if (reply === OFFLINE) throw new TypeError("offline");
    const data = reply === WAIT ? await new Promise((resolve) => { waiting[url] = resolve; }) : reply;
    return { ok: data.ok !== false, json: async () => data };
  };
  const document = {
    hidden: false,
    activeElement: null,
    documentElement: { dataset: {} },
    body: { dataset: { messages: JSON.stringify(messages) } },
    querySelector: find,
    createElement: (tagName) => new FakeNode(tagName),
    ...eventTarget(),
  };
  // 时间不会自己走，由测试触发检查状态。
  const intervals = {};
  const page = { reloads: 0 };
  const window = {
    setInterval: (run, delay) => { intervals[delay] = run; },
    location: { reload: () => { page.reloads += 1; } },
  };
  runScripts({ window, document, fetch, Event: FakeEvent }, "ui-helpers.js", "client-i18n.js", "app.js");
  await settle();

  return Object.assign(page, {
    find,
    document,
    summary: () => [find("#status-summary").dataset.state, find("#status-summary").textContent],
    sent: (url) => calls.filter((call) => call.url === url).map((call) => call.body),
    answer: (url, data) => { replies[url] = data; },
    reply: async (url, data) => {
      waiting[url](data);
      await settle();
    },
    // 和浏览器一样，禁用的按钮点了没有反应。
    click: async (node) => {
      if (!node.disabled) node.dispatchEvent({ type: "click" });
      await settle();
    },
    setAutolaunch: async (checked) => {
      find("#steamvr-autolaunch").checked = checked;
      find("#steamvr-autolaunch").dispatchEvent({ type: "change" });
      await settle();
    },
    checkStatus: async () => {
      intervals[10000]();
      await settle();
    },
  });
};

test("the status line shows what the subtitle section works out", async () => {
  const page = await openConsole();
  assert.deepEqual(page.summary(), ["ready", "等待进入 Live 地图"]);
  page.find(PANEL).summary = ["idle", "不显示字幕"];
  page.document.dispatchEvent(new FakeEvent("kanshasai-subtitle-renderer:panel"));
  assert.deepEqual(page.summary(), ["idle", "不显示字幕"]);
  // 元素还没有准备好。
  page.find(PANEL).summary = undefined;
  page.document.dispatchEvent(new FakeEvent("kanshasai-subtitle-renderer:panel"));
  assert.deepEqual(page.summary(), ["idle", "正在检查…"]);
});

test("a missing cache is not a problem", async () => {
  const page = await openConsole(readyStatus({ live_cache: { path: null, label: "未找到" }, detected_cache_root: null }));
  assert.deepEqual(page.summary(), ["ready", "等待进入 Live 地图"]);
  for (const id of ["#issues", "#warnings", "#refresh-button"]) assert.equal(page.find(id).hidden, true, id);
  assert.equal(page.find("#cache-path").placeholder, "未检测到 VRChat 缓存");
  assert.deepEqual(
    page.find("#status-list").children.map((row) => row.text),
    ["VRChat\n未运行", "Live 缓存\n未找到", "控制台地址\nhttp://127.0.0.1:17842/"],
  );
});

test("a lost connection is reported once and goes away", async () => {
  const load = { load_error: "配置读取失败，已回退默认值：文件格式无效。" };
  const page = await openConsole(readyStatus(), { load });
  page.answer("/api/status", OFFLINE);
  await page.checkStatus();
  assert.deepEqual(page.summary(), ["error", "无法检查服务状态"]);
  const [row] = page.find("#issues").children[0].children;
  // 第一行是原因，后面是要做的事。
  assert.deepEqual(row.children.map((line) => [line.className, line.textContent]), [
    ["", "无法连接控制台。"],
    ["next", "请确认控制台命令行窗口仍在运行，然后重试。"],
  ]);
  assert.equal(page.find("#warnings").hidden, true);
  assert.equal(page.find("#refresh-button").hidden, false);
  page.answer("/api/status", readyStatus());
  await page.click(page.find("#refresh-button"));
  assert.equal(page.find("#issues").hidden, true);
  assert.deepEqual(page.summary(), ["ready", "等待进入 Live 地图"]);
});

test("a settings file that cannot be read is reported with what to do", async () => {
  const load = { load_error: "配置读取失败，已回退默认值：文件格式无效。" };
  const page = await openConsole(readyStatus(), { load });
  assert.equal(
    page.find("#warnings").text,
    "配置读取失败，已回退默认值：文件格式无效。修改不会保存。\n"
    + "请检查或删除运行目录下的 kanshasai-subtitle-renderer.config.json，然后刷新页面。",
  );
  assert.equal(page.find("#refresh-button").hidden, false);
  // 服务器写的部分已经翻译，页面自己的部分用同一种语言。
  const english = await openConsole(readyStatus(), {
    load: { load_error: "Could not read." },
    messages: { "{0}{1}": "{0} {1}", "修改不会保存。": "Changes will not be saved." },
  });
  assert.match(english.find("#warnings").text, /^Could not read\. Changes will not be saved\.\n/);
});

test("status checks run one at a time and stop while the page is hidden", async () => {
  const page = await openConsole();
  const checks = () => page.sent("/api/status").length;
  page.answer("/api/status", WAIT);
  await page.checkStatus();
  await page.checkStatus();
  assert.equal(checks(), 2);
  await page.reply("/api/status", readyStatus());
  page.document.hidden = true;
  await page.checkStatus();
  assert.equal(checks(), 2);
  page.document.hidden = false;
  page.document.dispatchEvent(new FakeEvent("visibilitychange"));
  await settle();
  assert.equal(checks(), 3);
});

test("details are not rebuilt while the status stays the same", async () => {
  const page = await openConsole();
  const [first] = page.find("#status-list").children;
  await page.checkStatus();
  assert.equal(page.find("#status-list").children[0], first);
  page.answer("/api/status", readyStatus({ vrchat_running: true }));
  await page.checkStatus();
  assert.notEqual(page.find("#status-list").children[0], first);
});

test("the cache location is saved with Enter and stays focused while it is saved", async () => {
  const page = await openConsole();
  const input = page.find("#cache-path");
  assert.equal(input.placeholder, "D:/Cache-WindowsPlayer");
  input.value = "D:/VRChat";
  // 用输入法选字时按的 Enter 不算。
  input.dispatchEvent({ type: "keydown", key: "Enter", isComposing: true });
  assert.deepEqual(page.sent("/api/cache-location"), []);
  input.dispatchEvent({ type: "keydown", key: "Enter", isComposing: false });
  assert.deepEqual(page.sent("/api/cache-location"), [{ path: "D:/VRChat", browse: false }]);
  assert.equal(input.readOnly, true);
  assert.equal(input.disabled, false);
  assert.equal(page.find("#cache-location-browse").disabled, true);
  const location = { mode: "manual", path: "D:/VRChat/Cache-WindowsPlayer" };
  page.answer("/api/status", readyStatus({ cache_location: location }));
  await page.reply("/api/cache-location", { ok: true, cache_location: location });
  assert.equal(input.readOnly, false);
  assert.equal(page.find("#cache-location-browse").disabled, false);
  assert.equal(input.value, "D:/VRChat/Cache-WindowsPlayer");
  input.dispatchEvent({ type: "blur" });
  assert.equal(page.sent("/api/cache-location").length, 1);
  input.value = "D:/wrong";
  input.dispatchEvent({ type: "blur" });
  await page.reply("/api/cache-location", { ok: false, error: "找不到这个缓存位置。\n请检查路径后重试。" });
  assert.equal(page.find("#cache-location-message").text, "缓存位置设置失败\n找不到这个缓存位置。\n请检查路径后重试。");
});

test("a saved cache location that no longer works is fixed on the first screen", async () => {
  const broken = "上次保存的缓存位置不可用，已改用自动检测。\n请在“VRChat 缓存位置”里清空或重新填写有效路径。";
  const page = await openConsole(readyStatus({ cache_location_error: broken }));
  const home = () => page.find("#cache-location").parentElement;
  assert.equal(page.find("#warnings").text, broken);
  assert.equal(home(), page.find("#status"));
  page.find("#cache-path").dispatchEvent({ type: "blur" });
  assert.deepEqual(page.sent("/api/cache-location"), [{ path: null, browse: false }]);
  page.answer("/api/status", readyStatus());
  await page.reply("/api/cache-location", { ok: true, cache_location: { mode: "auto", path: null } });
  assert.equal(page.find("#warnings").hidden, true);
  assert.equal(home(), page.find("#advanced-settings .more-body"));
});

test("cancelling the folder dialog keeps text that has not been confirmed", async () => {
  const page = await openConsole();
  const browse = page.find("#cache-location-browse");
  page.find("#cache-path").value = "D:/half-typed";
  let keepsFocus = false;
  browse.dispatchEvent({ type: "mousedown", preventDefault: () => { keepsFocus = true; } });
  assert.equal(keepsFocus, true);
  await page.click(browse);
  assert.deepEqual(page.sent("/api/cache-location"), [{ path: "D:/half-typed", browse: true }]);
  await page.reply("/api/cache-location", { ok: true, cancelled: true });
  assert.equal(page.find("#cache-path").value, "D:/half-typed");
  assert.equal(page.find("#cache-path").readOnly, false);
  assert.equal(page.find("#cache-location-message").text, "");
});

test("the page works in the SteamVR panel, which has no folder button", async () => {
  const page = await openConsole(readyStatus(), { missing: "#cache-location-browse" });
  page.find("#cache-path").value = "D:/VRChat";
  page.find("#cache-path").dispatchEvent({ type: "blur" });
  await page.reply("/api/cache-location", { ok: true, cache_location: { mode: "manual", path: "D:/VRChat" } });
  assert.equal(page.find("#cache-location-message").text, "已使用这个缓存位置");
});

const steamvr = (autolaunch) => ({ ok: true, available: true, autolaunch });
const openWithSteamvr = (reply) => openConsole(readyStatus(), { server: { "/api/steamvr": reply } });

test("starting with SteamVR is offered only when the overlay is available", async () => {
  for (const [reply, hidden, checked] of [
    [{ ok: true, available: false, autolaunch: null }, true, false],
    [steamvr(false), false, false],
    [steamvr(true), false, true],
  ]) {
    const page = await openWithSteamvr(reply);
    assert.equal(page.find("#steamvr-settings").hidden, hidden);
    assert.equal(page.find("#steamvr-autolaunch").checked, checked);
  }
});

test("an unknown SteamVR setting is not shown as off and is read again when the section opens", async () => {
  const page = await openWithSteamvr(steamvr(null));
  const input = page.find("#steamvr-autolaunch");
  const section = page.find("#advanced-settings");
  assert.equal(page.find("#steamvr-hint").hidden, false);
  assert.equal(input.disabled, true);
  page.answer("/api/steamvr", steamvr(true));
  section.open = true;
  // 已经读到时不再重复读取。
  for (let count = 0; count < 2; count += 1) {
    section.dispatchEvent({ type: "toggle" });
    await settle();
  }
  assert.equal(page.sent("/api/steamvr").length, 2);
  assert.equal(page.find("#steamvr-hint").hidden, true);
  assert.equal(input.disabled, false);
  assert.equal(input.checked, true);
});

test("starting with SteamVR is saved by SteamVR, not in the settings", async () => {
  const page = await openWithSteamvr(steamvr(false));
  page.answer("/api/steamvr", steamvr(true));
  await page.setAutolaunch(true);
  assert.deepEqual(page.sent("/api/steamvr"), [null, { autolaunch: true }]);
  assert.equal(page.find("#steamvr-autolaunch").checked, true);
  assert.deepEqual(page.sent("/api/config"), [null]);
});

test("the SteamVR check box is off while it is saved and goes back when SteamVR refuses", async () => {
  const page = await openWithSteamvr(steamvr(false));
  const input = page.find("#steamvr-autolaunch");
  page.answer("/api/steamvr", WAIT);
  await page.setAutolaunch(true);
  assert.equal(input.disabled, true);
  await page.reply("/api/steamvr", { ok: false, error: "SteamVR 没有保存这项设置。" });
  assert.equal(input.disabled, false);
  assert.equal(input.checked, false);
  assert.equal(page.find("#steamvr-message").text, "自动启动设置失败\nSteamVR 没有保存这项设置。");
});

// 另一个页面也能改的配置。
const openShared = async () => {
  const shared = { config: savedConfig(), location: { mode: "auto", path: null } };
  const revision = () => JSON.stringify(shared);
  const page = await openConsole(null, {
    server: {
      "/api/config": () => ({ config: { ...shared.config }, revision: revision() }),
      "/api/status": () => readyStatus({ config_revision: revision(), cache_location: shared.location }),
    },
  });
  return [shared, page];
};

test("the settings are read again only after they changed", async () => {
  const [shared, page] = await openShared();
  await page.checkStatus();
  assert.equal(page.sent("/api/config").length, 1);
  shared.config.subtitle_pack = "b";
  await page.checkStatus();
  await page.checkStatus();
  assert.equal(page.sent("/api/config").length, 2);
  assert.equal(page.reloads, 0);
});

test("a cache location chosen on the other page is shown and not written back", async () => {
  const [shared, page] = await openShared();
  const input = page.find("#cache-path");
  shared.location = { mode: "manual", path: "D:/one" };
  await page.checkStatus();
  assert.equal(input.value, "D:/one");
  input.dispatchEvent({ type: "blur" });
  assert.deepEqual(page.sent("/api/cache-location"), []);
  input.value = "D:/half-typed";
  shared.location = { mode: "manual", path: "D:/two" };
  await page.checkStatus();
  assert.equal(input.value, "D:/half-typed");
});

test("a language, colour scheme or theme chosen on the other page reloads this one", async () => {
  for (const [key, value] of [["language", "ja"], ["color_scheme", "dark"], ["theme", "film"]]) {
    const [shared, page] = await openShared();
    await page.checkStatus();
    assert.equal(page.reloads, 0);
    shared.config[key] = value;
    await page.checkStatus();
    assert.equal(page.reloads, 1, key);
  }
  // 在这个页面换的外观已经生效。
  const [shared, page] = await openShared();
  page.document.documentElement.dataset.colorScheme = "dark";
  shared.config.color_scheme = "dark";
  await page.checkStatus();
  assert.equal(page.reloads, 0);
});

test("a reload waits for a typed subtitle path and a running import", async () => {
  const [shared, page] = await openShared();
  shared.config.language = "ja";
  for (const [busy, reloads] of [[true, 0], [false, 1]]) {
    page.find(PANEL).busy = busy;
    await page.checkStatus();
    assert.equal(page.reloads, reloads);
  }
});

test("a reload waits until a typed cache location is confirmed or taken back", async () => {
  const [shared, page] = await openShared();
  page.find("#cache-path").value = "D:/typed";
  shared.config.language = "ja";
  await page.checkStatus();
  assert.equal(page.reloads, 0);
  page.find("#cache-path").value = "";
  await page.checkStatus();
  assert.equal(page.reloads, 1);
});

// “字幕”一栏的元素。它是模块，只引入同一文件夹里的译文。这里去掉那一行，把译文当作全局变量，像普通脚本一样运行。
const PANEL_IMPORT = 'import messages from "./messages.js";\n';
const PANEL_SOURCE = fs.readFileSync(path.join(PANEL_DIR, "panel.js"), "utf8");
const PANEL_MESSAGES = (() => {
  const source = fs.readFileSync(path.join(PANEL_DIR, "messages.js"), "utf8");
  return JSON.parse(source.slice(source.indexOf("{"), source.lastIndexOf("}") + 1));
})();

// 元素自己建出全部内容，所以这里的假元素记录子元素，并能按标签、样式类和属性查找。
class PanelNode {
  constructor(tagName, document) {
    Object.assign(this, {
      tagName: tagName.toUpperCase(),
      ownerDocument: document,
      hidden: false,
      disabled: false,
      checked: false,
      className: "",
      value: "",
      ownText: "",
      dataset: {},
      attributes: {},
      childNodes: [],
      listeners: {},
      parentElement: null,
    });
  }

  get children() { return this.childNodes.filter((node) => node instanceof PanelNode); }

  get textContent() { return this.ownText + this.childNodes.map((node) => node.textContent).join(""); }

  set textContent(text) {
    this.childNodes = [];
    this.ownText = text;
  }

  // 和浏览器一样，放到别处时从原来的地方移走；文字成为文字节点。
  append(...contents) {
    for (const content of contents) {
      if (!(content instanceof PanelNode)) {
        this.childNodes.push({ textContent: String(content) });
        continue;
      }
      const parent = content.parentElement;
      if (parent) parent.childNodes = parent.childNodes.filter((node) => node !== content);
      content.parentElement = this;
      this.childNodes.push(content);
    }
  }

  replaceChildren(...contents) {
    for (const node of this.children) node.parentElement = null;
    this.childNodes = [];
    this.append(...contents);
  }

  setAttribute(name, value) { this.attributes[name] = String(value); }

  getAttribute(name) { return this.attributes[name] ?? null; }

  hasAttribute(name) { return name in this.attributes; }

  addEventListener(type, listener) { (this.listeners[type] ??= []).push(listener); }

  // 事件从触发的元素一级一级传到外层。
  dispatchEvent(event) {
    const details = { preventDefault() {}, ...event, target: this };
    for (let node = this; node; node = node.parentElement) {
      for (const listener of node.listeners[event.type] ?? []) listener(details);
    }
  }

  matches(selector) {
    if (selector.startsWith(".")) return this.className.split(" ").includes(selector.slice(1));
    if (selector === "[data-pack]") return "pack" in this.dataset;
    return this.tagName === selector.toUpperCase();
  }

  get descendants() { return this.children.flatMap((node) => [node, ...node.descendants]); }

  querySelectorAll(selector) { return this.descendants.filter((node) => node.matches(selector)); }

  closest(selector) {
    for (let node = this; node; node = node.parentElement) if (node.matches(selector)) return node;
    return null;
  }

  contains(node) { return node === this || this.descendants.includes(node); }

  focus() { this.ownerDocument.activeElement = this; }
}

// 页面的事件。元素离开页面时用 signal 取消监听。
const pageEvents = () => {
  const listeners = [];
  return {
    addEventListener: (type, listener, { signal } = {}) => {
      const entry = { type, listener };
      listeners.push(entry);
      signal?.addEventListener("abort", () => listeners.splice(listeners.indexOf(entry), 1));
    },
    emit: (type) => { for (const entry of [...listeners]) if (entry.type === type) entry.listener({ type }); },
    count: () => listeners.length,
  };
};

const showClock = (clock = {}, selection = null) => ({
  ok: true,
  clock: { state: "unknown", position: null, in_world: false, ...clock },
  selection,
});

const UPLOAD_LIMITS = { suffixes: [".ass", ".srt", ".ttf", ".zip"], names: ["subtitles.json"], max_bytes: 1000, max_files: 4 };

// 和服务器一样：单个字幕文件的编号带扩展名，名称不带；文件夹的编号和名称都是文件夹名。
const subtitleList = (ids, changes = {}) => ({
  ok: true,
  packs: ids.map((id) => ({
    id,
    ok: true,
    title: id.replace(/\.ass$/, ""),
    file: id.endsWith(".ass") ? id : "live.ass",
    languages: [],
    author: "",
  })),
  skipped: 0,
  upload: UPLOAD_LIMITS,
  renderer: "ready",
  selection: { pack: ids[0], language: null },
  ...changes,
});

const HOST_API = "/plugins/kanshasai-subtitle-renderer/api/";

// 把元素放进页面。reply 回答字幕列表、选择和导入的请求：[状态码, 回答]，没有回答表示内容不是 JSON，null 表示连不上。
// 演出进度、状态、配置和缓存位置由 page.server 回答，写法相同。
const openPanel = async (reply, { attributes = {}, clock = {} } = {}) => {
  const base = attributes["api-base"] ?? "/api/";
  const page = {
    calls: [],
    timers: new Map(),
    server: {
      "subtitles/clock": [200, showClock(clock)],
      status: [200, readyStatus()],
      config: [200, { ok: true, revision: "1", config: savedConfig(), load_error: null }],
      "cache-location": [200, { ok: true, cache_location: { mode: "auto", path: null } }],
    },
  };
  const documentEvents = pageEvents();
  const windowEvents = pageEvents();
  const document = {
    hidden: false,
    activeElement: null,
    createElement: (tagName) => new PanelNode(tagName, document),
    addEventListener: documentEvents.addEventListener,
  };
  const fetch = async (url, { body, headers } = {}) => {
    // 上传的内容记成 [相对路径, 文件内容]。
    const sent = body instanceof FormData
      ? await Promise.all(body.getAll("files").map(async (file) => [file.name, await file.text()]))
      : body && JSON.parse(body);
    const name = url.startsWith(base) ? url.slice(base.length) : url;
    page.calls.push({ url, name, body: sent, headers });
    const answer = await (name in page.server ? page.server[name] : reply(url, sent));
    if (!answer) throw new TypeError("offline");
    const [status, data] = answer;
    return { ok: status < 400, status, json: async () => JSON.parse(data ? JSON.stringify(data) : "<html>") };
  };
  let Panel;
  class HostElement extends PanelNode {
    constructor() { super(PANEL, document); }

    // 和浏览器一样，元素关心的属性变了会通知它。
    setAttribute(name, value) {
      super.setAttribute(name, value);
      if (Panel.observedAttributes.includes(name)) this.attributeChangedCallback(name);
    }

    removeAttribute(name) {
      delete this.attributes[name];
      if (Panel.observedAttributes.includes(name)) this.attributeChangedCallback(name);
    }
  }
  const globals = {
    messages: PANEL_MESSAGES,
    HTMLElement: HostElement,
    customElements: { define: (tagName, element) => { page.defined = tagName; Panel = element; } },
    document,
    window: { addEventListener: windowEvents.addEventListener },
    fetch,
    // 时间不会自己走，由测试触发。
    setInterval: (run, delay) => { page.timers.set(delay, run); return delay; },
    clearInterval: (delay) => page.timers.delete(delay),
    Event: FakeEvent,
    Intl,
    AbortController,
    FormData,
  };
  const script = PANEL_SOURCE.replace(PANEL_IMPORT, "");
  // 除了译文，模块不引入别的文件，也不导出东西。
  assert.ok(PANEL_SOURCE.includes(PANEL_IMPORT));
  assert.doesNotMatch(script, /^\s*(import|export)\b/m);
  vm.runInContext(script, vm.createContext(globals), { filename: "panel.js" });
  const host = new Panel();
  // 值为 null 的属性不写。
  for (const [name, value] of Object.entries({ lang: "zh-CN", "api-base": base, ...attributes })) {
    if (value !== null) host.setAttribute(name, value);
  }
  host.connectedCallback();
  await settle();

  const shown = (notice) => (notice.hidden ? null : [
    notice.attributes.role,
    ...notice.children.map((line) => [line.className, line.textContent].filter(Boolean).join("|")),
  ]);
  const problems = (notice) => (notice.hidden ? null : notice.children[0].children.map((row) => (
    row.children.map((line) => [line.className, line.textContent].filter(Boolean).join("|"))
  )));
  const part = () => {
    const [status, hint, listTitle, list, message, requirements, field] = host.children;
    const [summary, issues, warnings] = [status.children[0].children[0], status.children[1], status.children[2]];
    const [label, input, actions, dropHint, importMessage] = field.children;
    return {
      status, summary, issues, warnings, hint, listTitle, list, message, requirements,
      field, label, input, actions, dropHint, importMessage,
    };
  };
  return Object.assign(page, {
    host,
    document,
    documentEvents,
    windowEvents,
    part,
    get list() { return part().list; },
    get path() { return part().input; },
    get actionButtons() { return part().actions.children; },
    summary: () => [part().summary.dataset.state, part().summary.textContent],
    issues: () => problems(part().issues),
    warnings: () => problems(part().warnings),
    hint: () => shown(part().hint),
    message: () => shown(part().message),
    importMessage: () => shown(part().importMessage),
    rows: () => part().list.querySelectorAll("input").map((input) => input.value),
    // 每一行显示的名称，以及旁边的小字。
    names: () => part().list.querySelectorAll(".check-row").map((row) => {
      const [, text] = row.children;
      return [text.childNodes[0].textContent, ...text.children.flatMap((notes) => notes.children.map((note) => note.textContent))];
    }),
    chosen: () => part().list.querySelectorAll("input").filter((input) => input.checked).map((input) => input.value),
    sent: (name) => page.calls.filter((call) => call.name === name).map((call) => call.body),
    tick: async (delay) => {
      page.timers.get(delay)();
      await settle();
    },
    refresh: async () => {
      windowEvents.emit("focus");
      await settle();
    },
    choose: async (pack) => {
      part().list.querySelectorAll("input").find((input) => input.value === pack).dispatchEvent({ type: "click" });
      await settle();
    },
  });
};

test("the element has the status, the list, the folded requirements and the import box, in this order", async () => {
  const page = await openPanel(() => [200, subtitleList(["a"])]);
  assert.equal(page.defined, PANEL);
  const { status, summary, issues, warnings, listTitle, list, label, input, actions, dropHint, requirements } = page.part();
  // 要求在导入的上面。
  assert.deepEqual(
    page.host.children.map((node) => [node.tagName, node.className.split(" ")[0]]),
    [["DIV", "panel-status"], ["DIV", "notice"], ["DIV", "list-title"], ["DIV", "packs"], ["DIV", "notice"], ["DETAILS", "more"], ["DIV", "field"]],
  );
  assert.equal(status.hidden, false);
  assert.deepEqual([summary.className, issues.attributes.role, warnings.attributes.role], ["status-summary num", "alert", "status"]);
  const [listHeading] = listTitle.children;
  assert.deepEqual([listHeading.tagName, listHeading.textContent, listTitle.hidden], ["H2", "检测到以下字幕", false]);
  assert.deepEqual([list.attributes.role, list.attributes["aria-labelledby"]], ["radiogroup", listHeading.id]);
  assert.deepEqual([label.textContent, label.htmlFor, input.id, input.type], ["导入字幕", input.id, label.htmlFor, "text"]);
  assert.deepEqual(
    actions.children.map((button) => [button.tagName, button.type, button.textContent]),
    [["BUTTON", "button", "选择文件…"], ["BUTTON", "button", "选择文件夹…"], ["BUTTON", "button", "打开字幕文件夹"]],
  );
  assert.deepEqual([actions.hidden, dropHint.hidden], [false, false]);
  assert.equal(dropHint.textContent, "也可以把文件或文件夹拖到这里，或打开字幕文件夹自己放进去。");
  // 要求折叠着，展开才看到。
  assert.equal(requirements.open, undefined);
  assert.equal(requirements.children[0].textContent, "字幕文件要求");
  assert.deepEqual(requirements.querySelectorAll("dt").map((title) => title.textContent), ["格式", "时间", "字体"]);
  assert.match(requirements.querySelectorAll("dd")[0].textContent, /压缩包只支持 \.zip。$/);
  assert.deepEqual(
    requirements.querySelectorAll("code").map((code) => code.textContent),
    ['{"title": "Live", "file": "live.ass", "time_base": 36000}', '"fonts": ["title.ttf"]'],
  );
});

test("the status line says why nothing is shown, or how far the show is", async () => {
  const broken = { packs: [{ id: "a", ok: false, error: "字幕文件不完整。" }], selection: null };
  for (const [list, clock, expected] of [
    [subtitleList(["a"], { renderer: "missing" }), {}, ["warning", "缺少字幕组件"]],
    [subtitleList([], { selection: null }), {}, ["warning", "没有字幕文件"]],
    [subtitleList([], broken), {}, ["warning", "没有可显示的字幕"]],
    [subtitleList(["a"], { selection: null }), { state: "running", position: 5 }, ["idle", "不显示字幕"]],
    [subtitleList(["a"]), {}, ["ready", "等待进入 Live 地图"]],
    [subtitleList(["a"]), { in_world: true }, ["ready", "等待开演"]],
    [subtitleList(["a"]), { state: "before", position: -65.2, in_world: true }, ["ready", "等待开演，还有 1 分 5 秒"]],
    [subtitleList(["a"]), { state: "running", position: 5 }, ["ready", "演出进行中"]],
    [subtitleList(["a"]), { state: "ended", position: 4000 }, ["idle", "演出已结束"]],
    [subtitleList(["a"]), { state: "no_cache" }, ["warning", "无法读取 Live 缓存"]],
    [null, {}, ["idle", "正在检查…"]],
  ]) {
    const page = await openPanel(() => list && [200, list], { clock });
    assert.deepEqual(page.summary(), expected);
    // 数组来自脚本自己的运行环境，复制后再比较。
    assert.deepEqual([...page.host.summary], expected);
  }
});

test("the status line follows the show and the chosen subtitles", async () => {
  const state = { selection: { pack: "a", language: null } };
  const page = await openPanel((url, body) => {
    if (body) state.selection = body.pack && body;
    return [200, subtitleList(["a"], { selection: state.selection })];
  });
  let changes = 0;
  page.host.addEventListener("kanshasai-subtitle-renderer:panel", () => { changes += 1; });
  page.server["subtitles/clock"] = [200, showClock({ state: "running", position: 1 }, state.selection)];
  await page.tick(1000);
  assert.deepEqual(page.summary(), ["ready", "演出进行中"]);
  assert.ok(changes > 0);
  await page.choose("");
  assert.deepEqual(page.summary(), ["idle", "不显示字幕"]);
  // 离开页面时不问进度。
  const asked = page.sent("subtitles/clock").length;
  page.document.hidden = true;
  await page.tick(1000);
  assert.equal(page.sent("subtitles/clock").length, asked);
  page.document.hidden = false;
  page.documentEvents.emit("visibilitychange");
  await settle();
  assert.equal(page.sent("subtitles/clock").length, asked + 1);
});

test("a selection that changed on its own makes the element read its list again", async () => {
  const state = { ids: ["a"], selection: { pack: "a", language: null } };
  const page = await openPanel(() => [200, subtitleList(state.ids, { selection: state.selection })]);
  const lists = () => page.sent("subtitles").length;
  const before = lists();
  await page.tick(1000);
  assert.equal(lists(), before);
  // 别的页面换了字幕，或放入了新的文件。
  state.ids = ["a", "b"];
  state.selection = { pack: "b", language: null };
  page.server["subtitles/clock"] = [200, showClock({}, state.selection)];
  await page.tick(1000);
  await page.tick(1000);
  assert.equal(lists(), before + 1);
  assert.deepEqual([page.rows(), page.chosen()], [["a", "b", ""], ["b"]]);
});

test("a lost connection is reported once and goes away", async () => {
  const page = await openPanel(() => [200, subtitleList(["a"])]);
  assert.deepEqual([page.issues(), page.warnings()], [null, null]);
  page.server.status = null;
  page.server["subtitles/clock"] = null;
  await page.tick(10000);
  await page.tick(1000);
  assert.deepEqual(page.summary(), ["error", "无法检查服务状态"]);
  // 第一行是原因，后面是要做的事。
  assert.deepEqual(page.issues(), [["无法连接控制台。", "next|请确认控制台命令行窗口仍在运行，然后重试。"]]);
  assert.equal(page.warnings(), null);
  page.server.status = [200, readyStatus()];
  await page.tick(10000);
  assert.equal(page.issues(), null);
  assert.deepEqual(page.summary(), ["ready", "等待进入 Live 地图"]);
});

test("warnings say what is wrong with the settings and the saved cache location", async () => {
  const page = await openPanel(() => [200, subtitleList(["a"])]);
  const moved = "上次保存的缓存位置不可用，已改用自动检测。\n请在“VRChat 缓存位置”里清空或重新填写有效路径。";
  page.server.status = [200, readyStatus({ config_revision: "2", cache_location_error: moved })];
  page.server.config = [200, { ok: true, revision: "2", config: savedConfig(), load_error: "配置读取失败，已回退默认值：文件格式无效。" }];
  await page.tick(10000);
  assert.deepEqual(page.warnings(), [
    ["上次保存的缓存位置不可用，已改用自动检测。", "next|请在“VRChat 缓存位置”里清空或重新填写有效路径。"],
    [
      "配置读取失败，已回退默认值：文件格式无效。修改不会保存。",
      "next|请检查或删除运行目录下的 kanshasai-subtitle-renderer.config.json，然后刷新页面。",
    ],
  ]);
  assert.equal(page.part().warnings.className, "notice is-warning");
  // 配置没有再变，就不再读取。
  const reads = page.sent("config").length;
  await page.tick(10000);
  assert.equal(page.sent("config").length, reads);
  page.server.status = [200, readyStatus({ config_revision: "3" })];
  page.server.config = [200, { ok: true, revision: "3", config: savedConfig(), load_error: null }];
  await page.tick(10000);
  assert.equal(page.warnings(), null);
});

test("a page that shows the status itself gets no second status block", async () => {
  const page = await openPanel(() => [200, subtitleList(["a"])], { attributes: { "no-status": "" } });
  assert.equal(page.part().status.hidden, true);
  await page.tick(10000);
  assert.deepEqual([page.sent("status"), page.sent("config")], [[], []]);
  // 页面的状态行用这里算出的文字。
  assert.deepEqual([...page.host.summary], ["ready", "等待进入 Live 地图"]);
  let changes = 0;
  page.host.addEventListener("kanshasai-subtitle-renderer:panel", () => { changes += 1; });
  page.server["subtitles/clock"] = [200, showClock({ state: "running", position: 1 }, { pack: "a", language: null })];
  await page.tick(1000);
  assert.deepEqual([[...page.host.summary], changes > 0], [["ready", "演出进行中"], true]);
});

test("a page waits with its reload while a path is typed or an import runs", async () => {
  let finish;
  const page = await openPanel((url) => (
    url === "/api/subtitles/import" ? new Promise((resolve) => { finish = resolve; }) : [200, subtitleList(["a"])]
  ));
  assert.equal(page.host.busy, false);
  page.path.value = "D:/a.ass";
  assert.equal(page.host.busy, true);
  page.path.value = "";
  page.actionButtons[0].dispatchEvent({ type: "click" });
  assert.equal(page.host.busy, true);
  finish([200, { ok: true, cancelled: true }]);
  await settle();
  assert.equal(page.host.busy, false);
});

test("every request goes through the prefix the page gives", async () => {
  const state = { selection: { pack: "a", language: null } };
  const page = await openPanel((url, body) => {
    if (url.endsWith("/import")) return [200, { ok: true, imported: ["b"] }];
    if (body) state.selection = body;
    return [200, subtitleList(["a", "b"], { selection: state.selection })];
  }, { attributes: { "api-base": HOST_API, "vrchat-cache": "" } });
  page.path.value = "D:/b.ass";
  page.path.dispatchEvent({ type: "blur" });
  await settle();
  await page.tick(10000);
  assert.deepEqual(
    [...new Set(page.calls.map((call) => call.url))].sort(),
    ["cache-location", "config", "status", "subtitles", "subtitles/clock", "subtitles/import", "subtitles/selection"].map((name) => HOST_API + name),
  );
});

test("the cache location of the page is passed on, and again when it changes", async () => {
  const page = await openPanel(() => [200, subtitleList(["a"])], { attributes: { "vrchat-cache": "D:/Cache-WindowsPlayer" } });
  assert.deepEqual(page.sent("cache-location"), [{ path: "D:/Cache-WindowsPlayer" }]);
  // 空值表示页面在自动检测。
  page.host.setAttribute("vrchat-cache", "");
  await settle();
  assert.deepEqual(page.sent("cache-location"), [{ path: "D:/Cache-WindowsPlayer" }, { path: null }]);
  // 本工具不能用这个位置时，原因写在警告里；换成能用的位置后消失。
  page.server["cache-location"] = [400, { ok: false, error: "找不到这个缓存位置。\n请检查路径后重试。" }];
  page.host.setAttribute("vrchat-cache", "D:/missing");
  await settle();
  assert.deepEqual(page.warnings(), [["找不到这个缓存位置。", "next|请检查路径后重试。"]]);
  page.server["cache-location"] = [200, { ok: true }];
  page.host.setAttribute("vrchat-cache", "D:/found");
  await settle();
  assert.equal(page.warnings(), null);
  assert.equal(page.sent("cache-location").length, 4);

  // 页面没有给这个属性时，不改本工具的缓存位置。
  const own = await openPanel(() => [200, subtitleList(["a"])]);
  await own.tick(10000);
  assert.deepEqual(own.sent("cache-location"), []);
});

test("the text follows the lang attribute and falls back to English", async () => {
  for (const [lang, used] of [["zh-CN", "zh-CN"], ["zh-TW", "zh-TW"], ["ja", "ja"], ["en", "en"], ["ko", "ko"], ["vi", "vi"], ["fr", "en"], [null, "en"]]) {
    const page = await openPanel(() => [200, subtitleList(["a"])], { attributes: { "vrchat-cache": "", lang } });
    const text = (source) => (used === "zh-CN" ? source : PANEL_MESSAGES[used][source]);
    const { listTitle, label, input, actions, dropHint, requirements } = page.part();
    assert.deepEqual(
      [
        listTitle.children[0].textContent, label.textContent, input.placeholder, ...actions.children.map((button) => button.textContent),
        dropHint.textContent, requirements.children[0].textContent, page.summary()[1],
      ],
      [
        "检测到以下字幕", "导入字幕", "文件或文件夹的位置", "选择文件…", "选择文件夹…", "打开字幕文件夹",
        "也可以把文件或文件夹拖到这里，或打开字幕文件夹自己放进去。", "字幕文件要求", "等待进入 Live 地图",
      ].map(text),
      lang,
    );
    // 每个请求都写明页面的语言，服务器返回的错误和警告用同一种语言。
    assert.ok(page.calls.length >= 5);
    for (const call of page.calls) assert.equal(call.headers["X-Page-Language"], used, call.url);
  }
  const english = await openPanel(() => [200, subtitleList(["a"])], { attributes: { lang: "fr" } });
  assert.equal(english.part().requirements.children[0].textContent, "Subtitle file requirements");
});

test("the languages of subtitles are named in the language of the page", async () => {
  for (const [lang, names] of [["zh-CN", ["全部语言", "简体中文", "日语", "not a code"]], ["en", ["All languages", "Simplified Chinese", "Japanese", "not a code"]]]) {
    const answer = subtitleList(["a"]);
    answer.packs[0].languages = ["zh-CN", "ja", "not a code"];
    const page = await openPanel(() => [200, answer], { attributes: { lang } });
    assert.deepEqual(page.list.querySelectorAll("button").map((button) => button.textContent), names);
  }
});

test("the element stops checking when it leaves the page, and starts again when it is put back", async () => {
  const page = await openPanel(() => [200, subtitleList(["a"])]);
  assert.deepEqual([page.timers.size, page.documentEvents.count(), page.windowEvents.count()], [2, 1, 1]);
  page.host.disconnectedCallback();
  assert.deepEqual([page.timers.size, page.documentEvents.count(), page.windowEvents.count()], [0, 0, 0]);
  page.host.connectedCallback();
  await settle();
  assert.deepEqual([page.timers.size, page.host.children.length, page.rows()], [2, 7, ["a", ""]]);
});

test("the subtitle list says what it found", async () => {
  const state = { list: subtitleList([], { selection: null }) };
  const page = await openPanel(() => [200, state.list]);
  // 没有字幕时只有一句话，没有小标题，也没有可以选的。
  assert.deepEqual(page.hint(), ["status", "请在下面导入字幕。"]);
  assert.deepEqual([page.rows(), page.part().listTitle.hidden], [[], true]);
  state.list = subtitleList(["a"]);
  await page.refresh();
  assert.deepEqual([page.hint(), page.rows(), page.chosen()], [null, ["a", ""], ["a"]]);
  assert.equal(page.part().listTitle.hidden, false);
  state.list = subtitleList(["a"], { selection: null });
  await page.refresh();
  assert.deepEqual(page.chosen(), [""]);
});

test("the languages of the chosen subtitles are shown, and clicking one saves it", async () => {
  const state = { selection: { pack: "a", language: null }, sent: [] };
  const page = await openPanel((url, body) => {
    if (body) {
      state.sent.push(body);
      state.selection = body;
    }
    const answer = subtitleList(["a", "b"], { selection: state.selection });
    for (const pack of answer.packs) pack.languages = ["zh-CN", "ja"];
    return [200, answer];
  });
  const shown = () => page.list.querySelectorAll("[data-pack]").filter((row) => !row.hidden);
  assert.deepEqual(shown().map((row) => row.dataset.pack), ["a"]);
  shown()[0].children.find((button) => button.value === "ja").dispatchEvent({ type: "click" });
  await settle();
  assert.deepEqual(state.sent, [{ pack: "a", language: "ja" }]);
  const pressed = shown()[0].children.filter((button) => button.attributes["aria-pressed"] === "true");
  assert.deepEqual(pressed.map((button) => button.value), ["ja"]);
});

test("subtitles beyond the limit are counted until some are moved away", async () => {
  const state = { list: subtitleList(["a", "b"], { skipped: 3 }) };
  const page = await openPanel((url, body) => (
    [200, body ? { ok: true, selection: { pack: body.pack, language: null } } : state.list]
  ));
  const hint = ["status", "字幕太多，有 3 份没有列出", "next|请把不需要的字幕移出 subtitles 文件夹，最多留 2 份。"];
  assert.deepEqual(page.hint(), hint);
  await page.choose("b");
  assert.deepEqual(page.hint(), hint);
  state.list = subtitleList(["a", "b"], { skipped: 1 });
  await page.refresh();
  assert.equal(page.hint()[1], "字幕太多，有 1 份没有列出");
  state.list = subtitleList(["a", "b"]);
  await page.refresh();
  assert.equal(page.hint(), null);
  state.list = subtitleList(["a", "b"], { skipped: 3, renderer: "missing" });
  await page.refresh();
  assert.equal(page.hint().length, 2);
  assert.match(page.hint()[1], /，然后重新打开控制台。$/);
});

test("a refused subtitle choice shows the reason and what to do, and goes back", async () => {
  const refused = "配置读取失败，这次修改没有保存。\n请检查或删除运行目录下的 kanshasai-subtitle-renderer.config.json，然后刷新页面。";
  for (const [name, answer, lines] of [
    ["unreadable settings", [400, { ok: false, error: refused }], [
      "配置读取失败，这次修改没有保存。",
      "next|请检查或删除运行目录下的 kanshasai-subtitle-renderer.config.json，然后刷新页面。",
    ]],
    ["file removed", [404, { ok: false, error: "找不到这个字幕包。" }], [
      "找不到这个字幕包。",
      "next|请重新选择字幕或语言。",
    ]],
    ["settings not written", [500, { ok: false, error: "配置保存失败：磁盘空间不足。" }], [
      "配置保存失败：磁盘空间不足。",
      "next|请确认运行目录可写且配置文件未被占用，然后重试。",
    ]],
    ["not JSON", [400], ["请求失败（400）。", "next|请重新选择字幕或语言。"]],
    ["offline", null, ["无法连接控制台。", "next|请确认控制台命令行窗口仍在运行，然后重试。"]],
  ]) {
    const state = { list: subtitleList(["a", "b", "c"]), answer };
    const page = await openPanel((url, body) => (body ? state.answer : state.list && [200, state.list]));
    // 选择失败的同时列表也变了，消息仍要留着；连不上时列表读不到。
    state.list = answer && subtitleList(["a", "c"]);
    await page.choose("b");
    assert.deepEqual(page.message(), ["alert", "字幕设置没有更改", ...lines], name);
    assert.deepEqual(page.chosen(), ["a"], name);

    const selection = { pack: "c", language: null };
    state.list = subtitleList(["a", "c"], { selection });
    state.answer = [200, { ok: true, selection }];
    await page.choose("c");
    assert.equal(page.message(), null, name);
    assert.deepEqual(page.chosen(), ["c"], name);
  }
});

test("subtitles chosen on the other page are shown, and the shown choice can be clicked before that", async () => {
  const state = { selection: { pack: "b", language: "ja" }, sent: [] };
  const page = await openPanel((url, body) => {
    if (body) {
      state.sent.push(body);
      state.selection = body;
    }
    return [200, subtitleList(["a", "b"], { selection: state.selection })];
  });
  state.selection = { pack: "a", language: null };
  await page.choose("b");
  assert.deepEqual(state.sent, [{ pack: "b", language: "ja" }]);
  state.selection = { pack: "a", language: null };
  page.server["subtitles/clock"] = [200, showClock({}, state.selection)];
  await page.tick(1000);
  assert.deepEqual(page.chosen(), ["a"]);
});

test("a subtitle choice stays while it is saved, and files added meanwhile are listed after it", async () => {
  let save;
  const saved = new Promise((resolve) => { save = resolve; });
  const state = { list: subtitleList(["a", "b"]) };
  const page = await openPanel((url, body) => (body ? saved : [200, state.list]));
  await page.choose("b");
  state.list = subtitleList(["a", "b", "c"]);
  await page.refresh();
  assert.deepEqual(page.chosen(), ["b"]);
  const selection = { pack: "b", language: null };
  state.list = subtitleList(["a", "b", "c"], { selection });
  save([200, { ok: true, selection }]);
  await settle();
  assert.deepEqual([page.rows(), page.chosen()], [["a", "b", "c", ""], ["b"]]);
});

test("the focus stays on the same control when the subtitle list changes", async () => {
  const listed = (ids) => {
    const answer = subtitleList(ids);
    answer.packs[0].languages = ["zh-CN", "ja"];
    return [200, answer];
  };
  const state = { answer: listed(["a", "b"]) };
  const page = await openPanel(() => state.answer);
  const control = (tag, value) => page.list.querySelectorAll(tag).find((node) => node.value === value);
  control("input", "b").focus();
  state.answer = listed(["a", "b", "c"]);
  await page.refresh();
  assert.equal(page.document.activeElement, control("input", "b"));
  control("button", "ja").focus();
  state.answer = listed(["a", "b"]);
  await page.refresh();
  assert.equal(page.document.activeElement, control("button", "ja"));
});

test("a subtitle file that cannot be used only says so", async () => {
  const packs = [{ id: "a.ass", ok: false, error: "字幕文件不完整。" }];
  const page = await openPanel(() => [200, subtitleList([], { packs, selection: null })]);
  assert.deepEqual(page.list.querySelectorAll(".bad").map((note) => note.textContent), ["文件无法使用"]);
  // 有不能用的文件时，小标题也在。
  assert.deepEqual([page.names(), page.part().listTitle.hidden], [[["a.ass", "文件无法使用"], ["不显示字幕"]], false]);
});

test("each subtitle is listed with its file name and extension", async () => {
  const pack = (id, title, file, author = "") => ({ id, ok: true, title, file, languages: [], author });
  const packs = [
    pack("Festival-CN.ass", "Festival-CN", "Festival-CN.ass"),
    pack("live.v2.srt", "live.v2", "live.v2.srt", "字幕组"),
    // 文件夹和写了标题的字幕包显示名称，文件名是旁边的小字。
    pack("fansub-a", "fansub-a", "live.ass"),
    pack("fansub-b", "感谢祭 Live 双语字幕", "show.ssa", "字幕组"),
    { id: "broken.vtt", ok: false, error: "字幕文件不完整。" },
  ];
  const page = await openPanel(() => [200, subtitleList([], { packs, selection: null })]);
  assert.deepEqual(page.names(), [
    ["Festival-CN.ass"],
    ["live.v2.srt", "作者：字幕组"],
    ["fansub-a", "live.ass"],
    ["感谢祭 Live 双语字幕", "show.ssa", "作者：字幕组"],
    ["broken.vtt", "文件无法使用"],
    ["不显示字幕"],
  ]);
  // 小字都用同一种样式。
  assert.deepEqual(
    [...new Set(page.list.querySelectorAll(".names").map((notes) => notes.className))],
    ["names small", "names small bad"],
  );
});

// 导入的请求由测试回答，选择和列表像服务器一样变化。
const openImport = async (ids, options) => {
  const state = { ids, selection: null, imports: [], selections: [], answer: null };
  const page = await openPanel((url, body) => {
    if (url === "/api/subtitles/import") {
      state.imports.push(body);
      return state.answer;
    }
    if (body) {
      state.selections.push(body);
      state.selection = body;
    }
    return [200, subtitleList(state.ids, { selection: state.selection })];
  }, options);
  return [state, page];
};
const imported = (...names) => [200, { ok: true, imported: names }];

test("imported subtitles are listed and the last one is chosen", async () => {
  const [state, page] = await openImport([]);
  page.path.value = ' "D:/字幕" ';
  page.path.dispatchEvent({ type: "keydown", key: "Enter", isComposing: true });
  assert.deepEqual(state.imports, []);
  let finish;
  state.answer = new Promise((resolve) => { finish = resolve; });
  page.path.dispatchEvent({ type: "keydown", key: "Enter", isComposing: false });
  assert.equal(page.path.readOnly, true);
  assert.deepEqual(page.actionButtons.map((button) => button.disabled), [true, true, true]);
  page.path.dispatchEvent({ type: "blur" });
  state.ids = ["a", "b"];
  finish(imported("a", "b"));
  await settle();
  assert.deepEqual(state.imports, [{ path: '"D:/字幕"' }]);
  assert.deepEqual(state.selections, [{ pack: "b", language: null }]);
  assert.deepEqual([page.rows(), page.chosen()], [["a", "b", ""], ["b"]]);
  assert.deepEqual(page.importMessage(), ["status", "已导入 2 份字幕"]);
  assert.deepEqual([page.path.value, page.path.readOnly], ["", false]);
  assert.deepEqual(page.actionButtons.map((button) => button.disabled), [false, false, false]);
  // 清空以后离开输入框，不再导入。
  page.path.dispatchEvent({ type: "blur" });
  assert.equal(state.imports.length, 1);
});

test("importing the chosen subtitles again keeps the chosen language", async () => {
  const [state, page] = await openImport(["a"]);
  state.selection = { pack: "a", language: "ja" };
  state.answer = imported("a");
  page.path.value = "D:/a";
  page.path.dispatchEvent({ type: "blur" });
  await settle();
  assert.deepEqual([state.imports.length, state.selections], [1, []]);
  assert.deepEqual(page.chosen(), ["a"]);
});

test("a failed import keeps the path and is not repeated when the box is left", async () => {
  const [state, page] = await openImport(["a"]);
  const reason = "具体原因写在控制台命令行窗口里。\n请检查路径和“字幕文件要求”，然后重试。";
  for (const [answer, lines] of [
    [[400, { ok: false, error: reason }], [
      "具体原因写在控制台命令行窗口里。",
      "next|请检查路径和“字幕文件要求”，然后重试。",
    ]],
    [null, ["无法连接控制台。", "next|请确认控制台命令行窗口仍在运行，然后重试。"]],
  ]) {
    state.imports = [];
    state.answer = answer;
    page.path.value = "D:/bad.ass";
    page.path.dispatchEvent({ type: "keydown", key: "Enter", isComposing: false });
    await settle();
    page.path.dispatchEvent({ type: "blur" });
    await settle();
    assert.equal(state.imports.length, 1);
    assert.deepEqual(page.importMessage(), ["alert", "字幕导入失败", ...lines]);
    assert.equal(page.path.value, "D:/bad.ass");
  }
  assert.deepEqual(state.selections, []);
});

test("the import buttons open the file or folder dialog, and cancelling changes nothing", async () => {
  const [state, page] = await openImport(["a"]);
  state.answer = [200, { ok: true, cancelled: true }];
  for (const button of page.actionButtons.slice(0, 2)) {
    let keepsFocus = false;
    button.dispatchEvent({ type: "mousedown", preventDefault: () => { keepsFocus = true; } });
    assert.equal(keepsFocus, true);
    button.dispatchEvent({ type: "click" });
    await settle();
  }
  assert.deepEqual(state.imports, [{ path: null, browse: "file" }, { path: null, browse: "folder" }]);
  assert.deepEqual([page.importMessage(), state.selections, page.path.readOnly], [null, [], false]);
});

test("several files chosen in the file dialog are imported with one request", async () => {
  const [state, page] = await openImport([]);
  state.ids = ["a.ass", "b.ass", "zipped"];
  state.answer = imported("a.ass", "b.ass", "zipped");
  page.actionButtons[0].dispatchEvent({ type: "click" });
  await settle();
  // 选了哪些文件由选择窗口决定，页面只发一个请求。
  assert.deepEqual(state.imports, [{ path: null, browse: "file" }]);
  assert.deepEqual(page.importMessage(), ["status", "已导入 3 份字幕"]);
  assert.deepEqual([page.names().slice(0, 3), page.chosen()], [[["a.ass"], ["b.ass"], ["zipped", "live.ass"]], ["zipped"]]);
});

test("the subtitles folder is opened on the desktop, and a failure says why", async () => {
  const state = { answer: [200, { ok: true }] };
  const page = await openPanel((url) => (url.endsWith("/open-folder") ? state.answer : [200, subtitleList(["a"])]));
  const open = page.actionButtons[2];
  let keepsFocus = false;
  open.dispatchEvent({ type: "mousedown", preventDefault: () => { keepsFocus = true; } });
  open.dispatchEvent({ type: "click" });
  await settle();
  assert.equal(keepsFocus, true);
  assert.deepEqual(page.sent("subtitles/open-folder"), [{}]);
  assert.deepEqual([page.importMessage(), page.host.busy], [null, false]);
  for (const [answer, lines] of [
    [[500, { ok: false, error: "权限不足" }], ["权限不足"]],
    [null, ["无法连接控制台。", "next|请确认控制台命令行窗口仍在运行，然后重试。"]],
  ]) {
    state.answer = answer;
    open.dispatchEvent({ type: "click" });
    await settle();
    assert.deepEqual(page.importMessage(), ["alert", ...lines]);
  }
});

test("files put into the subtitles folder by hand are listed without touching the page", async () => {
  const state = { list: subtitleList(["a.ass"]) };
  const page = await openPanel(() => [200, state.list]);
  state.list = subtitleList(["a.ass", "b.ass"]);
  await page.tick(10000);
  assert.deepEqual(page.names(), [["a.ass"], ["b.ass"], ["不显示字幕"]]);
  // 页面隐藏时不读取。
  page.document.hidden = true;
  state.list = subtitleList(["a.ass"]);
  await page.tick(10000);
  assert.equal(page.names().length, 3);
});

// 拖进来的文件和文件夹。文件夹一次只给两项，和浏览器一样要读到空为止。
const droppedFile = (name, text = name) => ({ isFile: true, name, file: (done) => done(new File([text], name)) });
const droppedFolder = (name, children) => ({
  isFile: false,
  name,
  createReader: () => {
    const left = [...children];
    return { readEntries: (done) => done(left.splice(0, 2)) };
  },
});
const dragEvent = (type, entries, changes = {}) => {
  const event = {
    type,
    prevented: false,
    preventDefault: () => { event.prevented = true; },
    relatedTarget: null,
    dataTransfer: { types: ["Files"], items: entries.map((entry) => ({ webkitGetAsEntry: () => entry })) },
    ...changes,
  };
  return event;
};
// 把这些内容拖到“导入”这一块上放下，返回有没有接收。
const drop = async (page, entries) => {
  const event = dragEvent("drop", entries);
  page.part().field.dispatchEvent(event);
  await settle();
  await settle();
  return event.prevented;
};
const openDrop = async (ids, options) => {
  const state = { ids, selection: null, answer: null };
  const page = await openPanel((url, body) => {
    if (url.endsWith("/upload")) return state.answer;
    if (body) state.selection = body;
    return [200, subtitleList(state.ids, { selection: state.selection })];
  }, options);
  return [state, page];
};

test("dropped files and folders are uploaded with their folders, without files that are not needed", async () => {
  const [state, page] = await openDrop([], { attributes: { "api-base": HOST_API } });
  let finish;
  state.answer = new Promise((resolve) => { finish = resolve; });
  const entries = [
    droppedFile("Festival-CN.ASS", "甲"),
    droppedFile("notes.txt"),
    droppedFolder("字幕组", [
      droppedFile("subtitles.json", "{}"),
      droppedFile("show.ass", "乙"),
      droppedFile("cover.png"),
      // 子文件夹里的文件不导入，所以不上传。
      droppedFolder("更多", [droppedFile("other.ass")]),
      droppedFile("title.ttf", "丙"),
    ]),
  ];
  assert.equal(await drop(page, entries), true);
  assert.equal(page.host.busy, true);
  assert.deepEqual(page.actionButtons.map((button) => button.disabled), [true, true, true]);
  // 导入期间再拖进来的不接收，也不让浏览器去打开它。
  assert.equal(await drop(page, [droppedFile("late.ass")]), true);
  state.ids = ["Festival-CN.ASS", "字幕组"];
  finish(imported("Festival-CN.ASS", "字幕组"));
  await settle();
  const [call, ...others] = page.calls.filter((item) => item.name === "subtitles/upload");
  assert.deepEqual(others, []);
  assert.equal(call.url, `${HOST_API}subtitles/upload`);
  assert.deepEqual(call.body, [
    ["Festival-CN.ASS", "甲"],
    ["字幕组/subtitles.json", "{}"],
    ["字幕组/show.ass", "乙"],
    ["字幕组/title.ttf", "丙"],
  ]);
  // Content-Type 由浏览器写。
  assert.deepEqual({ ...call.headers }, { "X-Page-Language": "zh-CN" });
  assert.deepEqual(page.importMessage(), ["status", "已导入 2 份字幕"]);
  assert.deepEqual([page.chosen(), page.host.busy], [["字幕组"], false]);
});

test("a drop with nothing to import, or over the upload limits, is not sent", async () => {
  const [state, page] = await openDrop(["a"]);
  const refused = ["alert", "字幕导入失败", "next|请检查“字幕文件要求”，然后重试。"];
  for (const [name, entries] of [
    ["nothing usable", [droppedFile("movie.mp4"), droppedFolder("deep", [droppedFolder("deeper", [droppedFile("a.ass")])])]],
    ["too many files", ["a", "b", "c", "d", "e"].map((stem) => droppedFile(`${stem}.ass`))],
    ["too large", [droppedFile("a.ass", "a".repeat(600)), droppedFolder("b", [droppedFile("b.ttf", "b".repeat(401))])]],
    ["a file that cannot be read", [{ isFile: true, name: "a.ass", file: (done, fail) => fail(new Error("gone")) }]],
  ]) {
    state.answer = imported("a");
    await drop(page, [droppedFile("a.ass")]);
    assert.deepEqual(page.importMessage(), ["status", "已导入 1 份字幕"], name);
    const before = page.sent("subtitles/upload").length;
    assert.equal(await drop(page, entries), true, name);
    assert.deepEqual(page.importMessage(), refused, name);
    assert.deepEqual([page.sent("subtitles/upload").length, page.host.busy], [before, false], name);
  }
  // 正好在上限以内的照常上传。
  state.answer = imported("a");
  await drop(page, [droppedFile("a.ass", "a".repeat(600)), droppedFolder("b", [droppedFile("b.ttf", "b".repeat(400))])]);
  assert.deepEqual(page.importMessage(), ["status", "已导入 1 份字幕"]);
});

test("a refused or interrupted upload shows the reason", async () => {
  const [state, page] = await openDrop(["a"]);
  const reason = "具体原因写在控制台命令行窗口里。\n请检查路径和“字幕文件要求”，然后重试。";
  for (const [answer, lines] of [
    [[400, { ok: false, error: reason }], ["具体原因写在控制台命令行窗口里。", "next|请检查路径和“字幕文件要求”，然后重试。"]],
    [null, ["无法连接控制台。", "next|请确认控制台命令行窗口仍在运行，然后重试。"]],
  ]) {
    state.answer = answer;
    await drop(page, [droppedFile("a.ass")]);
    assert.deepEqual(page.importMessage(), ["alert", "字幕导入失败", ...lines]);
    assert.equal(page.host.busy, false);
  }
});

test("the import box is marked while files are dragged over it, and other drags are left alone", async () => {
  const [, page] = await openDrop(["a"]);
  const { field, input } = page.part();
  const over = (type, changes) => {
    const event = dragEvent(type, [], changes);
    input.dispatchEvent(event);
    return [event.prevented, field.className];
  };
  assert.deepEqual(over("dragenter"), [true, "field is-dropping"]);
  assert.deepEqual(over("dragover"), [true, "field is-dropping"]);
  // 从输入框拖到旁边的按钮上，还在这一块里。
  assert.deepEqual(over("dragleave", { relatedTarget: page.actionButtons[0] }), [false, "field is-dropping"]);
  assert.deepEqual(over("dragleave"), [false, "field"]);
  over("dragover");
  await drop(page, []);
  assert.equal(field.className, "field");
  // 拖进输入框的文字由浏览器处理。
  const text = { dataTransfer: { types: ["text/plain"], items: [] } };
  assert.deepEqual(over("dragover", text), [false, "field"]);
  input.dispatchEvent(dragEvent("drop", [], text));
  await settle();
  assert.deepEqual(page.sent("subtitles/upload"), []);
});

test("a path can be imported in the SteamVR panel, which has no buttons and takes no dropped files", async () => {
  const [state, page] = await openImport(["a"], { attributes: { overlay: "" } });
  const { actions, dropHint, input, field } = page.part();
  assert.deepEqual([actions.hidden, dropHint.hidden, input.hidden], [true, true, false]);
  const over = dragEvent("dragover", []);
  field.dispatchEvent(over);
  assert.deepEqual([over.prevented, field.className, await drop(page, [droppedFile("a.ass")])], [false, "field", false]);
  assert.deepEqual(page.calls.filter((call) => call.name === "subtitles/upload"), []);
  state.answer = imported("a");
  page.path.value = "D:/a.ass";
  page.path.dispatchEvent({ type: "blur" });
  await settle();
  assert.deepEqual(page.importMessage(), ["status", "已导入 1 份字幕"]);
  // 页面不在面板里了，按钮和拖放的说明回来。
  page.host.removeAttribute("overlay");
  assert.deepEqual([actions.hidden, dropHint.hidden], [false, false]);
});
