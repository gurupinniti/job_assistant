import io
import time

import pytest
from fastapi.testclient import TestClient

import db
import job_apply_api as api
import llm
from sample import make_resume


@pytest.fixture
def client():
    with TestClient(api.app, base_url="http://127.0.0.1") as c:
        c.cookies.set("joblark", "test-token")
        yield c


def fake_ai(system, user, use_cache=True):
    if "resume parsing" in system:
        return ('{"name":"Priya Example","email":"priya@example.com","phone":"+65 9123 4567","location":"Singapore",'
                '"linkedin":"","skills":["Python","PostgreSQL","Airflow","Docker"],"total_experience_years":5,'
                '"experience":[{"title":"Software Engineer","company":"Sample"}]}')
    if "reword" in system:
        return ('{"changes":[{"id":1,"updated":"Wrote runbooks and helped move batch jobs to Airflow","reason":"x"},'
                '{"id":2,"updated":"Fixed flaky tests, saving 30 hours a week","reason":"y"}]}')
    if "compare" in system:
        return '{"match_score":80,"verdict":"Good Match","matched_skills":["Python"],"missing_skills":["Kafka"]}'
    return "Dear Hiring Manager,\n\nI build services in Python.\n\nPriya Example"


def test_requests_without_the_app_token_are_refused():
    with TestClient(api.app, base_url="http://127.0.0.1") as c:
        assert c.get("/settings").status_code == 403
    with TestClient(api.app, base_url="http://evil.example", cookies={"joblark": "test-token"}) as c:
        assert c.get("/settings").status_code == 403


def test_whole_flow(client, tmp_path, monkeypatch):
    monkeypatch.setattr(llm, "ask", fake_ai)
    listing = {"title": "Data Engineer", "company": "Acme", "portal": "Arbeitnow", "url": "https://jobs.example/1?utm_source=x",
               "snippet": "Python"}
    listing["id"] = db.job_key(listing)
    monkeypatch.setattr(api.job_searcher, "search", lambda *a: {"jobs": [listing], "notes": [], "dropped": {}})
    started = []
    monkeypatch.setattr(api.engine, "start", started.extend)

    make_resume(tmp_path / "r.pdf")
    data = (tmp_path / "r.pdf").read_bytes()
    s = client.post("/upload-resume", files={"resume": ("My CV.pdf", io.BytesIO(data))},
                    data={"job_titles": "Data Engineer", "country": "singapore", "selected_portals": "Arbeitnow"}).json()
    sid = s["session_id"]
    assert client.get("/settings").json()["profile"]["first_name"] == "Priya"
    client.post("/search-jobs", json={"session_id": sid, "confirmed_portals": ["Arbeitnow"]})
    for _ in range(50):
        status = client.get(f"/search-status/{sid}").json()
        if status["status"] == "done":
            break
        time.sleep(0.05)
    job_id = status["jobs"][0]["id"]

    p = client.post("/preview-resume", json={"session_id": sid, "job_id": job_id}).json()
    assert [c["id"] for c in p["changes"]] == [1] and p["blocked"] == 1      # the invented "30 hours" is gone
    d = client.post("/documents", json={"session_id": sid, "job_id": job_id, "accepted": [1, 2], "cover_text": ""}).json()
    assert d["accepted"] == [1] and not d["cover"]
    assert client.get(f"/document-pdf/{sid}/{job_id}").content.startswith(b"%PDF")

    client.post("/apply", json={"session_id": sid, "job_ids": [job_id]})
    assert started[0]["job"]["url"] == listing["url"]
    db.upsert_application(listing, "ready")
    db.update_application(job_id, status="submitted")
    r = client.post("/apply", json={"session_id": sid, "job_ids": [job_id]}).json()
    assert r["queued"] == 0 and r["duplicates"][0]["id"] == job_id
    assert client.get("/sessions/latest").json()["session"]["session_id"] == sid


def test_ollama_never_uses_an_online_service(client, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "x")
    client.put("/settings", json={"settings": {"provider": "ollama"}})
    assert llm.active_providers() == ["ollama"]
    assert client.put("/settings", json={"settings": {"ollama_url": "http://example.com"}}).status_code == 400
    client.put("/settings", json={"settings": {"provider": "auto"}})


def test_interrupted_jobs_are_not_called_submitted():
    app_id = db.upsert_application({"title": "T", "company": "C", "url": "https://x.example/9"}, "ready")
    db.recover_interrupted()
    row = db.get_application(app_id)
    assert row["status"] == "not_confirmed" and row["submitted"] is None


def test_saved_files_are_found_after_the_rename(tmp_path):
    old, new = tmp_path / "QuickJob", tmp_path / "JobLark"
    job = {"title": "T", "company": "C", "url": "https://x.example/moved"}
    app_id = db.upsert_application(job, "ready", resume_path=f"{old}/uploads/cv.pdf")
    db.save_session({"id": "moved", "resume_path": f"{old}/uploads/cv.pdf"})
    db.update_moved_paths(old, new)
    assert db.get_application(app_id)["resume_path"] == f"{new}/uploads/cv.pdf"
    assert db.load_session("moved")["resume_path"] == f"{new}/uploads/cv.pdf"
