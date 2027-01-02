// “字幕”一栏：状态、字幕列表、字幕文件要求和导入字幕。
// 本工具的控制台用它，启动本工具的程序也把它放进自己的页面。所以它不用页面上的其他脚本和元素，
// 文字自己翻译，只通过 api-base 属性给的前缀访问本工具。
import messages from "./messages.js";

const TAG = "kanshasai-subtitle-renderer-panel";
const CHANGE_EVENT = "kanshasai-subtitle-renderer:panel";
const PATH_ID = "kanshasai-subtitle-renderer-path";
const LIST_TITLE_ID = "kanshasai-subtitle-renderer-list-title";
// 每个请求都带上页面的语言，本工具按它翻译错误和警告。
const LANGUAGE_HEADER = "X-Page-Language";
const SOURCE_LANGUAGE = "zh-CN";
const STATUS_CHECK_INTERVAL_MS = 10000;
const CLOCK_INTERVAL_MS = 1000;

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

// 第一行是发生了什么，后面几行是用户要做的事。
const messageParts = (message) => {
  const [cause, ...steps] = message.split("\n");
  return { cause, next: steps.join("\n") };
};

const formatDuration = (seconds, t) => {
  const total = Math.max(0, Math.floor(seconds));
  const days = Math.floor(total / 86400);
  if (days) return t("{0} 天 {1} 小时", days, Math.floor((total % 86400) / 3600));
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  if (hours) return t("{0} 小时 {1} 分", hours, minutes);
  if (minutes) return t("{0} 分 {1} 秒", minutes, total % 60);
  return t("{0} 秒", total);
};

const entryFile = (entry) => new Promise((resolve, reject) => { entry.file(resolve, reject); });

// 浏览器一次只给文件夹里的一部分内容，读到空为止。
const entryChildren = async (folder) => {
  const reader = folder.createReader();
  const children = [];
  for (;;) {
    const batch = await new Promise((resolve, reject) => { reader.readEntries(resolve, reject); });
    if (!batch.length) return children;
    children.push(...batch);
  }
};

// 拖进来的内容里导入用得到的文件：[相对路径, 文件]。
// 导入只读取顶层的文件和顶层文件夹里直接放着的文件，所以更深的不用找；其余的按 limits 里的扩展名和文件名去掉。
const droppedFiles = async (entries, limits) => {
  const wanted = (name) => (
    limits.names.includes(name.toLowerCase()) || limits.suffixes.some((suffix) => name.toLowerCase().endsWith(suffix))
  );
  const found = [];
  for (const entry of entries) {
    if (entry.isFile) found.push([entry.name, entry]);
    else for (const child of await entryChildren(entry)) if (child.isFile) found.push([`${entry.name}/${child.name}`, child]);
  }
  return Promise.all(found.filter(([, entry]) => wanted(entry.name)).map(async ([name, entry]) => [name, await entryFile(entry)]));
};

const createPanel = (host) => {
  // 文字跟随 lang 属性，没有这种语言时用英文。简体中文是原文，不用翻译。
  const wanted = host.getAttribute("lang");
  const language = wanted === SOURCE_LANGUAGE || Object.hasOwn(messages, wanted) ? wanted : "en";
  const catalog = messages[language] ?? {};
  const t = (text, ...values) => (catalog[text] ?? text).replace(/\{(\d)\}/g, (slot, index) => values[index]);
  // 页面自己显示状态时带 no-status，这里不再显示一次，也不检查状态。
  const showsStatus = !host.hasAttribute("no-status");
  let selection = null;
  let saved = null;
  let listKey = "";
  let listState = "";
  let changes = 0;
  let saving = false;
  let importing = false;
  let uploadLimits = null;
  let triedPath = "";
  let clock = null;
  let clockChecking = false;
  let selectionKey = null;
  let statusChecking = false;
  let statusChecks = 0;
  let statusFailed = false;
  let configRevision = null;
  let configWarning = null;
  let cacheError = null;
  let cacheSyncs = 0;

  const el = (tag, className, ...contents) => {
    const node = document.createElement(tag);
    if (className) node.className = className;
    node.append(...contents);
    return node;
  };

  const notice = (role) => {
    const node = el("div", "notice");
    node.setAttribute("role", role);
    node.hidden = true;
    return node;
  };

  const requirementRow = (title, ...contents) => el("div", "", el("dt", "", title), el("dd", "", ...contents));

  const summary = el("p", "status-summary num", t("正在检查…"));
  summary.dataset.state = "idle";
  summary.setAttribute("role", "status");
  const issues = notice("alert");
  const warnings = notice("status");
  const status = el("div", "panel-status", el("div", "status", summary), issues, warnings);
  status.hidden = !showsStatus;
  // 列表的提示随列表更新，选择失败的消息要留到下次选择成功，所以分开显示。
  const hint = notice("status");
  const listHeading = el("h2", "", t("检测到以下字幕"));
  listHeading.id = LIST_TITLE_ID;
  const listTitle = el("div", "list-title", listHeading);
  listTitle.hidden = true;
  const list = el("div", "packs");
  list.setAttribute("role", "radiogroup");
  list.setAttribute("aria-labelledby", LIST_TITLE_ID);
  const message = notice("status");
  const pathLabel = el("label", "label", t("导入字幕"));
  pathLabel.htmlFor = PATH_ID;
  const pathInput = el("input");
  Object.assign(pathInput, { id: PATH_ID, type: "text", placeholder: t("文件或文件夹的位置"), spellcheck: false, autocomplete: "off" });
  const actionButton = (text) => {
    const button = el("button", "button quiet", text);
    button.type = "button";
    return button;
  };
  const browseButtons = [["file", t("选择文件…")], ["folder", t("选择文件夹…")]].map(([browse, text]) => {
    const button = actionButton(text);
    button.dataset.browse = browse;
    return button;
  });
  const openButton = actionButton(t("打开字幕文件夹"));
  const actions = el("div", "import-actions", ...browseButtons, openButton);
  const dropHint = el("p", "small", t("也可以把文件或文件夹拖到这里，或打开字幕文件夹自己放进去。"));
  const importMessage = notice("status");
  const importBox = el("div", "field", pathLabel, pathInput, actions, dropHint, importMessage);
  const requirements = el(
    "details",
    "more",
    el("summary", "", t("字幕文件要求")),
    el("div", "more-body", el(
      "dl",
      "rows",
      requirementRow(
        t("格式"),
        el("p", "", t(".ass、.ssa、.srt 或 .vtt，每个文件最大 64 MB。编码用 UTF-8，或带 BOM 的 UTF-16。")),
        el("p", "", t("压缩包只支持 .zip。")),
      ),
      requirementRow(
        t("时间"),
        el("p", "", t("演出从 0:00:00 开始，或与官方直播录像一致（演出从 0:29:52 开始）。两种都会自动对准。")),
        el("p", "", t("按其他方式计时，或只有一部分演出的字幕，要和 subtitles.json 放进同一个文件夹，再导入这个文件夹。time_base 写演出开始时字幕文件里是第几秒，例如 10:00:00 写成 36000：")),
        el("code", "", '{"title": "Live", "file": "live.ass", "time_base": 36000}'),
      ),
      requirementRow(
        t("字体"),
        el("p", "", t("字体文件要和字幕放进同一个文件夹，再导入这个文件夹。.ass 和 .ssa 也可以嵌入字体。有 subtitles.json 时，还要在里面列出字体文件：")),
        el("code", "", '"fonts": ["title.ttf"]'),
        el("p", "", t(".srt 和 .vtt 使用第一个字体文件，不能是 .woff2。没有带的字体，使用电脑的默认字体。")),
      ),
    )),
  );
  host.replaceChildren(status, hint, listTitle, list, message, requirements, importBox);

  // SteamVR 面板里看不到桌面上的窗口，也没有东西可以拖进来。
  const showActions = () => {
    actions.hidden = dropHint.hidden = host.hasAttribute("overlay");
  };

  // 没有 payload 时是读取；payload 是 FormData 时上传文件，其他的按 JSON 发送。
  const request = async (path, payload) => {
    const headers = { [LANGUAGE_HEADER]: language };
    let options = { cache: "no-store", headers };
    // 上传时 Content-Type 由浏览器写，里面带着分隔各个文件的标记。
    if (payload instanceof FormData) options = { method: "POST", headers, body: payload };
    else if (payload !== undefined) {
      options = { method: "POST", headers: { ...headers, "Content-Type": "application/json" }, body: JSON.stringify(payload) };
    }
    const response = await fetch(`${host.getAttribute("api-base")}${path}`, options);
    const data = await response.json().catch(() => ({}));
    // 带 status 的错误是服务器的回答，没有的是连不上控制台。
    if (!data.ok) {
      throw Object.assign(new Error(data.error || t("请求失败（{0}）。", response.status)), { status: response.status });
    }
    return data;
  };

  const errorText = (error) => (
    error.status ? error.message : [t("无法连接控制台。"), t("请确认控制台命令行窗口仍在运行，然后重试。")].join("\n")
  );

  // 原因用普通字重，要做的事另起一行加粗。原文没有写要做什么时用 step。
  const messageLines = (text, step = "") => {
    const { cause, next } = messageParts(text);
    return [el("span", "", cause), ...(next || step ? [el("span", "next", next || step)] : [])];
  };

  // kind 是 error、warning 或 success；其他提示用 info，没有颜色。
  const showNotice = (node, kind, title, ...lines) => {
    node.hidden = !title;
    node.className = kind === "info" ? "notice" : `notice is-${kind}`;
    // 出错时读屏软件立即读出，其他提示等用户停下来再读。
    node.setAttribute("role", kind === "error" ? "alert" : "status");
    node.replaceChildren(...(title ? [el("strong", "", title), ...lines] : []));
  };

  const showProblems = (node, kind, items) => {
    const key = JSON.stringify(items);
    if (node.dataset.renderedKey === key) return;
    node.dataset.renderedKey = key;
    node.hidden = !items.length;
    node.className = `notice is-${kind}`;
    node.replaceChildren(el("ul", "", ...items.map((item) => el("li", "", ...messageLines(item)))));
  };

  // 配置文件读不出来时，后果跟在原因后面。英文的两句之间要有空格，所以连接方式也由译文决定。
  const unsavedWarning = (loadError) => {
    const { cause, next } = messageParts(loadError);
    const consequence = t("修改不会保存。");
    const step = t("请检查或删除运行目录下的 kanshasai-subtitle-renderer.config.json，然后刷新页面。");
    return [t("{0}{1}", cause, consequence), next || step].join("\n");
  };

  // 没有字幕可以显示时写原因，有字幕时写演出进行到哪一步。
  const describeShow = () => {
    const subtitles = listState === "ready" && !selection ? "off" : listState;
    if (statusFailed) return ["error", t("无法检查服务状态")];
    if (!clock || !subtitles) return ["idle", t("正在检查…")];
    if (subtitles === "missing") return ["warning", t("缺少字幕组件")];
    if (subtitles === "empty") return ["warning", t("没有字幕文件")];
    if (subtitles === "unusable") return ["warning", t("没有可显示的字幕")];
    if (subtitles === "off") return ["idle", t("不显示字幕")];
    if (clock.state === "running") return ["ready", t("演出进行中")];
    if (clock.state === "ended") return ["idle", t("演出已结束")];
    if (clock.state === "before") return ["ready", t("等待开演，还有 {0}", formatDuration(-clock.position, t))];
    if (clock.state === "no_cache") return ["warning", t("无法读取 Live 缓存")];
    return ["ready", clock.in_world ? t("等待开演") : t("等待进入 Live 地图")];
  };

  const renderSummary = () => {
    const [state, text] = describeShow();
    summary.dataset.state = state;
    // 内容没变就不重写，保留选中的文字。
    if (summary.textContent !== text) summary.textContent = text;
    // 自己显示状态的页面据此更新状态行。
    host.dispatchEvent(new Event(CHANGE_EVENT, { bubbles: true }));
  };

  const checkStatus = async () => {
    if (!showsStatus) return;
    // 只采用最后一次检查的结果：更早的检查可能不包括刚同步的缓存位置。
    statusChecks += 1;
    const number = statusChecks;
    statusChecking = true;
    let problems = [];
    let notes = [];
    let failed = false;
    try {
      const answer = await request("status");
      if (answer.config_revision !== configRevision) {
        const config = await request("config");
        configRevision = config.revision;
        configWarning = config.load_error ? unsavedWarning(config.load_error) : null;
      }
      notes = [cacheError, answer.cache_location_error, configWarning].filter(Boolean);
    } catch (error) {
      // 连不上控制台时只写这一个问题。
      failed = true;
      problems = [errorText(error)];
    }
    if (number !== statusChecks) return;
    statusChecking = false;
    statusFailed = failed;
    showProblems(issues, "error", problems);
    showProblems(warnings, "warning", notes);
    renderSummary();
  };

  // 页面给了 vrchat-cache 时，本工具使用同一个缓存位置；值是空的表示自动检测。
  const syncCache = async () => {
    if (host.hasAttribute("vrchat-cache")) {
      cacheSyncs += 1;
      const number = cacheSyncs;
      const error = await request("cache-location", { path: host.getAttribute("vrchat-cache") || null }).then(() => null, errorText);
      if (number !== cacheSyncs) return;
      cacheError = error;
    }
    await checkStatus();
  };

  const showSelectionError = (error) => {
    const step = error.status >= 500
      ? t("请确认运行目录可写且配置文件未被占用，然后重试。")
      : t("请重新选择字幕或语言。");
    showNotice(message, "error", t("字幕设置没有更改"), ...messageLines(errorText(error), step));
  };

  const row = (value, title, { notes = [], bad = false } = {}) => {
    const input = el("input");
    input.type = "radio";
    input.name = "subtitle_pack";
    input.value = value;
    input.disabled = bad;
    const text = el("span", "", title);
    if (notes.length) text.append(el("span", bad ? "names small bad" : "names small", ...notes.map((note) => el("span", "", note))));
    return el("label", "check-row", input, text);
  };

  const packRow = (pack) => {
    // 具体原因写在命令窗口里，原因有很多种，所以这里不写怎么处理。
    if (!pack.ok) return row(pack.id, pack.id, { notes: [t("文件无法使用")], bad: true });
    const author = pack.author ? [t("作者：{0}", pack.author)] : [];
    // 名称就是文件名时只写文件名；另有名称的（文件夹名，或 subtitles.json 里的标题），文件名写在旁边。
    return pack.title === pack.file.replace(/\.[^.]+$/, "")
      ? row(pack.id, pack.file, { notes: author })
      : row(pack.id, pack.title, { notes: [pack.file, ...author] });
  };

  const languageRow = (pack) => {
    const buttons = el("div", "steps");
    buttons.dataset.pack = pack.id;
    buttons.setAttribute("role", "group");
    buttons.setAttribute("aria-label", pack.title);
    for (const code of [null, ...pack.languages]) {
      const button = el("button", "step", code === null ? t("全部语言") : languageName(code, language));
      button.type = "button";
      button.value = code ?? "";
      buttons.append(button);
    }
    return buttons;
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
    renderSummary();
  };

  const load = async () => {
    // 保存期间读到的可能还是旧的选择。保存结束后会再读取。
    if (saving) return;
    const before = changes;
    const answer = await request("subtitles");
    // 询问期间改过选择时，这个回答已经过时。
    if (before !== changes) return;
    // 能用的排在前面，和没有选择时自动使用的那一份一致。
    const packs = [...answer.packs].sort((left, right) => right.ok - left.ok);
    selection = saved = answer.selection;
    uploadLimits = answer.upload;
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
      listTitle.hidden = !(ready && packs.length);
      list.replaceChildren(...(listTitle.hidden ? [] : [...rows, row("", t("不显示字幕"))]));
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

  const select = async (pack, code) => {
    // 先在页面上改，点按后立刻有反应。保存失败时恢复成 saved：连不上控制台时读不到。
    changes += 1;
    const current = changes;
    saving = true;
    selection = pack ? { pack, language: code } : null;
    renderSelection();
    try {
      const answer = await request("subtitles/selection", { pack: pack || null, language: code });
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
    for (const button of actions.children) button.disabled = value;
  };

  const showImported = async (answer) => {
    showNotice(importMessage, "success", t("已导入 {0} 份字幕", answer.imported.length));
    await load().catch(() => {});
    const last = answer.imported.at(-1);
    if (selection?.pack !== last) await select(last, null);
  };

  const showImportError = (error) => {
    showNotice(importMessage, "error", t("字幕导入失败"), ...messageLines(errorText(error), t("请确认控制台命令行窗口仍在运行，然后重试。")));
  };

  const importSubtitles = async (browse) => {
    const path = pathInput.value.trim();
    if (importing || !(path || browse)) return;
    if (!browse) triedPath = path;
    setImporting(true);
    try {
      const answer = await request("subtitles/import", { path: path || null, browse });
      if (answer.cancelled) return;
      pathInput.value = "";
      triedPath = "";
      await showImported(answer);
    } catch (error) {
      showImportError(error);
    } finally {
      setImporting(false);
    }
  };

  // 拖进来的文件没有本机的位置，只能上传。
  const importDropped = async (entries) => {
    if (importing) return;
    setImporting(true);
    try {
      const limits = uploadLimits ?? (await request("subtitles")).upload;
      // 读不了的文件和没有可导入的文件一样处理。
      const files = await droppedFiles(entries, limits).catch(() => []);
      const size = files.reduce((total, [, file]) => total + file.size, 0);
      // 没有可导入的文件，或超过一次上传的上限时不上传。上限写在文档里，这里只有一句提示。
      if (!files.length || files.length > limits.max_files || size > limits.max_bytes) {
        showNotice(importMessage, "error", t("字幕导入失败"), el("span", "next", t("请检查“字幕文件要求”，然后重试。")));
        return;
      }
      const form = new FormData();
      // 文件名写相对路径，拖进来的文件夹在服务器上保持原样。
      for (const [name, file] of files) form.append("files", file, name);
      await showImported(await request("subtitles/upload", form));
    } catch (error) {
      showImportError(error);
    } finally {
      setImporting(false);
    }
  };

  const openFolder = async () => {
    try {
      await request("subtitles/open-folder", {});
    } catch (error) {
      const { cause, next } = messageParts(errorText(error));
      showNotice(importMessage, "error", cause, ...(next ? [el("span", "next", next)] : []));
    }
  };

  const refresh = () => {
    if (!document.hidden) load().catch(() => {});
  };

  const checkClock = async () => {
    if (document.hidden || clockChecking) return;
    clockChecking = true;
    // 连不上控制台由状态检查报告，这里保留上一次的进度。
    const answer = await request("subtitles/clock").catch(() => null);
    clockChecking = false;
    if (!answer) return;
    clock = answer.clock;
    // 选择变了，可能是别的页面换了字幕，或放入、移走了字幕文件，重新读取列表。
    const key = JSON.stringify(answer.selection);
    if (selectionKey !== null && key !== selectionKey) refresh();
    selectionKey = key;
    renderSummary();
  };

  pathInput.addEventListener("keydown", (event) => {
    // 用输入法打字时，按 Enter 只是选字。
    if (event.key === "Enter" && !event.isComposing) void importSubtitles();
  });
  // 已经试过的位置，离开输入框时不再试一次。
  pathInput.addEventListener("blur", () => {
    if (pathInput.value.trim() !== triedPath) void importSubtitles();
  });
  // 点按钮时光标留在输入框里，否则没确认的内容会先被导入。
  actions.addEventListener("mousedown", (event) => event.preventDefault());
  for (const button of browseButtons) button.addEventListener("click", () => void importSubtitles(button.dataset.browse));
  openButton.addEventListener("click", () => void openFolder());

  // 只管拖进来的文件；拖进输入框的文字照常处理。SteamVR 面板里不接收。
  const dragsFiles = (event) => !host.hasAttribute("overlay") && event.dataTransfer.types.includes("Files");
  const showDropping = (value) => {
    importBox.className = value ? "field is-dropping" : "field";
  };
  for (const type of ["dragenter", "dragover"]) {
    importBox.addEventListener(type, (event) => {
      if (!dragsFiles(event)) return;
      // 不取消的话，浏览器会离开页面去打开放下的文件。正在导入时也取消，只是不接收。
      event.preventDefault();
      showDropping(!importing);
    });
  }
  importBox.addEventListener("dragleave", (event) => {
    // 拖过里面的按钮和输入框时也有 dragleave，这时还在这一块里。
    if (!importBox.contains(event.relatedTarget)) showDropping(false);
  });
  importBox.addEventListener("drop", (event) => {
    if (!dragsFiles(event)) return;
    event.preventDefault();
    showDropping(false);
    // 事件处理完以后 items 就读不到了，所以现在取出。
    void importDropped([...event.dataTransfer.items].map((item) => item.webkitGetAsEntry()).filter(Boolean));
  });
  // 不听 change：别的页面刚换过字幕时，再点这里还选中着的那一项没有 change。
  list.addEventListener("click", ({ target }) => {
    if (target.name === "subtitle_pack") void select(target.value, target.value === selection?.pack ? selection.language : null);
    const button = target.closest("button");
    if (button) void select(button.parentElement.dataset.pack, button.value || null);
  });

  // 元素离开页面后不再检查：页面上的监听和定时器都在这时停掉。
  const stopped = new AbortController();
  // 离开页面时不检查，回来后马上检查一次。
  document.addEventListener("visibilitychange", () => {
    refresh();
    void checkClock();
    if (!document.hidden && !statusChecking) void checkStatus();
  }, { signal: stopped.signal });
  // 在旁边的文件夹窗口里放入字幕后，页面一直可见，只有焦点变化；焦点没有回来时，靠下面定时读取列表。
  window.addEventListener("focus", refresh, { signal: stopped.signal });
  const timers = [
    setInterval(() => void checkClock(), CLOCK_INTERVAL_MS),
    setInterval(() => {
      refresh();
      if (!document.hidden && !statusChecking) void checkStatus();
    }, STATUS_CHECK_INTERVAL_MS),
  ];
  showActions();
  load().catch(() => {});
  void checkClock();
  void syncCache();

  return {
    stop: () => {
      stopped.abort();
      timers.forEach((timer) => clearInterval(timer));
    },
    changed: (name) => (name === "overlay" ? showActions() : void syncCache()),
    summary: describeShow,
    busy: () => importing || Boolean(pathInput.value),
  };
};

class SubtitlePanel extends HTMLElement {
  static observedAttributes = ["overlay", "vrchat-cache"];

  connectedCallback() {
    this.panel = createPanel(this);
  }

  disconnectedCallback() {
    this.panel.stop();
    this.panel = null;
  }

  attributeChangedCallback(name) {
    this.panel?.changed(name);
  }

  // 现在能不能显示字幕、演出进行到哪一步：[状态, 文字]。
  get summary() {
    return this.panel?.summary();
  }

  // 正在导入，或输入框里有还没导入的位置。
  get busy() {
    return Boolean(this.panel?.busy());
  }
}

customElements.define(TAG, SubtitlePanel);
