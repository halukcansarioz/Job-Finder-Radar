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

  function extractSkills(text) {
    const normalizedText = normalise(text);
    if (!normalizedText) return [];
    const found = [];

    for (const skill of SKILL_CATALOG) {
      const positions = skill.aliases
        .map(function (alias) { return findPhraseIndex(normalizedText, alias); })
        .filter(function (position) { return position >= 0; });
      if (positions.length) {
        found.push({ name: skill.name, position: Math.min.apply(null, positions) });
      }
    }

    found.sort(function (left, right) { return left.position - right.position; });
    return found.map(function (item) { return item.name; });
  }

  function extractEmail(text) {
    const matches = String(text || "").match(/[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}/gi);
    return matches ? matches[0].replace(/[),.;:]+$/, "") : "";
  }

  return Object.freeze({
    normalise: normalise,
    extractSkills: extractSkills,
    extractEmail: extractEmail
  });
});
