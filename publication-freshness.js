(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) {
    module.exports = api;
  } else {
    root.PublicationFreshness = api;
  }
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  "use strict";

  const DAY_MS = 24 * 60 * 60 * 1000;

  function parsePublicationDate(value) {
    if (typeof value !== "string" || !value.trim() || value.length > 50) return null;
    const parsed = new Date(value);
    if (Number.isNaN(parsed.getTime())) return null;
    return parsed;
  }

  function classify(value, now = new Date()) {
    const published = parsePublicationDate(value);
    if (!published) return null;

    const current = now instanceof Date ? now : new Date(now);
    if (Number.isNaN(current.getTime())) return null;

    const ageMs = current.getTime() - published.getTime();
    if (ageMs < 0) {
      return Object.freeze({
        status: "future",
        label: "Tarih kontrolü",
        css: "bg-amber-50 text-amber-800 border-amber-200",
        ageDays: null
      });
    }

    const ageDays = Math.floor(ageMs / DAY_MS);
    if (ageDays <= 7) {
      return Object.freeze({
        status: "new",
        label: "Yeni",
        css: "bg-emerald-50 text-emerald-800 border-emerald-200",
        ageDays
      });
    }
    if (ageDays <= 30) {
      return Object.freeze({
        status: "current",
        label: "Güncel",
        css: "bg-sky-50 text-sky-800 border-sky-200",
        ageDays
      });
    }
    if (ageDays <= 60) {
      return Object.freeze({
        status: "recent",
        label: "Son 60 gün",
        css: "bg-amber-50 text-amber-800 border-amber-200",
        ageDays
      });
    }
    return Object.freeze({
      status: "old",
      label: "Eski",
      css: "bg-slate-100 text-slate-600 border-slate-200",
      ageDays
    });
  }

  function formatDate(value, locale = "tr-TR") {
    const parsed = parsePublicationDate(value);
    if (!parsed) return "";
    return parsed.toLocaleDateString(locale, {
      day: "numeric",
      month: "short",
      year: "numeric",
      timeZone: "UTC"
    });
  }

  return Object.freeze({
    parsePublicationDate,
    classify,
    formatDate
  });
});
