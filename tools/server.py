"""Flask REST API server for Daily Gmail Digest.

Endpoints:
- GET  /api/status      : Check backend status & connection info
- GET  /api/prefs       : Fetch current preferences
- POST /api/prefs       : Update preferences
- GET  /api/digest      : Get digest for a date (?date=YYYY-MM-DD or today)
- POST /api/digest/run  : Manually trigger digest generation
"""
import logging
import os
import sys
from flask import Flask, jsonify, request
from flask_cors import CORS

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import (  # noqa: E402
    digest_path_for,
    load_digest,
    load_preferences,
    save_preferences,
)
from gmail_fetch import has_oauth_credentials, has_user_token  # noqa: E402
from scheduler import run_generation, start_scheduler  # noqa: E402
from summarize import get_model, has_anthropic_credentials  # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger("server")

app = Flask(__name__)
CORS(app)  # Enable CORS for React frontend


@app.route("/api/status", methods=["GET"])
def get_status():
    return jsonify({
        "status": "ok",
        "has_google_credentials": has_oauth_credentials(),
        "has_google_token": has_user_token(),
        "has_anthropic_key": has_anthropic_credentials(),
        "summarizer_model": get_model(),
    })


@app.route("/api/prefs", methods=["GET"])
def get_prefs():
    return jsonify(load_preferences())


@app.route("/api/prefs", methods=["POST"])
def update_prefs():
    data = request.json or {}
    updated = save_preferences(data)
    return jsonify(updated)


@app.route("/api/digest", methods=["GET"])
def get_digest():
    date_str = request.args.get("date")
    digest = load_digest(date_str)
    if digest is None:
        return jsonify({"error": "No digest found for date", "date": date_str}), 404
    return jsonify(digest)


@app.route("/api/digest/run", methods=["POST"])
def trigger_digest():
    force = request.args.get("force", "false").lower() in ("true", "1", "yes")
    try:
        digest = run_generation(force=force)
        if digest is None:
            # Check if it was because digest already exists
            prefs = load_preferences()
            from gmail_fetch import today_for_prefs
            today_str = today_for_prefs(prefs).isoformat()
            existing = load_digest(today_str)
            if existing:
                return jsonify({
                    "message": "Digest already exists for today.",
                    "digest": existing,
                })
            return jsonify({"message": "Generation already in progress or skipped."}), 202
        return jsonify({"message": "Digest generated successfully.", "digest": digest})
    except Exception as e:
        logger.exception("Manual digest generation failed.")
        return jsonify({"error": str(e)}), 500


def main():
    logger.info("Starting background scheduler...")
    stop_event, _ = start_scheduler()

    port = int(os.environ.get("PORT", 5000))
    logger.info(f"Starting API server on port {port}...")
    try:
        app.run(host="0.0.0.0", port=port, debug=False)
    finally:
        stop_event.set()


if __name__ == "__main__":
    main()
