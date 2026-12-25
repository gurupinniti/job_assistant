"""Runs the real engine in a real browser against a small fake job site."""
import os
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from playwright.sync_api import sync_playwright

import app_settings
import db
from apply_engine import ApplyEngine
from sample import make_resume

POSTS = []
FORM = """<h1>Apply: Data Engineer</h1><form method=post action="{action}" enctype=multipart/form-data>
<label>First name * <input name=first required></label><label>Last name <input name=last></label>
<label>Email * <input type=email name=email required></label><label>Phone <input name=phone></label>
<label>LinkedIn <input name=li></label><label>Current company <input name=company></label>
<label>Referrer name <input name=refname></label>
<label>Resume <input type=file name=resume></label><label>Cover letter <input type=file name=cover></label>
<label>Expected salary * <input name=salary required></label>
<label><input type=checkbox name=consent required> I agree to the terms *</label>
<p>Once your application has been submitted you will get an email.</p>
<button id=send>Submit application</button></form>"""
PAGES = {
    "/list": "<h1>Jobs</h1><a href=/other>Apply now</a>",
    "/job": "<h1>Data Engineer</h1><form><input name=alert type=email placeholder='Email me jobs'><button>Apply</button></form>"
            "<button onclick=\"window.open('/form')\">Apply now</button>",
    "/form": FORM.format(action="/done"),
    "/frame": "<h1>Data Engineer</h1><iframe width=900 height=900 src=/form></iframe>",
    "/login": "<h1>Data Engineer</h1><form action=/form method=get><label>Email <input type=email name=e></label>"
              "<label>Password <input type=password name=p></label><button id=in>Sign in</button></form>",
    "/bad": FORM.format(action="/form-error"),
}


class Site(BaseHTTPRequestHandler):
    def _send(self, body):
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(body.encode())

    def do_GET(self):
        self._send(PAGES.get(self.path.split("?")[0], "<h1>Other</h1>"))

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        POSTS.append((self.path, body))
        self._send("<h1>Thank you for applying!</h1>" if self.path == "/done"
                   else "<p>Please fix the errors below.</p>" + PAGES["/bad"])

    def log_message(self, *a):
        pass


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    server = ThreadingHTTPServer(("127.0.0.1", 0), Site)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    os.environ["QUICKJOB_BROWSER_ARGS"] = f"--remote-debugging-port={port}"
    app_settings.set_profile({"first_name": "Priya", "last_name": "Example", "email": "priya@example.com",
                              "phone": "+65 9123 4567", "linkedin": "https://linkedin.com/in/priya"})
    cv = tmp_path_factory.mktemp("cv") / "Priya CV.pdf"
    make_resume(cv)
    engine = ApplyEngine()
    with sync_playwright() as p:
        yield engine, f"http://127.0.0.1:{server.server_port}", str(cv), lambda: p.chromium.connect_over_cdp(f"http://127.0.0.1:{port}")
    engine.stop()
    server.shutdown()


def begin(world, path, title="Data Engineer"):
    engine, base, cv, _ = world
    job = {"title": title, "company": f"Acme {path}", "url": base + path, "portal": "Test"}
    engine.start([{"job": job, "resume_path": cv, "cover_path": "", "cover_text": ""}])
    return db.job_key(job)


def wait(engine, app_id, *statuses, seconds=25):
    end = time.time() + seconds
    while time.time() < end:
        item = engine.snapshot()["items"][app_id]
        if item["status"] in statuses:
            return item
        time.sleep(0.1)
    raise AssertionError(f"Wanted {statuses}, got {item}")


def user_page(world, ending):
    browser = world[3]()
    return next(p for c in browser.contexts for p in reversed(c.pages) if (p.url if "?" in ending else p.url.split("?")[0]).endswith(ending))


def test_fills_waits_and_only_confirms_after_the_user_submits(world):
    engine = world[0]
    POSTS.clear()
    app_id = begin(world, "/job")
    item = wait(engine, app_id, "ready")
    time.sleep(2.5)
    assert POSTS == []                                          # nothing sent by the engine
    assert engine.snapshot()["items"][app_id]["status"] == "ready"   # help text isn't a confirmation
    assert "Expected salary" in " ".join(item["todo"]) and "I agree" in " ".join(item["todo"])
    page = user_page(world, "/form")
    val = lambda n: page.input_value(f"[name={n}]")
    assert [val(n) for n in ("first", "last", "email", "li", "company", "refname", "salary")] == \
        ["Priya", "Example", "priya@example.com", "https://linkedin.com/in/priya", "", "", ""]
    assert page.evaluate("document.querySelector('[name=resume]').files[0].name") == "Priya CV.pdf"
    assert page.evaluate("document.querySelector('[name=cover]').files.length") == 0
    assert not page.is_checked("[name=consent]")
    page.fill("[name=salary]", "1")
    page.check("[name=consent]")
    page.click("#send")
    assert "confirmed" in wait(engine, app_id, "submitted")["message"]
    assert len(POSTS) == 1 and db.get_application(app_id)["submitted"]


def test_does_not_overwrite_what_the_user_typed(world):
    app_id = begin(world, "/form")
    wait(world[0], app_id, "ready")
    page = user_page(world, "/form")
    page.fill("[name=first]", "")
    page.fill("[name=phone]", "555")
    time.sleep(2)
    assert page.input_value("[name=first]") == "" and page.input_value("[name=phone]") == "555"
    world[0].command(app_id, "skip")
    wait(world[0], app_id, "skipped")


def test_form_inside_a_frame(world):
    app_id = begin(world, "/frame")
    assert "Resume" in wait(world[0], app_id, "ready")["filled"]
    world[0].command(app_id, "skip")
    wait(world[0], app_id, "skipped")


def test_sign_in_page_is_left_to_the_user(world):
    app_id = begin(world, "/login")
    wait(world[0], app_id, "needs_login")
    page = user_page(world, "/login")
    assert page.input_value("[name=e]") == "" and page.input_value("[name=p]") == ""
    page.click("#in")
    assert "Email" in wait(world[0], app_id, "ready")["filled"]
    world[0].command(app_id, "skip")
    wait(world[0], app_id, "skipped")


def test_form_error_is_not_reported_as_submitted(world):
    app_id = begin(world, "/bad")
    wait(world[0], app_id, "ready")
    page = user_page(world, "/bad")
    page.fill("[name=salary]", "1")
    page.check("[name=consent]")
    page.click("#send")
    time.sleep(3)
    assert world[0].snapshot()["items"][app_id]["status"] == "ready"
    world[0].command(app_id, "skip")
    wait(world[0], app_id, "skipped")


def test_closing_the_page_asks_instead_of_guessing(world):
    app_id = begin(world, "/form?x=2")
    wait(world[0], app_id, "ready")
    user_page(world, "/form?x=2").close()
    wait(world[0], app_id, "not_confirmed")
    assert db.get_application(app_id)["submitted"] is None
    world[0].command(app_id, "reopen")
    wait(world[0], app_id, "ready")
    world[0].command(app_id, "submitted")
    wait(world[0], app_id, "submitted")


def test_linkedin_is_left_alone_by_default():
    assert ApplyEngine._hands_off("https://www.linkedin.com/jobs/view/1")
    assert ApplyEngine._hands_off("https://www.naukri.com/job/1")
    assert ApplyEngine._hands_off("https://notlinkedin.com/x") is None
