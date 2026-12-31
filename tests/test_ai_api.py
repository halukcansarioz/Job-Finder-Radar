from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

import src.ai_api as ai_api


def valid_payload():
    return ai_api.AnalysisInput.model_validate(
        {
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
        }
    )


def test_health_reports_missing_key_without_leaking_secrets(monkeypatch):
    monkeypatch.setattr(ai_api, "API_KEY", "")
    result = ai_api.health()
    assert result["ok"] is True
    assert result["configured"] is False
    assert "api_key" not in result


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
    request = SimpleNamespace(client=SimpleNamespace(host="127.0.0.1"))
    result = ai_api.analyze(valid_payload(), request)
    assert result["ok"] is True
    assert result["analysis"] == expected


def test_ai_route_requires_key(monkeypatch):
    monkeypatch.setattr(ai_api, "API_KEY", "")
    request = SimpleNamespace(client=SimpleNamespace(host="127.0.0.1"))
    with pytest.raises(HTTPException) as context:
        ai_api.analyze(valid_payload(), request)
    assert context.value.status_code == 503


def test_schema_rejects_unexpected_personal_fields():
    with pytest.raises(ValidationError):
        ai_api.AnalysisInput.model_validate(
            {
                "job": {"title": "Python Developer"},
                "profile": {"skills": ["Python"], "email": "person@example.com"},
            }
        )


def test_rate_limiter_allows_five_then_blocks(monkeypatch):
    monkeypatch.setattr(ai_api, "_request_times", {})
    for _ in range(5):
        assert ai_api._allow_request("127.0.0.1", now=1000.0)
    assert not ai_api._allow_request("127.0.0.1", now=1000.0)
    assert ai_api._allow_request("127.0.0.1", now=1601.0)


def test_local_app_routes_serve_only_expected_assets():
    assert ai_api.serve_app().path.as_posix().endswith("index.html")
    assert ai_api.serve_cv_parser().path.as_posix().endswith("cv-parser.js")
    assert ai_api.serve_application_assistant().path.as_posix().endswith("application-assistant.js")
