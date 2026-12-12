import json
import os
import sys
from urllib.parse import urlparse, parse_qs

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
from common import load_env, load_digest, load_preferences
from scheduler import run_generation
from gmail_fetch import today_for_prefs


class handler:
    def do_POST(self):
        load_env()
        parsed_path = urlparse(self.path)
        params = parse_qs(parsed_path.query)
        force_param = params.get("force", ["false"])[0]
        force = force_param.lower() in ("true", "1", "yes")

        try:
            digest = run_generation(force=force)
            if digest is None:
                prefs = load_preferences()
                today_str = today_for_prefs(prefs).isoformat()
                existing = load_digest(today_str)
                if existing:
                    body = json.dumps({
                        "message": "Digest already exists for today.",
                        "digest": existing,
                    })
                    status = 200
                else:
                    body = json.dumps({"message": "Generation already in progress or skipped."})
                    status = 202
            else:
                body = json.dumps({"message": "Digest generated successfully.", "digest": digest})
                status = 200
        except Exception as e:
            body = json.dumps({"error": str(e)})
            status = 500

        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body.encode())

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()
