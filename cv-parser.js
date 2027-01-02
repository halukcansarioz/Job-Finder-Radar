(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) {
    module.exports = api;
  } else {
    root.CvParser = api;
  }
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  "use strict";

  const SKILL_CATALOG = [
    ["Python", ["python"]],
    ["Java", ["java"]],
    ["JavaScript", ["javascript"]],
    ["TypeScript", ["typescript"]],
    ["C++", ["c++", "cpp"]],
    ["C#", ["c#", "c sharp"]],
    ["React", ["react", "react.js"]],
    ["React Native", ["react native"]],
    ["Next.js", ["next.js", "nextjs"]],
    ["Node.js", ["node.js", "nodejs"]],
    ["FastAPI", ["fastapi"]],
    ["Django", ["django"]],
    ["Flask", ["flask"]],
    [".NET", [".net", "dotnet"]],
    ["ASP.NET", ["asp.net", "asp net"]],
    ["SQL", ["sql"]],
    ["PostgreSQL", ["postgresql", "postgres"]],
    ["MySQL", ["mysql"]],
    ["MongoDB", ["mongodb"]],
    ["Redis", ["redis"]],
    ["Docker", ["docker"]],
    ["Kubernetes", ["kubernetes", "k8s"]],
    ["AWS", ["aws", "amazon web services"]],
    ["Azure", ["azure", "microsoft azure"]],
    ["Google Cloud", ["google cloud", "gcp"]],
    ["Git", ["git"]],
    ["GitHub Actions", ["github actions"]],
    ["Linux", ["linux"]],
    ["REST API", ["rest api", "restful api"]],
    ["GraphQL", ["graphql"]],
    ["HTML", ["html"]],
    ["CSS", ["css"]],
    ["Selenium", ["selenium"]],
    ["Playwright", ["playwright"]],
    ["Pytest", ["pytest"]],
    ["Cypress", ["cypress"]],
    ["Jenkins", ["jenkins"]],
    ["CI/CD", ["ci/cd", "continuous integration", "continuous delivery"]],
    ["Machine Learning", ["machine learning", "makine ogrenmesi"]],
    ["Deep Learning", ["deep learning", "derin ogrenme"]],
    ["TensorFlow", ["tensorflow"]],
    ["PyTorch", ["pytorch"]],
    ["OpenCV", ["opencv"]],
    ["Computer Vision", ["computer vision", "bilgisayarli goru", "goruntu isleme"]],
    ["Embedded Systems", ["embedded systems", "gomulu sistemler"]],
    ["C Programming", ["c programming", "programming language c"]],
    ["Data Science", ["data science", "veri bilimi"]],
    ["Data Analysis", ["data analysis", "veri analizi"]],
    ["Pandas", ["pandas"]],
    ["NumPy", ["numpy"]],
    ["Power BI", ["power bi"]],
    ["Microsoft Excel", ["microsoft excel", "ms excel", "excel"]],
    ["Agile", ["agile", "cevik metodoloji"]],
    ["Scrum", ["scrum"]],
    ["Jira", ["jira"]],
    ["Test Automation", ["test automation", "automation testing", "test otomasyonu"]],
    ["Unit Testing", ["unit testing", "birim testi"]],
    ["Figma", ["figma"]]
  ].map(function (entry) {
    return {
      name: entry[0],
      aliases: entry[1].map(normalise)
    };
  });

  function normalise(value) {
    return String(value || "")
      .replace(/İ/g, "i")
      .replace(/I/g, "ı")
      .toLocaleLowerCase("tr-TR")
      .replace(/ı/g, "i")
      .normalize("NFKD")
      .replace(/[\u0300-\u036f]/g, "")
      .replace(/\s+/g, " ")
      .trim();
  }

  function findPhraseIndex(text, phrase) {
    if (!phrase) return -1;
    const regexSpecials = new Set(["\\", ".", "^", "$", "*", "+", "?", "(", ")", "[", "]", "{", "}", "|"]);
    const escaped = Array.from(phrase).map(function (character) {
      return regexSpecials.has(character) ? "\\" + character : character;
    }).join("");
    const pattern = new RegExp("(^|[^a-z0-9+#])(" + escaped + ")(?=$|[^a-z0-9+#])");
    const match = pattern.exec(text);
    return match ? match.index + match[1].length : -1;
  }

  function hasPhrase(text, phrase) {
    return findPhraseIndex(text, phrase) >= 0;
  }

  function sentenceContext(text, position) {
    const separators = /[.!?;\n]/g;
    let start = 0, end = text.length, match;
    while ((match = separators.exec(text)) !== null) {
      if (match.index < position) start = match.index + 1;
      else { end = match.index; break; }
    }
    return text.slice(start, end).trim();
  }

  function findAllPhraseIndexes(text, phrase) {
    const positions = [];
    let offset = 0;
    while (offset < text.length) {
      const relative = findPhraseIndex(text.slice(offset), phrase);
      if (relative < 0) break;
      const position = offset + relative;
      positions.push(position);
      offset = position + Math.max(phrase.length, 1);
    }
    return positions;
  }

  function extractSkillOccurrences(text) {
    const normalizedText = normalise(text);
    if (!normalizedText) return [];
    const found = [];
    for (const skill of SKILL_CATALOG) {
      const positions = skill.aliases.flatMap(alias => findAllPhraseIndexes(normalizedText, alias));
      [...new Set(positions)].sort((a, b) => a - b).forEach(position => {
        found.push({ name: skill.name, position, context: sentenceContext(normalizedText, position) });
      });
    }
    found.sort((left, right) => left.position - right.position || left.name.localeCompare(right.name));
    return found;
  }

  function extractSkills(text) {
    const seen = new Set();
    return extractSkillOccurrences(text).filter(item => {
      if (seen.has(item.name)) return false;
      seen.add(item.name);
      return true;
    }).map(item => item.name);
  }

  function extractEmail(text) {
    const matches = String(text || "").match(/[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}/gi);
    return matches ? matches[0].replace(/[),.;:]+$/, "") : "";
  }

  return Object.freeze({
    normalise: normalise,
    extractSkills: extractSkills,
    extractSkillOccurrences: extractSkillOccurrences,
    extractEmail: extractEmail
  });
});
