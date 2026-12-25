"""Builds the review package for one job: match, suggested wording and a cover letter draft."""
import tailor


def build(session, job):
    bullets = tailor.extract_bullets(session["resume_path"])
    match = tailor.match_job(session["resume"], job)
    changes = tailor.suggest_changes(bullets, session["resume_text"], job, match)
    cover, warnings = tailor.cover_letter(session["resume"], session["resume_text"], job, match)
    view = {**{k: match.get(k) for k in ("match_score", "verdict", "matched_skills", "missing_skills")},
            **changes, "bullets_found": len(bullets), "cover_text": cover, "cover_warnings": warnings}
    return {"view": view, "bullets": bullets}
