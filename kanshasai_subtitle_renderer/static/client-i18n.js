(() => {
  "use strict";

  // 页面文字写成 t("原文")，译文来自 gettext。接口返回的错误和警告已经由服务器翻译。
  const interpolate = (template, ...values) => (
    template.replace(/\{(\d)\}/g, (slot, index) => values[index])
  );

  const createTranslator = (messages = {}) => {
    const translate = (text) => messages[text] ?? text;
    const t = (text, ...values) => interpolate(translate(text), ...values);
    return { translate, t };
  };

  const api = { createTranslator, interpolate };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else window.KanshasaiSubtitleRendererI18n = api;
})();
