import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
from common import load_env
from storage import connected
from summarize import get_model, has_anthropic_credentials
from gmail_fetch import credentials_present


class handler:
    def do_GET(self):
        load_env()
        has_creds = credentials_present()
        # Debug logging for Vercel logs
        if not has_creds:
             print("DEBUG: Google credentials not found. Checked env vars and files.")

        body = json.dumps({
            "status": "ok",
            "has_google_credentials": has_creds,
            "has_google_token": connected("gmail"),
            "has_anthropic_key": has_anthropic_credentials(),
            "summarizer_model": get_model(),
        })
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body.encode())

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()
