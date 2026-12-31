import json
import unittest
from unittest.mock import Mock

import requests

from src.ai_career import (
    AIProviderError,
    DEFAULT_MODEL,
    analyse_with_openai,
    build_candidate_payload,
    extract_output_text,
    redact_personal_data,
)


def valid_ai_result():
    return {
        "fit_summary": "Profildeki Python ve Docker becerileri ilanla örtüşüyor.",
        "matched_strengths": ["Python", "Docker"],
        "gaps": ["PostgreSQL"],
        "learning_plan": ["PostgreSQL ile küçük bir CRUD uygulaması geliştir."],
        "interview_questions": ["Python'da async/await nasıl çalışır?"],
        "cover_letter_tr": "Sayın İşe Alım Ekibi...",
        "cover_letter_en": "Dear Hiring Team...",
        "evidence_notes": ["Python aday profilinde listelenmiş."],
    }


class TestCareerAI(unittest.TestCase):
    def test_personal_contact_details_are_redacted_from_optional_summary(self):
        text = "Python projesi. E-posta: candidate@example.com, tel: +90 555 123 45 67"
        redacted = redact_personal_data(text)
        self.assertNotIn("candidate@example.com", redacted)
        self.assertNotIn("+90 555 123 45 67", redacted)
        self.assertIn("[e-posta kaldırıldı]", redacted)
        self.assertIn("[telefon kaldırıldı]", redacted)

    def test_candidate_payload_excludes_name_email_and_phone(self):
        payload = build_candidate_payload(
            {"title": "Python Developer", "company": "Example", "summary": "Docker"},
            {
                "name": "Ada Lovelace",
                "email": "ada@example.com",
                "phone": "+90 555 000 00 00",
                "skills": "Python, Docker, python",
                "education": "Computer Science",
                "experience_summary": "Worked on a REST API. Contact: ada@example.com",
            },
        )
        candidate = payload["candidate"]
        self.assertEqual(candidate["skills"], ["Python", "Docker"])
        self.assertNotIn("name", candidate)
        self.assertNotIn("email", candidate)
        self.assertNotIn("phone", candidate)
        self.assertNotIn("ada@example.com", candidate["experience_project_summary"])

    def test_extract_output_text_handles_responses_api_content_items(self):
        body = {
            "output": [
                {"type": "reasoning", "summary": []},
                {
                    "type": "message",
                    "content": [{"type": "output_text", "text": "{\"ok\": true}"}],
                },
            ]
        }
        self.assertEqual(extract_output_text(body), '{"ok": true}')

    def test_openai_request_uses_responses_api_and_structured_output(self):
        response = Mock()
        response.status_code = 200
        response.json.return_value = {
            "output": [
                {
                    "type": "message",
                    "content": [
                        {"type": "output_text", "text": json.dumps(valid_ai_result())}
                    ],
                }
            ]
        }
        sender = Mock(return_value=response)

        result = analyse_with_openai(
            {"title": "Python Developer", "company": "Example"},
            {"skills": ["Python"], "education": "Computer Science"},
            api_key="test-key",
            post=sender,
        )

        self.assertEqual(result["gaps"], ["PostgreSQL"])
        args, kwargs = sender.call_args
        self.assertEqual(args[0], "https://api.openai.com/v1/responses")
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer test-key")
        self.assertEqual(kwargs["json"]["model"], DEFAULT_MODEL)
        self.assertFalse(kwargs["json"]["store"])
        self.assertEqual(kwargs["json"]["text"]["format"]["type"], "json_schema")
        self.assertEqual(kwargs["json"]["text"]["format"]["strict"], True)
        self.assertNotIn("test-key", json.dumps(kwargs["json"]))

    def test_missing_api_key_fails_without_network_request(self):
        sender = Mock()
        with self.assertRaises(AIProviderError) as context:
            analyse_with_openai(
                {"title": "Python Developer"},
                {"skills": ["Python"]},
                api_key="",
                post=sender,
            )
        self.assertEqual(context.exception.status_code, 503)
        sender.assert_not_called()

    def test_api_key_and_quota_errors_are_safely_mapped(self):
        for status_code, expected in [(401, 503), (429, 429), (500, 502)]:
            response = Mock()
            response.status_code = status_code
            sender = Mock(return_value=response)
            with self.subTest(status_code=status_code):
                with self.assertRaises(AIProviderError) as context:
                    analyse_with_openai(
                        {"title": "Python Developer"},
                        {"skills": ["Python"]},
                        api_key="test-key",
                        post=sender,
                    )
                self.assertEqual(context.exception.status_code, expected)

    def test_invalid_model_output_is_rejected(self):
        response = Mock()
        response.status_code = 200
        response.json.return_value = {"output_text": "not-json"}
        with self.assertRaises(AIProviderError) as context:
            analyse_with_openai(
                {"title": "Python Developer"},
                {"skills": ["Python"]},
                api_key="test-key",
                post=Mock(return_value=response),
            )
        self.assertEqual(context.exception.status_code, 502)

    def test_request_requires_some_candidate_information(self):
        with self.assertRaises(AIProviderError) as context:
            analyse_with_openai(
                {"title": "Python Developer"},
                {"skills": []},
                api_key="test-key",
                post=Mock(),
            )
        self.assertEqual(context.exception.status_code, 422)

    def test_refused_model_output_returns_safe_message(self):
        response = Mock()
        response.status_code = 200
        response.json.return_value = {
            "status": "completed",
            "output": [{"type": "message", "content": [{"type": "refusal", "refusal": "I cannot help."}]}],
        }
        with self.assertRaises(AIProviderError) as context:
            analyse_with_openai(
                {"title": "Python Developer"},
                {"skills": ["Python"]},
                api_key="test-key",
                post=Mock(return_value=response),
            )
        self.assertEqual(context.exception.status_code, 422)

    def test_incomplete_model_output_returns_retry_message(self):
        response = Mock()
        response.status_code = 200
        response.json.return_value = {"status": "incomplete", "output": []}
        with self.assertRaises(AIProviderError) as context:
            analyse_with_openai(
                {"title": "Python Developer"},
                {"skills": ["Python"]},
                api_key="test-key",
                post=Mock(return_value=response),
            )
        self.assertEqual(context.exception.status_code, 502)
    def test_contact_details_are_redacted_from_all_prompt_fields(self):
        payload = build_candidate_payload(
            {
                'title': 'Engineer candidate@example.com',
                'company': 'Example +90 555 123 45 67',
                'location': 'https://profile.example/me',
                'summary': 'Contact candidate@example.com or +90 555 123 45 67. Apply at https://example.com/apply',
            },
            {
                'skills': ['Python', 'person@example.com', '+90 555 111 22 33'],
                'education': 'Computer Science - person@example.com',
                'experience_summary': 'Built an API. Contact person@example.com',
            },
        )
        all_sent_text = json.dumps(payload, ensure_ascii=False)
        self.assertNotIn('candidate@example.com', all_sent_text)
        self.assertNotIn('person@example.com', all_sent_text)
        self.assertNotIn('+90 555 123 45 67', all_sent_text)
        self.assertNotIn('+90 555 111 22 33', all_sent_text)
        self.assertNotIn('https://profile.example/me', all_sent_text)
        self.assertNotIn('https://example.com/apply', all_sent_text)
    def test_non_object_model_response_is_rejected(self):
        response = Mock()
        response.status_code = 200
        response.json.return_value = ['unexpected', 'array']
        with self.assertRaises(AIProviderError) as context:
            analyse_with_openai(
                {'title': 'Python Developer'},
                {'skills': ['Python']},
                api_key='test-key',
                post=Mock(return_value=response),
            )
        self.assertEqual(context.exception.status_code, 502)
