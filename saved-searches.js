(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) {
    module.exports = api;
  } else {
    root.SavedJobSearches = api;
  }
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  "use strict";

  const MAX_TERMS = 12;
  const MAX_KNOWN_IDS = 10000;
  const MAX_NOTIFICATIONS = 100;

  function normalizeText(value) {
    return String(value == null ? "" : value)
      .replace(/[İI]/g, function (char) { return char === "İ" ? "i" : "ı"; })
      .toLocaleLowerCase("tr-TR")
      .normalize("NFKD")
      .replace(/[\u0300-\u036f]/g, "")
      .replace(/ı/g, "i")
      .replace(/\s+/g, " ")
      .trim();
  }

  function parseTerms(value) {
    const values = Array.isArray(value) ? value : String(value || "").split(/[,;\n]+/);
    const seen = new Set();
    const terms = [];
    for (const raw of values) {
      const label = String(raw || "").trim().slice(0, 80);
      const normalized = normalizeText(label);
      if (!normalized || seen.has(normalized)) continue;
      seen.add(normalized);
      terms.push(label);
      if (terms.length >= MAX_TERMS) break;
    }
    return terms;
  }

  function getId(job) {
    return String(job && (job.id || job.job_id) || "").trim();
  }

  function createSearch(input, existingJobs, options) {
    const values = input && typeof input === "object" ? input : {};
    const company = String(values.company || "").trim().slice(0, 100);
    const location = String(values.location || "").trim().slice(0, 100);
    const positionTerms = parseTerms(values.position);
    const skillTerms = parseTerms(values.skills);
    const name = String(values.name || "").trim().slice(0, 60);

    if (!name || (!company && !location && !positionTerms.length && !skillTerms.length)) {
      return null;
    }

    const search = {
      id: String(options && options.id || "").trim(),
      name: name,
      company: company,
      location: location,
      positionTerms: positionTerms,
      skillTerms: skillTerms,
      enabled: true,
      browserNotifications: false,
      knownJobIds: [],
      createdAt: String(options && options.now || new Date().toISOString())
    };
    if (!search.id) return null;

    const known = new Set();
    (Array.isArray(existingJobs) ? existingJobs : []).forEach(function (job) {
      const id = getId(job);
      if (id && matchesSearch(job, search)) known.add(id);
    });
    search.knownJobIds = Array.from(known).slice(-MAX_KNOWN_IDS);
    return search;
  }

  function matchesAny(terms, text) {
    if (!Array.isArray(terms) || !terms.length) return true;
    return terms.some(function (term) {
      return normalizeText(text).includes(normalizeText(term));
    });
  }

  function matchesSearch(job, search) {
    if (!job || !search || search.enabled === false) return false;
    const company = String(job.company || "");
    const location = String(job.location || "");
    const positionText = String(job.title || "") + " " + String(job.summary || "");

    if (search.company && !normalizeText(company).includes(normalizeText(search.company))) return false;
    if (search.location && !normalizeText(location).includes(normalizeText(search.location))) return false;
    if (!matchesAny(search.positionTerms, positionText)) return false;
    if (!matchesAny(search.skillTerms, positionText)) return false;
    return true;
  }

  function evaluateNewMatches(searches, jobs, notifications, now) {
    const safeSearches = Array.isArray(searches) ? searches : [];
    const safeJobs = Array.isArray(jobs) ? jobs : [];
    const previousNotifications = Array.isArray(notifications) ? notifications : [];
    const nextSearches = [];
    const added = [];
    const timestamp = String(now || new Date().toISOString());

    safeSearches.forEach(function (original) {
      if (!original || typeof original !== "object" || !original.id) return;
      const search = Object.assign({}, original);
      const enabled = search.enabled !== false;
      const matchingCriteria = enabled ? search : Object.assign({}, search, { enabled: true });
      const known = new Set(Array.isArray(search.knownJobIds) ? search.knownJobIds.map(String) : []);
      const currentMatches = safeJobs.filter(function (job) {
        return matchesSearch(job, matchingCriteria);
      });

      currentMatches.forEach(function (job) {
        const jobId = getId(job);
        if (!jobId) return;
        if (!known.has(jobId)) {
          // Duraklatılmış aramalar yeni eşleşmeleri sessizce başlangıç listesine alır.
          // Böylece yeniden etkinleştirmede eski ilanlar için geriye dönük bildirim üretilmez.
          if (enabled) {
            const notificationId = String(search.id) + ":" + jobId;
            added.push({
              id: notificationId,
              searchId: String(search.id),
              searchName: String(search.name || "Kayıtlı arama"),
              jobId: jobId,
              jobTitle: String(job.title || "Pozisyon").slice(0, 160),
              company: String(job.company || "").slice(0, 120),
              url: String(job.url || ""),
              createdAt: timestamp,
              read: false
            });
          }
          known.add(jobId);
        }
      });

      search.knownJobIds = Array.from(known).slice(-MAX_KNOWN_IDS);
      nextSearches.push(search);
    });

    const byId = new Map();
    previousNotifications.forEach(function (notification) {
      if (notification && notification.id) byId.set(String(notification.id), notification);
    });
    added.forEach(function (notification) {
      if (!byId.has(notification.id)) byId.set(notification.id, notification);
    });

    const allNotifications = Array.from(byId.values()).sort(function (a, b) {
      return String(b.createdAt || "").localeCompare(String(a.createdAt || ""));
    });
    return {
      searches: nextSearches,
      notifications: allNotifications.slice(0, MAX_NOTIFICATIONS),
      added: added
    };
  }

  function markNotificationRead(notifications, id) {
    return (Array.isArray(notifications) ? notifications : []).map(function (item) {
      return item && String(item.id) === String(id)
        ? Object.assign({}, item, { read: true })
        : item;
    });
  }

  function markAllNotificationsRead(notifications) {
    return (Array.isArray(notifications) ? notifications : []).map(function (item) {
      return item ? Object.assign({}, item, { read: true }) : item;
    });
  }

  function getUnreadCount(notifications) {
    return (Array.isArray(notifications) ? notifications : []).filter(function (item) {
      return item && item.read !== true;
    }).length;
  }

  function getMatchCount(jobs, search) {
    return (Array.isArray(jobs) ? jobs : []).filter(function (job) {
      return matchesSearch(job, search);
    }).length;
  }

  return Object.freeze({
    normalizeText: normalizeText,
    parseTerms: parseTerms,
    createSearch: createSearch,
    matchesSearch: matchesSearch,
    evaluateNewMatches: evaluateNewMatches,
    markNotificationRead: markNotificationRead,
    markAllNotificationsRead: markAllNotificationsRead,
    getUnreadCount: getUnreadCount,
    getMatchCount: getMatchCount
  });
});
