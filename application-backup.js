(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) {
    module.exports = api;
  } else {
    root.ApplicationBackup = api;
  }
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  "use strict";

  const FORMAT = "is-bulucu-application-backup";
  const VERSION = 1;
  const MAX_FILE_BYTES = 8 * 1024 * 1024;
  const MAX_JOBS = 5000;
  const MAX_PREP_ITEMS = 500;
  const MAX_COMPANY_APPLICATIONS = 1000;
  const MAX_SAVED_SEARCHES = 100;
  const MAX_KNOWN_JOB_IDS = 10000;
  const MAX_SEARCH_TERMS = 12;
  const MAX_SEARCH_NOTIFICATIONS = 100;
  const MAX_MARKED_JOB_IDS = 10000;
  const JOB_STATUSES = new Set([
    "yeni", "incelendi", "kaydedildi", "basvuruldu",
    "mulakat", "teklif", "kabul", "red"
  ]);
  const LISTING_TYPES = new Set(["job", "career_portal", "search_link"]);
  const HISTORY_TYPES = new Set([
    "note", "applied", "interview", "technical_interview",
    "hr_interview", "offer", "accepted", "rejected", "status"
  ]);
  const DATE_FIELDS = [
    "date", "applicationDate", "interviewDate", "offerDate", "followUpDate"
  ];
  const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

  function isObject(value) {
    return Boolean(value) && typeof value === "object" && !Array.isArray(value);
  }

  function cleanString(value, field, maxLength, fallback = "") {
    if (value == null) return fallback;
    if (typeof value !== "string") {
      throw new Error(field + " alanı metin olmalıdır.");
    }
    const clean = value.trim();
    if (clean.length > maxLength) {
      throw new Error(field + " alanı " + maxLength + " karakteri aşamaz.");
    }
    return clean;
  }

  function isValidDateOnly(value) {
    if (typeof value !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
    const [year, month, day] = value.split("-").map(Number);
    const date = new Date(Date.UTC(year, month - 1, day));
    return date.getUTCFullYear() === year &&
      date.getUTCMonth() === month - 1 &&
      date.getUTCDate() === day;
  }

  function cleanDate(value, field) {
    const date = cleanString(value, field, 10);
    if (date && !isValidDateOnly(date)) {
      throw new Error(field + " alanında geçerli bir YYYY-AA-GG tarihi olmalıdır.");
    }
    return date;
  }

  function normalizeProfile(value) {
    if (!isObject(value)) throw new Error("Yedekte geçerli aday profili bulunamadı.");
    const profile = {
      name: cleanString(value.name, "Ad", 120),
      email: cleanString(value.email, "E-posta", 254),
      phone: cleanString(value.phone, "Telefon", 40),
      edu: cleanString(value.edu, "Eğitim", 200),
      skills: cleanString(value.skills, "Beceriler", 2500)
    };
    if (profile.email && !EMAIL_PATTERN.test(profile.email)) {
      throw new Error("Yedekteki e-posta adresi geçerli görünmüyor.");
    }
    return profile;
  }

  function normalizeStringArray(value, field) {
    if (!Array.isArray(value)) throw new Error(field + " bir metin listesi olmalıdır.");
    if (value.length > 100) throw new Error(field + " en fazla 100 öğe içerebilir.");
    const result = [];
    const seen = new Set();
    for (const item of value) {
      const clean = cleanString(item, field, 80);
      if (!clean) continue;
      const key = clean.toLocaleLowerCase("tr-TR");
      if (!seen.has(key)) {
        seen.add(key);
        result.push(clean);
      }
    }
    return result;
  }

  function normalizeConfig(value) {
    if (!isObject(value)) throw new Error("Yedekte geçerli eşleşme ayarları bulunamadı.");
    return {
      keywords: normalizeStringArray(value.keywords || [], "Anahtar kelimeler"),
      excludes: normalizeStringArray(value.excludes || [], "Hariç tutulan kelimeler"),
      locations: normalizeStringArray(value.locations || [], "Konum tercihleri")
    };
  }

  function normalizeHistory(value) {
    if (value == null) return [];
    if (!Array.isArray(value)) throw new Error("Başvuru geçmişi bir liste olmalıdır.");
    if (value.length > 100) throw new Error("Bir ilanda en fazla 100 geçmiş kaydı saklanabilir.");
    const ids = new Set();
    return value.map((event, index) => {
      if (!isObject(event)) throw new Error("Başvuru geçmişinde " + (index + 1) + ". kayıt geçersiz.");
      const type = cleanString(event.type, "Geçmiş türü", 40);
      if (!HISTORY_TYPES.has(type)) throw new Error("Başvuru geçmişinde desteklenmeyen kayıt türü var.");
      const date = cleanDate(event.date, "Geçmiş tarihi");
      if (!date) throw new Error("Başvuru geçmişi kayıtlarında tarih zorunludur.");
      const id = cleanString(event.id, "Geçmiş kayıt kimliği", 100);
      if (id && ids.has(id)) throw new Error("Başvuru geçmişinde yinelenen kayıt kimliği var.");
      if (id) ids.add(id);
      return {
        id,
        type,
        date,
        note: cleanString(event.note, "Geçmiş notu", 2000)
      };
    });
  }

  function normalizeSourceLinks(value) {
    if (value == null) return [];
    if (!Array.isArray(value)) throw new Error("Alternatif kaynak bağlantıları bir liste olmalıdır.");
    if (value.length > 50) throw new Error("Bir ilan en fazla 50 alternatif kaynak bağlantısı içerebilir.");
    const seen = new Set();
    return value.map((item, index) => {
      if (!isObject(item)) throw new Error((index + 1) + ". kaynak bağlantısı geçersiz.");
      const source = cleanString(item.source, "Kaynak adı", 200);
      const url = normalizeHttpUrl(item.url, "Kaynak bağlantısı");
      if (!url || url === "#") throw new Error("Kaynak bağlantılarında geçerli bir HTTP/HTTPS adresi zorunludur.");
      if (seen.has(url)) throw new Error("Alternatif kaynaklarda yinelenen bağlantı var.");
      seen.add(url);
      const firstSeenAt = cleanString(item.first_seen_at ?? item.firstSeenAt, "İlk görülme zamanı", 64);
      const lastSeenAt = cleanString(item.last_seen_at ?? item.lastSeenAt, "Son görülme zamanı", 64);
      if (firstSeenAt && !Number.isFinite(Date.parse(firstSeenAt))) {
        throw new Error("Kaynak ilk görülme zamanı geçerli değil.");
      }
      if (lastSeenAt && !Number.isFinite(Date.parse(lastSeenAt))) {
        throw new Error("Kaynak son görülme zamanı geçerli değil.");
      }
      return { source, url, first_seen_at: firstSeenAt, last_seen_at: lastSeenAt };
    });
  }

  function normalizeJob(value, index) {
    if (!isObject(value)) throw new Error((index + 1) + ". ilan kaydı geçersiz.");
    const id = cleanString(value.id ?? value.job_id, "İlan kimliği", 180);
    const title = cleanString(value.title, "İlan başlığı", 300);
    if (!id || !title) throw new Error((index + 1) + ". ilanda kimlik ve başlık zorunludur.");

    const url = cleanString(value.url, "İlan bağlantısı", 2048);
    if (url && url !== "#") {
      let parsed;
      try { parsed = new URL(url); } catch (_) {
        throw new Error((index + 1) + ". ilanın bağlantısı geçerli değil.");
      }
      if (!["http:", "https:"].includes(parsed.protocol)) {
        throw new Error((index + 1) + ". ilanda yalnızca HTTP/HTTPS bağlantıları kullanılabilir.");
      }
    }

    const status = cleanString(value.status, "İlan durumu", 30, "yeni") || "yeni";
    if (!JOB_STATUSES.has(status)) throw new Error((index + 1) + ". ilanın durumu desteklenmiyor.");
    const listingType = cleanString(
      value.listingType ?? value.listing_type,
      "Kayıt türü",
      30,
      "job"
    ) || "job";
    if (!LISTING_TYPES.has(listingType)) {
      throw new Error((index + 1) + ". ilanın kayıt türü desteklenmiyor.");
    }

    const publishedAt = cleanString(
      value.publishedAt ?? value.published_at,
      "Yayın tarihi",
      50
    );
    if (publishedAt && !Number.isFinite(Date.parse(publishedAt))) {
      throw new Error((index + 1) + ". ilanın yayın tarihi geçerli değil.");
    }

    const job = {
      id,
      title,
      company: cleanString(value.company, "Şirket", 200),
      source: cleanString(value.source, "Kaynak", 200),
      category: cleanString(value.category, "Kategori", 80),
      listingType,
      location: cleanString(value.location, "Konum", 160),
      url,
      date: cleanDate(value.date, "İlan tarihi"),
      publishedAt,
      summary: cleanString(value.summary, "İlan açıklaması", 8000),
      status,
      notes: cleanString(value.notes, "İlan notu", 5000),
      applicationDate: cleanDate(value.applicationDate, "Başvuru tarihi"),
      interviewDate: cleanDate(value.interviewDate, "Mülakat tarihi"),
      offerDate: cleanDate(value.offerDate, "Teklif tarihi"),
      followUpDate: cleanDate(value.followUpDate, "Takip tarihi"),
      resultNote: cleanString(value.resultNote, "Sonuç notu", 2000),
      result: cleanString(value.result, "Başvuru sonucu", 30),
      history: normalizeHistory(value.history),
      sourceLinks: normalizeSourceLinks(value.sourceLinks ?? value.source_links)
    };
    const availability = cleanString(value.availability, "İlan bağlantı durumu", 30, "unknown") || "unknown";
    if (!new Set(["unknown", "active", "suspected_closed", "closed", "unreachable"]).has(availability)) {
      throw new Error((index + 1) + ". ilanın bağlantı durumu desteklenmiyor.");
    }
    job.availability = availability;
    const checkedAt = cleanString(
      value.availabilityCheckedAt ?? value.availability_checked_at,
      "İlan bağlantı kontrol zamanı",
      64
    );
    if (checkedAt && !Number.isFinite(Date.parse(checkedAt))) {
      throw new Error((index + 1) + ". ilanın bağlantı kontrol zamanı geçerli değil.");
    }
    job.availabilityCheckedAt = checkedAt;
    const httpStatus = value.availabilityHttpStatus ?? value.availability_http_status ?? null;
    if (httpStatus !== null && (!Number.isInteger(httpStatus) || httpStatus < 100 || httpStatus > 599)) {
      throw new Error((index + 1) + ". ilanın HTTP durum kodu geçersiz.");
    }
    job.availabilityHttpStatus = httpStatus;
    if (job.result && !["accepted", "rejected"].includes(job.result)) {
      throw new Error((index + 1) + ". ilanın sonucu desteklenmiyor.");
    }
    if (value.score != null) {
      if (!Number.isFinite(value.score) || value.score < 0 || value.score > 100) {
        throw new Error((index + 1) + ". ilanın puanı 0 ile 100 arasında olmalıdır.");
      }
      job.score = value.score;
    }
    return job;
  }

  function normalizeJobs(value) {
    if (!Array.isArray(value)) throw new Error("İlan kayıtları bir liste olmalıdır.");
    if (value.length > MAX_JOBS) throw new Error("Yedek en fazla " + MAX_JOBS + " ilan içerebilir.");
    const seen = new Set();
    return value.map((job, index) => {
      const normalized = normalizeJob(job, index);
      if (seen.has(normalized.id)) throw new Error("Yedekte yinelenen ilan kimliği var: " + normalized.id);
      seen.add(normalized.id);
      return normalized;
    });
  }

  function normalizePrepItems(value) {
    if (!Array.isArray(value)) throw new Error("Hazırlık listesi geçerli bir liste olmalıdır.");
    if (value.length > MAX_PREP_ITEMS) throw new Error("Hazırlık listesi en fazla " + MAX_PREP_ITEMS + " öğe içerebilir.");
    const ids = new Set();
    return value.map((item, index) => {
      if (!isObject(item)) throw new Error((index + 1) + ". hazırlık maddesi geçersiz.");
      const id = cleanString(item.id, "Hazırlık kimliği", 100);
      const text = cleanString(item.text, "Hazırlık maddesi", 500);
      const cat = cleanString(item.cat, "Hazırlık kategorisi", 60);
      if (!id || !text) throw new Error((index + 1) + ". hazırlık maddesinde kimlik ve metin zorunludur.");
      if (ids.has(id)) throw new Error("Hazırlık listesinde yinelenen kimlik var.");
      ids.add(id);
      if (typeof item.done !== "boolean") throw new Error((index + 1) + ". hazırlık maddesinin tamamlanma durumu geçersiz.");
      return { id, text, cat, done: item.done };
    });
  }

  function normalizeCompanyApplications(value) {
    if (value == null) return {};
    if (!isObject(value)) throw new Error("Şirket başvuru işaretleri geçerli bir nesne olmalıdır.");
    const entries = Object.entries(value);
    if (entries.length > MAX_COMPANY_APPLICATIONS) {
      throw new Error("Şirket başvuru listesi en fazla " + MAX_COMPANY_APPLICATIONS + " kayıt içerebilir.");
    }
    const result = {};
    for (const [name, date] of entries) {
      const cleanName = cleanString(name, "Şirket adı", 200);
      if (!cleanName) continue;
      result[cleanName] = cleanString(date, "Şirket başvuru tarihi", 40);
    }
    return result;
  }


  function normalizeSearchTerms(value, field) {
    if (value == null) return [];
    if (!Array.isArray(value)) throw new Error(field + " bir metin listesi olmalıdır.");
    if (value.length > MAX_SEARCH_TERMS) {
      throw new Error(field + " en fazla " + MAX_SEARCH_TERMS + " terim içerebilir.");
    }
    const result = [];
    const seen = new Set();
    for (const item of value) {
      const clean = cleanString(item, field, 80);
      if (!clean) continue;
      const key = clean.toLocaleLowerCase("tr-TR");
      if (!seen.has(key)) { seen.add(key); result.push(clean); }
    }
    return result;
  }

  function normalizeKnownJobIds(value) {
    if (value == null) return [];
    if (!Array.isArray(value)) throw new Error("Kayıtlı arama ilan kimlikleri bir liste olmalıdır.");
    if (value.length > MAX_KNOWN_JOB_IDS) {
      throw new Error("Bir kayıtlı arama en fazla " + MAX_KNOWN_JOB_IDS + " bilinen ilan kimliği saklayabilir.");
    }
    const result = [];
    const seen = new Set();
    for (const item of value) {
      const id = cleanString(item, "Bilinen ilan kimliği", 180);
      if (id && !seen.has(id)) { seen.add(id); result.push(id); }
    }
    return result;
  }

  function normalizeTimestamp(value, field) {
    const timestamp = cleanString(value, field, 64);
    if (!timestamp || !Number.isFinite(Date.parse(timestamp))) {
      throw new Error(field + " geçerli bir tarih/saat olmalıdır.");
    }
    return timestamp;
  }

  function normalizeHttpUrl(value, field) {
    const url = cleanString(value, field, 2048);
    if (!url || url === "#") return url;
    let parsed;
    try { parsed = new URL(url); } catch (_) {
      throw new Error(field + " geçerli bir bağlantı değil.");
    }
    if (!["http:", "https:"].includes(parsed.protocol)) {
      throw new Error(field + " yalnızca HTTP/HTTPS bağlantısı olabilir.");
    }
    return url;
  }

  function normalizeSavedSearches(value) {
    if (value == null) return [];
    if (!Array.isArray(value)) throw new Error("Kayıtlı aramalar bir liste olmalıdır.");
    if (value.length > MAX_SAVED_SEARCHES) {
      throw new Error("En fazla " + MAX_SAVED_SEARCHES + " kayıtlı arama yedeklenebilir.");
    }
    const ids = new Set();
    return value.map((item, index) => {
      if (!isObject(item)) throw new Error((index + 1) + ". kayıtlı arama geçersiz.");
      const id = cleanString(item.id, "Kayıtlı arama kimliği", 100);
      const name = cleanString(item.name, "Kayıtlı arama adı", 60);
      const company = cleanString(item.company, "Aranan şirket", 100);
      const location = cleanString(item.location, "Aranan konum", 100);
      const positionTerms = normalizeSearchTerms(item.positionTerms, "Pozisyon terimleri");
      const skillTerms = normalizeSearchTerms(item.skillTerms, "Beceri terimleri");
      if (!id || !name) throw new Error((index + 1) + ". kayıtlı aramada kimlik ve ad zorunludur.");
      if (ids.has(id)) throw new Error("Kayıtlı aramalarda yinelenen kimlik var.");
      ids.add(id);
      if (!company && !location && !positionTerms.length && !skillTerms.length) {
        throw new Error((index + 1) + ". kayıtlı aramada en az bir arama ölçütü bulunmalıdır.");
      }
      if (item.enabled != null && typeof item.enabled !== "boolean") {
        throw new Error((index + 1) + ". kayıtlı aramanın etkinlik durumu geçersiz.");
      }
      if (item.browserNotifications != null && typeof item.browserNotifications !== "boolean") {
        throw new Error((index + 1) + ". kayıtlı aramanın tarayıcı bildirim ayarı geçersiz.");
      }
      return {
        id, name, company, location, positionTerms, skillTerms,
        enabled: item.enabled !== false,
        browserNotifications: item.browserNotifications === true,
        knownJobIds: normalizeKnownJobIds(item.knownJobIds),
        createdAt: normalizeTimestamp(item.createdAt, "Kayıtlı arama oluşturulma zamanı")
      };
    });
  }

  function normalizeSearchNotifications(value) {
    if (value == null) return [];
    if (!Array.isArray(value)) throw new Error("Arama bildirimleri bir liste olmalıdır.");
    if (value.length > MAX_SEARCH_NOTIFICATIONS) {
      throw new Error("En fazla " + MAX_SEARCH_NOTIFICATIONS + " arama bildirimi yedeklenebilir.");
    }
    const ids = new Set();
    return value.map((item, index) => {
      if (!isObject(item)) throw new Error((index + 1) + ". arama bildirimi geçersiz.");
      const id = cleanString(item.id, "Bildirim kimliği", 300);
      const searchId = cleanString(item.searchId, "Bildirim arama kimliği", 100);
      const jobId = cleanString(item.jobId, "Bildirim ilan kimliği", 180);
      if (!id || !searchId || !jobId) {
        throw new Error((index + 1) + ". bildirimde kimlik, arama ve ilan kimliği zorunludur.");
      }
      if (ids.has(id)) throw new Error("Arama bildirimlerinde yinelenen kimlik var.");
      ids.add(id);
      if (typeof item.read !== "boolean") {
        throw new Error((index + 1) + ". bildirimin okunma durumu geçersiz.");
      }
      return {
        id, searchId,
        searchName: cleanString(item.searchName, "Bildirim arama adı", 60, "Kayıtlı arama"),
        jobId,
        jobTitle: cleanString(item.jobTitle, "Bildirim ilan başlığı", 160, "Pozisyon"),
        company: cleanString(item.company, "Bildirim şirketi", 120),
        url: normalizeHttpUrl(item.url, "Bildirim ilan bağlantısı"),
        createdAt: normalizeTimestamp(item.createdAt, "Bildirim oluşturulma zamanı"),
        read: item.read
      };
    });
  }

  function normalizeJobFilterMarks(value) {
    if (value == null) return { favorites: [], hidden: [] };
    if (!isObject(value)) throw new Error("Favori ve gizlenen ilan kayıtları geçerli bir nesne olmalıdır.");
    const normalizeIds = (items, field) => {
      if (items == null) return [];
      if (!Array.isArray(items)) throw new Error(field + " bir ilan kimliği listesi olmalıdır.");
      if (items.length > MAX_MARKED_JOB_IDS) {
        throw new Error(field + " en fazla " + MAX_MARKED_JOB_IDS + " ilan içerebilir.");
      }
      const seen = new Set();
      const result = [];
      for (const rawId of items) {
        const id = cleanString(rawId, field + " ilan kimliği", 180);
        if (!id) continue;
        if (!seen.has(id)) {
          seen.add(id);
          result.push(id);
        }
      }
      return result;
    };
    return {
      favorites: normalizeIds(value.favorites, "Favoriler"),
      hidden: normalizeIds(value.hidden, "Gizlenen ilanlar")
    };
  }

  function normalizeState(value) {
    if (!isObject(value)) throw new Error("Yedek içeriği geçerli bir nesne değil.");
    return {
      jobs: normalizeJobs(value.jobs),
      config: normalizeConfig(value.config),
      profile: normalizeProfile(value.profile),
      prepItems: normalizePrepItems(value.prepItems),
      companyApplications: normalizeCompanyApplications(value.companyApplications),
      jobFilterMarks: normalizeJobFilterMarks(value.jobFilterMarks),
      savedSearches: normalizeSavedSearches(value.savedSearches),
      searchNotifications: normalizeSearchNotifications(value.searchNotifications)
    };
  }

  function byteLength(value) {
    return new TextEncoder().encode(value).length;
  }

  function createExport(state, exportedAt) {
    const payload = {
      format: FORMAT,
      version: VERSION,
      exportedAt: exportedAt || new Date().toISOString(),
      state: normalizeState(state)
    };
    if (byteLength(JSON.stringify(payload)) > MAX_FILE_BYTES) {
      throw new Error("Tam yedek 8 MB sınırını aşıyor.");
    }
    return payload;
  }

  function parseImport(text) {
    if (typeof text !== "string") throw new Error("Yedek dosyası metin olarak okunamadı.");
    if (byteLength(text) > MAX_FILE_BYTES) throw new Error("Yedek dosyası 8 MB sınırını aşıyor.");

    let parsed;
    try { parsed = JSON.parse(text); } catch (_) {
      throw new Error("Yedek dosyası geçerli JSON değil.");
    }
    if (!isObject(parsed)) throw new Error("Yedek dosyası geçerli bir nesne olmalıdır.");

    // Eski sürümlerdeki { config, jobs } biçimini koru; bu dosyalarda profil ve
    // hazırlık listesi bulunmadığından içe aktarım sırasında mevcut değerler korunur.
    if (parsed.format == null && Array.isArray(parsed.jobs) && isObject(parsed.config)) {
      return {
        format: FORMAT,
        version: 0,
        legacy: true,
        state: {
          jobs: normalizeJobs(parsed.jobs),
          config: normalizeConfig(parsed.config)
        },
        includesSearchData: false,
        includesJobFilterMarks: false
      };
    }

    if (parsed.format !== FORMAT || parsed.version !== VERSION) {
      throw new Error("Dosya tanınan İş Bulucu tam yedeği değil veya sürümü desteklenmiyor.");
    }
    const includesSearchData = isObject(parsed.state) &&
      Object.prototype.hasOwnProperty.call(parsed.state, "savedSearches") &&
      Object.prototype.hasOwnProperty.call(parsed.state, "searchNotifications");
    const includesJobFilterMarks = isObject(parsed.state) &&
      Object.prototype.hasOwnProperty.call(parsed.state, "jobFilterMarks");
    return {
      format: FORMAT,
      version: VERSION,
      legacy: false,
      includesSearchData,
      includesJobFilterMarks,
      exportedAt: cleanString(parsed.exportedAt, "Yedek tarihi", 64),
      state: normalizeState(parsed.state)
    };
  }

  return Object.freeze({
    FORMAT,
    VERSION,
    MAX_FILE_BYTES,
    MAX_JOBS,
    MAX_PREP_ITEMS,
    MAX_SAVED_SEARCHES,
    MAX_SEARCH_NOTIFICATIONS,
    MAX_MARKED_JOB_IDS,
    normalizeJobFilterMarks,
    normalizeJob,
    normalizeJobs,
    normalizeState,
    createExport,
    parseImport
  });
});
