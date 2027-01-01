(() => {
  "use strict";

  // 演出进度由服务器计算，这里只按它绘制，所以头显、VRChat 窗口和 OBS 里的字幕一致。
  const POLL_MS = 1000;
  const RETRY_MS = 10000;
  const LOAD_TIMEOUT_MS = 30000;
  // 开演前这么早开始载入。一次载入最多等 30 秒，失败后隔 10 秒重试，两分钟够试三次，第一句不会晚。
  const PREPARE_SECONDS = 120;
  const RENDERER_URL = "/api/subtitles/renderer/";
  // 没有写 PlayRes 的字幕按这个大小排版。
  const DEFAULT_SIZE = [1280, 720];
  // 字幕缓存的上限。特效字幕不设上限会占用约 700 MB 内存。
  const CACHE_LIMIT_MB = 64;
  const GLYPH_LIMIT = 2000;

  // 两次询问之间用本页的时钟推算演出进度。
  const createShowClock = () => {
    let start = null;
    let duration = 0;
    const at = (now) => (start === null ? null : (now - start) / 1000);
    return {
      at,
      // 回答的误差最多是来回时间的一半。推算值在误差以内就不改，避免画面抖动。
      update(answer, sent, received) {
        duration = answer.duration;
        if (answer.position === null) {
          start = null;
          return;
        }
        const next = (sent + received) / 2 - answer.position * 1000;
        const tolerance = (received - sent) / 2 + 20;
        if (start === null || Math.abs(next - start) > tolerance) start = next;
      },
      // 开演前和结束后不绘制，不占用显卡。
      running(now) {
        const position = at(now);
        return position !== null && position >= 0 && position < duration;
      },
    };
  };

  // 演出是否正在进行或即将开始。用户在 Live 地图里、还不知道进度时，随时可能自己按下按钮开演，所以也算即将开始。
  const showIsNear = ({ state, position, in_world: inWorld }) => {
    if (state === "before") return position >= -PREPARE_SECONDS;
    return state === "running" || (state === "unknown" && inWorld);
  };

  const trackUrl = (pack, language) => (
    language === null ? pack.track.url : `${pack.track.url}?language=${encodeURIComponent(language)}`
  );

  // 字幕没带的字体和缺少的字，用电脑的默认字体绘制。渲染器遇到这种字幕时才下载它，它可能有几十 MB。
  // 没有 systemFont 时，用渲染器自带的字体。
  const fontOptions = (pack, systemFont, toUrl) => ({
    fonts: pack.fonts.map(({ url }) => toUrl(url)),
    ...(systemFont && {
      defaultFont: systemFont.name,
      availableFonts: { [systemFont.name]: toUrl(systemFont.url) },
    }),
  });

  const createSubtitlePage = ({ stage, message, transparent, getJson, createRenderer, now, nextFrame }) => {
    const clock = createShowClock();
    let chosen = null;
    let loading = null;
    let player = null;
    let failedAt = null;

    const show = (state) => { message.textContent = message.dataset[state] ?? ""; };

    const clear = () => {
      loading?.abort();
      loading = null;
      player?.close();
      player = null;
      failedAt = null;
    };

    const draw = (current) => {
      if (player !== current) return;
      nextFrame(() => draw(current));
      const time = now();
      const running = clock.running(time);
      player.canvas.toggleAttribute("data-idle", !running);
      if (running) player.draw(clock.at(time) + player.timeBase);
    };

    const load = async (selection) => {
      clear();
      // 载入期间又换了字幕或不再需要字幕时，token 不再相同，这次的结果作废，正在启动的渲染器也立刻停止。
      const token = new AbortController();
      loading = token;
      try {
        const { packs, renderer, system_font: systemFont } = await getJson("/api/subtitles");
        const pack = packs.find(({ id, ok }) => ok && id === selection.pack);
        if (loading !== token) return;
        if (!pack || renderer !== "ready") {
          failedAt = now();
          show(pack ? "missing" : "off");
          return;
        }
        const canvas = stage.ownerDocument.createElement("canvas");
        canvas.toggleAttribute("data-idle", true);
        stage.replaceChildren(canvas);
        const next = await createRenderer(canvas, pack, trackUrl(pack, selection.language), token.signal, systemFont);
        if (loading !== token) {
          next.close();
          return;
        }
        const current = { ...next, canvas, timeBase: pack.time_base };
        player = current;
        nextFrame(() => draw(current));
      } catch (error) {
        if (loading !== token) return;
        console.error(error);
        failedAt = now();
        show("error");
      }
    };

    const check = async () => {
      const sent = now();
      const answer = await getJson("/api/subtitles/clock");
      clock.update(answer.clock, sent, now());
      // 演出结束后放掉字幕占用的内存。透明页面玩其他游戏时也开着，所以只在演出前后载入；
      // 普通页面随时载入，方便提前检查字幕文件。
      const wanted = transparent ? showIsNear(answer.clock) : answer.clock.state !== "ended";
      const selection = wanted ? answer.selection : null;
      // 选择里带有文件的版本，所以换了同名文件也会重新载入。
      const key = JSON.stringify(selection);
      const retry = failedAt !== null && now() - failedAt >= RETRY_MS;
      if (key !== chosen || retry) {
        chosen = key;
        if (selection) {
          show("loading");
          void load(selection);
        } else {
          clear();
          stage.replaceChildren();
        }
      }
      if (!answer.selection) show("off");
      else if (!selection) show("");
      else if (player) show(answer.clock.state === "running" ? "" : "waiting");
    };

    return { check };
  };

  // 等渲染器启动。等得太久，或 signal 表示不再需要时，停止渲染器并抛出错误。
  const waitForRenderer = async (renderer, signal) => {
    let timer;
    const stopped = new Promise((_, reject) => {
      // 渲染器的脚本加载不了时，ready 不会有结果。
      timer = setTimeout(() => reject(new Error("The subtitle renderer did not start.")), LOAD_TIMEOUT_MS);
      signal.addEventListener("abort", () => reject(signal.reason));
    });
    try {
      await Promise.race([renderer.ready, stopped]);
    } catch (error) {
      renderer.destroy().catch(() => {});
      // destroy() 要等 ready 有结果才停止 worker。ready 一直没有结果时，每次重试都会多留下一个，所以在这里直接停止。
      // _worker 不是公开的接口，更新渲染器后可能没有，那时仍由 destroy() 停止。
      renderer._worker?.terminate();
      throw error;
    } finally {
      clearTimeout(timer);
    }
  };

  const api = { createShowClock, createSubtitlePage, fontOptions, showIsNear, trackUrl, waitForRenderer };
  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
    return;
  }

  const absolute = (path) => new URL(path, location.href).href;

  const createRenderer = async (canvas, pack, track, signal, systemFont) => {
    const { default: Jassub } = await import(`${RENDERER_URL}jassub.js`);
    signal.throwIfAborted();
    const [width, height] = pack.track.play_res ?? DEFAULT_SIZE;
    const wasm = absolute(`${RENDERER_URL}wasm/jassub-worker.wasm`);
    const glue = absolute(`${RENDERER_URL}wasm/jassub-worker.js`);
    // 渲染器只附带一份 WebAssembly，普通版和 modern 版的地址都指向它。
    // queryFonts 关闭后，渲染器自己不读取本机字体（浏览器会为此询问用户），也不联网下载。
    const renderer = new Jassub({
      canvas,
      subUrl: absolute(track),
      ...fontOptions(pack, systemFont, absolute),
      wasmUrl: wasm,
      modernWasmUrl: wasm,
      wasmWorkerUrl: glue,
      modernWasmWorkerUrl: glue,
      queryFonts: false,
      libassMemoryLimit: CACHE_LIMIT_MB,
      libassGlyphLimit: GLYPH_LIMIT,
    });
    await waitForRenderer(renderer, signal);
    const close = () => { renderer.destroy().catch(() => {}); };
    return { close, draw: (mediaTime) => { void renderer.manualRender({ mediaTime, width, height }); } };
  };

  const getJson = async (url) => {
    const response = await fetch(url, { cache: "no-store" });
    if (!response.ok) throw new Error(`${url}: HTTP ${response.status}`);
    return response.json();
  };

  const page = createSubtitlePage({
    stage: document.querySelector("#stage"),
    message: document.querySelector("#message"),
    transparent: document.documentElement.hasAttribute("data-transparent"),
    getJson,
    createRenderer,
    now: () => performance.now(),
    nextFrame: (callback) => requestAnimationFrame(callback),
  });

  const poll = async () => {
    try {
      await page.check();
    } catch {
      // 控制台暂时没有回答时，字幕照本页的时钟继续。
    }
    setTimeout(poll, POLL_MS);
  };
  void poll();
})();
