from types import SimpleNamespace
import asyncio

from starlette.requests import Request
from starlette.responses import Response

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
    assert ai_api.serve_profile_transfer().path.as_posix().endswith("profile-transfer.js")
    assert ai_api.serve_application_backup().path.as_posix().endswith("application-backup.js")
    assert ai_api.serve_automation_status().path.as_posix().endswith("automation-status.js")
    assert ai_api.serve_application_history().path.as_posix().endswith("application-history.js")
    assert ai_api.serve_follow_up_tracker().path.as_posix().endswith("follow-up-tracker.js")



def test_local_app_serves_every_local_script_referenced_by_the_ui():
    expected = {
        "cloud-sync.js": ai_api.serve_cloud_sync,
        "saved-searches.js": ai_api.serve_saved_searches,
        "turkey-eligibility.js": ai_api.serve_turkey_eligibility,
        "visa-support.js": ai_api.serve_visa_support,
        "application-next-step.js": ai_api.serve_application_next_step,
    }
    for filename, handler in expected.items():
        assert handler().path.as_posix().endswith(filename)


def invoke_local_middleware(headers, method='POST', path='/api/ai/analyze'):
    header_bytes = [(key.lower().encode(), value.encode()) for key, value in headers.items()]
    host = headers.get('host', '127.0.0.1:8765')
    scope = {
        'type': 'http',
        'http_version': '1.1',
        'method': method,
        'scheme': 'http',
        'path': path,
        'raw_path': path.encode(),
        'query_string': b'',
        'headers': header_bytes,
        'server': (host.split(':')[0], 8765),
        'client': ('127.0.0.1', 12345),
    }
    request = Request(scope)
    async def next_response(_request):
        return Response('ok')
    return asyncio.run(ai_api.protect_local_service(request, next_response))


def test_local_middleware_rejects_untrusted_host_and_origin():
    host_response = invoke_local_middleware({'host': 'attacker.example:8765'})
    assert host_response.status_code == 400
    origin_response = invoke_local_middleware({
        'host': '127.0.0.1:8765',
        'origin': 'https://attacker.example',
    })
    assert origin_response.status_code == 403


def test_local_middleware_allows_same_origin_api_request_without_cache():
    response = invoke_local_middleware({
        'host': '127.0.0.1:8765',
        'origin': 'http://127.0.0.1:8765',
        'content-length': '2',
    })
    assert response.status_code == 200
    assert response.headers['cache-control'] == 'no-store'
    assert response.headers['referrer-policy'] == 'no-referrer'

def invoke_body_limit_middleware(chunks, headers=None):
    headers = headers or {'host': '127.0.0.1:8765'}
    header_bytes = [(key.lower().encode(), value.encode()) for key, value in headers.items()]
    scope = {
        'type': 'http',
        'http_version': '1.1',
        'method': 'POST',
        'scheme': 'http',
        'path': '/api/ai/analyze',
        'raw_path': b'/api/ai/analyze',
        'query_string': b'',
        'headers': header_bytes,
        'server': ('127.0.0.1', 8765),
        'client': ('127.0.0.1', 12345),
    }
    pending = list(chunks)
    sent = []
    app_called = False
    async def receive():
        if pending:
            return pending.pop(0)
        return {'type': 'http.request', 'body': b'', 'more_body': False}
    async def send(message):
        sent.append(message)
    async def fake_app(_scope, _receive, _send):
        nonlocal app_called
        app_called = True
        await _send({'type': 'http.response.start', 'status': 200, 'headers': []})
        await _send({'type': 'http.response.body', 'body': b'ok'})
    middleware = ai_api.RequestBodyLimitMiddleware(fake_app, ai_api.MAX_REQUEST_BYTES)
    asyncio.run(middleware(scope, receive, send))
    status = next(message['status'] for message in sent if message['type'] == 'http.response.start')
    return status, app_called


def test_body_limit_middleware_rejects_chunked_payloads_over_limit():
    body = b'x' * (ai_api.MAX_REQUEST_BYTES + 1)
    status, app_called = invoke_body_limit_middleware([
        {'type': 'http.request', 'body': body[:8000], 'more_body': True},
        {'type': 'http.request', 'body': body[8000:], 'more_body': False},
    ])
    assert status == 413
    assert app_called is False


def test_body_limit_middleware_rejects_content_length_before_reading():
    status, app_called = invoke_body_limit_middleware([], {
        'host': '127.0.0.1:8765',
        'content-length': str(ai_api.MAX_REQUEST_BYTES + 1),
    })
    assert status == 413
    assert app_called is False

