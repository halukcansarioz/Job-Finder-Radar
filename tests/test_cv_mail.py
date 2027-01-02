import main
from src import cv_mail

JOBS = [
    {"job_id": "1", "title": "Gömülü Yazılım Mühendisi", "company": "A", "url": "https://example.com/1"},
    {"job_id": "2", "title": "CNC Torna Teknisyeni", "company": "B", "url": "https://example.com/2"},
    {"job_id": "3", "title": "Platform - 'Python' İlanları", "company": "C", "category": "platform"},
]


def test_select_keeps_only_matching_jobs():
    assert [j["job_id"] for j in cv_mail.select(JOBS, ["Python", "STM32"], 10)] == ["1"]


def test_email_escapes_and_contains_cover_letter():
    jobs = cv_mail.select([{**JOBS[0], "company": "<b>A</b>"}], ["Python"], 10)
    body = cv_mail.build_email(jobs, ["Python"], "Test Aday")
    assert "<b>A</b>" not in body and "Test Aday" in body and "İşe Alım Ekibi" in body


def test_scan_sends_matches_without_leaking_them(tmp_path, monkeypatch, capsys):
    sent = []
    monkeypatch.setattr(main, "DATA_DIR", tmp_path)
    monkeypatch.setattr(main, "DB_PATH", tmp_path / "jobs.db")
    monkeypatch.setattr(main, "send_email_digest", lambda s, b, e: (sent.append(b) or (True, "ok")))
    storage = main.JobStorage(tmp_path / "jobs.db")
    from src.models import JobPosting
    storage.upsert_jobs([JobPosting(title="Python Geliştirici", company="X", source="X", url="https://example.com")])
    monkeypatch.setenv("LIVE_SCAN", "0")
    monkeypatch.setenv("CV_SKILLS", "Python, GizliBeceri")
    monkeypatch.setenv("CV_NAME", "Gizli Aday")

    main.cmd_scan(notify=True)

    assert "Gizli Aday" in sent[0]
    public = capsys.readouterr().out + "".join(p.read_text(encoding="utf-8") for p in tmp_path.glob("*.[hj]*"))
    assert "Gizli" not in public


def test_skills_and_name_come_from_cv_text():
    text = "Test Aday\nPython ve C++ ile gömülü sistemler. STM32, JavaScript, makine öğrenmesi."
    skills = cv_mail.extract_skills(text)
    assert {"Python", "C++", "JavaScript", "gömülü", "stm32", "Machine Learning"} <= set(skills)
    assert "Java" not in skills
    assert cv_mail.extract_name(text) == "Test Aday"
    assert cv_mail.extract_name("ÖZGEÇMİŞ\nTest Aday") == ""

def test_personalized_email_rejects_credential_bearing_job_links():
    jobs = [{
        "match": 80,
        "title": "Python Developer",
        "company": "Example",
        "location": "Remote",
        "url": "https://user:secret@example.com/jobs/1",
    }]

    body = cv_mail.build_email(jobs, ["Python"], "Test Aday")

    assert 'href="#"' in body
    assert "user:secret" not in body
