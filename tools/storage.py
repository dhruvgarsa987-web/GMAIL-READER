"""Storage abstraction: filesystem (local) or PostgreSQL (Vercel/production)."""
import json
import os
import sys
from datetime import datetime, date
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import (  # noqa: E402
    DEFAULT_PREFERENCES,
    DATA_DIR,
    DIGEST_DIR,
    PREFS_PATH,
    TMP_DIR,
    load_env,
    now_in_timezone,
    sanitize_preferences,
)

# Database connection (Vercel Postgres uses POSTGRES_URL or DATABASE_URL)
DB_URL = os.environ.get("POSTGRES_URL") or os.environ.get("DATABASE_URL")

USE_DB = DB_URL is not None


def get_db_conn():
    """Get a database connection. Caller must close."""
    if not USE_DB:
        return None
    try:
        import psycopg
        return psycopg.connect(DB_URL)
    except Exception:
        return None


def init_db():
    """Create tables if they don't exist."""
    if not USE_DB:
        # Local filesystem - ensure directories exist
        Path(DATA_DIR).mkdir(parents=True, exist_ok=True)
        Path(DIGEST_DIR).mkdir(parents=True, exist_ok=True)
        Path(TMP_DIR).mkdir(parents=True, exist_ok=True)
        return

    conn = get_db_conn()
    if not conn:
        # Fallback to filesystem
        Path(DATA_DIR).mkdir(parents=True, exist_ok=True)
        Path(DIGEST_DIR).mkdir(parents=True, exist_ok=True)
        Path(TMP_DIR).mkdir(parents=True, exist_ok=True)
        return

    with conn.cursor() as cur:
        cur.execute("""
            CREATE TABLE IF NOT EXISTS preferences (
                key TEXT PRIMARY KEY,
                value JSONB NOT NULL
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS digests (
                date TEXT PRIMARY KEY,
                data JSONB NOT NULL,
                created_at TIMESTAMP DEFAULT NOW()
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS tokens (
                provider TEXT PRIMARY KEY,
                token_data JSONB NOT NULL,
                updated_at TIMESTAMP DEFAULT NOW()
            )
        """)
    conn.commit()
    conn.close()


# Initialize on import
init_db()


# ---------- Preferences ----------

def load_preferences():
    """Load user preferences from DB or filesystem."""
    load_env()

    if USE_DB:
        conn = get_db_conn()
        if conn:
            try:
                with conn.cursor() as cur:
                    cur.execute("SELECT value FROM preferences WHERE key = 'user'")
                    row = cur.fetchone()
                    if row:
                        prefs = dict(DEFAULT_PREFERENCES)
                        prefs.update(row[0])
                        conn.close()
                        return prefs
            except Exception:
                pass
            finally:
                conn.close()

    # Fallback to filesystem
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


def save_preferences(raw):
    """Save user preferences to DB or filesystem."""
    prefs = sanitize_preferences(raw)

    if USE_DB:
        conn = get_db_conn()
        if conn:
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        "INSERT INTO preferences (key, value) VALUES ('user', %s) "
                        "ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value",
                        (json.dumps(prefs),)
                    )
                conn.commit()
                conn.close()
                return prefs
            except Exception:
                pass
            finally:
                conn.close()

    # Fallback to filesystem
    Path(DATA_DIR).mkdir(parents=True, exist_ok=True)
    with open(PREFS_PATH, "w", encoding="utf-8") as fh:
        json.dump(prefs, fh, indent=2)
    return prefs


# ---------- Digests ----------

def digest_path_for(date_str):
    return os.path.join(DIGEST_DIR, f"{date_str}.json")


def save_digest(digest):
    """Save digest to DB or filesystem."""
    if USE_DB:
        conn = get_db_conn()
        if conn:
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        "INSERT INTO digests (date, data) VALUES (%s, %s) "
                        "ON CONFLICT (date) DO UPDATE SET data = EXCLUDED.data",
                        (digest["date"], json.dumps(digest))
                    )
                conn.commit()
                conn.close()
                return digest
            except Exception:
                pass
            finally:
                conn.close()

    # Fallback to filesystem
    Path(DIGEST_DIR).mkdir(parents=True, exist_ok=True)
    with open(digest_path_for(digest["date"]), "w", encoding="utf-8") as fh:
        json.dump(digest, fh, indent=2, ensure_ascii=False)
    return digest


def load_digest(date_str):
    """Load digest by date from DB or filesystem."""
    if USE_DB:
        conn = get_db_conn()
        if conn:
            try:
                with conn.cursor() as cur:
                    cur.execute("SELECT data FROM digests WHERE date = %s", (date_str,))
                    row = cur.fetchone()
                    if row:
                        conn.close()
                        return row[0]
            except Exception:
                pass
            finally:
                conn.close()

    # Fallback to filesystem
    path = digest_path_for(date_str)
    if not os.path.isfile(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (json.JSONDecodeError, OSError):
        return None


def latest_digest():
    """Load the most recent digest from DB or filesystem."""
    if USE_DB:
        conn = get_db_conn()
        if conn:
            try:
                with conn.cursor() as cur:
                    cur.execute("SELECT data FROM digests ORDER BY created_at DESC LIMIT 1")
                    row = cur.fetchone()
                    if row:
                        conn.close()
                        return row[0]
            except Exception:
                pass
            finally:
                conn.close()

    # Fallback to filesystem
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


# ---------- Tokens (OAuth) ----------

def save_token(provider, token_data):
    """Save OAuth token to DB or filesystem."""
    if USE_DB:
        conn = get_db_conn()
        if conn:
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        "INSERT INTO tokens (provider, token_data) VALUES (%s, %s) "
                        "ON CONFLICT (provider) DO UPDATE SET token_data = EXCLUDED.token_data, updated_at = NOW()",
                        (provider, json.dumps(token_data))
                    )
                conn.commit()
                conn.close()
                return True
            except Exception:
                pass
            finally:
                conn.close()

    # Fallback to filesystem
    token_path = os.path.join(os.path.dirname(PREFS_PATH), f"{provider}_token.json")
    Path(DATA_DIR).mkdir(parents=True, exist_ok=True)
    with open(token_path, "w", encoding="utf-8") as fh:
        json.dump(token_data, fh, indent=2)
    return True


def load_token(provider):
    """Load OAuth token from DB or filesystem."""
    if USE_DB:
        conn = get_db_conn()
        if conn:
            try:
                with conn.cursor() as cur:
                    cur.execute("SELECT token_data FROM tokens WHERE provider = %s", (provider,))
                    row = cur.fetchone()
                    if row:
                        conn.close()
                        return row[0]
            except Exception:
                pass
            finally:
                conn.close()

    # Fallback to filesystem
    token_path = os.path.join(os.path.dirname(PREFS_PATH), f"{provider}_token.json")
    if not os.path.isfile(token_path):
        return None
    try:
        with open(token_path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (json.JSONDecodeError, OSError):
        return None


def connected(provider="gmail"):
    """Check if user is connected to provider."""
    if USE_DB:
        conn = get_db_conn()
        if conn:
            try:
                with conn.cursor() as cur:
                    cur.execute("SELECT 1 FROM tokens WHERE provider = %s", (provider,))
                    result = cur.fetchone() is not None
                    conn.close()
                    return result
            except Exception:
                pass
            finally:
                conn.close()

    # Fallback to filesystem
    token_path = os.path.join(os.path.dirname(PREFS_PATH), f"{provider}_token.json")
    return os.path.isfile(token_path)
