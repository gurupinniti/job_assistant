"""Jobs read straight from companies' own careers boards.

Uses the public, documented job feeds of Greenhouse, Lever, Ashby and SmartRecruiters.
Nothing is sent except the company's board name.
"""
import html
import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from urllib.parse import parse_qs, urlsplit

import requests

import db
from paths import MEMORY_DIR

BUILT_IN = json.loads((MEMORY_DIR / "companies.json").read_text(encoding="utf-8"))
TOKEN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,80}$")
FEEDS = {
    "greenhouse": "https://boards-api.greenhouse.io/v1/boards/{}/jobs?content=true",
    "lever": "https://api.lever.co/v0/postings/{}?mode=json",
    "ashby": "https://api.ashbyhq.com/posting-api/job-board/{}?includeCompensation=true",
    "smartrecruiters": "https://api.smartrecruiters.com/v1/companies/{}/postings?limit=100",
}
FRESH = 6 * 3600


class BoardError(RuntimeError):
    pass


def plain(text):
    text = html.unescape(html.unescape(text or ""))
    text = re.sub(r"<(script|style)\b.*?</\1>", " ", text, flags=re.S | re.I)
    text = re.sub(r"<(br|/p|/li|/h\d|/div)[^>]*>", "\n", text, flags=re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s*\n\s*", "\n", re.sub(r"[ \t\xa0]+", " ", text)).strip()


def company_id(c):
    return f"{c['ats']}:{c['token']}"


def companies():
    saved = db.get_kv("companies") or {"added": [], "removed": []}
    removed = set(saved["removed"])
    seen, out = set(), []
    for c in saved["added"] + BUILT_IN:
        cid = company_id(c)
        if cid not in seen and cid not in removed:
            seen.add(cid)
            out.append({**c, "id": cid, "added": c in saved["added"]})
    return out


def parse_link(link):
    """(ats, token) from a careers-board link."""
    link = link.strip()
    parts = urlsplit(link if "//" in link else "https://" + link)
    host, path = (parts.hostname or "").lower(), [p for p in parts.path.split("/") if p]
    if host.endswith("greenhouse.io"):
        token = (parse_qs(parts.query).get("for") or [None])[0]
        if not token:
            token = path[2] if path[:2] == ["v1", "boards"] and len(path) > 2 else path[0] if path else None
        ats = "greenhouse"
    elif host in ("jobs.lever.co", "jobs.ashbyhq.com", "jobs.smartrecruiters.com", "careers.smartrecruiters.com"):
        ats, token = host.split(".")[1].replace("ashbyhq", "ashby"), path[0] if path else None
    else:
        raise BoardError("Paste a link from greenhouse.io, jobs.lever.co, jobs.ashbyhq.com or jobs.smartrecruiters.com. "
                         "It's usually where a company's Apply button leads.")
    if not token or not TOKEN.match(token):
        raise BoardError("That link has no company name in it.")
    return ats, token


def add(link, name=""):
    ats, token = parse_link(link)
    jobs = fetch({"ats": ats, "token": token, "name": name or token}, force=True)
    company = {"name": name.strip() or (jobs[0]["company"] if jobs else token), "ats": ats, "token": token}
    saved = db.get_kv("companies") or {"added": [], "removed": []}
    cid = company_id(company)
    saved["removed"] = [r for r in saved["removed"] if r != cid]
    saved["added"] = [company] + [c for c in saved["added"] if company_id(c) != cid]
    db.set_kv("companies", saved)
    return {**company, "id": cid, "added": True, "jobs": len(jobs)}


def remove(cid):
    saved = db.get_kv("companies") or {"added": [], "removed": []}
    saved["added"] = [c for c in saved["added"] if company_id(c) != cid]
    if cid not in saved["removed"]:
        saved["removed"].append(cid)
    db.set_kv("companies", saved)


# ── Reading feeds ───────────────────────────────────────────
def _iso(value):
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value / 1000, timezone.utc).isoformat()
    return value or ""


def _pay(low, high, currency, interval=""):
    if not low and not high:
        return ""
    amounts = " – ".join(f"{int(x):,}" for x in (low, high) if x)
    return f"{currency or ''} {amounts} {interval or ''}".strip()


def _greenhouse(data, name):
    for j in data["jobs"]:
        yield {"title": j["title"], "company": name, "url": j["absolute_url"],
               "location": (j.get("location") or {}).get("name", ""), "snippet": plain(j.get("content")),
               "posted_at": j.get("first_published") or j.get("updated_at"), "salary": ""}


def _lever(data, name):
    for j in data:
        cat, pay = j.get("categories") or {}, j.get("salaryRange") or {}
        places = cat.get("allLocations") or [cat.get("location") or ""]
        if j.get("workplaceType") == "remote":
            places = places + ["Remote"]
        text = "\n".join([j.get("descriptionPlain") or ""] + [f"{b.get('text', '')}\n{plain(b.get('content'))}"
                                                            for b in j.get("lists") or []])
        yield {"title": j["text"], "company": name, "url": j["hostedUrl"], "location": " / ".join(places),
               "snippet": text.strip(), "posted_at": _iso(j.get("createdAt")),
               "salary": _pay(pay.get("min"), pay.get("max"), pay.get("currency"))}


def _ashby(data, name):
    for j in data["jobs"]:
        if j.get("isListed") is False:
            continue
        places = [j.get("location") or ""] + [s.get("location") or "" for s in j.get("secondaryLocations") or []]
        if j.get("isRemote"):
            places.append("Remote")
        pay = j.get("compensation") or {}
        yield {"title": j["title"], "company": name, "url": j.get("jobUrl") or j["applyUrl"],
               "location": " / ".join(p for p in places if p), "snippet": j.get("descriptionPlain") or "",
               "posted_at": j.get("publishedAt"),
               "salary": pay.get("scrapeableCompensationSalarySummary") or pay.get("compensationTierSummary") or ""}


def _smartrecruiters(data, name, token):
    for j in data["content"]:
        loc = j.get("location") or {}
        place = ", ".join(p for p in (loc.get("city"), loc.get("region"), (loc.get("country") or "").upper()) if p)
        yield {"title": j["name"], "company": (j.get("company") or {}).get("name") or name,
               "url": f"https://jobs.smartrecruiters.com/{token}/{j['id']}", "location": place,
               "country_code": (loc.get("country") or "").lower(), "snippet": "",
               "posted_at": j.get("releasedDate"), "salary": ""}


def fetch(company, force=False):
    """Every open job on one board, kept for a few hours."""
    ats, token = company["ats"], company["token"]
    if ats not in FEEDS or not TOKEN.match(token):
        raise BoardError("Unknown board")
    key = db.cache_key("board-v1", ats, token)
    if not force and (saved := db.cache_get(key, FRESH)) is not None:
        return saved
    try:
        r = requests.get(FEEDS[ats].format(token), timeout=25, headers={"User-Agent": "JobLark/4.0"})
    except requests.RequestException as e:
        raise BoardError("could not be reached") from e
    if r.status_code == 404:
        raise BoardError("has no public board at this address")
    if not r.ok:
        raise BoardError(f"answered with an error ({r.status_code})")
    try:
        data = r.json()
        reader = {"greenhouse": _greenhouse, "lever": _lever, "ashby": _ashby}.get(ats)
        rows = list(reader(data, company["name"]) if reader else _smartrecruiters(data, company["name"], token))
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        raise BoardError("sent something unexpected") from e
    for row in rows:
        row["snippet"] = row["snippet"][:7000]
    db.cache_set(key, rows)
    return rows


def fetch_all(stop=lambda: False):
    """({company: jobs}, {company: problem}). One slow or missing board never stops the rest."""
    found, problems = {}, {}

    def one(c):
        if stop():
            return c, None, None
        try:
            return c, fetch(c), None
        except BoardError as e:
            return c, None, str(e)

    with ThreadPoolExecutor(8) as pool:
        for c, jobs, problem in pool.map(one, companies()):
            if jobs is not None:
                found[c["name"]] = jobs
            elif problem:
                problems[c["name"]] = problem
    db.set_kv("board_status", {"ok": {n: len(j) for n, j in found.items()}, "problems": problems})
    return found, problems
