const assert = require("node:assert/strict");
const test = require("node:test");

const { createShowClock, createSubtitlePage, fontOptions, showIsNear, trackUrl, waitForRenderer } = require("../kanshasai_subtitle_renderer/static/subtitles.js");
const { languageName } = require("../kanshasai_subtitle_renderer/static/subtitle-panel.js");

test("the show clock runs between answers and ignores small differences", () => {
  const clock = createShowClock();
  assert.equal(clock.at(0), null);
  assert.equal(clock.running(0), false);
  clock.update({ position: 100, duration: 200 }, 1000, 1010);
  assert.equal(clock.at(1005), 100);
  assert.equal(clock.at(3005), 102);
  // 差 15 毫秒，在误差以内。
  clock.update({ position: 102.015, duration: 200 }, 3000, 3010);
  assert.equal(clock.at(3005), 102);
  // 差 0.1 秒必须立刻改正，回答很慢时除外。
  clock.update({ position: 102.1, duration: 200 }, 3000, 3010);
  assert.equal(clock.at(3005), 102.1);
  clock.update({ position: 102.3, duration: 200 }, 2805, 3205);
  assert.equal(clock.at(3005), 102.1);
  clock.update({ position: null, duration: 200 }, 4000, 4010);
  assert.equal(clock.at(4000), null);
});

test("subtitles show only while the show runs", () => {
  const clock = createShowClock();
  clock.update({ position: -1, duration: 10 }, 0, 0);
  assert.equal(clock.running(999), false);
  assert.equal(clock.running(1000), true);
  assert.equal(clock.running(10999), true);
  assert.equal(clock.running(11000), false);
});

test("trackUrl asks for one language or for all of them", () => {
  const pack = { track: { url: "/track" } };
  assert.equal(trackUrl(pack, null), "/track");
  assert.equal(trackUrl(pack, "zh-CN"), "/track?language=zh-CN");
});

test("the system font is the fallback for fonts the pack does not have", () => {
  const toUrl = (path) => `http://host${path}`;
  const pack = { fonts: [{ url: "/a" }, { url: "/b" }] };
  const fonts = ["http://host/a", "http://host/b"];
  assert.deepEqual(fontOptions(pack, { name: "Yu Gothic UI", url: "/system" }, toUrl), {
    fonts,
    defaultFont: "Yu Gothic UI",
    availableFonts: { "Yu Gothic UI": "http://host/system" },
  });
  // 没有 defaultFont 时，渲染器使用自带的字体。
  assert.deepEqual(fontOptions(pack, null, toUrl), { fonts });
});

const fakePage = ({ transparent = false, renderer = async () => {} } = {}) => {
  const state = {
    time: 0,
    frames: [],
    drawn: [],
    opened: [],
    systemFonts: [],
    closed: 0,
    answer: { clock: { state: "running", position: 10, duration: 100 }, selection: { pack: "a", language: null } },
    list: { packs: [{ id: "a", ok: true, time_base: 1000, track: { url: "/a" } }], renderer: "ready", system_font: { name: "S", url: "/s" } },
  };
  const canvas = () => {
    const attributes = new Set(["data-idle"]);
    return { attributes, toggleAttribute: (name, on) => { attributes[on ? "add" : "delete"](name); } };
  };
  const stage = {
    children: [],
    ownerDocument: { createElement: canvas },
    replaceChildren: (...nodes) => { stage.children = nodes; },
  };
  const texts = { off: "off", missing: "missing", loading: "loading", error: "error", waiting: "waiting" };
  const message = { textContent: "", dataset: transparent ? { error: "error" } : texts };
  const page = createSubtitlePage({
    stage,
    message,
    transparent,
    getJson: async (url) => (url === "/api/subtitles" ? state.list : state.answer),
    createRenderer: async (_canvas, _pack, track, signal, systemFont) => {
      state.opened.push(track);
      state.systemFonts.push(systemFont);
      await renderer(signal);
      return { close: () => { state.closed += 1; }, draw: (time) => { state.drawn.push(time); } };
    },
    now: () => state.time,
    nextFrame: (callback) => { state.frames.push(callback); },
  });
  const check = async () => {
    await page.check();
    await new Promise((resolve) => { setImmediate(resolve); });
  };
  const frame = () => { for (const callback of state.frames.splice(0)) callback(); };
  return { state, stage, message, check, frame };
};

test("the page draws the chosen pack at the show position", async () => {
  const { state, stage, message, check, frame } = fakePage();
  await check();
  assert.deepEqual(state.opened, ["/a"]);
  assert.deepEqual(state.systemFonts, [{ name: "S", url: "/s" }]);
  frame();
  state.time = 500;
  frame();
  assert.deepEqual(state.drawn, [1010, 1010.5]);
  assert.equal(stage.children[0].attributes.has("data-idle"), false);
  state.answer.clock.position = 10.5;
  await check();
  assert.equal(message.textContent, "");
  assert.equal(state.opened.length, 1);
});

test("a changed subtitle file is loaded again", async () => {
  const { state, check } = fakePage();
  state.answer.selection = { pack: "a", language: null, version: "1" };
  await check();
  await check();
  assert.equal(state.opened.length, 1);
  state.answer.selection = { pack: "a", language: null, version: "2" };
  await check();
  assert.deepEqual([state.opened.length, state.closed], [2, 1]);
});

test("turning subtitles off clears the picture and stops drawing", async () => {
  const { state, stage, message, check, frame } = fakePage();
  await check();
  state.answer.selection = null;
  await check();
  assert.deepEqual([state.closed, stage.children.length, message.textContent], [1, 0, "off"]);
  frame();
  assert.deepEqual([state.frames.length, state.drawn.length], [0, 0]);
});

test("a finished show releases the renderer", async () => {
  const { state, message, check } = fakePage();
  await check();
  state.answer.clock = { state: "ended", position: 100, duration: 100 };
  await check();
  assert.deepEqual([state.closed, message.textContent], [1, ""]);
});

test("the page waits quietly before the show", async () => {
  const { state, stage, message, check, frame } = fakePage();
  state.answer.clock = { state: "before", position: -5, duration: 100 };
  await check();
  await check();
  frame();
  assert.deepEqual([state.drawn.length, message.textContent], [0, "waiting"]);
  assert.equal(stage.children[0].attributes.has("data-idle"), true);
  state.answer.clock = { state: "unknown", position: null, duration: 100 };
  await check();
  assert.equal(message.textContent, "waiting");
});

test("a language change while loading keeps only the last choice", async () => {
  const waiting = [];
  const { state, check, frame } = fakePage({ renderer: () => new Promise((resolve) => { waiting.push(resolve); }) });
  await check();
  state.answer.selection = { pack: "a", language: "ja" };
  await check();
  waiting[1]();
  await check();
  waiting[0]();
  await check();
  frame();
  assert.deepEqual([state.opened, state.closed, state.drawn.length], [["/a", "/a?language=ja"], 1, 1]);
});

test("a failed load is shown and tried again later", async () => {
  let failures = 1;
  const { state, message, check } = fakePage({ renderer: async () => { if (failures) { failures -= 1; throw new Error("broken"); } } });
  await quietly(check);
  assert.equal(message.textContent, "error");
  state.time = 9000;
  await check();
  assert.equal(state.opened.length, 1);
  state.time = 10000;
  await check();
  assert.equal(state.opened.length, 2);
});

// 与真正的渲染器一样，destroy() 要等 ready 有结果才停止 worker。
const fakeRenderers = () => {
  const workers = new Set();
  const start = (ready) => {
    const worker = { terminate: () => { workers.delete(worker); } };
    workers.add(worker);
    const destroy = async () => {
      try {
        await ready;
      } finally {
        worker.terminate();
      }
    };
    return { ready, destroy, _worker: worker };
  };
  return { workers, start };
};
const never = () => new Promise(() => {});

test("a renderer that never starts leaves no worker behind", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const { workers, start } = fakeRenderers();
  const { state, message, check } = fakePage({ renderer: (signal) => waitForRenderer(start(never()), signal) });
  for (let attempt = 1; attempt <= 3; attempt += 1) {
    await check();
    assert.deepEqual([state.opened.length, workers.size], [attempt, 1]);
    t.mock.timers.tick(30000);
    await quietly(check);
    assert.deepEqual([workers.size, message.textContent], [0, "error"]);
    state.time += 10000;
  }
});

test("a renderer that is no longer needed stops at once", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const { workers, start } = fakeRenderers();
  const { state, message, check } = fakePage({
    transparent: true,
    renderer: (signal) => waitForRenderer(start(never()), signal),
  });
  await check();
  state.answer.selection = { pack: "a", language: "ja" };
  await check();
  assert.deepEqual([state.opened.length, workers.size], [2, 1]);
  state.answer.clock = { state: "unknown", position: null, duration: 100, in_world: false };
  await check();
  assert.deepEqual([workers.size, message.textContent], [0, ""]);
});

test("a renderer without a known worker is released when it starts late", async () => {
  const { workers, start } = fakeRenderers();
  let finish;
  const renderer = start(new Promise((resolve) => { finish = resolve; }));
  delete renderer._worker;
  const controller = new AbortController();
  const waiting = waitForRenderer(renderer, controller.signal);
  controller.abort();
  await assert.rejects(waiting, { name: "AbortError" });
  assert.equal(workers.size, 1);
  finish();
  await new Promise((resolve) => { setImmediate(resolve); });
  assert.equal(workers.size, 0);
});

test("the show is near while it runs, shortly before it and in the live world", () => {
  for (const [state, position, inWorld, near] of [
    ["running", 0, false, true],
    ["before", -120, false, true],
    ["before", -121, true, false],
    ["unknown", null, true, true],
    ["unknown", null, false, false],
    ["ended", 3338, true, false],
  ]) {
    assert.equal(showIsNear({ state, position, in_world: inWorld }), near, `${state} ${position} ${inWorld}`);
  }
});

const quietly = async (action) => {
  const { error } = console;
  console.error = () => {};
  try {
    await action();
  } finally {
    console.error = error;
  }
};

test("a transparent page stays empty away from the show", async () => {
  const { state, message, check } = fakePage({ transparent: true, renderer: async () => { throw new Error("broken"); } });
  const away = { state: "unknown", position: null, duration: 100, in_world: false };
  const checkFor40Seconds = async () => {
    const end = state.time + 40000;
    for (; state.time <= end; state.time += 1000) {
      await check();
      assert.equal(message.textContent, "");
    }
  };
  state.answer.clock = away;
  await checkFor40Seconds();
  assert.equal(state.opened.length, 0);
  state.answer.clock = { ...away, in_world: true };
  await quietly(check);
  assert.deepEqual([state.opened.length, message.textContent], [1, "error"]);
  // 离开 Live 地图后，错误提示消失，也不再重试。
  state.answer.clock = away;
  await checkFor40Seconds();
  assert.equal(state.opened.length, 1);
});

test("a transparent page releases the renderer when the user leaves the show", async () => {
  const { state, stage, check } = fakePage({ transparent: true });
  await check();
  assert.deepEqual([state.opened.length, state.closed], [1, 0]);
  state.answer.clock = { state: "unknown", position: null, duration: 100, in_world: false };
  await check();
  assert.deepEqual([state.closed, stage.children.length], [1, 0]);
});

test("an ordinary page loads the subtitles at any time", async () => {
  const { state, message, check } = fakePage();
  state.answer.clock = { state: "unknown", position: null, duration: 100, in_world: false };
  await check();
  await check();
  assert.deepEqual([state.opened.length, message.textContent], [1, "waiting"]);
});

test("a missing pack or renderer is not an error", async () => {
  const packs = [{ id: "a", ok: true, track: { url: "/a" } }];
  for (const [list, text] of [
    [{ packs: [], renderer: "ready" }, "off"],
    [{ packs, renderer: "missing" }, "missing"],
    [{ packs, renderer: "damaged" }, "missing"],
  ]) {
    for (const transparent of [false, true]) {
      const { state, message, check } = fakePage({ transparent });
      state.list = list;
      await check();
      assert.deepEqual([state.opened.length, message.textContent], [0, transparent ? "" : text]);
    }
  }
});

test("languageName writes a code in the page language", () => {
  assert.equal(languageName("zh-CN", "zh-CN"), "简体中文");
  assert.equal(languageName("ja", "en"), "Japanese");
  assert.equal(languageName("not a code", "en"), "not a code");
});
