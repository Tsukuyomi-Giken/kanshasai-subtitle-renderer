(() => {
  "use strict";

  const { eventStatus, formatDuration, formatEventTime, formatUtcOffset } = window.KanshasaiSubtitleRendererUi;
  const { t } = window.KanshasaiSubtitleRendererI18n.createTranslator(JSON.parse(document.body.dataset.messages));
  // 服务器写好的时间和状态是打开页面那一刻的，之后由这里按浏览器的时区和时钟更新。
  const rows = [...document.querySelectorAll(".events time")].map((time) => {
    const start = Date.parse(time.dateTime);
    time.textContent = formatEventTime(new Date(start));
    return { start, row: time.closest("li"), state: time.closest("li").querySelector(".event-state") };
  });
  if (!rows.length) return;
  const duration = Number(document.querySelector(".events").dataset.liveDuration);

  // 按场次当天的时差写，夏令时期间打开也和下面的时间一致。
  document.querySelector("#events-offset").textContent = formatUtcOffset(-new Date(rows[0].start).getTimezoneOffset());

  const render = () => {
    const now = Date.now();
    for (const { start, row, state } of rows) {
      const { status, seconds } = eventStatus(start, now, duration);
      const text = {
        upcoming: () => t("还有 {0}", formatDuration(seconds, t)),
        ongoing: () => t("进行中"),
        ended: () => t("已结束"),
      }[status]();
      row.className = `is-${status}`;
      if (state.textContent !== text) state.textContent = text;
    }
  };

  render();
  window.setInterval(() => { if (!document.hidden) render(); }, 250);
})();
