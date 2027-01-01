(() => {
  "use strict";

  // 中文按简体和繁体显示，不显示地区。
  const SCRIPT_NAMES = { "zh-CN": "zh-Hans", "zh-SG": "zh-Hans", "zh-TW": "zh-Hant", "zh-HK": "zh-Hant" };

  // 语言代码写成当前页面语言里的名称，例如 ja 写成“日语”。
  const languageName = (code, pageLanguage) => {
    try {
      const names = new Intl.DisplayNames([pageLanguage], { type: "language" });
      return names.of(SCRIPT_NAMES[code] ?? code);
    } catch {
      return code;
    }
  };

  const createSubtitlePanel = ({ document, t, requestJson, messageParts }) => {
    const $ = (selector) => document.querySelector(selector);
    const panel = $("#subtitle-panel");
    const list = $("#subtitle-packs");
    // 列表的提示随列表更新，选择失败的消息要留到下次选择成功，所以分开显示。
    const hint = $("#subtitle-hint");
    const message = $("#subtitle-message");
    const pathInput = $("#subtitle-path");
    const importMessage = $("#subtitle-import-message");
    // SteamVR 面板里没有这些按钮。
    const browseButtons = [...document.querySelectorAll("[data-browse]")];
    let selection = null;
    let saved = null;
    let listKey = "";
    let listState = "";
    let changes = 0;
    let saving = false;
    let importing = false;
    let triedPath = "";

    const el = (tag, className, ...contents) => {
      const node = document.createElement(tag);
      if (className) node.className = className;
      node.append(...contents);
      return node;
    };

    const showNotice = (node, kind, title, ...lines) => {
      node.hidden = !title;
      node.className = `notice is-${kind}`;
      // 出错时读屏软件立即读出，其他提示等用户停下来再读。
      node.setAttribute("role", kind === "error" ? "alert" : "status");
      node.replaceChildren(...(title ? [el("strong", "", title), ...lines] : []));
    };

    // 服务器没有写要做什么时用 step。
    const errorLines = (error, step) => {
      const { cause, next } = error.status
        ? messageParts(error.message)
        : { cause: t("无法连接控制台。"), next: t("请确认控制台命令行窗口仍在运行，然后重试。") };
      return [el("span", "", cause), el("span", "next", next || step)];
    };

    const showSelectionError = (error) => {
      const step = error.status >= 500
        ? t("请确认运行目录可写且配置文件未被占用，然后重试。")
        : t("请重新选择字幕或语言。");
      showNotice(message, "error", t("字幕设置没有更改"), ...errorLines(error, step));
    };

    const row = (value, title, { note = "", bad = false } = {}) => {
      const input = el("input");
      input.type = "radio";
      input.name = "subtitle_pack";
      input.value = value;
      input.disabled = bad;
      const text = el("span", "", title);
      if (note) text.append(el("span", bad ? "names small bad" : "names small", note));
      return el("label", "check-row", input, text);
    };

    // 具体原因写在命令窗口里，原因有很多种，所以这里不写怎么处理。
    const packRow = (pack) => (
      pack.ok
        ? row(pack.id, pack.title, { note: pack.author ? t("作者：{0}", pack.author) : "" })
        : row(pack.id, pack.id, { note: t("文件无法使用"), bad: true })
    );

    const languageRow = (pack) => {
      const buttons = el("div", "steps");
      buttons.dataset.pack = pack.id;
      buttons.setAttribute("role", "group");
      buttons.setAttribute("aria-label", pack.title);
      for (const language of [null, ...pack.languages]) {
        const name = language === null ? t("全部语言") : languageName(language, document.documentElement.lang);
        const button = el("button", "step", name);
        button.type = "button";
        button.value = language ?? "";
        buttons.append(button);
      }
      return buttons;
    };

    // 状态行按它写出现在能不能显示字幕。
    const renderState = () => {
      panel.dataset.state = listState === "ready" && !selection ? "off" : listState;
      document.dispatchEvent(new Event("kanshasai-subtitle-renderer:panel"));
    };

    const renderSelection = () => {
      const chosen = selection?.pack ?? "";
      for (const input of list.querySelectorAll("input")) input.checked = input.value === chosen;
      for (const buttons of list.querySelectorAll("[data-pack]")) {
        buttons.hidden = buttons.dataset.pack !== chosen;
        for (const button of buttons.children) {
          button.setAttribute("aria-pressed", String(!buttons.hidden && button.value === (selection.language ?? "")));
        }
      }
      renderState();
    };

    const load = async () => {
      // 保存期间读到的可能还是旧的选择。保存结束后会再读取。
      if (saving) return;
      const before = changes;
      const answer = await requestJson("/api/subtitles");
      // 询问期间改过选择时，这个回答已经过时。
      if (before !== changes) return;
      // 能用的排在前面，和没有选择时自动使用的那一份一致。
      const packs = [...answer.packs].sort((left, right) => right.ok - left.ok);
      selection = saved = answer.selection;
      const ready = answer.renderer === "ready";
      if (!ready) listState = "missing";
      else if (!packs.length) listState = "empty";
      else listState = packs[0].ok ? "ready" : "unusable";
      const key = JSON.stringify([packs, answer.skipped, ready]);
      if (key !== listKey) {
        listKey = key;
        const rows = packs.flatMap((pack) => (
          pack.ok && pack.languages.length > 1 ? [packRow(pack), languageRow(pack)] : [packRow(pack)]
        ));
        const active = document.activeElement;
        const focused = list.contains(active);
        list.replaceChildren(...(ready && packs.length ? [...rows, row("", t("不显示字幕"))] : []));
        // 重建列表会丢掉焦点，放回同一个控件。
        if (focused) {
          [...list.querySelectorAll(active.tagName)].find((node) => (
            node.value === active.value && node.parentElement.dataset.pack === active.parentElement.dataset.pack
          ))?.focus();
        }
        // 缺少组件和没有字幕由状态行说明，这里只写要做什么。
        if (!ready) {
          showNotice(hint, "warning", t("请从发布包重新解压 subtitle-renderer 文件夹到 kanshasai-subtitle-renderer.exe 所在的文件夹，然后重新打开控制台。"));
        } else if (!packs.length) {
          showNotice(hint, "info", t("请在下面导入字幕。"));
        } else if (answer.skipped) {
          // 有没列出的字幕时，列出的份数就是上限。
          showNotice(
            hint,
            "warning",
            t("字幕太多，有 {0} 份没有列出", answer.skipped),
            el("span", "next", t("请把不需要的字幕移出 subtitles 文件夹，最多留 {0} 份。", packs.length)),
          );
        } else {
          showNotice(hint, "info");
        }
      }
      renderSelection();
    };

    const select = async (pack, language) => {
      // 先在页面上改，点按后立刻有反应。保存失败时恢复成 saved：连不上控制台时读不到。
      changes += 1;
      const current = changes;
      saving = true;
      selection = pack ? { pack, language } : null;
      renderSelection();
      try {
        const answer = await requestJson("/api/subtitles/selection", { pack: pack || null, language });
        if (current !== changes) return;
        showNotice(message, "info");
        selection = saved = answer.selection;
      } catch (error) {
        if (current !== changes) return;
        selection = saved;
        showSelectionError(error);
      }
      saving = false;
      renderSelection();
      await load().catch(() => {});
    };

    const setImporting = (value) => {
      importing = value;
      // 用只读代替禁用，导入时光标留在输入框里。
      pathInput.readOnly = value;
      for (const button of browseButtons) button.disabled = value;
    };

    const importSubtitles = async (browse) => {
      const path = pathInput.value.trim();
      if (importing || !(path || browse)) return;
      if (!browse) triedPath = path;
      setImporting(true);
      try {
        const answer = await requestJson("/api/subtitles/import", { path: path || null, browse });
        if (answer.cancelled) return;
        pathInput.value = "";
        triedPath = "";
        showNotice(importMessage, "success", t("已导入 {0} 份字幕", answer.imported.length));
        await load().catch(() => {});
        const last = answer.imported.at(-1);
        if (selection?.pack !== last) await select(last, null);
      } catch (error) {
        showNotice(importMessage, "error", t("字幕导入失败"), ...errorLines(error, t("请确认控制台命令行窗口仍在运行，然后重试。")));
      } finally {
        setImporting(false);
      }
    };

    pathInput.addEventListener("keydown", (event) => {
      // 用输入法打字时，按 Enter 只是选字。
      if (event.key === "Enter" && !event.isComposing) void importSubtitles();
    });
    // 已经试过的位置，离开输入框时不再试一次。
    pathInput.addEventListener("blur", () => {
      if (pathInput.value.trim() !== triedPath) void importSubtitles();
    });
    for (const button of browseButtons) {
      // 点按钮时光标留在输入框里，否则没确认的内容会先被导入。
      button.addEventListener("mousedown", (event) => event.preventDefault());
      button.addEventListener("click", () => void importSubtitles(button.dataset.browse));
    }

    // 不听 change：别的页面刚换过字幕时，再点这里还选中着的那一项没有 change。
    list.addEventListener("click", ({ target }) => {
      if (target.name === "subtitle_pack") void select(target.value, target.value === selection?.pack ? selection.language : null);
      const button = target.closest("button");
      if (button) void select(button.parentElement.dataset.pack, button.value || null);
    });
    const refresh = () => {
      if (!document.hidden) load().catch(() => {});
    };
    document.addEventListener("visibilitychange", refresh);
    // 在旁边的文件夹窗口里放入字幕后，页面一直可见，只有焦点变化。
    window.addEventListener("focus", refresh);
    // 配置在别的页面改过，可能是换了字幕。
    document.addEventListener("kanshasai-subtitle-renderer:config", refresh);
    return { load };
  };

  if (typeof module !== "undefined" && module.exports) {
    module.exports = { languageName };
    return;
  }

  const { t } = window.KanshasaiSubtitleRendererI18n.createTranslator(JSON.parse(document.body.dataset.messages));

  const requestJson = async (url, payload) => {
    const response = await fetch(url, payload === undefined ? { cache: "no-store" } : {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await response.json().catch(() => ({}));
    // 带 status 的错误是服务器的回答，没有的是连不上控制台。
    if (!data.ok) {
      throw Object.assign(new Error(data.error || t("请求失败（{0}）。", response.status)), { status: response.status });
    }
    return data;
  };

  const { messageParts } = window.KanshasaiSubtitleRendererUi;
  createSubtitlePanel({ document, t, requestJson, messageParts }).load().catch(() => {});
})();
