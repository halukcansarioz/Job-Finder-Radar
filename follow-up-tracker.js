(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) {
    module.exports = api;
  } else {
    root.FollowUpTracker = api;
  }
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  "use strict";

  const DAY_MS = 24 * 60 * 60 * 1000;
  const DATE_ONLY_PATTERN = /^\d{4}-\d{2}-\d{2}$/;

  function isValidDateOnly(value) {
    if (typeof value !== "string" || !DATE_ONLY_PATTERN.test(value)) return false;
    const parts = value.split("-").map(Number);
    const date = new Date(Date.UTC(parts[0], parts[1] - 1, parts[2]));
    return date.getUTCFullYear() === parts[0] &&
      date.getUTCMonth() === parts[1] - 1 &&
      date.getUTCDate() === parts[2];
  }

  function utcDay(value) {
    if (!isValidDateOnly(value)) return null;
    const [year, month, day] = value.split("-").map(Number);
    return Date.UTC(year, month - 1, day);
  }

  function daysUntil(followUpDate, today) {
    const now = new Date();
    const localToday = [now.getFullYear(), String(now.getMonth() + 1).padStart(2, "0"), String(now.getDate()).padStart(2, "0")].join("-");
    const currentDate = today || localToday;
    const target = utcDay(followUpDate);
    const current = utcDay(currentDate);
    if (target === null || current === null) return null;
    return Math.round((target - current) / DAY_MS);
  }

  function classifyDate(followUpDate, today) {
    const remaining = daysUntil(followUpDate, today);
    if (remaining === null) return "none";
    if (remaining < 0) return "overdue";
    if (remaining === 0) return "today";
    if (remaining <= 7) return "upcoming";
    return "later";
  }

  function getSummary(jobs, today) {
    const summary = {
      total: 0,
      overdue: 0,
      today: 0,
      upcoming: 0,
      later: 0,
      unscheduled: 0
    };

    (Array.isArray(jobs) ? jobs : []).forEach(function (job) {
      const date = job && job.followUpDate;
      const status = classifyDate(date, today);
      if (status === "none") {
        summary.unscheduled += 1;
        return;
      }
      summary.total += 1;
      summary[status] += 1;
    });
    return summary;
  }

  function filterJobsByFollowUp(jobs, filter, today, windowDays) {
    const supportedFilters = new Set(["overdue", "today", "upcoming", "unscheduled"]);
    if (!supportedFilters.has(filter)) return Array.isArray(jobs) ? jobs.slice() : [];
    const horizon = Number.isFinite(windowDays) ? Math.max(0, Math.floor(windowDays)) : 7;

    return (Array.isArray(jobs) ? jobs : []).filter(function (job) {
      const status = classifyDate(job && job.followUpDate, today);
      if (filter === "unscheduled") return status === "none";
      if (filter === "upcoming") {
        const remaining = daysUntil(job && job.followUpDate, today);
        return remaining !== null && remaining > 0 && remaining <= horizon;
      }
      return status === filter;
    });
  }

  function getDueJobs(jobs, today, windowDays) {
    const horizon = Number.isFinite(windowDays) ? Math.max(0, Math.floor(windowDays)) : 7;
    return (Array.isArray(jobs) ? jobs : [])
      .map(function (job) {
        const remaining = job && daysUntil(job.followUpDate, today);
        return remaining === null ? null : Object.assign({}, job, { _daysUntilFollowUp: remaining });
      })
      .filter(function (job) {
        return job && job._daysUntilFollowUp <= horizon;
      })
      .sort(function (a, b) {
        if (a._daysUntilFollowUp !== b._daysUntilFollowUp) {
          return a._daysUntilFollowUp - b._daysUntilFollowUp;
        }
        const companyOrder = String(a.company || "").localeCompare(String(b.company || ""), "tr");
        return companyOrder || String(a.title || "").localeCompare(String(b.title || ""), "tr");
      });
  }

  return Object.freeze({
    isValidDateOnly: isValidDateOnly,
    daysUntil: daysUntil,
    classifyDate: classifyDate,
    getSummary: getSummary,
    getDueJobs: getDueJobs,
    filterJobsByFollowUp: filterJobsByFollowUp
  });
});
