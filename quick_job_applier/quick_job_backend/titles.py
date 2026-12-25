"""Job title suggestions from the local taxonomy. The AI is only asked when that finds nothing."""
import json

import llm
from paths import MEMORY_DIR

TAXONOMY = json.loads((MEMORY_DIR / "job_title_taxonomy.json").read_text(encoding="utf-8"))
SYNONYMS = json.loads((MEMORY_DIR / "job_title_synonyms.json").read_text(encoding="utf-8"))


def _synonyms(title):
    for group in SYNONYMS.get("groups", []):
        if any(t.lower() == title.lower() for t in group):
            return [t for t in group if t.lower() != title.lower()]
    return []


def suggest(resume):
    years = int(resume.get("total_experience_years") or 0)
    bracket = "10+" if years >= 10 else "6-9" if years >= 6 else "3-5" if years >= 3 else "0-2"
    recent = [e.get("title", "").strip() for e in (resume.get("experience") or [])[:3] if e.get("title")]
    skills = " ".join(resume.get("skills") or []).lower()
    ranked = []
    for cat in TAXONOMY.get("categories", {}).values():
        hits = sum(s.lower() in skills for s in cat.get("skill_signals", []))
        if hits:
            ranked.append((hits, cat))
    ranked.sort(key=lambda x: -x[0])
    from_skills = []
    for _, cat in ranked[:2]:
        years_map = cat.get("titles_by_years", {})
        from_skills += years_map.get(bracket, years_map.get("3-5", []))
    titles = list(dict.fromkeys(recent + [s for t in recent for s in _synonyms(t)] + from_skills))
    source = "taxonomy"
    if not titles:
        data = llm.ask_json("You suggest realistic job titles for a candidate.",
                            f"Skills: {resume.get('skills')}\nSummary: {resume.get('summary')}\nYears: {years}\n"
                            'Format: {"titles": ["..."]} with up to 8 titles.')
        titles, source = [str(t) for t in data.get("titles", [])], "llm"
    return {"titles": titles[:12], "primary": titles[:4], "seniority": bracket, "source": source, "exp_years": years}
