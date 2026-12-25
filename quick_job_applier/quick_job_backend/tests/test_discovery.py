import pytest

import app_settings
import boards
from tools import job_searcher as js

GREENHOUSE = {"jobs": [
    {"title": "Data Engineer", "absolute_url": "https://x.example/1", "location": {"name": "Singapore, Singapore"},
     "content": "&lt;p&gt;Python &amp;amp; Airflow&lt;/p&gt;", "first_published": "2024-01-01T00:00:00Z"},
    {"title": "Data Engineer", "absolute_url": "https://x.example/2", "location": {"name": "Austin, US"}, "content": ""},
    {"title": "Data Entry Clerk", "absolute_url": "https://x.example/3", "location": {"name": "Singapore"}, "content": ""}]}
LEVER = [{"text": "Data Engineer", "hostedUrl": "https://l.example/1", "categories": {"location": "KL", "allLocations": ["KL", "Singapore"]},
          "descriptionPlain": "SQL", "lists": [{"text": "You", "content": "<li>Know Spark</li>"}], "createdAt": 1766000000000,
          "salaryRange": {"min": 90000, "max": 120000, "currency": "SGD"}}]
ASHBY = {"jobs": [{"title": "Hidden", "isListed": False, "jobUrl": "https://a.example/0"},
                  {"title": "Data Engineer", "location": "London", "secondaryLocations": [{"location": "Singapore"}],
                   "jobUrl": "https://a.example/1", "descriptionPlain": "Python", "publishedAt": "2026-12-01T00:00:00Z",
                   "compensation": {"compensationTierSummary": "S$100K"}}]}


class Reply:
    def __init__(self, data, status=200):
        self.data, self.status_code, self.ok = data, status, status < 400

    def json(self):
        return self.data


@pytest.fixture
def feeds(monkeypatch):
    def get(url, **_):
        if "greenhouse" in url:
            return Reply(GREENHOUSE)
        if "lever" in url:
            return Reply(LEVER)
        if "ashby" in url:
            return Reply(ASHBY)
        return Reply({}, 404)
    monkeypatch.setattr(boards.requests, "get", get)
    monkeypatch.setattr(boards.db, "cache_get", lambda *a, **k: None)
    monkeypatch.setattr(boards, "BUILT_IN", [{"name": "Gee", "ats": "greenhouse", "token": "gee"}, {"name": "Lev", "ats": "lever", "token": "lev"},
                                              {"name": "Ash", "ats": "ashby", "token": "ash"}, {"name": "Gone", "ats": "smartrecruiters", "token": "gone"}])


def test_company_boards_are_read_filtered_and_explained(feeds):
    r = js.search({"skills": ["Python", "Airflow"]}, ["Data Engineer"], "singapore", ["Company sites"])
    assert {j["company"] for j in r["jobs"]} == {"Gee", "Lev", "Ash"}
    gee = next(j for j in r["jobs"] if j["company"] == "Gee")
    assert gee["snippet"] == "Python & Airflow" and gee["match_score"] == 100
    lev = next(j for j in r["jobs"] if j["company"] == "Lev")
    assert "Know Spark" in lev["snippet"] and lev["salary"] == "SGD 90,000 – 120,000"
    assert r["dropped"] == {"elsewhere": 1, "other roles": 1} and "Gone" in r["notes"][0]


def test_hidden_companies_and_recruiters_stay_out(feeds, monkeypatch):
    monkeypatch.setattr(boards, "BUILT_IN", [{"name": "Acme Recruitment Pte Ltd", "ats": "greenhouse", "token": "a"},
                                              {"name": "Lev Pte. Ltd.", "ats": "lever", "token": "l"}])
    app_settings.update({"hidden_companies": ["LEV"]})
    r = js.search({"skills": []}, ["Data Engineer"], "singapore", ["Company sites"])
    app_settings.update({"hidden_companies": []})
    assert r["jobs"] == [] and r["dropped"]["recruitment agencies"] == 1 and r["dropped"]["companies you hid"] == 1


@pytest.mark.parametrize("place,country,ok", [("Miami", "malaysia", False), ("Remote, US", "singapore", False), ("Remote", "singapore", True),
                                              ("Remote - APAC", "singapore", True), ("Casablanca", "canada", False), ("", "singapore", False)])
def test_places(place, country, ok):
    assert js._location_matches(place, country) is ok


@pytest.mark.parametrize("title,wanted,ok", [("Data Entry Clerk", "Data Engineer", False), ("Backend Engineer", "Software Engineer", True),
                                             ("Product Manager", "Project Manager", False), ("Senior Data Engineer II", "Data Engineer", True)])
def test_title_fit(title, wanted, ok):
    assert bool(js.title_fit(title, [wanted])) is ok


def test_internal_is_not_an_internship():
    assert js._is_real_job("Internal Tools Engineer", "https://x.example", 5)
    assert not js._is_real_job("Software Engineer Intern", "https://x.example", 5)


@pytest.mark.parametrize("link,want", [
    ("https://job-boards.greenhouse.io/okx/jobs/1", ("greenhouse", "okx")), ("jobs.lever.co/shopback-2", ("lever", "shopback-2")),
    ("https://boards.greenhouse.io/embed/job_board?for=stripe", ("greenhouse", "stripe")), ("https://jobs.ashbyhq.com/exa/abc", ("ashby", "exa"))])
def test_links(link, want):
    assert boards.parse_link(link) == want


@pytest.mark.parametrize("link", ["https://evil.example/okx", "http://127.0.0.1:80/x", "https://greenhouse.io.evil.example/x", "https://jobs.lever.co/"])
def test_other_links_are_refused(link):
    with pytest.raises(boards.BoardError):
        boards.parse_link(link)
