"""Finds jobs, then keeps the ones that fit: right role, right place, named employer, recent."""
import json
import re
from datetime import datetime, timezone

import requests

import app_settings
import boards
import db

# Problems worth telling the user about, reset at each search
NOTES: list = []

# ---------------------------------------------------------------------------
# Portal catalogue — Tier 1 first
# ---------------------------------------------------------------------------

PORTAL_CATALOGUE = {
    "Company sites": {
        "tier": 1, "auth": "none",
        "description": "Straight from companies' own careers boards",
        "url": "", "easy_apply": True, "restriction": None,
    },
    "Adzuna": {
        "tier": 1, "auth": "none",
        "description": "Free API · direct apply links · no login",
        "url": "https://www.adzuna.com", "easy_apply": True, "restriction": None,
    },
    "Arbeitnow": {
        "tier": 1, "auth": "none",
        "description": "Global jobs API · no login · direct apply",
        "url": "https://arbeitnow.com", "easy_apply": True, "restriction": None,
    },
    "RemoteOK": {
        "tier": 1, "auth": "none",
        "description": "Remote jobs · no login · direct apply",
        "url": "https://remoteok.com", "easy_apply": True, "restriction": "Remote roles only",
    },
    "TheMuse": {
        "tier": 1, "auth": "none",
        "description": "Tech & creative roles · free API",
        "url": "https://www.themuse.com", "easy_apply": True, "restriction": None,
    },
    "Jobsdb": {
        "tier": 1, "auth": "none",
        "description": "Asia-Pacific jobs · no login needed",
        "url": "https://jobsdb.com", "easy_apply": True, "restriction": "Asia-Pacific focus",
    },
    "Indeed": {
        "tier": 2, "auth": "optional",
        "description": "Many jobs apply without login",
        "url": "https://www.indeed.com", "easy_apply": True, "restriction": "Some jobs require account",
    },
    "JobStreet": {
        "tier": 2, "auth": "optional",
        "description": "Southeast Asia focus",
        "url": "https://www.jobstreet.com", "easy_apply": True, "restriction": "Account recommended",
    },
    "Naukri": {
        "tier": 2, "auth": "optional",
        "description": "India focus",
        "url": "https://www.naukri.com", "easy_apply": True, "restriction": "India-focused",
    },
    "Seek": {
        "tier": 2, "auth": "optional",
        "description": "Australia/NZ focus",
        "url": "https://www.seek.com.au", "easy_apply": True, "restriction": "AU/NZ roles",
    },
    "Reed": {
        "tier": 2, "auth": "optional",
        "description": "UK focus",
        "url": "https://www.reed.co.uk", "easy_apply": True, "restriction": "UK roles",
    },
    "LinkedIn": {
        "tier": 3, "auth": "required",
        "description": "Login required for Easy Apply",
        "url": "https://www.linkedin.com/jobs", "easy_apply": False, "restriction": "Login required",
    },
    "MyCareersFuture": {
        "tier": 3, "auth": "required",
        "description": "SingPass login required",
        "url": "https://www.mycareersfuture.gov.sg", "easy_apply": False, "restriction": "SingPass required",
    },
    "Glassdoor": {
        "tier": 3, "auth": "required",
        "description": "Login required",
        "url": "https://www.glassdoor.com", "easy_apply": False, "restriction": "Login required",
    },
}

COUNTRY_PORTALS = {
    "singapore": ["Company sites","Adzuna","Jobsdb","JobStreet","Indeed","MyCareersFuture","LinkedIn","Glassdoor"],
    "india":     ["Company sites","Adzuna","Naukri","Indeed","LinkedIn","Glassdoor"],
    "australia": ["Company sites","Adzuna","Seek","Indeed","LinkedIn","Glassdoor"],
    "usa":       ["Company sites","Adzuna","Indeed","TheMuse","RemoteOK","Arbeitnow","LinkedIn","Glassdoor"],
    "uk":        ["Company sites","Adzuna","Reed","Indeed","LinkedIn","Glassdoor"],
    "malaysia":  ["Company sites","Adzuna","JobStreet","Jobsdb","Indeed","LinkedIn"],
    "uae":       ["Company sites","Adzuna","Indeed","LinkedIn","Glassdoor"],
    "germany":   ["Company sites","Adzuna","Arbeitnow","Indeed","LinkedIn","Glassdoor"],
    "canada":    ["Company sites","Adzuna","Indeed","LinkedIn","Glassdoor"],
    "default":   ["Company sites","Adzuna","Indeed","RemoteOK","LinkedIn"],
}

# Adzuna country codes
ADZUNA_CC = {
    "singapore": "sg", "india": "in", "australia": "au", "usa": "us",
    "uk": "gb", "malaysia": "my", "canada": "ca", "germany": "de",
    "uae": "ae", "default": "gb",
}

# Words that indicate it's a real job posting (not an article/guide)
JOB_TITLE_SIGNALS = [
    "engineer", "developer", "scientist", "analyst", "manager", "director",
    "specialist", "consultant", "architect", "lead", "senior", "junior",
    "associate", "coordinator", "officer", "executive", "head", "vp",
    "intern", "trainee", "researcher", "administrator", "designer",
    "data", "software", "product", "project", "operations", "hr",
    "finance", "marketing", "sales", "devops", "cloud", "ai", "ml",
]

ARTICLE_SIGNALS = [
    "what is", "what does", "how to", "guide to", "introduction to",
    "best practices", "tips for", "learn ", "course", "salary guide",
    "interview questions", "vs ", "tutorial",
]

INTERNSHIP_SIGNALS = [
    "intern", "internship", "trainee", "apprentice", "graduate trainee",
    "fresh graduate", "entry level", "0-1 year", "0 year",
]

SENIOR_SIGNALS = [
    "senior", "lead", "principal", "staff", "head of", "director",
    "manager", "architect", "vp ", "chief", "c-level",
]

def _is_real_job(title: str, url: str, min_years_exp: int = 0) -> bool:
    """Filter out articles, guides, and jobs that don't match seniority."""
    title_l = title.lower()
    # Reject articles
    if any(sig in title_l for sig in ARTICLE_SIGNALS):
        return False
    # Reject if URL is a blog/guide/article page
    url_l = url.lower()
    if any(x in url_l for x in ["/blog/", "/guide/", "/advice/", "/article/", "/learn/"]):
        return False
    # Filter internships for experienced candidates (>2 years exp)
    if min_years_exp > 2:
        if any(re.search(rf"\b{re.escape(sig)}s?\b", title_l) for sig in INTERNSHIP_SIGNALS):
            return False
    # Must have at least one job signal in title
    return any(sig in title_l for sig in JOB_TITLE_SIGNALS)

PLACES = {
    "singapore": (["singapore", "sg", "sgp"], ["apac", "asia", "southeast asia", "sea"]),
    "india":     (["india", "ind", "bangalore", "bengaluru", "mumbai", "delhi", "gurgaon", "gurugram", "noida",
                   "hyderabad", "chennai", "pune", "kolkata"], ["apac", "asia"]),
    "australia": (["australia", "aus", "sydney", "melbourne", "brisbane", "perth", "adelaide", "canberra"], ["apac", "anz"]),
    "usa":       (["usa", "us", "u.s.", "united states", "new york", "nyc", "san francisco", "california", "texas",
                   "seattle", "boston", "chicago", "austin", "los angeles"], ["americas", "north america"]),
    "uk":        (["uk", "gb", "united kingdom", "england", "scotland", "london", "manchester", "birmingham",
                   "edinburgh"], ["emea", "europe"]),
    "malaysia":  (["malaysia", "mys", "kuala lumpur", "penang", "selangor", "johor"], ["apac", "asia", "southeast asia"]),
    "uae":       (["uae", "dubai", "abu dhabi", "united arab emirates"], ["emea", "middle east"]),
    "germany":   (["germany", "deu", "deutschland", "berlin", "munich", "frankfurt", "hamburg", "cologne"],
                  ["emea", "europe", "eu"]),
    "canada":    (["canada", "can", "toronto", "vancouver", "montreal", "ottawa", "calgary"], ["americas", "north america"]),
}


def _has_word(words, text):
    return any(re.search(rf"(?<![a-z]){re.escape(w)}(?![a-z])", text) for w in words)


def _location_matches(place: str, country: str) -> bool:
    """Whole words only, so 'my' no longer matches Miami. Remote counts only if it's open to this region."""
    text, country = (place or "").lower(), country.lower()
    names, regions = PLACES.get(country, ([country], []))
    if _has_word(names, text):
        return True
    if "remote" in text or "anywhere" in text:
        rest = re.sub(r"[^a-z ]", " ", re.sub(r"remote|anywhere|worldwide|global|only|in the world|hybrid", " ", text)).strip()
        return not rest or _has_word(regions, text)
    return False


# ---------------------------------------------------------------------------
# Adzuna API
# ---------------------------------------------------------------------------

def _search_adzuna(title: str, location: str, country: str, count: int = 20) -> list:
    try:
        app_id  = app_settings.get_secret("ADZUNA_APP_ID")
        app_key = app_settings.get_secret("ADZUNA_APP_KEY")
        cc      = ADZUNA_CC.get(country.lower(), ADZUNA_CC["default"])

        if not app_id or not app_key:
            NOTES.append("Adzuna was skipped: add its ID and key in Settings.")
            return []

        # Use exact country location in `where` param
        where = location if location.lower() != country.lower() else location

        url    = f"https://api.adzuna.com/v1/api/jobs/{cc}/search/1"
        params = {
            "app_id":           app_id,
            "app_key":          app_key,
            "what":             title,
            "where":            where,
            "results_per_page": count,
            "sort_by":          "date",        # newest first
            "content-type":     "application/json",
        }
        resp = requests.get(url, params=params, timeout=15)
        resp.raise_for_status()
        data = resp.json()
        jobs = []
        for r in data.get("results", []):
            job_title = r.get("title", title)
            job_url   = r.get("redirect_url", "")
            job_loc   = r.get("location", {}).get("display_name", location)
            if not _is_real_job(job_title, job_url):
                continue
            jobs.append({
                "title":       job_title,
                "company":     r.get("company", {}).get("display_name", ""),
                "location":    job_loc,
                "country":     country.title(),
                "url":         job_url,
                "snippet":     r.get("description", "")[:7000],
                "salary":      _fmt_salary(r),
                "posted":      _fmt_date(r.get("created", "")),
                "posted_at":  r.get("created", ""),
                "via":         "Adzuna",
                "portal":      "Adzuna",
                "source":      "adzuna_api",
                "country_code": cc,     # Adzuna already searched this country
            })
        print(f"  [Adzuna] {len(jobs)} jobs in {cc} ({where})")
        return jobs
    except Exception as e:
        NOTES.append(f"Adzuna search failed ({type(e).__name__}).")
        return []

def _fmt_salary(r: dict) -> str:
    lo = r.get("salary_min")
    hi = r.get("salary_max")
    if lo and hi: return f"${int(lo):,} – ${int(hi):,}/yr"
    if lo:        return f"From ${int(lo):,}/yr"
    return ""

def _fmt_date(iso: str) -> str:
    if not iso: return ""
    try:
        from datetime import datetime, timezone
        dt   = datetime.fromisoformat(iso.replace("Z", "+00:00"))
        diff = datetime.now(timezone.utc) - dt
        d    = diff.days
        if d == 0:   return "Today"
        if d == 1:   return "Yesterday"
        if d < 7:    return f"{d} days ago"
        if d < 30:   return f"{d//7}w ago"
        return f"{d//30}mo ago"
    except Exception:
        return iso[:10]

# ---------------------------------------------------------------------------
# Serper Google Jobs — most important source, location-aware
# ---------------------------------------------------------------------------

def _search_serper_jobs(title: str, location: str, country: str,
                        api_key: str, count: int = 20) -> list:
    """
    Serper /jobs endpoint = Google Jobs aggregator.
    Passes location in query for accurate country filtering.
    """
    try:
        # Include country name explicitly in query to force location filtering
        query   = f"{title} jobs in {location}"
        payload = json.dumps({"q": query, "num": count, "gl": ADZUNA_CC.get(country.lower(), "sg")})
        headers = {"X-API-KEY": api_key, "Content-Type": "application/json"}
        resp    = requests.post("https://google.serper.dev/jobs",
                                headers=headers, data=payload, timeout=15)
        resp.raise_for_status()
        jobs = []
        for r in resp.json().get("jobs", []):
            job_title = r.get("title", title)
            job_url   = r.get("link", "") or r.get("applyLink", "")
            job_loc   = r.get("location", location)

            if not _is_real_job(job_title, job_url):
                continue
            if not _location_matches(job_loc, country):
                continue   # skip jobs from wrong country

            portal = _portal_from_via(r.get("via", ""))
            jobs.append({
                "title":      job_title,
                "company":    r.get("company", ""),
                "location":   job_loc,
                "country":    country.title(),
                "url":        job_url,
                "snippet":    (r.get("description") or r.get("snippet") or "")[:7000],
                "salary":     r.get("salary", ""),
                "posted":     r.get("date", ""),
                "via":        r.get("via", ""),
                "portal":     portal,
                "source":     "serper_jobs",
            })
        print(f"  [Serper] {len(jobs)} jobs for '{title}' in {location}")
        return jobs
    except Exception as e:
        NOTES.append(f"Serper search failed ({type(e).__name__}).")
        return []

def _portal_from_via(via: str) -> str:
    via_l = via.lower()
    for name in PORTAL_CATALOGUE:
        if name.lower() in via_l:
            return name
    if "indeed"    in via_l: return "Indeed"
    if "linkedin"  in via_l: return "LinkedIn"
    if "glassdoor" in via_l: return "Glassdoor"
    if "seek"      in via_l: return "Seek"
    if "naukri"    in via_l: return "Naukri"
    return "Indeed"

# ---------------------------------------------------------------------------
# RemoteOK — only for remote roles, include regardless of country
# ---------------------------------------------------------------------------

def _search_remoteok(title: str, count: int = 10) -> list:
    try:
        headers = {"User-Agent": "JobLark/4.0"}
        resp    = requests.get("https://remoteok.com/api", headers=headers, timeout=10)
        resp.raise_for_status()
        data    = resp.json()
        jobs    = []
        for r in data[1:]:
            if not isinstance(r, dict): continue
            jt = r.get("position", "")
            if not title_fit(jt, [title]): continue
            if not _is_real_job(jt, r.get("url", "")): continue
            jobs.append({
                "title":      jt,
                "company":    r.get("company", ""),
                "location":   f"Remote, {r.get('location') or ''}".strip(", "),
                "country":    "Remote",
                "url":        r.get("url", ""),
                "snippet":    boards.plain(r.get("description", ""))[:7000],
                "salary":     r.get("salary", ""),
                "posted":     _fmt_date(r.get("date", "")),
                "posted_at":  r.get("date", ""),
                "via":        "RemoteOK",
                "portal":     "RemoteOK",
                "source":     "remoteok_api",
            })
            if len(jobs) >= count: break
        print(f"  [RemoteOK] {len(jobs)} jobs")
        return jobs
    except Exception as e:
        NOTES.append(f"RemoteOK search failed ({type(e).__name__}).")
        return []

# ---------------------------------------------------------------------------
# Arbeitnow — global jobs, filter by location
# ---------------------------------------------------------------------------

def _search_arbeitnow(title: str, location: str, country: str, count: int = 15) -> list:
    try:
        resp = requests.get(
            "https://arbeitnow.com/api/job-board-api",
            params={"search": f"{title} {location}"},
            timeout=10
        )
        resp.raise_for_status()
        jobs = []
        for r in resp.json().get("data", []):
            jt  = r.get("title", title)
            jl  = r.get("location", "")
            url = r.get("url", "")
            if r.get("remote"): jl = f"{jl} (remote)"
            if not _location_matches(jl, country) or not title_fit(jt, [title]): continue
            when = boards._iso((r.get("created_at") or 0) * 1000)
            if not _is_real_job(jt, url, 0): continue
            jobs.append({
                "title":      jt,
                "company":    r.get("company_name", ""),
                "location":   jl or "Remote" if r.get("remote") else jl,
                "country":    country.title(),
                "url":        url,
                "snippet":    boards.plain(r.get("description", ""))[:7000],
                "salary":     "",
                "posted":     _fmt_date(when),
                "posted_at":  when,
                "via":        "Arbeitnow",
                "portal":     "Arbeitnow",
                "source":     "arbeitnow_api",
            })
            if len(jobs) >= count: break
        print(f"  [Arbeitnow] {len(jobs)} jobs")
        return jobs
    except Exception as e:
        NOTES.append(f"Arbeitnow search failed ({type(e).__name__}).")
        return []

# ---------------------------------------------------------------------------
# TheMuse — filter by country
# ---------------------------------------------------------------------------

def _search_themuse(title: str, location: str, country: str, count: int = 10) -> list:
    try:
        resp = requests.get(
            "https://www.themuse.com/api/public/jobs",
            params={"descending": "true", "page": 1, "location": location.title()},
            timeout=10
        )
        resp.raise_for_status()
        jobs = []
        for r in resp.json().get("results", []):
            jt  = r.get("name", "")
            if not title_fit(jt, [title]): continue
            locs = [l.get("name", "") for l in r.get("locations", [])]
            loc  = " / ".join(locs)
            url = r.get("refs", {}).get("landing_page", "")
            if not _is_real_job(jt, url, 0): continue
            jobs.append({
                "title":      jt,
                "company":    r.get("company", {}).get("name", ""),
                "location":   loc,
                "country":    country.title(),
                "url":        url,
                "snippet":    boards.plain(r.get("contents", ""))[:7000],
                "salary":     "",
                "posted":     _fmt_date(r.get("publication_date", "")),
                "posted_at":  r.get("publication_date", ""),
                "via":        "TheMuse",
                "portal":     "TheMuse",
                "source":     "themuse_api",
            })
            if len(jobs) >= count: break
        print(f"  [TheMuse] {len(jobs)} jobs")
        return jobs
    except Exception as e:
        NOTES.append(f"TheMuse search failed ({type(e).__name__}).")
        return []

# ---------------------------------------------------------------------------
# Fit
# ---------------------------------------------------------------------------

MAX_TITLES = 6
AGGREGATORS = ("Adzuna", "RemoteOK", "Arbeitnow", "TheMuse")
LEVELS = {"senior", "sr", "junior", "jr", "lead", "principal", "staff", "head", "chief", "associate", "assistant", "vp",
          "director", "i", "ii", "iii", "iv", "mid", "intern", "internship", "graduate", "executive"}
ROLES = {"engineer", "developer", "manager", "analyst", "scientist", "architect", "designer", "consultant", "specialist",
         "administrator", "officer", "coordinator", "researcher", "accountant", "auditor", "nurse", "recruiter", "owner"}
SAME = {"developer": "engineer", "engineering": "engineer", "programmer": "engineer", "swe": "software", "sre": "reliability",
        "ml": "machine", "ai": "machine", "frontend": "software", "backend": "software", "fullstack": "software",
        "web": "software", "analytics": "data", "bi": "data", "mlops": "machine", "devops": "platform",
        "infrastructure": "platform", "infra": "platform", "cloud": "platform", "reliability": "platform"}
FILLER = {"the", "and", "of", "for", "a", "in", "to", "with", "stack", "site", "learning", "intelligence", "artificial"}
RECRUITERS = re.compile(
    r"\b(recruit(ment|ers?|ing)?|staffing|manpower|headhunt\w*|talent (partners?|solutions|search)|executive search|"
    r"employment agency|personnel|randstad|michael page|page personnel|robert (walters|half)|hays|adecco|kelly services|"
    r"persolkelly|persol|jobstudio|jobster|morgan mckinley|ambition group|reeracoen|cornerstone global|hudson|"
    r"trust recruit|people advantage|scientec|gmp group|bgc group|jac recruitment|charterhouse|argyll scott|"
    r"phaidon|selby jennings|nicoll curtin|ethos beathchapman)\b", re.I)


def _words(title):
    text = re.sub(r"full[ -]stack", "fullstack", title.lower())
    text = re.sub(r"(front|back)[ -]end", r"\1end", text)
    return [w for w in re.findall(r"[a-z+#]+", text) if w not in FILLER and w not in LEVELS]


def title_fit(title: str, wanted: list) -> int:
    """0-100: how close a job title is to the best of the wanted titles."""
    have = _words(title)
    have_all = set(have) | {SAME[w] for w in have if w in SAME}
    best = 0
    for w in wanted:
        want = _words(w)
        roles = {SAME.get(x, x) for x in want if SAME.get(x, x) in ROLES}
        topics = [x for x in want if SAME.get(x, x) not in ROLES]
        if roles and not roles & have_all:
            continue
        exact = sum(t in have for t in topics)
        near = sum(t not in have and SAME.get(t, t) in have_all for t in topics)
        if topics and not exact + near:
            continue
        best = max(best, round(100 * (exact + 0.6 * near) / len(topics)) if topics else 70)
    return best


def _score(resume: dict, job: dict, fit: int) -> int:
    """Title fit plus the share of the candidate's skills the listing names. Ten or more counts as full."""
    skills  = [s.lower() for s in resume.get("skills", []) if s]
    content = f"{job.get('title', '')} {job.get('snippet', '')}".lower()
    matched = sum(1 for s in skills if re.search(rf"(?<![a-z0-9]){re.escape(s)}(?![a-z0-9])", content))
    skill = 100 * min(matched, 10) / min(len(skills), 10) if skills else 0
    return round(0.45 * fit + 0.55 * skill)


def _age_days(job):
    try:
        when = datetime.fromisoformat(str(job.get("posted_at") or "").replace("Z", "+00:00"))
        return (datetime.now(timezone.utc) - (when if when.tzinfo else when.replace(tzinfo=timezone.utc))).days
    except ValueError:
        return None


def company_key(name):
    text = re.sub(r"\b(pte|ltd|inc|llc|limited|private|pvt|corp|co|gmbh|plc|sdn|bhd|singapore)\b", " ", (name or "").lower())
    return re.sub(r"[^a-z0-9]", "", text)


# ---------------------------------------------------------------------------
# Search
# ---------------------------------------------------------------------------

def search(resume: dict, job_titles: list, location: str, portals: list, wanted: list = None,
           stop=lambda: False, say=lambda text: None) -> dict:
    """job_titles are searched for; wanted (default: the same) decides which results count as relevant."""
    NOTES.clear()
    country, prefs = location.lower(), app_settings.get()
    api_key   = app_settings.get_secret("SERPER_API_KEY")
    years     = resume.get("total_experience_years", 0) or 0
    confirmed = {p.lower() for p in portals}
    wanted    = wanted or job_titles
    hidden    = {company_key(c) for c in prefs["hidden_companies"]}
    raw, dropped = [], {}

    if "Company sites" in portals:
        found, problems = boards.fetch_all(stop)
        for jobs in found.values():
            raw += [{**j, "portal": "Company sites", "via": "Company site", "posted": _fmt_date(j.get("posted_at") or "")}
                    for j in jobs]
        say(f"Read {sum(map(len, found.values())):,} openings on {len(found)} company careers boards")
        if problems:
            names = sorted(problems)
            NOTES.append(f"{len(names)} company board{'' if len(names) == 1 else 's'} couldn't be read: {', '.join(names[:8])}{'…' if len(names) > 8 else ''}.")

    titles = job_titles[:MAX_TITLES]
    if len(job_titles) > MAX_TITLES:
        NOTES.append(f"Only the first {MAX_TITLES} job titles were searched.")
    google = [p for p in portals if p not in AGGREGATORS and p != "Company sites"]
    if google and not api_key:
        NOTES.append(f"{', '.join(google)}: add a Serper key in Settings to search these.")
    for title in titles:
        if stop():
            break
        if "Adzuna" in portals:
            raw += _search_adzuna(title, location, country, count=30)
        if "RemoteOK" in portals:
            raw += _search_remoteok(title, count=15)
        if "Arbeitnow" in portals:
            raw += _search_arbeitnow(title, location, country, count=20)
        if "TheMuse" in portals:
            raw += _search_themuse(title, location, country, count=15)
        if google and api_key:
            raw += _search_serper_jobs(title, location, country, api_key, count=20)

    def drop(reason):
        dropped[reason] = dropped.get(reason, 0) + 1

    kept, same_job = {}, {}
    for job in raw:     # company sites come first, so they win over copies elsewhere
        if not str(job.get("url", "")).startswith(("http://", "https://")) or job.get("portal", "").lower() not in confirmed:
            continue
        if not _location_matches(job.get("location", ""), country) and \
                job.get("country_code", "-") != ADZUNA_CC.get(country, ""):
            drop("elsewhere")
            continue
        fit = title_fit(job.get("title", ""), wanted)
        if not fit or not _is_real_job(job.get("title", ""), job["url"], years):
            drop("other roles")
            continue
        company = (job.get("company") or "").strip()
        if not company:
            drop("no employer named")
            continue
        if company_key(company) in hidden:
            drop("companies you hid")
            continue
        if prefs["hide_recruiters"] and RECRUITERS.search(company):
            drop("recruitment agencies")
            continue
        age = _age_days(job)
        if age is not None and age > prefs["max_age_days"] and job["portal"] != "Company sites":
            drop("old listings")
            continue
        job = {**job, "id": db.job_key(job)}
        twin = (company_key(company), " ".join(sorted(_words(job["title"]))), job["title"].lower())
        if job["id"] in kept or twin in same_job:
            continue
        info = PORTAL_CATALOGUE.get(job["portal"], {})
        job.update(match_score=_score(resume, job, fit), tier=info.get("tier", 2), auth_required=info.get("auth", "optional"))
        kept[job["id"]] = same_job[twin] = job

    found = sorted(kept.values(), key=lambda j: (-j["match_score"], j["portal"] != "Company sites"))
    return {"jobs": found, "notes": list(dict.fromkeys(NOTES)), "dropped": dropped}
