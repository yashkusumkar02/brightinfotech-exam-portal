"""Unit tests for Admin-uploaded encrypted keys, xAI Grok Responses API, Groq, backoff, and error handling."""

import json
import os
import sys

from fastapi.testclient import TestClient
import httpx
import pytest

os.environ["APP_ENV"] = "test"
os.environ["DATABASE_URL"] = "sqlite:///./test_brightinfotech.db"

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.main import app

client = TestClient(app)


def _admin_headers():
    r = client.post(
        "/api/v1/auth/admin/login",
        json={"email": "teacher@brightinfotech.example", "password": "AdminSecret!123"},
    )
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _upload_ai_key(admin_hdrs, *, provider="grok", model="grok-4.7", api_key="xai-secret-grok-key-12345", base_url=None):
    resp = client.put(
        "/api/v1/admin/settings",
        headers=admin_hdrs,
        json={
            "default_ai_provider": provider,
            "ai_model": model,
            "ai_base_url": base_url,
            "ai_api_key": api_key,
        },
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


def _clear_ai_key(admin_hdrs):
    resp = client.put(
        "/api/v1/admin/settings",
        headers=admin_hdrs,
        json={"clear_ai_key": True},
    )
    assert resp.status_code == 200
    return resp.json()


def test_admin_upload_grok_key_masked_and_verified_only_after_live_test(monkeypatch):
    admin_hdrs = _admin_headers()
    captured = {}

    class _DummyResp:
        status_code = 200

        def raise_for_status(self):
            return None

        def json(self):
            return {"output_text": "OK"}

    class _DummyClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, json=None, headers=None):
            captured["url"] = url
            captured["json"] = json
            captured["headers"] = headers
            return _DummyResp()

    monkeypatch.setattr("app.ai.question_generator.httpx.Client", _DummyClient)

    # Upload key via Admin Settings -> must be masked and NOT marked verified yet
    saved = _upload_ai_key(admin_hdrs, provider="grok", model="gpt-4o-mini", api_key="xai-SecretGrokKey12345")
    istatus = saved["integrations_status"]
    assert istatus["ai_api_key_present"] is True
    assert istatus["ai_api_key_masked"] == "xai-••••2345"
    assert istatus["ai_connection_verified"] is False
    assert "xai-SecretGrokKey12345" not in json.dumps(saved)

    # Connection test performs minimal text generation via xAI /v1/responses
    resp = client.post("/api/v1/admin/questions/ai/test-connection", headers=admin_hdrs)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["ok"] is True
    assert body["connected"] is True
    assert body["saved_key_verified"] is True
    assert body["provider"] == "grok"
    assert body["model"] == "grok-4.7"
    assert body["reply"] == "OK"
    assert captured["url"] == "https://api.x.ai/v1/responses"
    assert captured["json"]["model"] == "grok-4.7"
    assert captured["json"]["input"] == "Reply with OK."
    assert captured["json"]["max_output_tokens"] == 16
    assert "text" not in captured["json"]

    # Subsequent GET /admin/settings reflects verified=True without exposing plaintext key
    after = client.get("/api/v1/admin/settings", headers=admin_hdrs).json()
    assert after["integrations_status"]["ai_connection_verified"] is True
    assert "xai-SecretGrokKey12345" not in json.dumps(after)


def test_frontend_ad_hoc_grok_key_test_before_saving(monkeypatch):
    admin_hdrs = _admin_headers()
    _clear_ai_key(admin_hdrs)
    captured = {}

    class _DummyResp:
        status_code = 200

        def raise_for_status(self):
            return None

        def json(self):
            return {"output": [{"content": [{"type": "output_text", "text": "OK"}]}]}

    class _DummyClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, json=None, headers=None):
            captured["headers"] = headers
            return _DummyResp()

    monkeypatch.setattr("app.ai.question_generator.httpx.Client", _DummyClient)

    resp = client.post(
        "/api/v1/admin/questions/ai/test-connection",
        headers=admin_hdrs,
        json={"provider": "grok", "model": "grok-4.7", "api_key": "xai-FrontendTestKey99"},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["connected"] is True
    assert resp.json()["saved_key_verified"] is False
    assert captured["headers"]["Authorization"] == "Bearer xai-FrontendTestKey99"


def test_grok_question_generation_via_responses_api(monkeypatch):
    admin_hdrs = _admin_headers()
    captured = {}

    sample_json = {
        "questions": [
            {
                "course_name": "Python Programming",
                "topic": "Variables",
                "difficulty": "easy",
                "question_type": "mcq",
                "question_text": "What is type(10)?",
                "code_snippet": None,
                "marks": 2.0,
                "options": ["int", "str", "float", "bool"],
                "correct_answer": "int",
                "explanation": "10 is an integer literal.",
                "starter_code": None,
                "public_test_cases": [],
                "hidden_test_cases": [],
            }
        ]
    }

    class _DummyResp:
        status_code = 200

        def raise_for_status(self):
            return None

        def json(self):
            return {"output_text": json.dumps(sample_json)}

    class _DummyClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, json=None, headers=None):
            captured["url"] = url
            captured["json"] = json
            return _DummyResp()

    _upload_ai_key(admin_hdrs, provider="grok", model="grok-4.7", api_key="xai-secret-grok-key-12345")
    monkeypatch.setattr("app.ai.question_generator.httpx.Client", _DummyClient)

    resp = client.post(
        "/api/v1/admin/questions/ai/generate",
        headers=admin_hdrs,
        json={
            "course_name": "Python Programming",
            "completed_topics": ["Variables"],
            "difficulty": "easy",
            "mcq_count": 1,
            "output_count": 0,
            "debugging_count": 0,
            "coding_count": 0,
            "total_marks": 2,
        },
    )
    assert resp.status_code == 200, resp.text
    assert len(resp.json()["questions"]) == 1
    assert captured["url"] == "https://api.x.ai/v1/responses"
    assert captured["json"]["text"] == {"format": {"type": "json_object"}}


def test_grok_exponential_backoff_retries_transient_503_and_succeeds(monkeypatch):
    admin_hdrs = _admin_headers()
    calls = {"count": 0}
    sleep_delays = []

    class _DummyResp:
        def __init__(self, status_code, body):
            self.status_code = status_code
            self._body = body
            self.text = json.dumps(body)

        def raise_for_status(self):
            if self.status_code >= 400:
                req = httpx.Request("POST", "https://api.x.ai/v1/responses")
                resp = httpx.Response(self.status_code, request=req, text=self.text)
                raise httpx.HTTPStatusError("upstream error", request=req, response=resp)

        def json(self):
            return self._body

    class _DummyClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, json=None, headers=None):
            calls["count"] += 1
            if calls["count"] < 3:
                return _DummyResp(503, {"error": "Temporarily unavailable"})
            return _DummyResp(200, {"output_text": "OK"})

    _upload_ai_key(admin_hdrs, provider="grok", model="grok-4.7", api_key="xai-secret-grok-key-12345")
    monkeypatch.setattr("app.ai.question_generator.httpx.Client", _DummyClient)
    monkeypatch.setattr("app.ai.question_generator.time.sleep", lambda d: sleep_delays.append(d))

    resp = client.post("/api/v1/admin/questions/ai/test-connection", headers=admin_hdrs)
    assert resp.status_code == 200, resp.text
    assert calls["count"] == 3
    assert len(sleep_delays) == 2
    assert all(d > 0 for d in sleep_delays)


@pytest.mark.parametrize(
    "status_code,expected_fragment",
    [
        (400, "Bad request"),
        (401, "Authentication failed"),
        (403, "Permission denied"),
        (404, "not found"),
        (429, "Rate limit"),
        (500, "internal server error"),
        (502, "Bad gateway"),
        (503, "temporarily unavailable"),
        (504, "gateway timeout"),
    ],
)
def test_grok_error_status_mapping_and_no_key_leak(monkeypatch, status_code, expected_fragment):
    admin_hdrs = _admin_headers()
    secret_key = "xai-SecretKeyNeverExpose999"

    class _DummyClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, json=None, headers=None):
            req = httpx.Request("POST", url)
            resp = httpx.Response(status_code, request=req, text=f"Upstream error Bearer {secret_key}")
            raise httpx.HTTPStatusError("upstream error", request=req, response=resp)

    _upload_ai_key(admin_hdrs, provider="grok", model="grok-4.7", api_key=secret_key)
    monkeypatch.setattr("app.ai.question_generator.httpx.Client", _DummyClient)
    monkeypatch.setattr("app.ai.question_generator.time.sleep", lambda _d: None)

    resp = client.post("/api/v1/admin/questions/ai/test-connection", headers=admin_hdrs)
    assert resp.status_code == status_code
    detail = resp.json()["detail"]
    assert expected_fragment.lower() in detail.lower()
    assert secret_key not in detail


def test_missing_and_cleared_api_key_returns_503():
    admin_hdrs = _admin_headers()
    cleared = _clear_ai_key(admin_hdrs)
    assert cleared["integrations_status"]["ai_api_key_present"] is False
    assert cleared["integrations_status"]["ai_connection_verified"] is False

    resp = client.post("/api/v1/admin/questions/ai/test-connection", headers=admin_hdrs)
    assert resp.status_code == 503
    assert "No API key is configured" in resp.json()["detail"]


def test_gemini_and_openrouter_providers_supported(monkeypatch):
    admin_hdrs = _admin_headers()

    class _DummyResp:
        status_code = 200

        def raise_for_status(self):
            return None

        def json(self):
            return {"choices": [{"message": {"content": "OK"}}]}

    class _DummyHttpxClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, json=None, headers=None):
            return _DummyResp()

    monkeypatch.setattr("app.ai.question_generator.httpx.Client", _DummyHttpxClient)
    resp_or = client.post(
        "/api/v1/admin/questions/ai/test-connection",
        headers=admin_hdrs,
        json={"provider": "openrouter", "model": "openai/gpt-4o-mini", "api_key": "sk-or-v1-dummy"},
    )
    assert resp_or.status_code == 200
    assert resp_or.json()["provider"] == "openrouter"

    monkeypatch.setattr("app.ai.question_generator._call_gemini_interactions", lambda *_a, **_kw: "OK")
    resp_gem = client.post(
        "/api/v1/admin/questions/ai/test-connection",
        headers=admin_hdrs,
        json={"provider": "gemini", "model": "gemini-2.5-flash", "api_key": "AIzaDummyGeminiKey123"},
    )
    assert resp_gem.status_code == 200
    assert resp_gem.json()["provider"] == "gemini"


@pytest.mark.parametrize(
    "provider,model,mock_json",
    [
        ("groq", "llama-3.3-70b-versatile", {"choices": [{"message": {"content": "OK"}}]}),
        ("groq", "openai/gpt-oss-20b", {"choices": [{"message": {"content": "OK"}}]}),
        ("openai", "gpt-4o-mini", {"choices": [{"message": {"content": "OK"}}]}),
        ("openai_compatible", "llama-3.3-70b", {"choices": [{"message": {"content": "OK"}}]}),
        ("anthropic", "claude-3-5-haiku-latest", {"content": [{"text": "OK"}]}),
    ],
)
def test_other_providers_preserved_with_uploaded_key(monkeypatch, provider, model, mock_json):
    admin_hdrs = _admin_headers()

    class _DummyResp:
        status_code = 200

        def raise_for_status(self):
            return None

        def json(self):
            return mock_json

    class _DummyHttpxClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, json=None, headers=None):
            return _DummyResp()

    _upload_ai_key(admin_hdrs, provider=provider, model=model, api_key="test-other-key")
    monkeypatch.setattr("app.ai.question_generator.httpx.Client", _DummyHttpxClient)

    resp = client.post("/api/v1/admin/questions/ai/test-connection", headers=admin_hdrs)
    assert resp.status_code == 200, resp.text
    res = resp.json()
    assert res["ok"] is True
    assert res["provider"] == provider
    assert res["reply"] == "OK"


def test_groq_json_validate_failed_retries_without_response_format(monkeypatch):
    admin_hdrs = _admin_headers()
    payloads_seen = []

    sample_json = {
        "questions": [
            {
                "course_name": "Python Programming",
                "topic": "Variables",
                "difficulty": "easy",
                "question_type": "mcq",
                "question_text": "Which is an int?",
                "code_snippet": None,
                "marks": 2.0,
                "options": ["1", "'1'", "1.0", "True"],
                "correct_answer": "1",
                "explanation": "1 is an int.",
                "starter_code": None,
                "public_test_cases": [],
                "hidden_test_cases": [],
            }
        ]
    }

    class _DummyResp:
        def __init__(self, status_code, data):
            self.status_code = status_code
            self._data = data
            self.text = json.dumps(data)

        def raise_for_status(self):
            if self.status_code >= 400:
                req = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
                raise httpx.HTTPStatusError("err", request=req, response=self)

        def json(self):
            return self._data

    class _DummyClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, json=None, headers=None):
            payloads_seen.append(dict(json))
            if "response_format" in json:
                return _DummyResp(400, {"error": {"code": "json_validate_failed", "failed_generation": ""}})
            return _DummyResp(200, {"choices": [{"message": {"content": f"```json\n{json_module.dumps(sample_json)}\n```"}}]})

    import json as json_module

    _upload_ai_key(admin_hdrs, provider="groq", model="openai/gpt-oss-20b", api_key="gsk_test_key")
    monkeypatch.setattr("app.ai.question_generator.httpx.Client", _DummyClient)

    resp = client.post(
        "/api/v1/admin/questions/ai/generate",
        headers=admin_hdrs,
        json={
            "course_name": "Python Programming",
            "completed_topics": ["Variables"],
            "difficulty": "easy",
            "mcq_count": 1,
            "output_count": 0,
            "debugging_count": 0,
            "coding_count": 0,
            "total_marks": 2,
        },
    )
    assert resp.status_code == 200, resp.text
    assert len(resp.json()["questions"]) == 1
    assert len(payloads_seen) == 2
    assert "response_format" in payloads_seen[0]
    assert payloads_seen[0]["reasoning_effort"] == "low"
    assert "response_format" not in payloads_seen[1]


def test_ai_question_validator_normalizes_null_options_on_coding_questions():
    from app.ai.question_generator import validate_generated_questions

    raw = {
        "questions": [
            {
                "course_name": "Python Programming",
                "topic": "Functions",
                "difficulty": "Medium",
                "question_type": "Coding",
                "question_text": "Write a function to square a number.",
                "code_snippet": None,
                "marks": 5,
                "options": None,
                "correct_answer": None,
                "explanation": "Return n * n",
                "starter_code": "n = int(input())\n",
                "public_test_cases": [{"input": None, "expected_output": 25, "weight": None}],
                "hidden_test_cases": None,
            }
        ]
    }
    validated = validate_generated_questions(raw)
    assert len(validated) == 1
    assert validated[0].question_type == "coding"
    assert validated[0].options == []
    assert validated[0].hidden_test_cases == []
    assert validated[0].public_test_cases[0].input == ""
    assert validated[0].public_test_cases[0].expected_output == "25"
    assert validated[0].public_test_cases[0].weight == 1.0
