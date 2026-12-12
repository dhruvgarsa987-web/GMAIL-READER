"""Daily scheduler: checks the clock and triggers email summarization.

Runs in a loop (30s) or can be triggered manually by the server.
Saves the final digest to `data/digests/YYYY-MM-DD.json`.
"""
import logging
import os
import sys
import threading
import time
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import (  # noqa: E402
    TMP_DIR,
    load_preferences,
    now_in_timezone,
)
from storage import save_digest, load_digest
from gmail_fetch import fetch_emails, today_for_prefs  # noqa: E402
from summarize import summarize_emails  # noqa: E402

# Generation lock to prevent concurrent runs
LOCK_FILE = os.path.join(TMP_DIR, "generate.lock")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger("scheduler")


def run_generation(prefs=None, day=None, force=False):
    """
    The core generation task. Returns the digest dict.
    If force is False, skips if the digest already exists.
    """
    if prefs is None:
        prefs = load_preferences()
    if day is None:
        day = today_for_prefs(prefs)

    date_str = day.isoformat()

    if not force:
        existing = load_digest(date_str)
        if existing:
            logger.info(f"Digest for {date_str} already exists. Skipping.")
            return None

    # Simple file-based lock
    os.makedirs(TMP_DIR, exist_ok=True)
    try:
        # Use O_CREAT | O_EXCL for atomic lock creation
        fd = os.open(LOCK_FILE, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        with os.fdopen(fd, "w") as f:
            f.write(str(os.getpid()))
    except FileExistsError:
        logger.warning("Generation already in progress (lock file exists).")
        return None
    except Exception as e:
        logger.error(f"Could not create lock file: {e}")
        return None

    try:
        logger.info(f"Starting generation for {date_str}...")
        emails = fetch_emails(prefs, day)
        logger.info(f"Fetched {len(emails)} emails.")

        summary_data, model = summarize_emails(emails, prefs)
        logger.info(f"Summarization complete (model: {model}).")

        digest = {
            "date": date_str,
            "generated_at": datetime.now().isoformat(),
            "model": model,
            "email_count": len(emails),
            "summary": summary_data,
        }

        save_digest(digest)
        logger.info(f"Digest saved for {date_str}")
        return digest
    except Exception as e:
        logger.exception(f"Generation failed: {e}")
        raise
    finally:
        try:
            os.remove(LOCK_FILE)
        except OSError:
            pass


def check_and_trigger():
    """Check if it's time for the daily digest."""
    prefs = load_preferences()
    now = now_in_timezone(prefs.get("timezone", "UTC"))
    today = now.date()

    # Is it time?
    target_time_str = prefs.get("digest_time", "20:00")
    try:
        hour, minute = map(int, target_time_str.split(":"))
        target_dt = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    except (ValueError, AttributeError):
        logger.error(f"Invalid digest_time in prefs: {target_time_str}")
        return

    if now >= target_dt:
        # It's at or past the time. Do we have a digest for today?
        existing = load_digest(today.isoformat())
        if not existing:
            logger.info(f"It's {now.time()}, past {target_time_str}. Triggering digest.")
            try:
                run_generation(prefs, today)
            except Exception:
                # Error is already logged in run_generation
                pass


def scheduler_loop(stop_event):
    """Background loop checking every 30s."""
    logger.info("Scheduler loop started.")
    while not stop_event.is_set():
        try:
            check_and_trigger()
        except Exception as e:
            logger.error(f"Error in scheduler check: {e}")

        # Sleep in small increments to respond to stop_event
        for _ in range(30):
            if stop_event.is_set():
                break
            time.sleep(1)
    logger.info("Scheduler loop stopped.")


def start_scheduler():
    """Start the scheduler in a background thread."""
    stop_event = threading.Event()
    thread = threading.Thread(target=scheduler_loop, args=(stop_event,), daemon=True)
    thread.start()
    return stop_event, thread


if __name__ == "__main__":
    # If run directly, just run once or enter a loop
    if "--now" in sys.argv:
        run_generation(force=True)
    else:
        logger.info("Starting scheduler in foreground (Ctrl+C to stop)...")
        event = threading.Event()
        try:
            scheduler_loop(event)
        except KeyboardInterrupt:
            event.set()
            logger.info("Shutting down...")
