(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) {
    module.exports = api;
  } else {
    root.ProfileTransfer = api;
  }
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  "use strict";

  const FORMAT = "is-bulucu-profile";
  const VERSION = 1;
  const MAX_FILE_BYTES = 24 * 1024;
  const LIMITS = Object.freeze({
    name: 120,
    email: 254,
    phone: 40,
    edu: 200,
    skills: 2500
  });
  const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

  function cleanField(value, field) {
    if (value == null) return "";
    if (typeof value !== "string") {
      throw new Error("Profil dosyasında geçersiz alan türü var: " + field);
    }
    const clean = value.trim();
    if (clean.length > LIMITS[field]) {
      throw new Error(field + " alanı " + LIMITS[field] + " karakteri aşamaz.");
    }
    return clean;
  }

  function normaliseProfile(value) {
    if (!value || typeof value !== "object" || Array.isArray(value)) {
      throw new Error("Profil verisi geçerli bir nesne olmalıdır.");
    }
    const profile = {
      name: cleanField(value.name, "name"),
      email: cleanField(value.email, "email"),
      phone: cleanField(value.phone, "phone"),
      edu: cleanField(value.edu, "edu"),
      skills: cleanField(value.skills, "skills")
    };
    if (profile.email && !EMAIL_PATTERN.test(profile.email)) {
      throw new Error("Profil dosyasındaki e-posta adresi geçerli görünmüyor.");
    }
    return profile;
  }

  function createExport(profile, exportedAt) {
    return {
      format: FORMAT,
      version: VERSION,
      exportedAt: exportedAt || new Date().toISOString(),
      profile: normaliseProfile(profile)
    };
  }

  function parseImport(text) {
    if (typeof text !== "string") {
      throw new Error("Profil dosyası metin biçiminde okunamadı.");
    }
    if (new TextEncoder().encode(text).length > MAX_FILE_BYTES) {
      throw new Error("Profil dosyası 24 KB sınırını aşıyor.");
    }

    let parsed;
    try {
      parsed = JSON.parse(text);
    } catch (_) {
      throw new Error("Profil dosyası geçerli JSON değil.");
    }
    if (!parsed || parsed.format !== FORMAT || parsed.version !== VERSION) {
      throw new Error("Dosya tanınan İş Bulucu profil yedeği değil veya sürümü desteklenmiyor.");
    }
    return normaliseProfile(parsed.profile);
  }

  return Object.freeze({
    FORMAT: FORMAT,
    VERSION: VERSION,
    MAX_FILE_BYTES: MAX_FILE_BYTES,
    normaliseProfile: normaliseProfile,
    createExport: createExport,
    parseImport: parseImport
  });
});
