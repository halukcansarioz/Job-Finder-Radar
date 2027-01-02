(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.VisaSupport = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  "use strict";

  function normalize(value) {
    return String(value || "")
      .replace(/İ/g, "i").replace(/I/g, "ı").toLowerCase()
      .normalize("NFKD").replace(/[\u0300-\u036f]/g, "")
      .replace(/ı/g, "i").replace(/[^a-z0-9]+/g, " ")
      .replace(/\s+/g, " ").trim();
  }

  const POSITIVE = [
    /\bvisa sponsorship (?:is )?(?:available|offered|provided)\b/,
    /\b(?:work )?visa sponsorship available\b/,
    /\b(?:we|our company|the company|employer) (?:will|does) sponsor (?:a )?(?:work )?visas?\b/,
    /\bwe sponsor (?:work )?visas?\b/,
    /\b(?:work permit|work authorization) support (?:is )?(?:available|offered|provided)\b/,
    /\bimmigration support (?:is )?(?:available|offered|provided)\b/,
    /\b(?:vize sponsorlugu|calisma izni destegi) (?:saglanir|sunulur|verilir|mevcuttur)\b/,
    /\b(?:vize sponsorlugu|calisma izni sponsorlugu) sunuyoruz\b/
  ];

  const NEGATIVE = [
    /\bno visa sponsorship\b/,
    /\b(?:visa )?sponsorship (?:is )?(?:not available|unavailable|not provided|not offered|not supported)\b/,
    /\b(?:we|our company|the company|employer|this role|this position) (?:do not|don t|does not|doesn t|cannot|can t|will not|won t|are unable to) (?:provide|offer|support)(?: \w+){0,3} (?:visa|work|immigration)? ?sponsorship\b/,
    /\b(?:we|our company|the company|employer|this role|this position) (?:do not|don t|does not|doesn t|cannot|can t|will not|won t|are unable to) sponsor(?: \w+){0,3} visas?\b/,
    /\b(?:unable|not able|cannot|can t) to (?:provide|offer|support) (?:any )?(?:visa |work |immigration )?sponsorship\b/,
    /\b(?:unable|not able|cannot|can t) to sponsor (?:work )?visas?\b/,
    /\bnot eligible for (?:visa )?sponsorship\b/,
    /\bmust not require (?:visa )?sponsorship\b/,
    /\bno sponsorship (?:is )?(?:available|provided|offered)\b/,
    /\b(?:vize sponsorlugu|calisma izni sponsorlugu|calisma izni destegi) (?:saglanmaz|saglanmiyor|saglanmamaktadir|sunulmaz|sunulmuyor|yapilmiyor|yapmiyoruz)\b/,
    /\b(?:vize sponsorlugu|calisma izni sponsorlugu|calisma izni destegi) yok\b/
  ];

  const POSSIBLE = [
    /\bvisa sponsorship (?:can|may|might|could) be (?:available|offered|provided|considered)\b/,
    /\b(?:we|our company|the company|employer) (?:can|may|might|could) sponsor (?:a )?(?:work )?visas?\b/,
    /\b(?:we|our company|the company|employer) (?:can|may|might|could) (?:provide|offer) (?:any )?(?:visa )?sponsorship\b/,
    /\b(?:may|might|could) be able to provide (?:visa )?sponsorship\b/
  ];

  const AUTH_REQUIRED = [
    /\bmust (?:already )?(?:be )?(?:legally )?authorized to work\b/,
    /\bmust (?:already )?(?:be )?(?:legally )?authorised to work\b/,
    /\bmust be legally entitled to work\b/,
    /\bmust be eligible to work in\b/,
    /\bmust have (?:existing )?(?:work authorization|work authorisation|the right to work)\b/,
    /\brequires? (?:existing )?(?:work authorization|work authorisation)\b/,
    /\bcandidates? must be (?:legally )?eligible to work\b/,
    /\bmust be eligible to work without sponsorship\b/,
    /\bmust be authorized to work without sponsorship\b/,
    /\bmust be authorised to work without sponsorship\b/,
    /\bcalisma iznine sahip olmalidir\b/,
    /\bmevcut calisma iznine sahip olmalidir\b/,
    /\bcalisma hakkina sahip olmalidir\b/,
    /\bsponsorluga ihtiyac duymadan calisabilmeli\b/
  ];

  function classify(job) {
    const item = job && typeof job === "object" ? job : {};
    const description = normalize([item.title, item.summary, item.requirements].filter(Boolean).join(" "));
    if (!description) {
      return { status: "unknown", label: "Vize koşulu belirtilmemiş", reason: "İlan metninde vize sponsorluğu veya çalışma izni hakkında açık bir ifade bulunamadı." };
    }

    const offered = POSITIVE.some(pattern => pattern.test(description));
    const refused = NEGATIVE.some(pattern => pattern.test(description));
    const existingAuthorization = AUTH_REQUIRED.some(pattern => pattern.test(description));
    const possible = POSSIBLE.some(pattern => pattern.test(description));

    if (possible) {
      return {
        status: "verify",
        label: "Vize koşulunu doğrula",
        reason: "İlan sponsorluğun mümkün olabileceğini belirtiyor ancak kesin destek sözü vermiyor; işverenle doğrula."
      };
    }
    if ((offered && refused) || (offered && existingAuthorization)) {
      return {
        status: "verify",
        label: "Vize koşulunu doğrula",
        reason: "İlan metninde sponsorluk ve mevcut çalışma izniyle ilgili birbiriyle çelişebilecek ifadeler var; işverenle doğrula."
      };
    }
    if (offered) {
      return {
        status: "available",
        label: "Vize sponsorluğu belirtilmiş",
        reason: "İlan metni vize/çalışma izni sponsorluğu veya desteği sunulduğunu açıkça belirtiyor."
      };
    }
    if (refused) {
      return {
        status: "not_available",
        label: "Vize sponsorluğu sunulmuyor",
        reason: "İlan metni işverenin vize sponsorluğu sunmadığını açıkça belirtiyor."
      };
    }
    if (existingAuthorization) {
      return {
        status: "authorization_required",
        label: "Mevcut çalışma izni şartı",
        reason: "İlan, adayın mevcut çalışma iznine veya çalışma hakkına sahip olmasını istiyor; sponsorluğun ayrıca sunulduğu belirtilmiyor."
      };
    }
    return {
      status: "unknown",
      label: "Vize koşulu belirtilmemiş",
      reason: "İlan metninde vize sponsorluğu veya çalışma izni hakkında açık bir ifade bulunamadı; bu durum sponsorluğun olmadığı anlamına gelmez."
    };
  }

  return Object.freeze({ normalize, classify });
});
