"""Settings. API keys live in the macOS Keychain; everything else is in SQLite."""
import os

import db

SERVICE = "JobLark"
OLD_SERVICES = ("Hirelark", "QuickJob")      # the app's earlier names
SECRET_NAMES = ["GROQ_API_KEY", "GEMINI_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY",
                "SERPER_API_KEY", "ADZUNA_APP_ID", "ADZUNA_APP_KEY"]
DEFAULTS = {
    "provider": "auto",                 # auto | ollama | groq | gemini | openai | anthropic
    "models": {},                       # provider -> model name; blank picks one
    "ollama_url": "http://127.0.0.1:11434",
    "linkedin_assist": False,
    "hide_recruiters": True,            # recruitment agencies rarely name the employer
    "hidden_companies": [],
    "max_age_days": 45,
}
BRIEF_DEFAULTS = {"must_have": "", "avoid": "", "target": 10, "prepare": 3, "daily": False}
PROFILE_FIELDS = ["first_name", "last_name", "email", "phone", "city", "country",
                  "linkedin", "github", "website"]
_session_secrets = {}


class KeychainError(RuntimeError):
    pass


def get_secret(name):
    if os.environ.get(name):
        return os.environ[name]
    if name in _session_secrets:
        return _session_secrets[name]
    try:
        import keyring
        value = next((v for v in (keyring.get_password(sv, name) for sv in (SERVICE, *OLD_SERVICES)) if v), "")
    except Exception:
        return ""
    _session_secrets[name] = value
    return value


def set_secret(name, value):
    if name not in SECRET_NAMES:
        raise ValueError("Unknown key name")
    value = (value or "").strip()
    try:
        import keyring
        if value:
            keyring.set_password(SERVICE, name, value)
        for service in OLD_SERVICES if value else (SERVICE, *OLD_SERVICES):
            if keyring.get_password(service, name):
                keyring.delete_password(service, name)
    except Exception as e:
        raise KeychainError(f"Could not save to Keychain: {e}") from e
    _session_secrets[name] = value


def get():
    return {**DEFAULTS, **(db.get_kv("settings") or {})}


def update(values):
    merged = {**get(), **{k: v for k, v in values.items() if k in DEFAULTS}}
    db.set_kv("settings", merged)
    return merged


def get_profile():
    saved = db.get_kv("profile") or {}
    return {k: saved.get(k, "") for k in PROFILE_FIELDS}


def set_profile(values):
    db.set_kv("profile", {k: str(values.get(k) or "").strip() for k in PROFILE_FIELDS})
    return get_profile()


def seed_profile(resume):
    """Fill blanks from the parsed resume. Never replaces what the user typed."""
    current = get_profile()
    names = (resume.get("name") or "").split()
    found = {
        "first_name": names[0].title() if names else "",
        "last_name": " ".join(names[1:]).title() if len(names) > 1 else "",
        "email": resume.get("email"), "phone": resume.get("phone"),
        "city": (resume.get("location") or "").split(",")[0], "linkedin": resume.get("linkedin"),
    }
    return set_profile({k: current[k] or found.get(k) or "" for k in PROFILE_FIELDS})


def get_brief():
    return {**BRIEF_DEFAULTS, **(db.get_kv("brief") or {})}


def set_brief(values):
    brief = {**get_brief(), **{k: v for k, v in values.items() if k in BRIEF_DEFAULTS}}
    brief["target"] = max(3, min(int(brief["target"]), 25))
    brief["prepare"] = max(0, min(int(brief["prepare"]), 5))
    brief["daily"] = bool(brief["daily"])
    for k in ("must_have", "avoid"):
        brief[k] = str(brief[k])[:600]
    db.set_kv("brief", brief)
    return brief
