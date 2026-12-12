# Workflow: Daily Gmail Digest

## Objective

Once a day, at the time and timezone the user chose in the app, read **only**
the Gmail messages received today that match the user's saved preferences,
summarize them with Claude into Urgent / Actions / FYI / Newsletters, save the
digest, and show it in the app over the DitherVeil background.

## Inputs

- `data/preferences.json` — digest_time, timezone, categories, unread_only,
  include/exclude senders and keywords, max_emails, summary_style, language.
  (Edited from the Preferences tab; defaults live in `tools/common.py`.)
- `credentials.json` (or the downloaded `client_secret_*.json`) — Google OAuth
  client. Never commit it.
- `token.json` — created on first interactive authorization. Never commit it.
- `.env` — `ANTHROPIC_API_KEY` (and optional `ANTHROPIC_MODEL`). Never commit it.

## Steps (deterministic tools do the work; the agent only coordinates)

1. `tools/scheduler.py` checks the clock every 30 seconds.
   - "Today" is the calendar date in the user's saved timezone.
   - If the current time is at or past `digest_time` and no digest file exists
     for today (`data/digests/YYYY-MM-DD.json`), it triggers generation.
   - The same generation can be triggered immediately from the app
     ("Run digest now" → `POST /api/run-now`).
2. `tools/gmail_fetch.py` builds ONE Gmail search query from the preferences:
   `after:`/`before:` for today in the user's timezone, `in:inbox`,
   `category:` terms (braced OR when several), `is:unread` if set,
   `from:`/`-from:` filters, keyword / `-keyword` filters.
   It paginates `messages.list`, fetches each message, and extracts
   From / Subject / Date / plain-text body (truncated per email).
   Raw fetched mail is cached in `.tmp/emails-YYYY-MM-DD.json` (disposable).
3. `tools/summarize.py` sends the emails to the Claude API with instructions
   to return strict JSON: `headline`, `urgent[]`, `actions[]`, `fyi[]`,
   `newsletters[]`. Every email is categorized exactly once; `action` holds a
   concrete next step when one exists. Style and language come from preferences.
4. `tools/scheduler.py` saves the digest to `data/digests/YYYY-MM-DD.json`.
   `tools/server.py` serves it at `GET /api/digest/latest`; the frontend
   renders it (and falls back to sample data in demo mode).

## Edge cases learned / rules

- **No automatic browser auth from the server.** If `token.json` is missing or
  expired, generation fails with a clear message. The user connects Gmail once
  by running `python tools/gmail_fetch.py --auth` in a terminal and approving
  Google's consent screen (their Gmail must be a Test User on the OAuth
  consent screen until the app is verified).
- **Duplicate runs:** one digest file per date; the scheduler checks for an
  existing file before generating, and generation holds a lock.
- **Zero matching emails:** still save a digest saying no mail matched the
  preferences, so the user sees the app ran.
- **Missing Anthropic key:** summarization fails with setup instructions; never
  fabricate a summary from real mail.
- **Long mail:** bodies are truncated before the API call; `max_emails`
  (preference, default 100) caps the day's volume and API cost.
- **Paid API calls:** if the Claude call fails (rate limit, bad key), check
  with the user before retrying repeatedly.
- **Secrets:** keys only in `.env`; Google files (`credentials.json`,
  `token.json`, `client_secret_*.json`) stay gitignored and local.

## Run / verify

```powershell
python -m pip install -r requirements.txt
python tools/gmail_fetch.py --auth   # once: browser approval -> token.json
python tools/server.py               # backend + daily scheduler on :8000
```

Frontend (separate terminal): `npm --prefix frontend run dev` → http://localhost:5173
Then in the app: set preferences, click "Run digest now", confirm the digest appears.
