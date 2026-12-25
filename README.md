# JobLark

A Mac app with an agent that finds jobs that suit you, explains why, and drafts your applications. You approve the wording, review each form and click Submit yourself.

## Install

1. Build the app: `quick_job_applier/mac/build_app.sh ~/Applications`
2. Open JobLark from Spotlight. The first launch takes a few minutes to set up.
3. If macOS blocks it, open System Settings > Privacy & Security and choose Open Anyway.

You need macOS 12 or later and an internet connection. JobLark uses Google Chrome if you have it, and downloads a browser if you don't. Build again after changing the code; your data is kept.

## First run

Open **Settings** and set up:

| What | Why |
|---|---|
| An AI service | Reads your resume and suggests wording. Use a key from Groq, Gemini, OpenAI or Anthropic, or choose Ollama. |
| Adzuna ID and key | Adds Adzuna listings. |
| Serper key | Adds listings from LinkedIn, Indeed, JobStreet, Glassdoor and others through Google Jobs. |

Arbeitnow, RemoteOK and TheMuse need no key.

## What the agent does

1. **Plans:** reads your resume, titles and instructions ("must have", "avoid"), and adds other titles employers use for the same work.
2. **Searches:** reads companies' own careers boards first, then any job sites you select.
3. **Filters:** leaves out other countries, unrelated roles, recruitment agencies, unnamed employers, old job-site listings and companies you hid.
4. **Judges:** reads up to 48 listings per run and scores each one, with reasons and concerns.
5. **Rethinks:** if there are too few good matches, it tries new titles, for up to three rounds.
6. **Drafts:** suggests resume wording and a cover letter for your best matches.

It stops there. It never submits an application or approves wording. If you turn on the daily search, it looks for new jobs once a day while the app is open.

## Where jobs come from

`quick_job_backend/memory/companies.json` lists companies with public boards on Greenhouse, Lever or Ashby, chosen mainly for roles in Singapore. Boards move and close, so the app checks each one when it searches and shows any it couldn't read in Settings. You can add a company there by pasting a careers board link, or remove one.

## How applying works

1. JobLark opens the exact link of the job you chose in its own browser window.
2. You sign in if the site asks. The browser profile is saved, so sign-ins last between sessions. JobLark never fills in sign-in pages.
3. It fills empty fields it recognises and attaches your resume. It doesn't answer salary, visa, diversity or consent questions.
4. You check the form and click Submit on the page.
5. The job is marked submitted when the site shows a confirmation, or when you say so.

JobLark doesn't fill in Naukri or MyCareersFuture pages, and leaves LinkedIn alone unless you turn it on in Settings. LinkedIn restricts automation tools and could limit your account.

Some sites, and "Sign in with Google", may refuse a browser that is being automated. Use the site's email sign-in, or apply in your normal browser.

## Resume changes

The AI only suggests new wording for existing bullet points. Code then rejects suggestions with numbers, named tools, or leadership words that the original doesn't support. This check can't catch everything, so read each change before you tick it. Unticked bullets stay exactly as they were.

## Privacy

- Online AI services receive your resume text and the job listings. With Ollama selected, it stays on your Mac.
- API keys are in the macOS Keychain.
- Everything else is in `~/Library/Application Support/JobLark`. Delete that folder to erase your data.

## Uninstall

Quit JobLark and drag it to the Trash. To erase your data too, delete the folder above, and remove the "JobLark" entries in Keychain Access.

## Development

```bash
cd quick_job_applier/quick_job_backend
python3.13 -m venv ~/joblark-venv && source ~/joblark-venv/bin/activate
pip install -r requirements.txt pytest httpx && playwright install chromium
python -m pytest tests                                          # uses a fake job site
JOBLARK_DEV=1 uvicorn job_apply_api:app --port 8001            # backend

cd ../quick_job_ui
npm install && npm run dev                                      # screens, with live reload
npm run build                                                   # writes ../quick_job_backend/webui
```

`JOBLARK_DEV=1` turns off the launch token, so use it only while developing.

| File | Does |
|---|---|
| `agent.py` | Plans, searches, judges, rethinks and drafts |
| `boards.py` | Reads companies' careers boards |
| `tools/job_searcher.py` | Job sites, filtering and ranking |
| `apply_engine.py` | Opens jobs, fills forms, watches for confirmation |
| `tailor.py` | Wording suggestions, claim checks, PDF editing |
| `llm.py` | AI services |
| `job_apply_api.py` | Local API |
| `desktop_app.py` | Mac window |
