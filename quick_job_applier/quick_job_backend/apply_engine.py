"""Assisted applying: opens the chosen job, fills the form, then hands over.

The engine never clicks a submit button. It fills empty fields only, never touches sign-in
pages, and records "submitted" only when the site itself confirms it or the user says so.
"""
import os
import queue
import re
import shlex
import sys
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit

import app_settings
import db
from paths import BROWSER_PROFILE_DIR

FINISHED = {"submitted", "skipped"}
# Sites where the first Apply button can send the application straight away, or that need a
# government sign-in: the page is opened and the rest is left to the user.
HANDS_OFF = {"naukri.com": "Naukri's Apply button can send your application at once, so click it yourself.",
             "mycareersfuture.gov.sg": "MyCareersFuture needs Singpass, so sign in and apply on the page."}
NO_CONSENT = re.compile(r"\b(once|after|when|if|before|until|not|unless)\b[^.]{0,60}$", re.I)
CONFIRMED = re.compile(
    r"(application (has been |was |is )?(successfully )?(submitted|received|sent)\b"
    r"|thank(s| you) for (applying|your application|submitting your application)"
    r"|we('ve| have) received your application|(you have |you've )?successfully applied)", re.I)
APPLY_TEXT = re.compile(r"^\s*(easy apply|apply( now| here| online| today)?|apply (for|to) (this )?(job|position|role)"
                        r"|apply on (company|employer)( web)?site|start (your )?application|i'?m interested)\s*$", re.I)

RULES = [   # first match wins
    ("cover_file", r"cover.?letter|motivation.?letter", "file"),
    ("resume_file", r"resume|résumé|\bcv\b|curriculum", "file"),
    ("cover_text", r"cover.?letter|motivation.?letter", "textarea"),
    ("skip", r"company|employer|school|university|college|emergency|refer(ral|red|ence|ee|rer)|manager|user.?name|middle|"
             r"preferred|maiden|nick|pronounc|search|keyword|coupon|captcha|password|date|salary|notice|year", "any"),
    ("email", r"e-?mail", "any"),
    ("phone", r"phone|mobile|\btel\b|contact number", "any"),
    ("first_name", r"first.?name|given.?name|\bfname\b", "any"),
    ("last_name", r"last.?name|family.?name|surname|\blname\b", "any"),
    ("linkedin", r"linked.?in", "any"),
    ("github", r"git.?hub", "any"),
    ("website", r"website|portfolio|personal (site|url)", "any"),
    ("full_name", r"(full|your|legal|candidate|applicant).?name|^name\b|\bname$", "any"),
    ("city", r"\bcity\b|\btown\b|current location|^location\b", "any"),
]

COLLECT_JS = r"""() => {
  const seen = el => { const r = el.getBoundingClientRect(), s = getComputedStyle(el);
    return r.width > 1 && r.height > 1 && s.visibility !== 'hidden' && s.display !== 'none' && s.opacity !== '0'; };
  const label = el => {
    const parts = [];
    if (el.labels) for (const l of el.labels) parts.push(l.innerText);
    if (el.getAttribute('aria-label')) parts.push(el.getAttribute('aria-label'));
    for (const id of (el.getAttribute('aria-labelledby') || '').split(' ')) {
      const n = id && document.getElementById(id); if (n) parts.push(n.innerText); }
    const fs = el.closest('fieldset'); if (fs && fs.querySelector('legend') && ['radio','checkbox'].includes(el.type))
      parts.unshift(fs.querySelector('legend').innerText);
    return parts.join(' ').replace(/\s+/g, ' ').trim().slice(0, 160); };
  const forms = [...document.forms], out = [];
  let n = 0;
  for (const el of document.querySelectorAll('input, textarea, select')) {
    const type = (el.type || el.tagName).toLowerCase();
    if (['hidden','submit','button','image','reset'].includes(type)) continue;
    const box = type === 'file' || type === 'radio' || type === 'checkbox';
    const visible = seen(el) || (box && el.parentElement && seen(el.parentElement));
    if (!visible || el.disabled || el.readOnly) continue;
    if (!el.dataset.qj) el.dataset.qj = Date.now().toString(36) + '-' + (n++) + Math.random().toString(36).slice(2, 6);
    const near = type === 'file' ? (el.closest('div,section,fieldset,label') || el).innerText.slice(0, 120) : '';
    out.push({ref: el.dataset.qj, type, tag: el.tagName.toLowerCase(), label: label(el), near,
      name: el.name || '', id: el.id || '', placeholder: el.placeholder || '', autocomplete: el.autocomplete || '',
      required: el.required || el.getAttribute('aria-required') === 'true' || /\*\s*$/.test(label(el)),
      empty: type === 'file' ? el.files.length === 0
           : type === 'radio' ? ![...document.getElementsByName(el.name)].some(x => x.checked)
           : type === 'checkbox' ? !el.checked : !el.value.trim(),
      form: el.form ? forms.indexOf(el.form) : -1,
      search: !!el.closest('[role=search]') || type === 'search'});
  }
  return out;
}"""
FIND_APPLY_JS = r"""(source) => {
  const re = new RegExp(source, 'i');
  const seen = el => { const r = el.getBoundingClientRect(), s = getComputedStyle(el);
    return r.width > 1 && r.height > 1 && s.visibility !== 'hidden' && s.display !== 'none'; };
  for (const el of document.querySelectorAll('a, button, [role=button]')) {
    const text = (el.innerText || el.getAttribute('aria-label') || '').trim();
    if (!re.test(text) || !seen(el) || el.disabled) continue;
    // A button inside a form with fields could be the submit button: leave it alone.
    if (el.tagName !== 'A' && el.closest('form') &&
        el.closest('form').querySelector('input:not([type=hidden]):not([type=submit]), textarea, select')) continue;
    document.querySelectorAll('[data-qj-apply]').forEach(x => x.removeAttribute('data-qj-apply'));
    el.setAttribute('data-qj-apply', '1');
    return true;
  }
  return false;
}"""


def classify(field):
    text = " ".join(field.get(k) or "" for k in ("label", "name", "id", "placeholder"))
    text = re.sub(r"([a-z])([A-Z])", r"\1 \2", text)
    text = re.sub(r"[_\-\[\].*]+", " ", text).strip().lower()
    if field["type"] == "file":
        text += " " + field.get("near", "").lower()
    kind = "file" if field["type"] == "file" else "textarea" if field["tag"] == "textarea" else "any"
    if kind == "any" and (field["type"] not in ("text", "email", "tel", "url") or field.get("search")):
        return None
    auto = {"given-name": "first_name", "family-name": "last_name", "name": "full_name", "email": "email",
            "tel": "phone"}.get(field.get("autocomplete"))
    if auto and kind == "any":
        return auto
    for name, pattern, wants in RULES:
        if wants == kind and re.search(pattern, text):
            return None if name == "skip" else name
    if kind == "any" and field["type"] == "email":
        return "email"
    if kind == "any" and field["type"] == "tel":
        return "phone"
    return "resume_file" if kind == "file" and not re.search(r"photo|image|picture|avatar|transcript|certificate", text) else None


class ApplyEngine:
    def __init__(self):
        self._commands, self._lock = queue.Queue(), threading.RLock()
        self._items, self._order, self._active = {}, [], None
        self._thread = self._context = self._playwright = None
        self._stopping = False

    # ── called from the web server ──────────────────────────
    def start(self, entries):
        with self._lock:
            for e in entries:
                app_id = db.upsert_application(e["job"], "queued", "Waiting", e.get("resume_path", ""),
                                               e.get("cover_path", ""))
                self._items[app_id] = {**e, "id": app_id, "status": "queued", "message": "Waiting",
                                       "filled": [], "todo": []}
                if app_id not in self._order and app_id != self._active:
                    self._order.append(app_id)
            if not self._thread or not self._thread.is_alive():
                self._stopping = False
                self._thread = threading.Thread(target=self._loop, name="apply-engine", daemon=True)
                self._thread.start()

    def is_active(self, app_id):
        with self._lock:
            return app_id == self._active or app_id in self._order

    def command(self, app_id, action):
        with self._lock:
            if app_id not in self._items:
                return False
            if app_id in self._order and action == "skip":
                self._order.remove(app_id)
                self._set(app_id, "skipped", "Skipped")
                return True
        if app_id == self._active:
            self._commands.put((app_id, action))
            return True
        return False

    def snapshot(self):
        with self._lock:
            return {"active": self._active, "items": {
                i: {k: v[k] for k in ("id", "status", "message", "filled", "todo")} |
                   {k: v["job"].get(k) for k in ("title", "company", "portal", "url")}
                for i, v in self._items.items()}}

    def stop(self):
        self._stopping = True
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=8)

    # ── worker thread ───────────────────────────────────────
    def _set(self, app_id, status, message):
        with self._lock:
            item = self._items[app_id]
            if (item["status"], item["message"]) == (status, message):
                return
            item["status"], item["message"] = status, message
        db.update_application(app_id, status=status, message=message)

    def _loop(self):
        while not self._stopping:
            with self._lock:
                self._active = self._order.pop(0) if self._order else None
            if self._active is None:
                try:    # keep Playwright's connection serviced so the browser stays usable
                    if self._context and self._context.pages:
                        self._context.pages[0].wait_for_timeout(300)
                    else:
                        time.sleep(0.3)
                except Exception:
                    self._context = None
                continue
            app_id = self._active
            while not self._commands.empty():
                self._commands.get_nowait()
            try:
                self._run_job(self._items[app_id])
            except Exception as e:
                message = str(e).splitlines()[0][:220] if str(e) else type(e).__name__
                self._set(app_id, "error", message)
        try:
            if self._context:
                self._context.close()
            if self._playwright:
                self._playwright.stop()
        except Exception:
            pass
        self._context = self._playwright = None

    def _browser(self):
        if self._context:
            try:
                self._context.pages
                self._context.cookies("https://example.com")
                return self._context
            except Exception:
                self._context = None
        from playwright.sync_api import sync_playwright
        if not self._playwright:
            self._playwright = sync_playwright().start()
        options = {"headless": os.environ.get("QUICKJOB_HEADLESS") == "1", "no_viewport": True,
                   "args": shlex.split(os.environ.get("QUICKJOB_BROWSER_ARGS", "")),
                   "chromium_sandbox": os.environ.get("QUICKJOB_NO_SANDBOX") != "1"}
        if os.environ.get("QUICKJOB_BROWSER"):
            options["executable_path"] = os.environ["QUICKJOB_BROWSER"]
        elif sys.platform == "darwin" and Path("/Applications/Google Chrome.app").exists():
            options["channel"] = "chrome"
        try:
            self._context = self._playwright.chromium.launch_persistent_context(str(BROWSER_PROFILE_DIR), **options)
        except Exception as e:
            if "Executable doesn't exist" in str(e) or "not found" in str(e):
                raise RuntimeError("No browser found. Install Google Chrome, then try again.") from e
            raise
        self._context.on("close", lambda *_: setattr(self, "_context", None))
        return self._context

    @staticmethod
    def _hands_off(url):
        host = (urlsplit(url).hostname or "").lower()
        for domain, message in HANDS_OFF.items():
            if host == domain or host.endswith("." + domain):
                return message
        if (host == "linkedin.com" or host.endswith(".linkedin.com")) and not app_settings.get()["linkedin_assist"]:
            return "Form filling is off for LinkedIn. Apply on the page, or turn it on in Settings."
        return None

    def _run_job(self, item):
        while True:
            outcome = self._attempt(item)
            if outcome != "reopen":
                return

    def _attempt(self, item):
        app_id, job = item["id"], item["job"]
        self._set(app_id, "opening", "Opening the job page")
        item.update(filled=[], todo=[])
        context = self._browser()
        pages = []
        page = context.new_page()
        pages.append(page)
        on_page = pages.append
        context.on("page", on_page)
        try:
            page.goto(job["url"], timeout=45000, wait_until="domcontentloaded")
            page.wait_for_timeout(1200)
            page.bring_to_front()
            state = {"attempted": set(), "form_seen": False, "opened": False, "opener_tries": 0,
                     "baseline": {id(page): self._confirmation(page)}}
            self._title_check(page, item)
            while not self._stopping:
                action = self._next_command(app_id)
                if action == "submitted":
                    self._set(app_id, "submitted", "Marked as submitted by you")
                    return
                if action == "skip":
                    self._set(app_id, "skipped", "Skipped")
                    for p in pages:
                        if len(context.pages) > 1 and not p.is_closed():
                            p.close()
                    return
                if action == "reopen":
                    return "reopen"
                if action == "refill":
                    state.update(attempted=set(), opener_tries=0, opened=False)
                live = [p for p in pages if not p.is_closed()]
                if not live or self._context is None:
                    self._set(app_id, "not_confirmed", "The page was closed before the site confirmed. Did you submit it?")
                    return self._wait_for_answer(app_id)
                if self._tick(item, live, state):
                    return
                live[-1].wait_for_timeout(700)
        except Exception as e:
            if "has been closed" in str(e) or "Target closed" in str(e) or self._context is None:
                self._set(app_id, "not_confirmed", "The page was closed before the site confirmed. Did you submit it?")
                return self._wait_for_answer(app_id)
            raise
        finally:
            try:
                context.remove_listener("page", on_page)
            except Exception:
                pass

    def _next_command(self, app_id):
        try:
            target, action = self._commands.get_nowait()
            return action if target == app_id else None
        except queue.Empty:
            return None

    def _wait_for_answer(self, app_id):
        while not self._stopping:
            action = self._next_command(app_id)
            if action == "submitted":
                self._set(app_id, "submitted", "Marked as submitted by you")
                return
            if action == "skip":
                self._set(app_id, "skipped", "Not submitted")
                return
            if action in ("reopen", "refill"):
                return "reopen"
            time.sleep(0.2)

    def _title_check(self, page, item):
        words = {w for w in re.findall(r"[a-z]{4,}", (item["job"].get("title") or "").lower())}
        try:
            text = (page.title() + " " + page.inner_text("body", timeout=4000)).lower()
        except Exception:
            return
        item["title_warning"] = bool(words) and not any(w in text for w in words)

    def _confirmation(self, page):
        for frame in page.frames:
            try:
                text = frame.inner_text("body", timeout=1500)
            except Exception:
                continue
            for m in CONFIRMED.finditer(text):
                if not NO_CONSENT.search(text[max(0, m.start() - 80):m.start()]):
                    return re.sub(r"\s+", " ", m.group(0)).strip()
        return None

    def _forms(self, page, state):
        """Application form fields per frame, and whether a sign-in box is showing."""
        groups, login = [], False
        for frame in page.frames:
            try:
                fields = frame.evaluate(COLLECT_JS)
            except Exception:
                continue
            by_form = {}
            for f in fields:
                f["kind"] = classify(f)
                by_form.setdefault(f["form"], []).append(f)
            for members in by_form.values():
                if any(f["type"] == "password" for f in members):
                    login = True
                    continue
                kinds = {f["kind"] for f in members} - {None}
                names = {"first_name", "last_name", "full_name"}
                real = "resume_file" in kinds or ("email" in kinds and kinds & (names | {"phone"}))
                later_step = state["form_seen"] and len(members) > 1 and not any(f["search"] for f in members)
                if real or later_step:
                    groups.append((frame, members, real))
        return groups, login

    def _tick(self, item, live, state):
        """One look at the open pages. True once the site has confirmed the application."""
        app_id, page = item["id"], live[-1]
        groups, login = self._forms(page, state)
        hands_off = self._hands_off(page.url)
        for p in live:
            found = self._confirmation(p)
            if found and found != state["baseline"].get(id(p)) and not (p is page and groups):
                self._set(app_id, "submitted", f"The site confirmed it: “{found}”")
                return True
        if hands_off:
            self._set(app_id, "needs_you", hands_off)
            return False
        if login:
            self._set(app_id, "needs_login", "Sign in (or create an account) on the page. Filling continues after that.")
            return False
        if groups:
            state["form_seen"] = state["form_seen"] or any(real for *_, real in groups)
            todo = []
            for frame, fields, _ in groups:
                todo += self._fill(frame, fields, item, state)
            item["todo"] = list(dict.fromkeys(todo))[:12]
            note = "Check every answer, then click Submit on the page yourself."
            if item.get("title_warning"):
                note = "This page doesn't mention the job title, so check it's the right job. " + note
            self._set(app_id, "ready", note)
            return False
        if not state["opened"] and state["opener_tries"] < 6:
            state["opener_tries"] += 1
            for frame in page.frames:
                try:
                    if frame.evaluate(FIND_APPLY_JS, APPLY_TEXT.pattern):
                        state["opened"] = True
                        frame.locator("[data-qj-apply]").first.click(timeout=5000)
                        page.wait_for_timeout(1000)
                        return False
                except Exception:
                    continue
            return False
        if state["form_seen"]:
            self._set(app_id, "ready", "Carry on in the browser. QuickJob Applier fills any new fields it recognises.")
        else:
            self._set(app_id, "needs_you", "No form found yet. Open the application form on the page and it will be filled in.")
        return False

    def _fill(self, frame, fields, item, state):
        profile = app_settings.get_profile()
        values = {**profile, "full_name": f"{profile['first_name']} {profile['last_name']}".strip(),
                  "resume_file": item.get("resume_path"), "cover_file": item.get("cover_path"),
                  "cover_text": item.get("cover_text")}
        todo = []
        for f in fields:
            label = (f["label"] or f["placeholder"] or f["name"] or f["type"]).rstrip(" *")[:90]
            if not f["empty"]:
                continue
            value = values.get(f["kind"]) if f["kind"] else None
            key = (frame.url.split("#")[0], f["form"], f["name"] or f["id"] or f["label"], f["kind"])
            if value and key not in state["attempted"]:
                state["attempted"].add(key)
                try:
                    target = frame.locator(f'[data-qj="{f["ref"]}"]')
                    if f["type"] == "file":
                        if Path(value).is_file():
                            target.set_input_files(value, timeout=8000)
                    else:
                        target.fill(value, timeout=3000)
                    name = {"resume_file": "Resume", "cover_file": "Cover letter", "cover_text": "Cover letter"}.get(
                        f["kind"], f["kind"].replace("_", " ").capitalize())
                    if name not in item["filled"]:
                        item["filled"].append(name)
                    continue
                except Exception:
                    pass
            if f["required"]:
                todo.append(label)
        return todo


engine = ApplyEngine()
