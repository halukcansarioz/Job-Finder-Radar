const test = require("node:test");
const assert = require("node:assert/strict");
const Assistant = require("../application-assistant.js");

test("extracts technical requirements from title and summary", () => {
  const result = Assistant.analyseApplication(
    {
      title: "Python Backend Developer",
      summary: "We use Docker, PostgreSQL and REST API."
    },
    { skills: "Python, Docker" }
  );
  assert.deepEqual(result.requirements, ["Python", "Docker", "PostgreSQL", "REST API"]);
  assert.deepEqual(result.matchedSkills, ["Python", "Docker"]);
  assert.deepEqual(result.missingSkills, ["PostgreSQL", "REST API"]);
  assert.equal(result.coverage, 60);
});

test("recognises canonical aliases in the candidate profile", () => {
  const result = Assistant.analyseApplication(
    { title: "PostgreSQL Developer", summary: "C++ and Kubernetes" },
    { skills: "Postgres, cpp, K8s" }
  );
  assert.deepEqual(result.matchedSkills, ["PostgreSQL", "C++", "Kubernetes"]);
  assert.deepEqual(result.missingSkills, []);
  assert.equal(result.coverage, 100);
});

test("returns null coverage when no catalogue requirements are found", () => {
  const result = Assistant.analyseApplication(
    { title: "Project Coordinator", summary: "Communication and planning" },
    { skills: "Python" }
  );
  assert.equal(result.hasRequirements, false);
  assert.equal(result.coverage, null);
  assert.deepEqual(result.missingSkills, []);
});

test("does not invent experience or years in the generated Turkish letter", () => {
  const job = { company: "Example", title: "Python Engineer", location: "İzmit" };
  const profile = { name: "Ada", edu: "Bilgisayar Mühendisliği", skills: "Python" };
  const report = Assistant.analyseApplication(job, profile);
  const letter = Assistant.buildCoverLetter(job, profile, "tr", report);
  assert.match(letter, /Python/);
  assert.match(letter, /İzmit/);
  assert.doesNotMatch(letter, /5 yıl|10 yıl|uzun yıllara dayanan deneyim/i);
});

test("generates an English letter and uses profile-relevant matched skills", () => {
  const job = { company: "Example", title: "Python Developer" };
  const profile = { name: "Ada Lovelace", edu: "Computer Science", skills: "Python, Docker" };
  const report = Assistant.analyseApplication(job, profile);
  const letter = Assistant.buildCoverLetter(job, profile, "en", report);
  assert.match(letter, /Dear Example Hiring Team/);
  assert.match(letter, /Python/);
  assert.match(letter, /Ada Lovelace/);
});

test("deduplicates repeated candidate skills", () => {
  const result = Assistant.analyseApplication(
    { title: "Python Developer", summary: "Python and Docker" },
    { skills: "Python, python, Docker" }
  );
  assert.deepEqual(result.matchedSkills, ["Python", "Docker"]);
});


test("weights explicit required skills above preferred mentions", () => {
  const result = Assistant.analyseApplication(
    { title: "Python Backend Developer", summary: "Must have Python and Docker. PostgreSQL is nice to have." },
    { skills: "Python" }
  );
  assert.deepEqual(result.matchedRequiredSkills, ["Python"]);
  assert.deepEqual(result.missingRequiredSkills, ["Docker"]);
  assert.deepEqual(result.missingPreferredSkills, ["PostgreSQL"]);
  assert.equal(result.requiredCoverage, 50);
  assert.equal(result.coverage, 43);
  assert.equal(result.confidence, "high");
});

test("does not infer missing skills when catalogue requirements are absent", () => {
  const result = Assistant.analyseApplication(
    { title: "Project Coordinator", summary: "Communication and planning" },
    { skills: "Python, Docker" }
  );
  assert.equal(result.score, null);
  assert.deepEqual(result.missingSkills, []);
  assert.equal(result.confidence, "low");
});


test("does not treat negative requirement statements as mandatory", () => {
  const result = Assistant.analyseApplication(
    {
      title: "Backend Developer",
      summary: "Python is not required. Docker is required. PostgreSQL is preferred but not required."
    },
    { skills: "Python, Docker" }
  );
  assert.deepEqual(result.matchedRequiredSkills, ["Docker"]);
  assert.deepEqual(result.missingRequiredSkills, []);
  assert.deepEqual(result.missingPreferredSkills, ["PostgreSQL"]);
  assert.equal(result.requiredCoverage, 100);
});

test("separates different skills across contrast clauses", () => {
  const requirements = Assistant.extractJobRequirements({
    title: "Backend Developer",
    summary: "Python is not required but Docker is required."
  });
  assert.equal(requirements.find(item => item.name === "Python").level, "mentioned");
  assert.equal(requirements.find(item => item.name === "Docker").level, "required");
});

test("recognises Turkish negative and preferred requirement wording", () => {
  const requirements = Assistant.extractJobRequirements({
    title: "Backend Developer",
    summary: "Python zorunlu değildir. Docker gereklidir. PostgreSQL tercih sebebidir ancak zorunlu değil."
  });
  assert.equal(requirements.find(item => item.name === "Python").level, "mentioned");
  assert.equal(requirements.find(item => item.name === "Docker").level, "required");
  assert.equal(requirements.find(item => item.name === "PostgreSQL").level, "preferred");
});
