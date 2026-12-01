from __future__ import annotations

from contextlib import contextmanager

from backend.services import llm


class _Resp:
    def __init__(self, status_code: int = 200, data=None, lines=None, text: str = ""):
        self.status_code = status_code
        self._data = data or {}
        self._lines = lines or []
        self.text = text

    def json(self):
        return self._data

    def iter_lines(self):
        return iter(self._lines)

    def read(self):
        return self.text.encode()


def test_provider_and_url_auto_adaptation():
    assert llm.resolve_provider("auto", "https://generativelanguage.googleapis.com", "") == "gemini"
    assert llm.resolve_provider("auto", "", "gemini-2.5-flash") == "gemini"
    assert llm.resolve_provider("auto", "http://127.0.0.1:11434/v1", "qwen2.5:14b") == "ollama"
    assert llm.resolve_provider("auto", "https://api.deepseek.com/v1", "deepseek-chat") == "openai"

    assert (
        llm.normalize_base_url("gemini", "")
        == "https://generativelanguage.googleapis.com/v1beta/openai"
    )
    assert (
        llm.normalize_base_url("gemini", "https://generativelanguage.googleapis.com")
        == "https://generativelanguage.googleapis.com/v1beta/openai"
    )
    assert (
        llm.normalize_base_url("gemini", "https://generativelanguage.googleapis.com/v1beta")
        == "https://generativelanguage.googleapis.com/v1beta/openai"
    )
    assert (
        llm.normalize_base_url("gemini", "https://proxy.example.com/v1")
        == "https://proxy.example.com/v1"
    )
    assert llm.normalize_base_url("ollama", "http://127.0.0.1:11434") == "http://127.0.0.1:11434/v1"
    assert llm.normalize_model("gemini", "models/gemini-2.5-flash") == "gemini-2.5-flash"
    assert llm.normalize_model("gemini", "Gemini 4 Neon") == "gemini-4-neon"


def test_gemini_chat_and_stream_send_bearer_and_redact_errors(monkeypatch):
    seen: list[tuple[str, dict, dict | None]] = []

    def fake_post(url, json, timeout, headers=None):  # noqa: A002
        seen.append((url, json, headers))
        return _Resp(data={"choices": [{"message": {"role": "assistant", "content": "ok"}}]})

    @contextmanager
    def fake_stream(method, url, json, timeout, headers=None):  # noqa: A002
        seen.append((url, json, headers))
        yield _Resp(
            lines=[
                'data: {"choices": []}',
                'data: {"choices": [{"delta": {"content": "hello"}}]}',
                "data: [DONE]",
            ]
        )

    monkeypatch.setattr(llm.httpx, "post", fake_post)
    monkeypatch.setattr(llm.httpx, "stream", fake_stream)

    cfg = llm.build_config(
        enabled=True,
        provider="gemini",
        base_url="https://generativelanguage.googleapis.com/v1beta",
        model="models/gemini-2.5-flash",
        timeout=30,
        api_key="AIzaSecretKey123456",
    )
    msg = llm.chat([{"role": "user", "content": "hi"}], cfg_override=cfg)
    assert msg["content"] == "ok"
    chunks = list(llm.stream_chat([{"role": "user", "content": "hi"}], cfg_override=cfg))
    assert chunks == ["hello"]

    assert len(seen) == 2
    for url, payload, headers in seen:
        assert url == "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
        assert payload["model"] == "gemini-2.5-flash"
        assert headers == {"Authorization": "Bearer AIzaSecretKey123456"}

    def fail_post(url, json, timeout, headers=None):  # noqa: A002
        return _Resp(status_code=401, text="bad key AIzaSecretKey123456")

    monkeypatch.setattr(llm.httpx, "post", fail_post)
    try:
        llm.chat([{"role": "user", "content": "hi"}], retries=0, cfg_override=cfg)
    except llm.LlmError as err:
        assert "AIzaSecretKey123456" not in str(err)
        assert "***" in str(err)
    else:
        raise AssertionError("Expected LlmError")


def test_admin_llm_settings_crud_and_provider_key_isolation(admin, make_user, monkeypatch):
    # Prevent real network model discovery during unit test
    monkeypatch.setattr(llm, "discover_ollama_models", lambda base_url=None: ["qwen2.5:14b"])
    monkeypatch.setattr(
        llm, "discover_gemini_models", lambda base_url=None, api_key=None: ["gemini-2.5-flash"]
    )

    # Non-admin cannot access
    bob_client, _ = make_user("bob")
    assert bob_client.get("/api/admin/llm").status_code == 403

    # Admin reads initial view
    r = admin.get("/api/admin/llm")
    assert r.status_code == 200
    body = r.json()
    assert body["source"] == "env"
    assert "gemini" in body["presets"]
    assert body["presets"]["ollama"]["models"] == ["qwen2.5:14b"]

    # Save Gemini config with API key
    r = admin.put(
        "/api/admin/llm",
        json={
            "enabled": True,
            "provider": "gemini",
            "base_url": "https://generativelanguage.googleapis.com",
            "model": "models/gemini-2.5-flash",
            "timeout": 60,
            "api_key": "AIzaDemoGeminiKey9876",
        },
    )
    assert r.status_code == 200
    saved = r.json()
    assert saved["source"] == "override"
    assert saved["resolved_provider"] == "gemini"
    assert saved["base_url"] == "https://generativelanguage.googleapis.com/v1beta/openai"
    assert saved["model"] == "gemini-2.5-flash"
    assert saved["has_api_key"] is True
    assert saved["api_key_preview"] == "AIza••••9876"
    assert "AIzaDemoGeminiKey9876" not in r.text

    # Switch to Ollama: does NOT send Gemini key to Ollama, and remembers Gemini key separately
    r = admin.put(
        "/api/admin/llm",
        json={
            "enabled": True,
            "provider": "ollama",
            "base_url": "http://127.0.0.1:11434",
            "model": "qwen2.5:14b",
            "timeout": 90,
        },
    )
    assert r.status_code == 200
    ol = r.json()
    assert ol["resolved_provider"] == "ollama"
    assert ol["base_url"] == "http://127.0.0.1:11434/v1"
    assert ol["has_api_key"] is False
    assert llm.config().api_key == ""
    assert ol["presets"]["gemini"]["has_api_key"] is True
    assert ol["presets"]["gemini"]["api_key_preview"] == "AIza••••9876"

    # Test Gemini draft without re-sending API key -> uses remembered Gemini key
    captured: list[dict | None] = []

    def fake_post(url, json, timeout, headers=None):  # noqa: A002
        captured.append(headers)
        return _Resp(
            data={
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": "",
                            "tool_calls": [
                                {
                                    "id": "1",
                                    "type": "function",
                                    "function": {"name": "ping", "arguments": '{"x":"1"}'},
                                }
                            ],
                        }
                    }
                ]
            }
        )

    monkeypatch.setattr(llm.httpx, "post", fake_post)
    rt = admin.post(
        "/api/admin/llm/test",
        json={
            "enabled": True,
            "provider": "gemini",
            "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
            "model": "gemini-2.5-flash",
            "timeout": 60,
        },
    )
    assert rt.status_code == 200
    tr = rt.json()
    assert tr["reachable"] is True
    assert tr["tool_mode"] == "native"
    assert captured == [{"Authorization": "Bearer AIzaDemoGeminiKey9876"}]

    # Reset back to .env defaults
    rd = admin.delete("/api/admin/llm")
    assert rd.status_code == 200
    assert rd.json()["source"] == "env"
