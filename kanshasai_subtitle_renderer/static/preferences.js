(() => {
  "use strict";

  // 语言、外观和页面主题保存在配置文件里，由服务器写进页面，所以首帧就是选好的样子。

  const { t } = window.KanshasaiSubtitleRendererI18n.createTranslator(JSON.parse(document.body.dataset.messages));

  // 返回错误；保存成功时为空。
  const save = async (preference, value) => {
    try {
      const response = await fetch("/api/config", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ [preference]: value }),
      });
      const data = await response.json();
      return response.ok ? "" : data.error;
    } catch (error) {
      const unreachable = t("无法连接控制台。");
      const retry = t("请确认控制台命令行窗口仍在运行，然后重试。");
      return `${unreachable}\n${retry}`;
    }
  };

  const showError = (group, error) => {
    const node = group.parentElement.querySelector("[data-preference-error]");
    const [cause, ...steps] = error.split("\n");
    node.querySelector("span").textContent = cause;
    node.querySelector(".next").textContent = steps.join("\n");
    node.hidden = !error;
  };

  const applyColorScheme = (scheme) => {
    const system = scheme === "system";
    if (system) delete document.documentElement.dataset.colorScheme;
    else document.documentElement.dataset.colorScheme = scheme;
    document.querySelector('meta[name="color-scheme"]').content = system ? "light dark" : scheme;
  };

  // 存好后才换。没存成时页面保持原样，不会显示一个刷新后就消失的选择。
  const choose = async (group, value) => {
    const { preference } = group.dataset;
    const error = await save(preference, value);
    showError(group, error);
    if (error) return;
    if (preference !== "color_scheme") {
      // 语言和主题由服务器写进页面，要重新载入。
      window.location.reload();
      return;
    }
    applyColorScheme(value);
    for (const button of group.querySelectorAll("button")) button.setAttribute("aria-pressed", button.value === value);
  };

  document.addEventListener("click", (event) => {
    const button = event.target.closest("[data-preference] button");
    if (button) void choose(button.closest("[data-preference]"), button.value);
  });
})();
