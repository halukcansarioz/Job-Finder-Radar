(function (root, factory) {
  const parser = typeof module === "object" && module.exports
    ? require("./cv-parser.js")
    : root.CvParser;
  const api = factory(parser);
  if (typeof module === "object" && module.exports) {
    module.exports = api;
  } else {
    root.ApplicationAssistant = api;
  }
})(typeof globalThis !== "undefined" ? globalThis : this, function (cvParser) {
  "use strict";

  function normalise(value) {
    if (cvParser && typeof cvParser.normalise === "function") {
      return cvParser.normalise(value);
    }
    return String(value || "").toLocaleLowerCase("tr-TR")
      .replace(/ı/g, "i").normalize("NFKD")
      .replace(/[\u0300-\u036f]/g, "").replace(/\s+/g, " ").trim();
  }

  function unique(values) {
    const result = [];
    const seen = new Set();
    for (const value of values) {
      const display = String(value || "").trim();
      const key = normalise(display);
      if (key && !seen.has(key)) {
        seen.add(key);
        result.push(display);
      }
    }
    return result;
  }

  function splitProfileSkills(profile) {
    const raw = String((profile && profile.skills) || "")
      .split(/[,;|\n]+/)
      .map(function (skill) { return skill.trim(); })
      .filter(Boolean);
    const catalogueSkills = cvParser && typeof cvParser.extractSkills === "function"
      ? cvParser.extractSkills(raw.join(", "))
      : [];
    return unique(raw.concat(catalogueSkills));
  }

  function extractJobRequirements(job) {
    const title = String((job && job.title) || "");
    const summary = String((job && job.summary) || "");
    const sourceText = title + "\n" + summary;
    const skills = cvParser && typeof cvParser.extractSkills === "function"
      ? cvParser.extractSkills(sourceText)
      : [];
    return unique(skills).map(function (skill) {
      const normalisedTitle = normalise(title);
      const source = normalisedTitle.includes(normalise(skill)) ? "title" : "summary";
      return { name: skill, source: source };
    });
  }

  function analyseApplication(job, profile) {
    const requirements = extractJobRequirements(job || {});
    const candidateSkills = splitProfileSkills(profile || {});
    const candidateKeys = new Set(candidateSkills.map(normalise));
    const matchedSkills = [];
    const missingSkills = [];

    for (const requirement of requirements) {
      if (candidateKeys.has(normalise(requirement.name))) {
        matchedSkills.push(requirement.name);
      } else {
        missingSkills.push(requirement.name);
      }
    }

    const coverage = requirements.length
      ? Math.round((matchedSkills.length / requirements.length) * 100)
      : null;

    return {
      requirements: requirements.map(function (item) { return item.name; }),
      matchedSkills: matchedSkills,
      missingSkills: missingSkills,
      profileSkills: candidateSkills,
      coverage: coverage,
      hasRequirements: requirements.length > 0
    };
  }

  function buildCoverLetter(job, profile, language, analysis) {
    const posting = job || {};
    const candidate = profile || {};
    const report = analysis || analyseApplication(posting, candidate);
    const english = language === "en";
    const company = String(posting.company || (english ? "[Company]" : "[Şirket]"));
    const title = String(posting.title || (english ? "[Position]" : "[Pozisyon]"));
    const location = String(posting.location || "");
    const name = String(candidate.name || (english ? "[Full name]" : "[Ad Soyad]"));
    const education = String(candidate.edu || (english ? "[Education / Department]" : "[Üniversite / Bölüm]"));
    const email = String(candidate.email || "[E-posta]");
    const phone = String(candidate.phone || "[Telefon]");
    const relevantSkills = report.matchedSkills.length
      ? report.matchedSkills
      : report.profileSkills.slice(0, 4);
    const skillText = relevantSkills.length ? relevantSkills.join(", ") : "";
    const locationText = location ? " (" + location + ")" : "";

    if (english) {
      const skillParagraph = skillText
        ? "The skills listed in my profile that are relevant to this role include " + skillText +
          ". I would be glad to explain how my knowledge in these areas aligns with the position and where I can contribute."
        : "I would welcome the opportunity to discuss how my education and current skills align with this position.";
      return "Dear " + company + " Hiring Team,\n\n" +
        "I am applying for the " + title + " position" + locationText +
        ". My educational background in " + education +
        " has helped me build a foundation that I would like to apply in this role.\n\n" +
        skillParagraph + "\n\n" +
        "Thank you for considering my application. I would appreciate the opportunity to discuss the role and my suitability in more detail.\n\n" +
        "Best regards,\n" + name + "\n" + email + " | " + phone;
    }

    const skillParagraph = skillText
      ? "Profilimde yer alan ve bu pozisyonla örtüşen becerilerim arasında " + skillText +
        " bulunuyor. Bu alanlardaki bilgi birikimimin pozisyonun ihtiyaçlarıyla nasıl örtüştüğünü ve hangi konularda katkı sağlayabileceğimi görüşmede detaylandırmaktan memnuniyet duyarım."
      : "Eğitimimi ve mevcut yetkinliklerimi bu pozisyonun sorumluluklarıyla nasıl buluşturabileceğimi görüşmede paylaşmaktan memnuniyet duyarım.";

    return "Sayın " + company + " İnsan Kaynakları Ekibi,\n\n" +
      (location ? location + " lokasyonunda " : "") +
      "yayımlanan \"" + title + "\" pozisyonuna başvurumu iletmek isterim. " + education +
      " alanındaki eğitimimle edindiğim altyapıyı bu rolde geliştirmeyi ve ekibinize katkı sunmayı hedefliyorum.\n\n" +
      skillParagraph + "\n\n" +
      "Başvurumu değerlendirdiğiniz için teşekkür ederim. Pozisyonun beklentilerini ve uygunluğumu daha ayrıntılı konuşma fırsatı bulmayı isterim.\n\n" +
      "Saygılarımla,\n" + name + "\n" + email + " | " + phone;
  }

  return Object.freeze({
    normalise: normalise,
    splitProfileSkills: splitProfileSkills,
    extractJobRequirements: extractJobRequirements,
    analyseApplication: analyseApplication,
    buildCoverLetter: buildCoverLetter
  });
});
