(function (root, factory) {
  const followUp = typeof module === "object" && module.exports
    ? require("./follow-up-tracker.js")
    : root.FollowUpTracker;
  const turkeyEligibility = typeof module === "object" && module.exports
    ? require("./turkey-eligibility.js")
    : root.TurkeyEligibility;
  const visaSupport = typeof module === "object" && module.exports
    ? require("./visa-support.js")
    : root.VisaSupport;
  const api = factory(followUp, turkeyEligibility, visaSupport);
  if (typeof module === "object" && module.exports) {
    module.exports = api;
  } else {
    root.ApplicationNextStep = api;
  }
})(typeof globalThis !== "undefined" ? globalThis : this, function (followUp, turkeyEligibility, visaSupport) {
  "use strict";

  const IN_PROGRESS_STATUSES = new Set(["basvuruldu", "mulakat", "teklif"]);
  const TERMINAL_STATUSES = new Set(["kabul", "red"]);
  const APPLICATION_EVENTS = new Set(["applied", "interview", "technical_interview", "hr_interview", "offer"]);

  function hasHttpUrl(value) {
    if (typeof value !== "string" || !value.trim()) return false;
    try {
      const parsed = new URL(value.trim());
      return (parsed.protocol === "http:" || parsed.protocol === "https:") && Boolean(parsed.hostname);
    } catch (_) {
      return false;
    }
  }

  function hasApplicationHistory(job) {
    if (!job || typeof job !== "object") return false;
    if (IN_PROGRESS_STATUSES.has(job.status)) return true;
    if (typeof job.applicationDate === "string" && /^\d{4}-\d{2}-\d{2}$/.test(job.applicationDate)) return true;
    return Array.isArray(job.history) && job.history.some(event =>
      event && typeof event === "object" && APPLICATION_EVENTS.has(event.type)
    );
  }

  function result(code, priority, label, detail, queueable) {
    return {
      code,
      priority,
      label,
      detail,
      queueable: queueable !== false
    };
  }

  function getNextStep(job, today) {
    if (!job || typeof job !== "object" || Array.isArray(job)) return null;
    if (job.listingType === "career_portal") {
      return result("portal", 9, "Kariyer portalını incele", "Bu kayıt doğrudan bir pozisyon değil; şirketin kariyer sayfasında uygun bir ilan ara.", false);
    }

    if (TERMINAL_STATUSES.has(job.status) || job.result === "accepted" || job.result === "rejected") {
      return result("completed", 9, "Başvuru süreci tamamlandı", "Kayıt tamamlandı; yeni ilanlara veya mevcut teklif/işe başlama adımlarına odaklan.", false);
    }

    if (hasApplicationHistory(job)) {
      const followUpStatus = followUp && typeof followUp.classifyDate === "function"
        ? followUp.classifyDate(job.followUpDate, today)
        : "none";

      if (followUpStatus === "overdue") {
        return result("followup-overdue", 0, "Geciken başvuru takibini yap", "Takip tarihi geçti. İşveren yanıtını ve başvuru kanalını kontrol et; yaptığın görüşmeyi geçmişe kaydet.");
      }
      if (followUpStatus === "today") {
        return result("followup-today", 0, "Bugünkü başvuru takibini yap", "Bugün için belirlediğin takip tarihini kontrol et ve sonucu başvuru geçmişine ekle.");
      }
      if (followUpStatus === "upcoming") {
        return result("followup-upcoming", 2, "Yaklaşan takip tarihini hazırla", "Takip tarihi önümüzdeki 7 gün içinde. İlan notlarını ve iletişim bilgilerini gözden geçir.");
      }
      if (followUpStatus === "later") {
        return result("followup-scheduled", 4, "Planlanan takip tarihini bekle", "Takip tarihi daha ileride. Tarih geldiğinde başvuru durumunu yeniden kontrol et.");
      }
      return result("schedule-followup", 1, "Başvuru için takip tarihi belirle", "Başvuru geçmişi var ancak takip tarihi yok. Yanıt bekleme sürene göre bir tarih ekle.");
    }

    if (!hasHttpUrl(job.url)) {
      return result("missing-link", 1, "İlan bağlantısını tamamla", "Geçerli bir HTTP/HTTPS ilan bağlantısı bulunmuyor. Kaynağı açıp doğru başvuru URL’sini kaydet.");
    }

    if (job.availability === "closed") {
      return result("link-closed", 0, "Alternatif ilan bağlantısını doğrula", "Bağlantı iki kontrol sonunda kapalı işaretlendi. Alternatif kaynak bağlantısını veya şirket kariyer sayfasını kontrol et.");
    }
    if (job.availability === "suspected_closed") {
      return result("link-suspected-closed", 1, "İlanın hâlâ açık olduğunu doğrula", "Otomatik kontrol kapanma sinyali buldu. İlanın kaynak sayfasında hâlâ başvuru kabul edilip edilmediğini doğrula.");
    }
    if (job.availability === "unreachable") {
      return result("link-unreachable", 1, "İlan bağlantısını yeniden dene", "Bağlantıya erişilemedi. Bu sonuç tek başına ilanın kapandığını göstermez; sayfayı tarayıcıda tekrar dene.");
    }
    if (!job.availabilityCheckedAt) {
      return result("link-unchecked", 2, "İlan bağlantısını kontrol et", "Henüz otomatik bağlantı kontrolü kaydı yok. Kaynak sayfasını açıp pozisyonun yayında olduğunu doğrula.");
    }
    if (job.availability === "unknown") {
      const http = Number.isInteger(job.availabilityHttpStatus) ? " HTTP " + job.availabilityHttpStatus : "";
      return result("link-unknown", 2, "İlan bağlantısını elle doğrula", "Otomatik kontrol kesin sonuç veremedi" + http + ". Bu durum ilanın kapalı olduğunu kanıtlamaz; kaynak sayfasını tarayıcıda kontrol et.");
    }

    const location = turkeyEligibility && typeof turkeyEligibility.classify === "function"
      ? turkeyEligibility.classify(job)
      : { status: "verify" };
    const visa = visaSupport && typeof visaSupport.classify === "function"
      ? visaSupport.classify(job)
      : { status: "unknown" };

    if (location.status === "restricted") {
      return result("location-restricted", 3, "Konum kısıtını doğrula", "İlanın coğrafi kapsamı Türkiye dışıyla sınırlı görünüyor. Türkiye'den başvuru kabul edilip edilmediğini kaynak metninden doğrula.");
    }
    if (visa.status === "authorization_required") {
      return result("work-authorization", 2, "Çalışma izni şartını doğrula", "İlan mevcut çalışma izni/çalışma yetkisi arıyor. Ülke ve aday koşullarını başvuru sayfasında kontrol et.");
    }
    if (location.status === "verify") {
      return result("location-verify", 2, "Türkiye'den çalışma kapsamını doğrula", "Konum veya uzaktan çalışma kapsamı net değil. Türkiye'den çalışmaya ve başvuruya izin verilip verilmediğini işverenden doğrula.");
    }
    if (visa.status === "verify") {
      return result("visa-verify", 2, "Vize ve sponsorluğu doğrula", "Açıklamada kesin olmayan sponsor/izin ifadeleri var. İşverenin güncel politikasını doğrudan doğrula.");
    }
    if (visa.status === "unknown") {
      return result("visa-unknown", 2, "Vize ve çalışma izni politikasını sor", "İlan metninde sponsor veya çalışma izni bilgisi bulunamadı. Başvurmadan önce işverenden teyit al.");
    }
    if (visa.status === "not_available") {
      return result("visa-not-available", 3, "Çalışma hakkı koşulunu değerlendir", "İlan sponsor desteği sunmadığını belirtiyor. Başvuru için mevcut çalışma hakkının yeterli olup olmadığını kontrol et.");
    }

    return result("review-apply", 3, "İlanı incele ve uygunsa başvur", "Konum, bağlantı ve çalışma izni sinyallerinde açık bir engel görünmüyor. İlanın güncel koşullarını okuyup kararını kendin ver.");
  }

  function getActionQueue(jobs, today) {
    return (Array.isArray(jobs) ? jobs : [])
      .map(job => {
        const nextStep = getNextStep(job, today);
        return nextStep ? Object.assign({}, job, { _nextStep: nextStep }) : null;
      })
      .filter(item => item && item._nextStep.queueable && item._nextStep.priority <= 3)
      .sort((a, b) => {
        const priorityDifference = a._nextStep.priority - b._nextStep.priority;
        if (priorityDifference) return priorityDifference;

        const aDue = followUp && typeof followUp.daysUntil === "function"
          ? followUp.daysUntil(a.followUpDate, today)
          : null;
        const bDue = followUp && typeof followUp.daysUntil === "function"
          ? followUp.daysUntil(b.followUpDate, today)
          : null;
        if (aDue !== null && bDue !== null && aDue !== bDue) return aDue - bDue;
        if (aDue !== null && bDue === null) return -1;
        if (aDue === null && bDue !== null) return 1;

        const scoreDifference = Number(b._score ?? b.score ?? 0) - Number(a._score ?? a.score ?? 0);
        if (scoreDifference) return scoreDifference;
        const companyOrder = String(a.company || "").localeCompare(String(b.company || ""), "tr");
        return companyOrder || String(a.title || "").localeCompare(String(b.title || ""), "tr");
      });
  }

  return Object.freeze({
    hasHttpUrl,
    hasApplicationHistory,
    getNextStep,
    getActionQueue
  });
});
