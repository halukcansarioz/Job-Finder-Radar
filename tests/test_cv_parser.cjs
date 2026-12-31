const test = require("node:test");
const assert = require("node:assert/strict");
const CvParser = require("../cv-parser.js");

test("recognises common technical skills in English and Turkish CV text", () => {
  const text = "Gömülü sistemler, Python, C++ ve REST API geliştirme; Docker kullanımı.";
  assert.deepEqual(CvParser.extractSkills(text), [
    "Embedded Systems",
    "Python",
    "C++",
    "REST API",
    "Docker"
  ]);
});

test("normalises Turkish characters and deduplicates aliases", () => {
  const text = "PYTHON, python; Makine Öğrenmesi ve Machine Learning";
  assert.deepEqual(CvParser.extractSkills(text), [
    "Python",
    "Machine Learning"
  ]);
});

test("does not mistake short skills embedded in other words", () => {
  const text = "Main Detail Analyst; JavaScript developer";
  assert.deepEqual(CvParser.extractSkills(text), ["JavaScript"]);
});

test("distinguishes Java from JavaScript and detects C++, C# and .NET", () => {
  const text = "JavaScript, Java, C++, C# and .NET";
  assert.deepEqual(CvParser.extractSkills(text), [
    "JavaScript",
    "Java",
    "C++",
    "C#",
    ".NET"
  ]);
});

test("recognises skills before sentence-ending punctuation", () => {
  assert.deepEqual(CvParser.extractSkills("Required: REST API. Preferred: Docker."), [
    "REST API",
    "Docker"
  ]);
});

test("recognises Turkish computer vision terminology", () => {
  assert.deepEqual(
    CvParser.extractSkills("Bilgisayarlı görü ve görüntü işleme"),
    ["Computer Vision"]
  );
});

test("returns no skills for empty or unrelated CV text", () => {
  assert.deepEqual(CvParser.extractSkills(""), []);
  assert.deepEqual(CvParser.extractSkills("İletişim ve kişisel bilgiler"), []);
});

test("extracts a plausible email address without surrounding punctuation", () => {
  assert.equal(
    CvParser.extractEmail("İletişim: aday@example.com, LinkedIn profili"),
    "aday@example.com"
  );
  assert.equal(CvParser.extractEmail("E-posta bilgisi yok"), "");
});
