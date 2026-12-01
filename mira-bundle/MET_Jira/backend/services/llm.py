"""OpenAI-compatible LLM client with Ollama, Gemini, and OpenAI auto-adaptation."""

from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx

from ..config import get_settings
from .locale import current_lang

LOGGER = logging.getLogger(__name__)
PROBE_TTL = 600

OLLAMA_DEFAULT_BASE_URL = "http://127.0.0.1:11434/v1"
OLLAMA_DEFAULT_MODEL = "qwen2.5:14b"
GEMINI_DEFAULT_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai"
GEMINI_DEFAULT_MODEL = "gemini-2.5-flash"
GEMINI_MODELS = (
    "gemini-2.5-flash",
    "gemini-2.5-pro",
    "gemini-2.5-flash-lite",
    "gemini-2.0-flash",
)
VALID_PROVIDERS = ("auto", "ollama", "gemini", "openai")

ENGLISH_REPLY = (
    "The user's interface language is English. Write every natural-language part of your reply "
    "in English, overriding any instruction above to answer in Chinese, even though the "
    "instructions and data are in Chinese. Keep issue keys, people names, JSON keys, tool names "
    "and enum values unchanged."
)


class LlmError(RuntimeError):
    pass


@dataclass(frozen=True)
class LlmConfig:
    enabled: bool
    base_url: str
    model: str
    timeout: int
    provider: str = "auto"
    api_key: str = ""


_override_lock = threading.Lock()


def _override_path() -> Path:
    return get_settings().data_dir / "llm_settings.json"


def resolve_provider(provider: str | None, base_url: str | None, model: str | None) -> str:
    """Determine effective provider ('ollama' | 'gemini' | 'openai') from config hints."""
    raw = (provider or "auto").strip().lower()
    if raw in {"ollama", "gemini", "openai"}:
        return raw
    url = (base_url or "").strip().lower()
    mdl = (model or "").strip().lower()
    if (
        "generativelanguage.googleapis.com" in url
        or mdl.startswith("gemini")
        or mdl.startswith("models/gemini")
    ):
        return "gemini"
    if ":11434" in url or "ollama" in url:
        return "ollama"
    return "openai"


def normalize_base_url(provider: str, base_url: str | None) -> str:
    """Adapt common user-supplied URLs to an OpenAI-compatible base URL."""
    url = (base_url or "").strip().rstrip("/")
    if provider == "gemini":
        if not url:
            return GEMINI_DEFAULT_BASE_URL
        if (
            url.endswith("/chat/completions")
            or url.endswith("/openai")
            or url.endswith("/openai/v1")
        ):
            return url
        parsed = urlparse(url)
        if "generativelanguage.googleapis.com" in (parsed.netloc or "").lower():
            path = (parsed.path or "").rstrip("/")
            if not path:
                return f"{url}/v1beta/openai"
            if path in {"/v1beta", "/v1"}:
                return f"{url}/openai"
        return url
    if provider == "ollama":
        if not url:
            return OLLAMA_DEFAULT_BASE_URL
        if url.endswith("/chat/completions") or url.endswith("/v1"):
            return url
        parsed = urlparse(url)
        if not (parsed.path or "").strip("/"):
            return f"{url}/v1"
        return url
    return url


def normalize_model(provider: str, model: str | None) -> str:
    """Normalize model IDs (e.g. 'models/gemini-2.5-flash' or 'Gemini 4 Neon' -> slug)."""
    mdl = (model or "").strip()
    if provider == "gemini":
        if mdl.startswith("models/"):
            mdl = mdl[len("models/") :]
        if any(ch.isspace() for ch in mdl) or any(ch.isupper() for ch in mdl):
            mdl = re.sub(r"\s+", "-", mdl).lower()
        return mdl or GEMINI_DEFAULT_MODEL
    if provider == "ollama":
        return mdl or OLLAMA_DEFAULT_MODEL
    return mdl


def mask_api_key(api_key: str | None) -> str:
    key = (api_key or "").strip()
    if not key:
        return ""
    if len(key) <= 8:
        return "••••"
    return f"{key[:4]}••••{key[-4:]}"


def load_override() -> dict[str, Any] | None:
    path = _override_path()
    with _override_lock:
        if not path.is_file():
            return None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            LOGGER.warning("Ignoring invalid llm_settings.json at %s", path)
            return None
        return data if isinstance(data, dict) else None


def invalidate_probe_cache() -> None:
    with _probe_lock:
        _probe_cache.clear()


def _env_defaults() -> dict[str, Any]:
    s = get_settings()
    return {
        "enabled": s.llm_enabled,
        "provider": s.llm_provider if s.llm_provider in VALID_PROVIDERS else "auto",
        "base_url": s.llm_base_url,
        "model": s.llm_model,
        "api_key": s.llm_api_key,
        "timeout": s.llm_timeout,
    }


def build_config(
    *,
    enabled: bool,
    provider: str | None,
    base_url: str | None,
    model: str | None,
    timeout: int,
    api_key: str | None = "",
) -> LlmConfig:
    resolved = resolve_provider(provider, base_url, model)
    norm_url = normalize_base_url(resolved, base_url)
    norm_model = normalize_model(resolved, model)
    clean_timeout = max(5, min(600, int(timeout)))
    clean_key = (api_key or "").strip()
    return LlmConfig(
        enabled=bool(enabled) and bool(norm_url),
        base_url=norm_url,
        model=norm_model,
        timeout=clean_timeout,
        provider=resolved,
        api_key=clean_key,
    )


def _stored_key_for(data: dict[str, Any], resolved: str) -> str:
    keys = data.get("provider_keys")
    if isinstance(keys, dict) and resolved in keys:
        return str(keys.get(resolved) or "").strip()
    saved_resolved = resolve_provider(
        str(data.get("provider") or "auto"),
        str(data.get("base_url") or ""),
        str(data.get("model") or ""),
    )
    if saved_resolved == resolved:
        return str(data.get("api_key") or "").strip()
    return ""


def stored_api_key_for(provider: str | None, base_url: str | None, model: str | None) -> str:
    resolved = resolve_provider(provider, base_url, model)
    override = load_override()
    if override is not None:
        key = _stored_key_for(override, resolved)
        if key:
            return key
    defaults = _env_defaults()
    return _stored_key_for(defaults, resolved)


def config() -> LlmConfig:
    defaults = _env_defaults()
    override = load_override() or {}
    merged = {**defaults, **override}
    raw_provider = str(merged.get("provider") or "auto")
    base_url = str(merged.get("base_url") or "")
    model = str(merged.get("model") or "")
    resolved = resolve_provider(raw_provider, base_url, model)
    api_key = (
        _stored_key_for(override, resolved)
        if override
        else _stored_key_for(defaults, resolved)
    )
    if not api_key and not override:
        api_key = str(defaults.get("api_key") or "")
    return build_config(
        enabled=bool(merged.get("enabled", True)),
        provider=raw_provider,
        base_url=base_url,
        model=model,
        timeout=int(merged.get("timeout") or 90),
        api_key=api_key,
    )


def save_override(
    *,
    enabled: bool,
    provider: str,
    base_url: str,
    model: str,
    timeout: int,
    api_key: str | None = None,
    clear_api_key: bool = False,
) -> dict[str, Any]:
    raw_provider = (provider or "auto").strip().lower()
    if raw_provider not in VALID_PROVIDERS:
        raise ValueError("不支持的模型提供方")
    existing = load_override() or {}
    defaults = _env_defaults()

    resolved = resolve_provider(raw_provider, base_url, model)
    norm_url = normalize_base_url(resolved, base_url)
    norm_model = normalize_model(resolved, model)
    if enabled and not norm_url:
        raise ValueError("请填写接口地址（Base URL）")
    if enabled and not norm_model:
        raise ValueError("请填写模型名称")

    provider_keys = dict(existing.get("provider_keys") or {})
    if not provider_keys and existing.get("api_key"):
        prev_resolved = resolve_provider(
            str(existing.get("provider") or "auto"),
            str(existing.get("base_url") or ""),
            str(existing.get("model") or ""),
        )
        provider_keys[prev_resolved] = str(existing.get("api_key") or "")

    if clear_api_key:
        stored_key = ""
    elif api_key is not None and api_key.strip():
        stored_key = api_key.strip()
    else:
        stored_key = _stored_key_for(existing, resolved) or _stored_key_for(defaults, resolved)
    provider_keys[resolved] = stored_key

    provider_profiles = dict(existing.get("provider_profiles") or {})
    provider_profiles[resolved] = {"base_url": norm_url, "model": norm_model}

    payload = {
        "enabled": bool(enabled),
        "provider": raw_provider,
        "base_url": norm_url,
        "model": norm_model,
        "timeout": max(5, min(600, int(timeout))),
        "api_key": stored_key,
        "provider_keys": provider_keys,
        "provider_profiles": provider_profiles,
    }
    path = _override_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    with _override_lock:
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        os.replace(tmp, path)
    invalidate_probe_cache()
    return settings_view()


def clear_override() -> dict[str, Any]:
    path = _override_path()
    with _override_lock:
        if path.is_file():
            path.unlink()
    invalidate_probe_cache()
    return settings_view()


def discover_ollama_models(base_url: str | None = None) -> list[str]:
    """Query local Ollama /api/tags best-effort so the UI can list installed models."""
    candidate = (base_url or OLLAMA_DEFAULT_BASE_URL).strip().rstrip("/")
    parsed = urlparse(candidate)
    if not parsed.scheme or not parsed.netloc:
        root = "http://127.0.0.1:11434"
    elif "generativelanguage.googleapis.com" in parsed.netloc.lower():
        root = "http://127.0.0.1:11434"
    else:
        root = f"{parsed.scheme}://{parsed.netloc}"
    try:
        resp = httpx.get(f"{root}/api/tags", timeout=1.5)
        if resp.status_code != 200:
            return []
        models = resp.json().get("models") or []
        return [str(m.get("name")) for m in models if isinstance(m, dict) and m.get("name")]
    except (httpx.HTTPError, ValueError, TypeError):
        return []


_GEMINI_SKIP_PARTS = (
    "tts",
    "image",
    "embedding",
    "audio",
    "transcribe",
    "live",
    "nano-banana",
    "computer-use",
    "robotics",
    "decision",
)


def discover_gemini_models(base_url: str | None, api_key: str | None) -> list[str]:
    """Query Gemini OpenAI-compatible /models best-effort when an API key is configured."""
    key = (api_key or "").strip()
    if not key:
        return []
    base = normalize_base_url("gemini", base_url).rstrip("/")
    if base.endswith("/chat/completions"):
        base = base[: -len("/chat/completions")]
    try:
        resp = httpx.get(
            f"{base}/models",
            headers={"Authorization": f"Bearer {key}"},
            timeout=2.5,
        )
        if resp.status_code != 200:
            return []
        rows = resp.json().get("data") or []
        found: list[str] = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            mid = str(row.get("id") or "").removeprefix("models/").strip()
            low = mid.lower()
            if not low.startswith("gemini"):
                continue
            if any(part in low for part in _GEMINI_SKIP_PARTS):
                continue
            if mid not in found:
                found.append(mid)
        # Put recommended/newer chat models first, capped for clean UI chips.
        priority = [m for m in found if m.startswith("gemini-4-")]
        priority += [
            m
            for m in ("gemini-2.5-flash", "gemini-2.5-pro", "gemini-2.5-flash-lite")
            if m in found
        ]
        rest = [m for m in found if m not in priority]
        return (priority + rest)[:12]
    except (httpx.HTTPError, ValueError, TypeError):
        return []


def settings_view(*, include_ollama_models: bool = True) -> dict[str, Any]:
    defaults = _env_defaults()
    override = load_override()
    source = "override" if override is not None else "env"
    merged = {**defaults, **(override or {})}
    raw_provider = str(merged.get("provider") or "auto").lower()
    if raw_provider not in VALID_PROVIDERS:
        raw_provider = "auto"
    cfg = config()
    ollama_models = (
        discover_ollama_models(
            cfg.base_url if cfg.provider == "ollama" else OLLAMA_DEFAULT_BASE_URL
        )
        if include_ollama_models
        else []
    )
    gemini_key = stored_api_key_for("gemini", GEMINI_DEFAULT_BASE_URL, GEMINI_DEFAULT_MODEL)
    gemini_saved_url = (
        (override or {}).get("provider_profiles", {}).get("gemini", {}).get("base_url")
        if isinstance((override or {}).get("provider_profiles"), dict)
        else None
    )
    gemini_models = (
        discover_gemini_models(gemini_saved_url or GEMINI_DEFAULT_BASE_URL, gemini_key)
        if include_ollama_models and gemini_key
        else []
    )
    saved_profiles = (override or {}).get("provider_profiles") or {}

    def _preset(
        name: str, default_url: str, default_model: str, models: list[str]
    ) -> dict[str, Any]:
        prof = saved_profiles.get(name) if isinstance(saved_profiles, dict) else None
        key = stored_api_key_for(name, default_url, default_model)
        return {
            "base_url": (prof or {}).get("base_url") or default_url,
            "model": (prof or {}).get("model") or default_model,
            "models": models,
            "has_api_key": bool(key),
            "api_key_preview": mask_api_key(key),
        }

    default_env_resolved = resolve_provider(
        defaults["provider"], defaults["base_url"], defaults["model"]
    )
    ollama_default_url = (
        defaults["base_url"] if default_env_resolved == "ollama" else OLLAMA_DEFAULT_BASE_URL
    )
    ollama_default_model = (
        defaults["model"]
        if default_env_resolved == "ollama" and defaults["model"]
        else (ollama_models[0] if ollama_models else OLLAMA_DEFAULT_MODEL)
    )
    openai_default_url = (
        defaults["base_url"] if default_env_resolved == "openai" else ""
    )
    openai_default_model = (
        defaults["model"] if default_env_resolved == "openai" else ""
    )

    return {
        "enabled": bool(merged.get("enabled", True)),
        "provider": raw_provider,
        "resolved_provider": cfg.provider,
        "base_url": cfg.base_url,
        "model": cfg.model,
        "timeout": cfg.timeout,
        "has_api_key": bool(cfg.api_key),
        "api_key_preview": mask_api_key(cfg.api_key),
        "source": source,
        "ollama_models": ollama_models,
        "presets": {
            "ollama": _preset(
                "ollama",
                ollama_default_url,
                ollama_default_model,
                ollama_models or [OLLAMA_DEFAULT_MODEL, "qwen2.5:7b", "qwen3:8b"],
            ),
            "gemini": _preset(
                "gemini",
                GEMINI_DEFAULT_BASE_URL,
                GEMINI_DEFAULT_MODEL,
                gemini_models or list(GEMINI_MODELS),
            ),
            "openai": _preset(
                "openai",
                openai_default_url,
                openai_default_model,
                [],
            ),
        },
    }


def _url(base: str) -> str:
    return base if base.endswith("/chat/completions") else f"{base}/chat/completions"


def _headers(cfg: LlmConfig) -> dict[str, str]:
    if cfg.api_key:
        return {"Authorization": f"Bearer {cfg.api_key}"}
    return {}


def _sanitize_error(text: str, api_key: str) -> str:
    cleaned = text[:300]
    if api_key:
        cleaned = cleaned.replace(api_key, "***")
    return cleaned


def localize(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Ask for English replies when the request came from the English UI.

    Merged into the leading system message: some chat templates reject system messages
    mid-conversation.
    """
    if current_lang() != "en":
        return messages
    if messages and messages[0].get("role") == "system":
        first = {
            **messages[0],
            "content": f"{messages[0].get('content') or ''}\n\n{ENGLISH_REPLY}",
        }
        return [first, *messages[1:]]
    return [{"role": "system", "content": ENGLISH_REPLY}, *messages]


def chat(
    messages: list[dict[str, Any]],
    *,
    tools: list[dict[str, Any]] | None = None,
    temperature: float = 0.2,
    max_tokens: int | None = 2048,
    json_mode: bool = False,
    retries: int = 1,
    cfg_override: LlmConfig | None = None,
) -> dict[str, Any]:
    """Return the assistant message dict (content / tool_calls)."""
    cfg = cfg_override or config()
    if not cfg.enabled:
        raise LlmError("LLM 未启用")
    resolved = resolve_provider(cfg.provider, cfg.base_url, cfg.model)
    if resolved == "gemini" and not cfg.api_key:
        raise LlmError("请填写 Gemini API Key")
    payload: dict[str, Any] = {
        "model": normalize_model(resolved, cfg.model),
        "messages": localize(messages),
        "temperature": temperature,
    }
    if max_tokens:
        payload["max_tokens"] = max_tokens
    if tools:
        payload["tools"] = tools
        payload["tool_choice"] = "auto"
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    headers = _headers(cfg)
    req_kwargs: dict[str, Any] = {"headers": headers} if headers else {}
    target_url = _url(normalize_base_url(resolved, cfg.base_url))
    last: Exception | None = None
    for attempt in range(retries + 1):
        try:
            response = httpx.post(target_url, json=payload, timeout=cfg.timeout, **req_kwargs)
            if response.status_code >= 500 and attempt < retries:
                last = LlmError(f"LLM HTTP {response.status_code}")
                time.sleep(0.8)
                continue
            if response.status_code >= 400:
                detail = _sanitize_error(response.text, cfg.api_key)
                raise LlmError(f"LLM HTTP {response.status_code}: {detail}")
            data = response.json()
            return data["choices"][0]["message"]
        except (httpx.HTTPError, KeyError, IndexError, ValueError) as error:
            last = error
            if attempt < retries:
                time.sleep(0.8)
    raise LlmError(f"LLM 请求失败：{_sanitize_error(str(last), cfg.api_key)}")


def stream_chat(
    messages: list[dict[str, Any]],
    *,
    temperature: float = 0.3,
    max_tokens: int | None = 3000,
    localized: bool = True,
    cfg_override: LlmConfig | None = None,
) -> Iterator[str]:
    """``localized=False`` keeps the reply in the source text's language (for rewriting)."""
    cfg = cfg_override or config()
    if not cfg.enabled:
        raise LlmError("LLM 未启用")
    resolved = resolve_provider(cfg.provider, cfg.base_url, cfg.model)
    if resolved == "gemini" and not cfg.api_key:
        raise LlmError("请填写 Gemini API Key")
    payload: dict[str, Any] = {
        "model": normalize_model(resolved, cfg.model),
        "messages": localize(messages) if localized else messages,
        "temperature": temperature,
        "stream": True,
    }
    if max_tokens:
        payload["max_tokens"] = max_tokens
    headers = _headers(cfg)
    req_kwargs: dict[str, Any] = {"headers": headers} if headers else {}
    target_url = _url(normalize_base_url(resolved, cfg.base_url))
    try:
        with httpx.stream(
            "POST", target_url, json=payload, timeout=cfg.timeout, **req_kwargs
        ) as resp:
            if resp.status_code >= 400:
                resp.read()
                detail = _sanitize_error(resp.text, cfg.api_key)
                raise LlmError(f"LLM HTTP {resp.status_code}: {detail}")
            for line in resp.iter_lines():
                if not line.startswith("data:"):
                    continue
                chunk = line[5:].strip()
                if chunk == "[DONE]":
                    break
                try:
                    choices = json.loads(chunk).get("choices") or []
                    delta = (choices[0].get("delta") or {}) if choices else {}
                except (ValueError, KeyError, IndexError, AttributeError):
                    continue
                text = delta.get("content")
                if text:
                    yield text
    except httpx.HTTPError as error:
        raise LlmError(f"LLM 请求失败：{_sanitize_error(str(error), cfg.api_key)}") from error


_probe_lock = threading.Lock()
_probe_cache: dict[str, Any] = {}


def _probe_config(cfg: LlmConfig) -> dict[str, Any]:
    resolved = resolve_provider(cfg.provider, cfg.base_url, cfg.model)
    if not cfg.enabled:
        return {
            "enabled": False,
            "reachable": False,
            "tool_mode": "json",
            "provider": resolved,
            "model": cfg.model,
            "base_url": cfg.base_url,
        }
    result: dict[str, Any] = {
        "enabled": True,
        "reachable": False,
        "tool_mode": "json",
        "provider": resolved,
        "model": normalize_model(resolved, cfg.model),
        "base_url": normalize_base_url(resolved, cfg.base_url),
    }
    tool = {
        "type": "function",
        "function": {
            "name": "ping",
            "description": "Return pong",
            "parameters": {
                "type": "object",
                "properties": {"x": {"type": "string"}},
                "required": ["x"],
            },
        },
    }
    started = time.perf_counter()
    # Gemini 2.5 reasoning models may use thinking tokens before emitting a tool call.
    probe_tokens = 256 if resolved == "gemini" else 64
    try:
        message = chat(
            [{"role": "user", "content": "调用 ping 工具，参数 x=1"}],
            tools=[tool],
            max_tokens=probe_tokens,
            retries=0,
            cfg_override=cfg,
        )
        result["reachable"] = True
        if message.get("tool_calls"):
            result["tool_mode"] = "native"
    except LlmError as error:
        if "HTTP 4" in str(error) and "HTTP 401" not in str(error) and "HTTP 403" not in str(error):
            try:
                chat(
                    [{"role": "user", "content": "ping"}],
                    max_tokens=32 if resolved == "gemini" else 8,
                    retries=0,
                    cfg_override=cfg,
                )
                result["reachable"] = True
            except LlmError:
                pass
        result["error"] = str(error)[:240]
    result["latency_ms"] = int((time.perf_counter() - started) * 1000)
    return result


def probe(force: bool = False, cfg_override: LlmConfig | None = None) -> dict[str, Any]:
    """Detect reachability and whether native tool calling works (cached for active config)."""
    if cfg_override is not None:
        return _probe_config(cfg_override)
    cfg = config()
    if not cfg.enabled:
        return {
            "enabled": False,
            "reachable": False,
            "tool_mode": "json",
            "provider": resolve_provider(cfg.provider, cfg.base_url, cfg.model),
            "model": cfg.model,
            "base_url": cfg.base_url,
        }
    with _probe_lock:
        cached = _probe_cache.get("result")
        if cached and not force and time.time() - _probe_cache.get("at", 0) < PROBE_TTL:
            return cached
        result = _probe_config(cfg)
        _probe_cache.update(result=result, at=time.time())
        return result


JSON_BLOCK = re.compile(r"```(?:json)?\s*(.*?)```", re.S)


def parse_json(text: str | None) -> Any:
    if not text:
        raise LlmError("LLM 未返回内容")
    candidates = [m.group(1) for m in JSON_BLOCK.finditer(text)] + [text]
    for candidate in candidates:
        candidate = candidate.strip()
        try:
            return json.loads(candidate)
        except ValueError:
            pass
        for opener, closer in (("{", "}"), ("[", "]")):
            start, end = candidate.find(opener), candidate.rfind(closer)
            if start != -1 and end > start:
                try:
                    return json.loads(candidate[start : end + 1])
                except ValueError:
                    continue
    raise LlmError("无法解析 LLM 返回的 JSON")
