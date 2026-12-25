# Hirelark

A Mac app that finds jobs, helps you tailor your resume, and fills in application forms. You review each form and click Submit yourself.

## Install

1. Build the app: `quick_job_applier/mac/build_app.sh ~/Applications`
2. Open Hirelark from Spotlight. The first launch takes a few minutes to set up.
3. If macOS blocks it, open System Settings > Privacy & Security and choose Open Anyway.

You need macOS 12 or later and an internet connection. Hirelark uses Google Chrome if you have it, and downloads a browser if you don't. Build again after changing the code; your data is kept.

## First run

Open **Settings** and set up:

| What | Why |
|---|---|
| An AI service | Reads your resume and suggests wording. Use a key from Groq, Gemini, OpenAI or Anthropic, or choose Ollama. |
| Adzuna ID and key | Adds Adzuna listings. |
| Serper key | Adds listings from LinkedIn, Indeed, JobStreet, Glassdoor and others through Google Jobs. |

Arbeitnow, RemoteOK and TheMuse need no key.

## How applying works

1. Hirelark opens the exact link of the job you chose in its own browser window.
2. You sign in if the site asks. The browser profile is saved, so sign-ins last between sessions. Hirelark never fills in sign-in pages.
3. It fills empty fields it recognises and attaches your resume. It doesn't answer salary, visa, diversity or consent questions.
4. You check the form and click Submit on the page.
5. The job is marked submitted when the site shows a confirmation, or when you say so.

Hirelark doesn't fill in Naukri or MyCareersFuture pages, and leaves LinkedIn alone unless you turn it on in Settings. LinkedIn restricts automation tools and could limit your account.

Some sites, and "Sign in with Google", may refuse a browser that is being automated. Use the site's email sign-in, or apply in your normal browser.

## Resume changes

The AI only suggests new wording for existing bullet points. Code then rejects suggestions with numbers, named tools, or leadership words that the original doesn't support. This check can't catch everything, so read each change before you tick it. Unticked bullets stay exactly as they were.

## Privacy

- Online AI services receive your resume text. With Ollama selected, it stays on your Mac.
- API keys are in the macOS Keychain.
- Everything else is in `~/Library/Application Support/Hirelark`. Delete that folder to erase your data.

## Uninstall

Quit Hirelark and drag it to the Trash. To erase your data too, delete the folder above, and remove the "Hirelark" entries in Keychain Access.

## Development

```bash
cd quick_job_applier/quick_job_backend
python3.13 -m venv ~/hirelark-venv && source ~/hirelark-venv/bin/activate
pip install -r requirements.txt pytest httpx && playwright install chromium
python -m pytest tests                                          # uses a fake job site
HIRELARK_DEV=1 uvicorn job_apply_api:app --port 8001            # backend

cd ../quick_job_ui
npm install && npm run dev                                      # screens, with live reload
npm run build                                                   # writes ../quick_job_backend/webui
```

`HIRELARK_DEV=1` turns off the launch token, so use it only while developing.

| File | Does |
|---|---|
| `apply_engine.py` | Opens jobs, fills forms, watches for confirmation |
| `tailor.py` | Wording suggestions, claim checks, PDF editing |
| `llm.py` | AI services |
| `job_apply_api.py` | Local API |
| `desktop_app.py` | Mac window |
