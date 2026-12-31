from fastapi.testclient import TestClient

import src.ai_api as ai_api


client = TestClient(ai_api.app)


def test_health_reports_missing_key_without_leaking_secrets(monkeypatch):
    monkeypatch.setattr(ai_api, "API_KEY", "")
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["configured"] is False
    assert "api_key" not in response.json()


def test_ai_route_returns_structured_analysis(monkeypatch):
    monkeypatch.setattr(ai_api, "API_KEY", "test-secret")
    monkeypatch.setattr(ai_api, "_request_times", {})
    expected = {
        "fit_summary": "Python becerisi örtüşüyor.",
        "matched_strengths": ["Python"],
        "gaps": [],
        "learning_plan": [],
        "interview_questions": [],
        "cover_letter_tr": "Sayın İşe Alım Ekibi...",
        "cover_letter_en": "Dear Hiring Team...",
        "evidence_notes": [],
    }

    def fake_analysis(**kwargs):
        assert kwargs["job"]["title"] == "Python Developer"
        assert kwargs["profile"]["skills"] == ["Python"]
        assert "name" not in kwargs["profile"]
        return expected

    monkeypatch.setattr(ai_api, "analyse_with_openai", fake_analysis)
    response = client.post(
        "/api/ai/analyze",
        json={
            "job": {
                "title": "Python Developer",
                "company": "Example",
                "location": "Kocaeli",
                "summary": "Python and Docker",
            },
            "profile": {
                "skills": ["Python"],
                "education": "Computer Science",
                "experience_summary": "A small API project",
            },
        },
    )
    assert response.status_code == 200
    assert response.json()["analysis"] == expected
    assert response.headers["cache-control"] == "no-store"


def test_ai_route_requires_key(monkeypatch):
    monkeypatch.setattr(ai_api, "API_KEY", "")
    response = client.post(
        "/api/ai/analyze",
        json={
            "job": {"title": "Python Developer"},
            "profile": {"skills": ["Python"]},
        },
    )
    assert response.status_code == 503


def test_ai_route_rejects_unexpected_personal_fields():
    response = client.post(
        "/api/ai/analyze",
        json={
            "job": {"title": "Python Developer"},
            "profile": {"skills": ["Python"], "email": "person@example.com"},
        },
    )
    assert response.status_code == 422


def test_rate_limiter_allows_five_then_blocks(monkeypatch):
    monkeypatch.setattr(ai_api, "_request_times", {})
    for _ in range(5):
        assert ai_api._allow_request("127.0.0.1", now=1000.0)
    assert not ai_api._allow_request("127.0.0.1", now=1000.0)
    assert ai_api._allow_request("127.0.0.1", now=1601.0)


def test_local_app_routes_serve_only_expected_assets():
    home = client.get("/")
    assert home.status_code == 200
    assert "İş Bulucu Radarı" in home.text
    assert client.get("/cv-parser.js").status_code == 200
    assert client.get("/application-assistant.js").status_code == 200
