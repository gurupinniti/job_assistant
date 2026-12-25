"""JobLark API. Listens on this Mac only.

Every request needs the token created at launch, so other websites open in your
browser can't reach it. For development without a token, set JOBLARK_DEV=1.
"""
import hmac
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Dict, List, Optional

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import app_settings
import boards
import db
import llm
import prep
import tailor
import titles as title_suggester
from agent import agent, daily_loop
from apply_engine import engine
from paths import DOCUMENTS_DIR, UPLOADS_DIR
from tools import job_searcher
from tools.job_searcher import COUNTRY_PORTALS, PORTAL_CATALOGUE
from tools.resume_parser import ResumeParser

TOKEN = os.environ.get("JOBLARK_TOKEN") or secrets.token_urlsafe(32)
DEV = os.environ.get("JOBLARK_DEV") == "1"
WEB_DIR = Path(__file__).resolve().parent / "webui"
MAX_UPLOAD = 15 * 1024 * 1024
TRACKER_STATUSES = {"submitted", "not_confirmed", "skipped", "interview", "offer", "rejected"}

DEFAULT_TITLES = sorted([
    "Software Engineer", "Senior Software Engineer", "Full Stack Developer", "Frontend Developer",
    "Backend Developer", "DevOps Engineer", "Data Engineer", "Data Scientist", "Machine Learning Engineer",
    "AI Engineer", "Cloud Architect", "Site Reliability Engineer", "Mobile Developer", "Product Manager",
    "Engineering Manager", "Financial Analyst", "Risk Analyst", "Accountant", "Auditor",
    "Digital Marketing Manager", "Content Strategist", "HR Manager", "Talent Acquisition", "Project Manager",
    "Business Analyst", "Operations Manager", "Sales Manager", "Customer Success Manager", "UX Designer",
    "Nurse", "Pharmacist", "Healthcare Administrator"])


@asynccontextmanager
async def lifespan(_app):
    db.recover_interrupted()
    stop = threading.Event()
    threading.Thread(target=daily_loop, args=(stop,), daemon=True).start()
    yield
    stop.set()
    agent.stop()
    engine.stop()


app = FastAPI(title="JobLark", version="4.0.0", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def guard(request: Request, call_next):
    host = (request.headers.get("host") or "").rsplit(":", 1)[0]
    if host not in ("127.0.0.1", "localhost"):
        return JSONResponse({"detail": "Local use only."}, 403)
    if request.url.path == "/launch":
        if not hmac.compare_digest(request.query_params.get("token", ""), TOKEN):
            return JSONResponse({"detail": "Open JobLark from the app."}, 403)
        response = RedirectResponse("/", 303)
        response.set_cookie("joblark", TOKEN, httponly=True, samesite="strict")
        return response
    if not DEV and not hmac.compare_digest(request.cookies.get("joblark", ""), TOKEN):
        return JSONResponse({"detail": "Open JobLark from the app."}, 403)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


# ── Helpers ─────────────────────────────────────────────────
_session_lock = db.session_lock


def get_session(session_id):
    session = db.load_session(session_id)
    if not session:
        raise HTTPException(404, "Session not found. Please upload your resume again.")
    return session


def edit_session(session_id, **changes):
    with _session_lock:
        session = get_session(session_id)
        session.update(changes)
        db.save_session(session)
        return session


def find_job(session, job_id):
    """Jobs always come from the saved search, so the link applied to is the one listed."""
    job = next((j for j in session.get("jobs", []) if j["id"] == job_id), None)
    if not job:
        raise HTTPException(404, "That job is no longer in this search.")
    return job


def ai(fn, *args):
    try:
        return fn(*args)
    except llm.LLMError as e:
        raise HTTPException(503, str(e)) from e


def portal_list(country):
    names = COUNTRY_PORTALS.get(country.lower().strip(), COUNTRY_PORTALS["default"])
    return sorted(({"name": n, **PORTAL_CATALOGUE.get(n, {})} for n in names), key=lambda p: p.get("tier", 2))


def save_upload(upload):
    data = upload.file.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        raise HTTPException(400, "That PDF is larger than 15 MB.")
    if not data.startswith(b"%PDF"):
        raise HTTPException(400, "Please choose a PDF resume.")
    folder = UPLOADS_DIR / uuid.uuid4().hex[:12]
    folder.mkdir()
    name = re.sub(r"[^\w .()-]", "_", Path(upload.filename or "resume.pdf").name)[:80]
    path = folder / (name if name.lower().endswith(".pdf") else name + ".pdf")
    path.write_bytes(data)
    return path


def parse(path):
    try:
        return ResumeParser().parse(str(path))
    except ValueError as e:
        raise HTTPException(400, str(e)) from e


def pdf(path):
    path = Path(path or "")
    if not path.is_file():
        raise HTTPException(404, "File not found.")
    return FileResponse(path, media_type="application/pdf", content_disposition_type="inline", filename=path.name)


def with_history(jobs, previews=()):
    out = []
    hidden = {job_searcher.company_key(c) for c in app_settings.get()["hidden_companies"]}
    for job in jobs:
        if job_searcher.company_key(job.get("company")) in hidden:
            continue
        earlier = db.find_submitted(job)
        out.append({**job, "applied_on": earlier["submitted"] if earlier else None,
                    "drafted": job["id"] in previews})
    return out


# ── Basics ──────────────────────────────────────────────────
@app.get("/health")
def health():
    return {"status": "ok", "ai_ready": bool(llm.active_providers())}


@app.get("/job-titles")
def job_titles():
    return {"job_titles": DEFAULT_TITLES}


@app.get("/countries")
def countries():
    return {c.title(): portal_list(c) for c in COUNTRY_PORTALS if c != "default"}


# ── Settings ────────────────────────────────────────────────
class SettingsIn(BaseModel):
    settings: Optional[dict] = None
    profile: Optional[dict] = None
    secrets: Optional[Dict[str, str]] = None


@app.get("/settings")
def read_settings():
    return {"settings": app_settings.get(), "profile": app_settings.get_profile(),
            "keys_set": {n: bool(app_settings.get_secret(n)) for n in app_settings.SECRET_NAMES},
            "ai_ready": bool(llm.active_providers())}


@app.put("/settings")
def write_settings(body: SettingsIn):
    if body.settings is not None:
        if body.settings.get("provider", "auto") not in ("auto", "ollama", *llm.ORDER):
            raise HTTPException(400, "Unknown AI service.")
        url = body.settings.get("ollama_url")
        if url and not re.match(r"^http://(127\.0\.0\.1|localhost)(:\d+)?/?$", url):
            raise HTTPException(400, "The Ollama address must be on this Mac, such as http://127.0.0.1:11434.")
        app_settings.update(body.settings)
    if body.profile is not None:
        app_settings.set_profile(body.profile)
    try:
        for name, value in (body.secrets or {}).items():
            app_settings.set_secret(name, value)
    except (app_settings.KeychainError, ValueError) as e:
        raise HTTPException(500, str(e)) from e
    llm._resolved.clear()
    return read_settings()


@app.post("/settings/test-ai")
def test_ai():
    providers = llm.active_providers()
    answer = ai(llm.ask, "Reply with one word.", "Say ready.", False)
    names = [p for p in providers if p in llm._resolved or app_settings.get()["models"].get(p)]
    return {"ok": bool(answer), "using": ", ".join(f"{p}: {llm.model_for(p)}" for p in names[:1])}


@app.get("/settings/models/{provider}")
def models(provider: str):
    if provider != "ollama" and provider not in llm.PROVIDERS:
        raise HTTPException(404, "Unknown AI service.")
    return {"models": ai(llm.list_models, provider)}


# ── Step 1: resume ──────────────────────────────────────────
@app.post("/resume-job-titles")
def resume_job_titles(resume: UploadFile = File(...)):
    path = save_upload(resume)
    try:
        return title_suggester.suggest(parse(path))
    except llm.LLMError:
        return {"titles": DEFAULT_TITLES, "primary": [], "seniority": "", "source": "static"}
    finally:
        shutil.rmtree(path.parent, ignore_errors=True)


@app.post("/upload-resume")
def upload_resume(resume: UploadFile = File(...), job_titles: str = Form(...), country: str = Form(...),
                  selected_portals: str = Form("")):
    titles = [t.strip() for t in job_titles.split(",") if t.strip()]
    path = save_upload(resume)
    data = parse(path)
    raw_text = data.pop("_raw_text", "")
    app_settings.seed_profile(data)
    chosen = [p for p in selected_portals.split(",") if p in PORTAL_CATALOGUE]
    session = {"id": uuid.uuid4().hex, "resume_path": str(path), "resume": data, "resume_text": raw_text,
               "titles": titles, "country": country, "portals": chosen or [p["name"] for p in portal_list(country)],
               "jobs": [], "notes": [], "previews": {}, "documents": {}, "status": "ready"}
    db.save_session(session)
    return session_view(session)


def session_view(s):
    r = s["resume"]
    return {"session_id": s["id"], "candidate": r.get("name"), "skills_found": (r.get("skills") or [])[:12],
            "experience": r.get("total_experience_years"), "country": s["country"], "job_titles": s["titles"],
            "portals": [{"name": n, **PORTAL_CATALOGUE.get(n, {})} for n in s["portals"]],
            "parse_warning": r.get("_parse_error"), "resume_name": Path(s["resume_path"]).name,
            "documents": {k: {"cover": bool(v.get("cover_path")), "changes": v.get("changes", 0)}
                          for k, v in s["documents"].items()}}


@app.get("/sessions/latest")
def latest_session():
    s = db.latest_session()
    if not s or not Path(s["resume_path"]).exists():
        return {"session": None}
    return {"session": session_view(s), "jobs": with_history(s["jobs"], s["previews"]), "notes": s["notes"]}


@app.get("/resume-pdf/{session_id}")
def resume_pdf(session_id: str):
    return pdf(get_session(session_id)["resume_path"])


# ── Step 2: search ──────────────────────────────────────────
class SearchIn(BaseModel):
    session_id: str
    confirmed_portals: List[str]
    confirmed_job_titles: List[str] = []


def _search(session_id):
    s = get_session(session_id)
    try:
        prefs = {k: app_settings.get()[k] for k in ("hide_recruiters", "hidden_companies", "max_age_days")}
        key = db.cache_key("jobs-v4", prefs, sorted(s["titles"]), s["country"].lower(), sorted(s["portals"]),
                           sorted(s["resume"].get("skills") or []))
        result = db.cache_get(key, max_age=6 * 3600)
        if not result:
            result = job_searcher.search(s["resume"], s["titles"], s["country"], s["portals"])
            if result["jobs"] and not result["notes"]:
                db.cache_set(key, result)
        edit_session(session_id, jobs=result["jobs"], notes=result["notes"], status="done")
    except Exception as e:
        edit_session(session_id, status="error", error=f"Search failed: {e}")


@app.post("/search-jobs")
def search_jobs(body: SearchIn):
    if agent.running():
        raise HTTPException(409, "The agent is working. Stop it first.")
    portals = [p for p in body.confirmed_portals if p in PORTAL_CATALOGUE]
    if not portals:
        raise HTTPException(400, "Select at least one portal.")
    s = get_session(body.session_id)
    edit_session(body.session_id, portals=portals, titles=body.confirmed_job_titles or s["titles"],
                 status="searching", jobs=[], notes=[])
    threading.Thread(target=_search, args=(body.session_id,), daemon=True).start()
    return {"status": "searching"}


@app.get("/search-status/{session_id}")
def search_status(session_id: str):
    s = get_session(session_id)
    out = {"status": s["status"]}
    if s["status"] == "done":
        out.update(jobs=with_history(s["jobs"], s["previews"]), notes=s["notes"])
    if s["status"] == "error":
        out["error"] = s.get("error")
    return out


# ── The agent ───────────────────────────────────────────────
class AgentIn(BaseModel):
    session_id: str
    portals: List[str]
    brief: dict = {}


@app.get("/agent")
def agent_status():
    return {"run": agent.snapshot(), "brief": app_settings.get_brief()}


@app.post("/agent/start")
def agent_start(body: AgentIn):
    s = get_session(body.session_id)
    portals = [p for p in body.portals if p in PORTAL_CATALOGUE]
    if not portals:
        raise HTTPException(400, "Select at least one place to search.")
    if not llm.active_providers():
        raise HTTPException(400, "The agent needs an AI service. Add a key or choose Ollama in Settings.")
    if agent.running() or s["status"] == "searching":
        raise HTTPException(409, "A search is already running.")
    try:
        app_settings.set_brief(body.brief)
    except (TypeError, ValueError) as e:
        raise HTTPException(400, "Check the numbers in your instructions.") from e
    edit_session(body.session_id, portals=portals, jobs=[], notes=[])
    agent.start(body.session_id)
    return agent_status()


@app.post("/agent/stop")
def agent_stop():
    agent.stop()
    return {"ok": True}


# ── Companies ───────────────────────────────────────────────
class CompanyIn(BaseModel):
    link: str
    name: str = ""


class HideIn(BaseModel):
    company: str
    hidden: bool = True


@app.get("/companies")
def list_companies():
    status = db.get_kv("board_status") or {"ok": {}, "problems": {}}
    return {"companies": [{**c, "jobs": status["ok"].get(c["name"]), "problem": status["problems"].get(c["name"])}
                          for c in boards.companies()], "hidden": app_settings.get()["hidden_companies"]}


@app.post("/companies")
def add_company(body: CompanyIn):
    try:
        return boards.add(body.link, body.name)
    except boards.BoardError as e:
        text = str(e)
        raise HTTPException(400, text if text[0].isupper() else f"That board {text}.") from e


@app.delete("/companies/{company_id}")
def remove_company(company_id: str):
    boards.remove(company_id)
    return {"ok": True}


@app.post("/companies/hide")
def hide_company(body: HideIn):
    key = job_searcher.company_key(body.company)
    names = [c for c in app_settings.get()["hidden_companies"] if job_searcher.company_key(c) != key]
    app_settings.update({"hidden_companies": names + [body.company] if body.hidden and key else names})
    return {"hidden": app_settings.get()["hidden_companies"]}


# ── Step 3: tailoring ───────────────────────────────────────
class JobRef(BaseModel):
    session_id: str
    job_id: str
    refresh: bool = False


class DocumentsIn(BaseModel):
    session_id: str
    job_id: str
    accepted: List[int] = []
    cover_text: str = ""


@app.post("/preview-resume")
def preview(body: JobRef):
    s = get_session(body.session_id)
    job = find_job(s, body.job_id)
    if not body.refresh and body.job_id in s["previews"]:
        return {**s["previews"][body.job_id]["view"], "saved": s["documents"].get(body.job_id, {}).get("view")}
    package = ai(prep.build, s, job)
    with _session_lock:
        s = get_session(body.session_id)
        s["previews"][body.job_id] = package
        db.save_session(s)
    return {**package["view"], "saved": None}


@app.post("/documents")
def documents(body: DocumentsIn):
    """Build the files for one job from exactly the changes the user approved."""
    s = get_session(body.session_id)
    job, saved = find_job(s, body.job_id), s["previews"].get(body.job_id)
    if not saved:
        raise HTTPException(400, "Open the preview first.")
    offered = {c["id"]: c["updated"] for c in saved["view"]["changes"]}
    accepted = {i: offered[i] for i in body.accepted if i in offered}
    company = re.sub(r"[^\w-]+", "_", job.get("company") or "job").strip("_")[:40] or "job"
    folder = DOCUMENTS_DIR / f"{time.strftime('%Y%m%d_%H%M%S')}_{company}_{body.job_id[:6]}"
    folder.mkdir(parents=True, exist_ok=True)
    resume_path, skipped = s["resume_path"], []
    if accepted:
        out = folder / Path(s["resume_path"]).name
        try:
            skipped = tailor.apply_changes(s["resume_path"], saved["bullets"], accepted, out)
        except RuntimeError as e:
            raise HTTPException(500, str(e)) from e
        resume_path = str(out)
    cover_path = ""
    if body.cover_text.strip():
        cover_path = str(folder / f"Cover_Letter_{company}.pdf")
        tailor.save_cover_pdf(body.cover_text, Path(cover_path))
    if not any(folder.iterdir()):
        folder.rmdir()
    view = {"accepted": [i for i in accepted if i not in skipped], "skipped": skipped,
            "cover": bool(cover_path), "cover_text": body.cover_text.strip()}
    with _session_lock:
        s = get_session(body.session_id)
        s["documents"][body.job_id] = {"resume_path": resume_path, "cover_path": cover_path, "view": view,
                                       "cover_text": body.cover_text.strip(), "changes": len(view["accepted"])}
        db.save_session(s)
    return view


@app.get("/document-pdf/{session_id}/{job_id}")
def document_pdf(session_id: str, job_id: str, doc: str = "resume"):
    s = get_session(session_id)
    files = s["documents"].get(job_id, {})
    return pdf(files.get("cover_path") if doc == "cover" else files.get("resume_path") or s["resume_path"])


@app.post("/study-plan")
def study_plan(body: JobRef):
    s = get_session(body.session_id)
    return {"study_plan": ai(tailor.study_plan, s["resume"], find_job(s, body.job_id))}


# ── Step 4: apply ───────────────────────────────────────────
class ApplyIn(BaseModel):
    session_id: str
    job_ids: List[str]
    apply_again: List[str] = []


class ActionIn(BaseModel):
    id: str
    action: str


@app.post("/apply")
def apply(body: ApplyIn):
    s = get_session(body.session_id)
    entries, duplicates = [], []
    for job_id in dict.fromkeys(body.job_ids):
        job = find_job(s, job_id)
        earlier = db.find_submitted(job)
        if earlier and job_id not in body.apply_again:
            duplicates.append({"id": job_id, "title": job["title"], "company": job.get("company"),
                               "submitted": earlier["submitted"]})
            continue
        if engine.is_active(job_id):
            continue
        files = s["documents"].get(job_id, {})
        entries.append({"job": job, "resume_path": files.get("resume_path") or s["resume_path"],
                        "cover_path": files.get("cover_path", ""), "cover_text": files.get("cover_text", "")})
    if entries:
        engine.start(entries)
    return {"queued": len(entries), "duplicates": duplicates}


@app.get("/apply-status")
def apply_status():
    return engine.snapshot()


@app.post("/apply-action")
def apply_action(body: ActionIn):
    if body.action not in ("submitted", "skip", "refill", "reopen"):
        raise HTTPException(400, "Unknown action.")
    if not engine.command(body.id, body.action):
        raise HTTPException(409, "That job isn't open right now.")
    return {"ok": True}


# ── Tracker ─────────────────────────────────────────────────
class TrackerIn(BaseModel):
    status: Optional[str] = None
    notes: Optional[str] = None


@app.get("/applications")
def applications():
    return {"applications": [{**a, "has_resume": Path(a["resume_path"] or "-").is_file(),
                              "has_cover": Path(a["cover_path"] or "-").is_file(),
                              "active": engine.is_active(a["id"])} for a in db.list_applications()]}


@app.patch("/applications/{app_id}")
def edit_application(app_id: str, body: TrackerIn):
    if not db.get_application(app_id):
        raise HTTPException(404, "Not found.")
    if engine.is_active(app_id) and body.status:
        raise HTTPException(409, "Finish this job on the Apply screen first.")
    if body.status and body.status not in TRACKER_STATUSES:
        raise HTTPException(400, "Unknown status.")
    changes = {k: v for k, v in body.model_dump().items() if v is not None}
    if body.status:
        changes["message"] = "Updated by you"
    return db.update_application(app_id, **changes)


@app.delete("/applications/{app_id}")
def remove_application(app_id: str):
    if engine.is_active(app_id):
        raise HTTPException(409, "Finish or skip this job first.")
    db.delete_application(app_id)
    return {"ok": True}


@app.get("/applications/{app_id}/pdf")
def application_pdf(app_id: str, doc: str = "resume"):
    a = db.get_application(app_id)
    if not a:
        raise HTTPException(404, "Not found.")
    return pdf(a["cover_path"] if doc == "cover" else a["resume_path"])


@app.post("/open-documents")
def open_documents():
    if sys.platform != "darwin":
        raise HTTPException(400, f"Your files are in {DOCUMENTS_DIR}")
    subprocess.Popen(["open", str(DOCUMENTS_DIR)])
    return {"ok": True}


if WEB_DIR.is_dir():
    app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")
