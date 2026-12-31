(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) {
    module.exports = api;
  } else {
    root.ApplicationHistory = api;
  }
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  "use strict";

  const MAX_EVENTS = 100;
  const EVENT_LABELS = Object.freeze({
    note: "Not eklendi",
    applied: "Başvuru gönderildi",
    interview: "Mülakat",
    technical_interview: "Teknik görüşme",
    hr_interview: "İK görüşmesi",
    offer: "İş teklifi",
    accepted: "Teklif kabul edildi",
    rejected: "Olumsuz sonuç",
    status: "Durum değişikliği"
  });
  const DATE_PATTERN = /^\d{4}-\d{2}-\d{2}$/;

  function isValidDateOnly(value) {
    if (typeof value !== "string" || !DATE_PATTERN.test(value)) return false;
    const [year, month, day] = value.split("-").map(Number);
    const date = new Date(Date.UTC(year, month - 1, day));
    return date.getUTCFullYear() === year &&
      date.getUTCMonth() === month - 1 &&
      date.getUTCDate() === day;
  }

  function normalizeEvent(event) {
    if (!event || typeof event !== "object" || Array.isArray(event)) return null;
    if (!Object.prototype.hasOwnProperty.call(EVENT_LABELS, event.type)) return null;
    if (!isValidDateOnly(event.date)) return null;

    const note = typeof event.note === "string" ? event.note.trim().slice(0, 2000) : "";
    const id = typeof event.id === "string" && event.id.trim()
      ? event.id.trim().slice(0, 100)
      : "";
    return {
      id,
      type: event.type,
      date: event.date,
      note
    };
  }

  function normalizeHistory(history) {
    if (!Array.isArray(history)) return [];
    return history
      .map(normalizeEvent)
      .filter(Boolean)
      .slice(-MAX_EVENTS);
  }

  function appendEvent(history, event) {
    const normalized = normalizeEvent(event);
    if (!normalized) throw new TypeError("Geçmiş kaydı için geçerli tür ve tarih gereklidir.");
    const current = normalizeHistory(history);
    if (normalized.id && current.some(item => item.id === normalized.id)) {
      throw new Error("Bu geçmiş kaydı zaten mevcut.");
    }
    return [...current, normalized].slice(-MAX_EVENTS);
  }

  function getTimeline(history) {
    return normalizeHistory(history)
      .map((event, index) => Object.assign({ _index: index }, event))
      .sort((a, b) => b.date.localeCompare(a.date) || b._index - a._index)
      .map(({ _index, ...event }) => Object.assign({}, event, {
        label: EVENT_LABELS[event.type]
      }));
  }

  function getMilestones(job) {
    const events = normalizeHistory(job && job.history);
    const latestDate = type => {
      const matches = events.filter(event => event.type === type);
      return matches.reduce((latest, event) => !latest || event.date > latest ? event.date : latest, "");
    };

    const validFallback = value => isValidDateOnly(value) ? value : "";
    return {
      applicationDate: latestDate("applied") || validFallback(job && job.applicationDate),
      interviewDate: latestDate("interview") ||
        latestDate("technical_interview") ||
        latestDate("hr_interview") ||
        validFallback(job && job.interviewDate),
      offerDate: latestDate("offer") || validFallback(job && job.offerDate),
      resultNote: typeof (job && job.resultNote) === "string" ? job.resultNote.slice(0, 2000) : ""
    };
  }

  function applyEvent(job, event) {
    if (!job || typeof job !== "object" || Array.isArray(job)) {
      throw new TypeError("Geçerli bir ilan kaydı gereklidir.");
    }
    const normalized = normalizeEvent(event);
    if (!normalized) throw new TypeError("Geçmiş kaydı için geçerli tür ve tarih gereklidir.");

    const updated = Object.assign({}, job, {
      history: appendEvent(job.history, normalized)
    });

    if (normalized.type === "applied") {
      updated.applicationDate = normalized.date;
      if (updated.status === "yeni" || updated.status === "incelendi" || updated.status === "kaydedildi") {
        updated.status = "basvuruldu";
      }
    } else if (["interview", "technical_interview", "hr_interview"].includes(normalized.type)) {
      updated.interviewDate = normalized.date;
      if (updated.status !== "red") updated.status = "mulakat";
    } else if (normalized.type === "offer") {
      updated.offerDate = normalized.date;
      updated.status = "teklif";
      updated.resultNote = normalized.note;
    } else if (normalized.type === "accepted") {
      updated.status = "kabul";
      updated.result = "accepted";
      updated.resultNote = normalized.note;
    } else if (normalized.type === "rejected") {
      updated.status = "red";
      updated.result = "rejected";
      updated.resultNote = normalized.note;
    }
    return updated;
  }

  function summarizeJobs(jobs) {
    const summary = {
      jobs: 0,
      events: 0,
      applied: 0,
      interviewed: 0,
      offers: 0,
      accepted: 0,
      rejected: 0
    };

    (Array.isArray(jobs) ? jobs : []).forEach(job => {
      if (!job || typeof job !== "object") return;
      summary.jobs += 1;
      const history = normalizeHistory(job.history);
      summary.events += history.length;
      const types = new Set(history.map(event => event.type));
      const milestones = getMilestones(job);

      if (types.has("applied") || isValidDateOnly(job.applicationDate) ||
          ["basvuruldu", "mulakat", "teklif", "kabul", "red"].includes(job.status)) summary.applied += 1;
      if (types.has("interview") || types.has("technical_interview") || types.has("hr_interview") ||
          isValidDateOnly(job.interviewDate) || job.status === "mulakat") summary.interviewed += 1;
      if (types.has("offer") || Boolean(milestones.offerDate)) summary.offers += 1;
      if (types.has("accepted") || job.result === "accepted") summary.accepted += 1;
      if (types.has("rejected") || job.result === "rejected" || job.status === "red") summary.rejected += 1;
    });
    return summary;
  }

  return Object.freeze({
    MAX_EVENTS,
    EVENT_LABELS,
    isValidDateOnly,
    normalizeEvent,
    normalizeHistory,
    appendEvent,
    getTimeline,
    getMilestones,
    applyEvent,
    summarizeJobs
  });
});
