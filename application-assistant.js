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

  const REQUIRED_PATTERN = /\b(required|must have|must possess|mandatory|essential|minimum|need to have|requirements)\b|zorunlu|gereklidir|gerekli|olmali|sart|aranan nitelik|temel bilgi/;
  const PREFERRED_PATTERN = /\b(preferred|nice to have|desirable|a plus|bonus|ideally)\b|tercihen|tercih sebebi|arti puan|olursa tercih/;
  const NOT_REQUIRED_PATTERN = /\b(not required|not mandatory|not essential|not needed|no requirement|optional)\b|zorunlu\s+degil(?:dir)?|gerekli\s+degil(?:dir)?|sart\s+degil(?:dir)?|gerekmemektedir|aranmiyor/;
  const CONTRAST_PATTERN = /\b(?:but|however|whereas|yet|fakat|ancak|oysa)\b/i;

  function requirementContextForSkill(context, skillName) {
    const original = String(context || "");
    const clauses = original.split(CONTRAST_PATTERN);
    const skillKey = normalise(skillName);
    const index = clauses.findIndex(clause => normalise(clause).includes(skillKey));
    if (index < 0) return original;

    let selected = clauses[index];
    const selectedText = normalise(selected);
    const next = clauses[index + 1] || "";
    const nextText = normalise(next);
    const nextContainsAnotherSkill = cvParser && typeof cvParser.extractSkills === "function"
      ? cvParser.extractSkills(next).some(name => normalise(name) !== skillKey)
      : false;

    // "Python is not required but preferred" describes one skill, while
    // "Python is not required but Docker is required" describes two clauses.
    if (NOT_REQUIRED_PATTERN.test(selectedText) && PREFERRED_PATTERN.test(nextText) && !nextContainsAnotherSkill) {
      selected += " preferred";
    }
    return selected;
  }

  function classifyRequirement(context, skillName) {
    const text = normalise(requirementContextForSkill(context, skillName));
    const notRequired = NOT_REQUIRED_PATTERN.test(text);
    const preferred = PREFERRED_PATTERN.test(text);
    if (notRequired) return preferred ? "preferred" : "mentioned";
    if (REQUIRED_PATTERN.test(text)) return "required";
    if (preferred) return "preferred";
    return "mentioned";
  }

  function extractJobRequirements(job) {
    const title = String((job && job.title) || "");
    const summary = String((job && job.summary) || "");
    const sourceText = title + "\n" + summary;
    const normalizedTitle = normalise(title);
    const occurrences = cvParser && typeof cvParser.extractSkillOccurrences === "function"
      ? cvParser.extractSkillOccurrences(sourceText)
      : (cvParser && typeof cvParser.extractSkills === "function"
        ? cvParser.extractSkills(sourceText).map(name => ({
            name: name, position: normalise(sourceText).indexOf(normalise(name)),
            context: normalise(sourceText)
          }))
        : []);
    const byName = new Map();
    const priority = { mentioned: 1, preferred: 2, required: 3, core: 4 };
    occurrences.forEach(occurrence => {
      const name = String(occurrence.name || "").trim();
      if (!name) return;
      const source = occurrence.position >= 0 && occurrence.position < normalizedTitle.length ? "title" : "summary";
      const level = source === "title" ? "core" : classifyRequirement(occurrence.context || "", name);
      const item = { name, source, level, context: String(occurrence.context || "").slice(0, 240) };
      const key = normalise(name);
      const previous = byName.get(key);
      if (!previous || priority[level] > priority[previous.level]) byName.set(key, item);
    });
    return Array.from(byName.values());
  }

  function analyseApplication(job, profile) {
    const requirements = extractJobRequirements(job || {});
    const candidateSkills = splitProfileSkills(profile || {});
    const candidateKeys = new Set(candidateSkills.map(normalise));
    const matchedSkills = [], missingSkills = [];
    const matchedRequiredSkills = [], missingRequiredSkills = [];
    const matchedPreferredSkills = [], missingPreferredSkills = [];
    const details = [];

    if (!requirements.length) {
      return {
        requirements: [], matchedSkills: [], missingSkills: [],
        matchedRequiredSkills: [], missingRequiredSkills: [],
        matchedPreferredSkills: [], missingPreferredSkills: [],
        profileSkills: candidateSkills, details: [],
        coverage: null, score: null, requiredCoverage: null,
        confidence: "low", method: "insufficient_job_evidence", hasRequirements: false
      };
    }

    let totalWeight = 0, matchedWeight = 0, requiredWeight = 0, matchedRequiredWeight = 0;
    for (const requirement of requirements) {
      const weight = requirement.level === "core" || requirement.level === "required"
        ? 3 : requirement.level === "preferred" ? 1 : 1.5;
      const isMatch = candidateKeys.has(normalise(requirement.name));
      totalWeight += weight;
      (isMatch ? matchedSkills : missingSkills).push(requirement.name);
      if (isMatch) matchedWeight += weight;
      if (requirement.level === "core" || requirement.level === "required") {
        requiredWeight += weight;
        (isMatch ? matchedRequiredSkills : missingRequiredSkills).push(requirement.name);
        if (isMatch) matchedRequiredWeight += weight;
      }
      if (requirement.level === "preferred") {
        (isMatch ? matchedPreferredSkills : missingPreferredSkills).push(requirement.name);
      }
      details.push({
        skill: requirement.name, level: requirement.level, source: requirement.source,
        context: requirement.context, matched: isMatch
      });
    }

    const coverage = totalWeight ? Math.round((matchedWeight / totalWeight) * 100) : null;
    const explicitPriority = requirements.some(item => ["required", "preferred"].includes(item.level));
    return {
      requirements: requirements.map(item => item.name),
      matchedSkills, missingSkills, matchedRequiredSkills, missingRequiredSkills,
      matchedPreferredSkills, missingPreferredSkills, profileSkills: candidateSkills,
      details, coverage, score: coverage,
      requiredCoverage: requiredWeight ? Math.round((matchedRequiredWeight / requiredWeight) * 100) : null,
      confidence: explicitPriority ? "high" : "medium",
      method: "job_requirements", hasRequirements: true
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
