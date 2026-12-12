"""Fetch today's Gmail matching the user's preferences (read-only).

Usage:
  python tools/gmail_fetch.py --auth    # one-time browser approval -> token.json
  python tools/gmail_fetch.py --test    # fetch with saved prefs, print subjects
"""
import base64
import glob
import json
import os
import re
import sys
from datetime import timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import ROOT, TMP_DIR, load_env, load_preferences, now_in_timezone  # noqa: E402
from storage import save_token, load_token, connected as storage_connected

SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]
CATEGORY_MAP = {
    "primary": "category:primary",
    "updates": "category:updates",
    "promotions": "category:promotions",
    "social": "category:social",
    "forums": "category:forums",
}


class GmailError(RuntimeError):
    pass


def find_credentials_file():
    """Find Google OAuth credentials file or configuration.

    Priority:
    1. Individual env vars (GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET) - Best for Vercel Hobby
    2. GOOGLE_CREDENTIALS env var - if it's a file path or inline JSON
    3. credentials.json in project root
    4. client_secret*.json in project root
    """
    load_env()

    # 1. Check for individual env vars first (Hobby plan friendly)
    if os.environ.get("GOOGLE_CLIENT_ID") and os.environ.get("GOOGLE_CLIENT_SECRET"):
        return "ENV_VARS"

    candidates = []
    env_path = os.environ.get("GOOGLE_CREDENTIALS")
    if env_path:
        # If it's a file path (Render mounts secret files at /etc/secrets/...)
        if os.path.isfile(env_path):
            candidates.append(env_path)
        # If it's inline JSON content, write to temp file
        elif env_path.strip().startswith("{"):
            import tempfile
            with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as tf:
                tf.write(env_path)
                candidates.append(tf.name)
        else:
            candidates.append(env_path)

    candidates.append(os.path.join(ROOT, "credentials.json"))
    candidates.extend(sorted(glob.glob(os.path.join(ROOT, "client_secret*.json"))))

    for path in candidates:
        if path and os.path.isfile(path):
            return path
    return None


def credentials_present():
    """Check if Google OAuth credentials are available (file or env vars)."""
    # Check individual env vars first (works on Hobby plan)
    if os.environ.get("GOOGLE_CLIENT_ID") and os.environ.get("GOOGLE_CLIENT_SECRET"):
        return True
    return find_credentials_file() is not None


def has_oauth_credentials():
    """Check if Google OAuth credentials file is present."""
    return credentials_present()


def has_user_token():
    """Check if saved Gmail user token exists."""
    return connected()


def connected():
    return storage_connected("gmail")


def get_service(interactive=False):
    """Build an authorized Gmail service. Only --auth (interactive) may open a browser."""
    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build
    except ImportError as exc:
        raise GmailError(
            "Google API libraries are not installed. Run: python -m pip install -r requirements.txt"
        ) from exc

    creds_data = load_token("gmail")
    creds = None
    if creds_data:
        try:
            creds = Credentials.from_authorized_user_info(creds_data, SCOPES)
        except Exception as exc:
            raise GmailError(f"Saved token is unreadable ({exc}). Re-run: python tools/gmail_fetch.py --auth") from exc

    if creds and creds.valid:
        return build("gmail", "v1", credentials=creds)

    if creds and creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
            # Convert Credentials object back to JSON-serializable dict
            # creds.to_json() returns a string, we need a dict for save_token
            refreshed_data = json.loads(creds.to_json())
            save_token("gmail", refreshed_data)
        except Exception as exc:
            raise GmailError(
                f"Your saved Gmail connection expired and could not refresh ({exc}). "
                "Re-run: python tools/gmail_fetch.py --auth"
            ) from exc
    elif interactive:
        cred_path = find_credentials_file()
        if not cred_path:
            raise GmailError("No Google credentials found.")

        from google_auth_oauthlib.flow import InstalledAppFlow
        if cred_path == "ENV_VARS":
            config = {
                "web": {
                    "client_id": os.environ.get("GOOGLE_CLIENT_ID"),
                    "client_secret": os.environ.get("GOOGLE_CLIENT_SECRET"),
                    "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                    "token_uri": "https://oauth2.googleapis.com/token",
                    "project_id": os.environ.get("GOOGLE_PROJECT_ID", "gmail-digest-app")
                }
            }
            flow = InstalledAppFlow.from_client_config(config, SCOPES)
        else:
            flow = InstalledAppFlow.from_client_secrets_file(cred_path, SCOPES)
        creds = flow.run_local_server(port=0)
    else:
        # Check if we can build flow from config even if not interactive
        # This is needed for the serverless callback
        cred_path = find_credentials_file()
        if not cred_path:
            raise GmailError("Gmail is not connected yet and no credentials found.")

        # If we have a token (above) it would have returned.
        # If we reach here, we need to auth, but we can't be interactive.
        raise GmailError(
            "Gmail is not connected yet. Visit the app and click 'Connect Gmail' to authorize."
        )

    if creds and creds.valid:
        save_token("gmail", json.loads(creds.to_json()))
        return build("gmail", "v1", credentials=creds)
    raise GmailError("Gmail authorization failed.")


def build_query(prefs, day):
    """Turn preferences + a date into one Gmail search query (after: is exclusive)."""
    parts = [
        f"after:{day:%Y/%m/%d}",
        f"before:{day + timedelta(days=1):%Y/%m/%d}",
        "in:inbox",
    ]
    categories = [c for c in (prefs.get("categories") or []) if c in CATEGORY_MAP]
    terms = [CATEGORY_MAP[c] for c in categories]
    if 0 < len(terms) < len(CATEGORY_MAP):
        parts.append("{" + " ".join(terms) + "}" if len(terms) > 1 else terms[0])
    if prefs.get("unread_only"):
        parts.append("is:unread")
    include_senders = prefs.get("include_senders") or []
    if include_senders:
        parts.append("(" + " OR ".join(f"from:{s}" for s in include_senders) + ")")
    for sender in prefs.get("exclude_senders") or []:
        parts.append(f"-from:{sender}")
    for keyword in prefs.get("include_keywords") or []:
        parts.append(f'"{keyword}"' if " " in keyword else keyword)
    for keyword in prefs.get("exclude_keywords") or []:
        parts.append(f'-"{keyword}"' if " " in keyword else f"-{keyword}")
    return " ".join(parts)


def _decode_body(data):
    if not data:
        return ""
    try:
        return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4)).decode("utf-8", errors="replace")
    except Exception:
        return ""


def _extract_text(payload):
    """Return plain-text body, falling back to stripped HTML."""
    plain = ""
    html = ""

    def walk(part):
        nonlocal plain, html
        mime = part.get("mimeType", "")
        body_data = (part.get("body") or {}).get("data")
        if mime == "text/plain" and body_data and not plain:
            plain = _decode_body(body_data)
        elif mime == "text/html" and body_data and not html:
            html = _decode_body(body_data)
        for sub in part.get("parts") or []:
            walk(sub)

    walk(payload or {})
    if plain.strip():
        return plain
    stripped = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", html, flags=re.S | re.I)
    stripped = re.sub(r"<[^>]+>", " ", stripped)
    return re.sub(r"\s+", " ", stripped).strip()


def _parse_message(message):
    headers = {}
    for header in (message.get("payload") or {}).get("headers") or []:
        headers[header.get("name", "").lower()] = header.get("value", "")
    body = _extract_text(message.get("payload") or {})
    return {
        "id": message.get("id", ""),
        "from": headers.get("from", "(unknown sender)"),
        "subject": headers.get("subject", "(no subject)"),
        "date": headers.get("date", ""),
        "snippet": message.get("snippet", ""),
        "body": re.sub(r"\s+", " ", body).strip()[:4000],
    }


def fetch_emails(prefs, day, service=None):
    """Fetch up to prefs['max_emails'] messages for `day` (a date) matching prefs."""
    service = service or get_service(interactive=False)
    max_emails = int(prefs.get("max_emails") or 100)
    query = build_query(prefs, day)

    ids = []
    page_token = None
    while len(ids) < max_emails:
        request = service.users().messages().list(
            userId="me", q=query, maxResults=min(100, max_emails - len(ids)), pageToken=page_token
        )
        response = request.execute()
        ids.extend(m["id"] for m in response.get("messages", []))
        page_token = response.get("nextPageToken")
        if not page_token:
            break

    emails = []
    for msg_id in ids[:max_emails]:
        message = service.users().messages().get(userId="me", id=msg_id, format="full").execute()
        emails.append(_parse_message(message))

    os.makedirs(TMP_DIR, exist_ok=True)
    cache_path = os.path.join(TMP_DIR, f"emails-{day.isoformat()}.json")
    with open(cache_path, "w", encoding="utf-8") as fh:
        json.dump({"query": query, "emails": emails}, fh, indent=2, ensure_ascii=False)
    return emails


def today_for_prefs(prefs):
    return now_in_timezone(prefs.get("timezone") or "UTC").date()


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    prefs = load_preferences()
    if "--auth" in argv:
        service = get_service(interactive=True)
        profile = service.users().getProfile(userId="me").execute()
        print(f"Connected. Gmail account: {profile.get('emailAddress')}")
        print("token.json saved — the app can now read (never send) your mail.")
        return 0
    # default / --test
    day = today_for_prefs(prefs)
    try:
        emails = fetch_emails(prefs, day)
    except GmailError as exc:
        print(str(exc))
        return 1
    print(f"Query for {day}: {build_query(prefs, day)}")
    print(f"Fetched {len(emails)} email(s):")
    for email in emails:
        print(f"- {email['from']} | {email['subject']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
