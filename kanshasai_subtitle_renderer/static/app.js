(() => {
  "use strict";

  const $ = (selector) => document.querySelector(selector);
  const { formatDuration, messageParts } = window.KanshasaiSubtitleRendererUi;
  const messages = JSON.parse(document.body.dataset.messages);
  const { translate, t } = window.KanshasaiSubtitleRendererI18n.createTranslator(messages);
  const cachePathInput = $("#cache-path");
  const subtitlePathInput = $("#subtitle-path");
  const autolaunchInput = $("#steamvr-autolaunch");
  const STATUS_CHECK_INTERVAL_MS = 10000;
  const CLOCK_INTERVAL_MS = 1000;
  let savingLocation = false;
  let statusLoadFailed = false;
  let statusIssues = [];
  let statusChecking = false;
  let statusCheckNumber = 0;
  let configWarning = null;
  let configRevision = null;
  let pageConfig = null;
  // 在别的页面换过语言、外观或主题，这个页面要重新载入。
  let pageOutdated = false;
  // SteamVR 没有运行时读不到自动启动的设置，也不能改。
  let autolaunchUnknown = false;
  let autolaunchSaving = false;
  let cacheLocationError = null;
  let currentCacheLocation = { mode: "auto", path: null };
  let detectedCacheRoot;
  let renderedStatusKey = null;
  let clock = null;
  let clockChecking = false;
  let selectionKey = null;

  const el = (tag, className, text) => {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  };

  // 内容没变就不重写，保留选中的文字。
  const setText = (node, text) => {
    if (node.textContent !== text) node.textContent = text;
  };

  // 原因用普通字重，要做的事另起一行加粗。
  const appendMessage = (node, message) => {
    const { cause, next } = messageParts(message);
    for (const [className, text] of [["", cause], ["next", next]]) {
      if (text) node.append(el("span", className, text));
    }
  };

  // 后果跟在原因后面；原文没说要做什么时用 nextStep。
  const withConsequence = (message, consequence, nextStep) => {
    const { cause, next } = messageParts(message);
    // 英文的两句之间要有空格，所以连接方式也由译文决定。
    const line = t("{0}{1}", cause, consequence);
    return `${line}\n${next || nextStep}`;
  };

  const showNotice = (node, title, message, kind) => {
    node.replaceChildren(el("strong", "", title));
    appendMessage(node, message);
    node.className = `notice is-${kind}`;
    // 出错时读屏软件立即读出，其他结果等用户停下来再读。
    node.setAttribute("role", kind === "error" ? "alert" : "status");
    node.hidden = false;
  };

  const requestJson = async (url, options = {}) => {
    let response;
    let data;
    try {
      response = await fetch(url, { headers: { "Content-Type": "application/json" }, ...options });
      data = await response.json();
    } catch (error) {
      const unreachable = t("无法连接控制台。");
      const retry = t("请确认控制台命令行窗口仍在运行，然后重试。");
      throw new Error(`${unreachable}\n${retry}`);
    }
    if (!response.ok) throw new Error(data.error);
    return data;
  };

  const renderProblemList = (node, items, kind) => {
    const key = JSON.stringify(items);
    if (node.dataset.renderedKey === key) return;
    node.dataset.renderedKey = key;
    node.hidden = !items.length;
    const list = el("ul");
    for (const item of items) {
      const row = el("li");
      appendMessage(row, item);
      list.append(row);
    }
    node.replaceChildren(list);
    node.className = `notice is-${kind}`;
  };

  // 没有字幕可以显示时写原因，有字幕时写演出进行到哪一步。
  const describeShow = () => {
    const subtitles = $("#subtitle-panel").dataset.state;
    if (statusLoadFailed) return ["error", t("无法检查服务状态")];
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
    const summary = $("#status-summary");
    const [state, text] = describeShow();
    summary.dataset.state = state;
    setText(summary, text);
  };

  const checkClock = async () => {
    if (document.hidden || clockChecking) return;
    clockChecking = true;
    // 连不上控制台由状态检查报告，这里保留上一次的进度。
    const answer = await requestJson("/api/subtitles/clock").catch(() => null);
    clockChecking = false;
    if (!answer) return;
    clock = answer.clock;
    // 选择变了，可能是放入或移走了字幕文件，让字幕一栏重新读取列表。
    const key = JSON.stringify(answer.selection);
    if (selectionKey !== null && key !== selectionKey) document.dispatchEvent(new Event("kanshasai-subtitle-renderer:config"));
    selectionKey = key;
    renderSummary();
  };

  // 连不上控制台时，状态里已经写了原因，不再重复提示配置。
  const warnings = () => (statusLoadFailed ? [] : [cacheLocationError, configWarning].filter(Boolean));

  const syncRefreshButton = () => {
    const button = $("#refresh-button");
    button.hidden = !(statusIssues.length || warnings().length);
    button.disabled = savingLocation || statusChecking;
    setText(button, statusChecking ? t("正在检查…") : t("刷新状态"));
  };

  // 平时缓存位置在高级设置里；保存的位置失效时移到状态下面。
  const placeCacheLocation = () => {
    const box = $("#cache-location");
    const home = cacheLocationError ? $("#status") : $("#advanced-settings .more-body");
    if (box.parentElement !== home && !box.contains(document.activeElement)) home.append(box);
  };

  const renderProblems = () => {
    renderProblemList($("#issues"), statusIssues, "error");
    renderProblemList($("#warnings"), warnings(), "warning");
    renderSummary();
    placeCacheLocation();
    syncRefreshButton();
  };

  const cachePathPlaceholder = () => {
    if (currentCacheLocation.mode === "manual") return t("留空后自动检测");
    if (detectedCacheRoot === undefined) return t("正在检测…");
    return detectedCacheRoot ?? t("未检测到 VRChat 缓存");
  };

  const cachePathEdited = () => cachePathInput.value !== (currentCacheLocation.path ?? "");

  // 没改过的输入框跟着换成新位置，填了一半的留着。
  const renderCacheLocation = (location, fillInput = false) => {
    if (fillInput || !cachePathEdited()) cachePathInput.value = location.path ?? "";
    currentCacheLocation = location;
    cachePathInput.placeholder = cachePathPlaceholder();
  };

  const setSavingLocation = (value) => {
    savingLocation = value;
    // 用只读代替禁用，保存位置时光标留在输入框里。
    cachePathInput.readOnly = value;
    // SteamVR 面板里没有这个按钮。
    const browseButton = $("#cache-location-browse");
    if (browseButton) browseButton.disabled = value;
    syncRefreshButton();
  };

  const saveCacheLocation = async (value, { browse = false } = {}) => {
    if (savingLocation) return;
    const message = $("#cache-location-message");
    setSavingLocation(true);
    try {
      const data = await requestJson("/api/cache-location", {
        method: "POST",
        body: JSON.stringify({ path: value, browse }),
      });
      if (data.cancelled) return;
      renderCacheLocation(data.cache_location, true);
      if (data.warning) {
        showNotice(
          message,
          t("缓存位置已切换"),
          withConsequence(data.warning, t("下次启动不会使用这个位置。"), t("请确认运行目录可写且配置文件未被占用，然后重试。")),
          "warning",
        );
      } else {
        showNotice(message, data.cache_location.mode === "manual" ? t("已使用这个缓存位置") : t("已恢复自动检测"), "", "success");
      }
      await refreshStatus();
    } catch (error) {
      showNotice(message, t("缓存位置设置失败"), error.message, "error");
    } finally {
      setSavingLocation(false);
    }
  };

  const applyCacheLocationFromInput = () => {
    const value = cachePathInput.value.trim();
    // 保存的位置失效时已经在自动检测，清空后确认一次才会删掉它。
    const clearsBrokenLocation = !value && cacheLocationError;
    if (value === (currentCacheLocation.path ?? "") && !clearsBrokenLocation) return;
    void saveCacheLocation(value || null);
  };

  const syncAutolaunch = () => {
    autolaunchInput.disabled = autolaunchUnknown || autolaunchSaving;
  };

  const renderAutolaunch = (data) => {
    autolaunchUnknown = data.available && data.autolaunch === null;
    $("#steamvr-settings").hidden = !data.available;
    $("#steamvr-hint").hidden = !autolaunchUnknown;
    autolaunchInput.checked = data.autolaunch === true;
    syncAutolaunch();
  };

  const loadAutolaunch = async () => {
    try {
      renderAutolaunch(await requestJson("/api/steamvr"));
    } catch (error) {
      // 读不到时不显示这一项。
    }
  };

  const saveAutolaunch = async () => {
    const message = $("#steamvr-message");
    const autolaunch = autolaunchInput.checked;
    message.hidden = true;
    autolaunchSaving = true;
    syncAutolaunch();
    try {
      renderAutolaunch(await requestJson("/api/steamvr", {
        method: "POST",
        body: JSON.stringify({ autolaunch }),
      }));
    } catch (error) {
      autolaunchInput.checked = !autolaunch;
      showNotice(message, t("自动启动设置失败"), error.message, "error");
    }
    autolaunchSaving = false;
    syncAutolaunch();
  };

  const loadConfig = async () => {
    const data = await requestJson("/api/config").catch((error) => ({ load_error: error.message }));
    configWarning = data.load_error ? withConsequence(
      data.load_error,
      t("修改不会保存。"),
      t("请检查或删除运行目录下的 kanshasai-subtitle-renderer.config.json，然后刷新页面。"),
    ) : null;
    if (!data.config) return;
    const { config } = data;
    pageConfig ??= config;
    // 在这个页面换外观不用重新载入，所以外观和页面上的比较。
    pageOutdated = config.language !== pageConfig.language
      || config.theme !== pageConfig.theme
      || config.color_scheme !== (document.documentElement.dataset.colorScheme ?? "system");
    configRevision = data.revision;
    document.dispatchEvent(new Event("kanshasai-subtitle-renderer:config"));
  };

  // 一行标题加内容，空的内容跳过。
  const addRow = (list, label, ...contents) => {
    const value = el("dd");
    value.append(...contents.filter(Boolean));
    const row = el("div");
    row.append(el("dt", "", label), value);
    list.append(row);
  };

  const renderStatusList = ({ vrchat_running: running, live_cache: live, console_url: url }) => {
    const list = $("#status-list");
    list.replaceChildren();
    addRow(list, "VRChat", el("span", "", running ? t("运行中") : t("未运行")));
    addRow(list, t("Live 缓存"), el("span", "", translate(live.label)), live.path && el("code", "", live.path));
    addRow(list, t("控制台地址"), el("code", "", url));
  };

  const renderStatus = (data) => {
    statusLoadFailed = false;
    statusIssues = [];
    cacheLocationError = data.cache_location_error;
    detectedCacheRoot = data.detected_cache_root;
    renderCacheLocation(data.cache_location);
    renderProblems();
    // 状态没变就不重建，保留详情里的焦点和选中的文字。
    const statusKey = JSON.stringify([data.vrchat_running, data.live_cache, data.console_url]);
    if (statusKey !== renderedStatusKey) {
      renderedStatusKey = statusKey;
      renderStatusList(data);
    }
  };

  const refreshStatus = async () => {
    // 只采用最后一次检查的结果：更早的检查可能不包括刚保存的位置。
    statusCheckNumber += 1;
    const number = statusCheckNumber;
    statusChecking = true;
    syncRefreshButton();
    const data = await requestJson("/api/status").catch((error) => ({ error }));
    if (number !== statusCheckNumber) return;
    if (!data.error && data.config_revision !== configRevision) await loadConfig();
    if (number !== statusCheckNumber) return;
    statusChecking = false;
    if (data.error) {
      statusLoadFailed = true;
      statusIssues = [data.error.message];
      renderProblems();
      return;
    }
    renderStatus(data);
    // 重新载入会丢掉填了一半的位置，也会打断正在进行的导入，所以等到没有时再做。
    const importing = subtitlePathInput.readOnly || subtitlePathInput.value;
    if (pageOutdated && !savingLocation && !cachePathEdited() && !importing) window.location.reload();
  };

  autolaunchInput.addEventListener("change", () => void saveAutolaunch());
  $("#advanced-settings").addEventListener("toggle", ({ target }) => {
    if (target.open && autolaunchUnknown) void loadAutolaunch();
  });
  cachePathInput.addEventListener("keydown", (event) => {
    // 用输入法打字时，按 Enter 只是选字。
    if (event.key === "Enter" && !event.isComposing) applyCacheLocationFromInput();
  });
  cachePathInput.addEventListener("blur", applyCacheLocationFromInput);
  // 点按钮时光标留在输入框里，否则没确认的内容会先被当成新位置保存。SteamVR 面板里没有这个按钮。
  $("#cache-location-browse")?.addEventListener("mousedown", (event) => event.preventDefault());
  $("#cache-location-browse")?.addEventListener("click", () => {
    void saveCacheLocation(cachePathInput.value.trim() || null, { browse: true });
  });
  $("#refresh-button").addEventListener("click", () => void refreshStatus());
  // 字幕一栏读到新的列表或改了选择，状态里的文字也要跟着变。
  document.addEventListener("kanshasai-subtitle-renderer:panel", renderSummary);

  // 离开页面时不检查，回来后马上检查一次。
  const checkStatusIfIdle = () => {
    if (!document.hidden && !savingLocation && !statusChecking) void refreshStatus();
  };
  document.addEventListener("visibilitychange", () => {
    checkStatusIfIdle();
    void checkClock();
  });
  window.setInterval(checkStatusIfIdle, STATUS_CHECK_INTERVAL_MS);
  window.setInterval(() => void checkClock(), CLOCK_INTERVAL_MS);
  void loadAutolaunch();
  void refreshStatus();
  void checkClock();
})();
