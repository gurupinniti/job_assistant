"""One small client for every AI service, over plain HTTP.

'ollama' keeps resume text on this Mac and never falls back to an online service.
'auto' uses whichever online services have a key, in order.
"""
import json
import re

import requests

import app_settings
import db

ORDER = ["groq", "gemini", "openai", "anthropic"]
PROVIDERS = {
    "groq": {"key": "GROQ_API_KEY", "base": "https://api.groq.com/openai/v1",
             "prefer": ["openai/gpt-oss-120b", "openai/gpt-oss-20b"]},
    "gemini": {"key": "GEMINI_API_KEY", "base": "https://generativelanguage.googleapis.com/v1beta/openai",
               "prefer": ["gemini-3.8-flash", "gemini-3.7-flash", "gemini-3.6-flash", "gemini-3.5-flash"]},
    "openai": {"key": "OPENAI_API_KEY", "base": "https://api.openai.com/v1",
               "prefer": ["gpt-6-luna", "gpt-5.6-luna", "gpt-5.4-mini"]},
    "anthropic": {"key": "ANTHROPIC_API_KEY", "base": "https://api.anthropic.com/v1",
                  "prefer": ["claude-haiku-5-5", "claude-sonnet-5-6"]},
}


class LLMError(RuntimeError):
    pass


def _base(provider):
    if provider == "ollama":
        return app_settings.get()["ollama_url"].rstrip("/") + "/v1"
    return PROVIDERS[provider]["base"]


def _headers(provider):
    if provider == "ollama":
        return {}
    key = app_settings.get_secret(PROVIDERS[provider]["key"])
    if provider == "anthropic":
        return {"x-api-key": key, "anthropic-version": "2023-06-01"}
    return {"Authorization": f"Bearer {key}"}


def _check(provider, response):
    if response.ok:
        return response.json()
    try:
        detail = response.json()
        detail = detail[0] if isinstance(detail, list) else detail
        detail = detail.get("error", detail)
        detail = detail.get("message", detail) if isinstance(detail, dict) else detail
    except ValueError:
        detail = response.text
    raise LLMError(f"{provider.title()} returned {response.status_code}: {str(detail)[:200]}")


def active_providers():
    choice = app_settings.get()["provider"]
    if choice == "ollama":
        return ["ollama"]
    names = ORDER if choice == "auto" else [choice]
    return [p for p in names if app_settings.get_secret(PROVIDERS[p]["key"])]


def list_models(provider):
    try:
        data = _check(provider, requests.get(_base(provider) + "/models", headers=_headers(provider), timeout=15))
    except requests.RequestException as e:
        where = "Ollama. Is it running?" if provider == "ollama" else provider.title()
        raise LLMError(f"Could not reach {where}") from e
    return sorted(m["id"].removeprefix("models/") for m in data.get("data") or [])


_resolved = {}


def model_for(provider):
    chosen = (app_settings.get()["models"].get(provider) or "").strip()
    if chosen:
        return chosen
    if provider not in _resolved:
        available = list_models(provider)
        if not available:
            raise LLMError("Ollama has no models yet. In Terminal, run: ollama pull <model name>"
                           if provider == "ollama" else f"{provider.title()} listed no models for this key.")
        preferred = PROVIDERS.get(provider, {}).get("prefer", [])
        pick = next((m for m in preferred if m in available), None)
        if not pick and provider == "ollama":
            pick = next((m for m in available if "embed" not in m), None)
        if not pick:
            raise LLMError(f"Choose a {provider.title()} model in Settings.")
        _resolved[provider] = pick
    return _resolved[provider]


def _call(provider, model, system, user):
    if provider == "anthropic":
        body = {"model": model, "max_tokens": 4096, "system": system,
                "messages": [{"role": "user", "content": user}]}
        data = _check(provider, requests.post(_base(provider) + "/messages", headers=_headers(provider),
                                              json=body, timeout=120))
        return "".join(b.get("text", "") for b in data.get("content", []))
    body = {"model": model, "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    timeout = 600 if provider == "ollama" else 120
    data = _check(provider, requests.post(_base(provider) + "/chat/completions", headers=_headers(provider),
                                          json=body, timeout=timeout))
    return data["choices"][0]["message"].get("content") or ""


def ask(system, user, use_cache=True):
    providers = active_providers()
    if not providers:
        raise LLMError("No AI service is set up. Add a key or choose Ollama in Settings.")
    errors = []
    for provider in providers:
        try:
            model = model_for(provider)
            key = db.cache_key("llm", provider, model, system, user)
            cached = db.cache_get(key) if use_cache else None
            if cached:
                return cached
            text = re.sub(r"<think>.*?</think>", "", _call(provider, model, system, user), flags=re.S).strip()
            if not text:
                raise LLMError(f"{provider.title()} returned an empty answer")
            if use_cache:
                db.cache_set(key, text)
            return text
        except requests.RequestException as e:
            errors.append(f"Could not reach {provider.title()} ({type(e).__name__})")
        except LLMError as e:
            errors.append(str(e))
        except (KeyError, IndexError, ValueError) as e:
            errors.append(f"{provider.title()} sent an unexpected answer ({type(e).__name__})")
    raise LLMError(" | ".join(errors))


def ask_json(system, user):
    raw = ask(system + " Return ONLY valid JSON, with no markdown.", user)
    match = re.search(r"\{.*\}", raw, re.S)
    try:
        return json.loads(match.group(0) if match else raw)
    except ValueError as e:
        raise LLMError("The AI answer was not valid JSON. Please try again.") from e
