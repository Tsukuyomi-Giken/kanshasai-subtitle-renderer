(() => {
  "use strict";

  // 第一行是发生了什么，后面几行是用户要做的事。
  const messageParts = (message) => {
    const [cause, ...steps] = message.split("\n");
    return { cause, next: steps.join("\n") };
  };

  const padNumber = (value, size = 2) => String(value).padStart(size, "0");

  // 官方场次的时间，整分时不写秒。
  const formatEventTime = (date) => {
    const day = `${padNumber(date.getFullYear(), 4)}/${padNumber(date.getMonth() + 1)}/${padNumber(date.getDate())}`;
    const seconds = date.getSeconds() ? `:${padNumber(date.getSeconds())}` : "";
    return `${day} ${padNumber(date.getHours())}:${padNumber(date.getMinutes())}${seconds}`;
  };

  const eventStatus = (start, now, durationSeconds) => {
    if (now < start) return { status: "upcoming", seconds: (start - now) / 1000 };
    return { status: now < start + durationSeconds * 1000 ? "ongoing" : "ended", seconds: 0 };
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

  const formatUtcOffset = (offsetMinutes) => {
    const absolute = Math.abs(offsetMinutes);
    return `UTC${offsetMinutes >= 0 ? "+" : "-"}${padNumber(Math.floor(absolute / 60))}:${padNumber(absolute % 60)}`;
  };

  const api = { eventStatus, formatDuration, formatEventTime, formatUtcOffset, messageParts };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else window.KanshasaiSubtitleRendererUi = api;
})();
