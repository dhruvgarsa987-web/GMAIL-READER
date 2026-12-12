"""Shared helpers: paths, .env loading, preferences and digest storage."""
import json
import os
from datetime import datetime
from zoneinfo import ZoneInfo

TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS_DIR)
DATA_DIR = os.path.join(ROOT, "data")
DIGEST_DIR = os.path.join(DATA_DIR, "digests")
PREFS_PATH = os.path.join(DATA_DIR, "preferences.json")
TMP_DIR = os.path.join(ROOT, ".tmp")

DEFAULT_PREFERENCES = {
    "digest_time": "20:00",
    "timezone": "UTC",
    "categories": ["primary", "updates", "promotions"],
    "unread_only": False,
    "include_senders": [],
    "exclude_senders": [],
    "include_keywords": [],
    "exclude_keywords": [],
    "max_emails": 100,
    "summary_style": "bullets",
    "language": "en",
}


def load_env():
    """Load KEY=VALUE lines from the project .env into os.environ (no overwrite)."""
    env_path = os.path.join(ROOT, ".env")
    if not os.path.isfile(env_path):
        return
    with open(env_path, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def now_in_timezone(tz_name):
    try:
        tz = ZoneInfo(tz_name)
    except Exception:
        tz = ZoneInfo("UTC")
    return datetime.now(tz)


def load_preferences():
    prefs = dict(DEFAULT_PREFERENCES)
    if os.path.isfile(PREFS_PATH):
        try:
            with open(PREFS_PATH, "r", encoding="utf-8") as fh:
                stored = json.load(fh)
            if isinstance(stored, dict):
                prefs.update(stored)
        except (json.JSONDecodeError, OSError):
            pass
    return prefs


def _clean_str_list(value):
    if not isinstance(value, list):
        return []
    return [str(v).strip() for v in value if str(v).strip()]


def sanitize_preferences(raw):
    prefs = dict(DEFAULT_PREFERENCES)
    if not isinstance(raw, dict):
        return prefs
    prefs.update(raw)
    prefs["categories"] = _clean_str_list(prefs.get("categories"))
    prefs["include_senders"] = _clean_str_list(prefs.get("include_senders"))
    prefs["exclude_senders"] = _clean_str_list(prefs.get("exclude_senders"))
    prefs["include_keywords"] = _clean_str_list(prefs.get("include_keywords"))
    prefs["exclude_keywords"] = _clean_str_list(prefs.get("exclude_keywords"))
    prefs["unread_only"] = bool(prefs.get("unread_only"))
    try:
        prefs["max_emails"] = max(1, min(500, int(prefs.get("max_emails", 100))))
    except (TypeError, ValueError):
        prefs["max_emails"] = 100
    digest_time = str(prefs.get("digest_time") or "20:00")
    parts = digest_time.split(":")
    if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
        prefs["digest_time"] = f"{int(parts[0]):02d}:{int(parts[1]):02d}"
    else:
        prefs["digest_time"] = "20:00"
    return prefs


def save_preferences(raw):
    prefs = sanitize_preferences(raw)
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(PREFS_PATH, "w", encoding="utf-8") as fh:
        json.dump(prefs, fh, indent=2)
    return prefs


def digest_path_for(date_str):
    return os.path.join(DIGEST_DIR, f"{date_str}.json")


def save_digest(digest):
    os.makedirs(DIGEST_DIR, exist_ok=True)
    with open(digest_path_for(digest["date"]), "w", encoding="utf-8") as fh:
        json.dump(digest, fh, indent=2, ensure_ascii=False)
    return digest


def latest_digest():
    if not os.path.isdir(DIGEST_DIR):
        return None
    files = [f for f in os.listdir(DIGEST_DIR) if f.endswith(".json")]
    if not files:
        return None
    newest = max(files, key=lambda f: os.path.getmtime(os.path.join(DIGEST_DIR, f)))
    try:
        with open(os.path.join(DIGEST_DIR, newest), "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (json.JSONDecodeError, OSError):
        return None


def load_digest(date_str):
    """Load a digest by date string (YYYY-MM-DD)."""
    path = digest_path_for(date_str)
    if not os.path.isfile(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (json.JSONDecodeError, OSError):
        return None
