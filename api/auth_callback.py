import json
import os
import sys
from urllib.parse import urlparse, parse_qs

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
from common import load_env
from storage import save_token
from gmail_fetch import SCOPES


class handler:
    def do_GET(self):
        load_env()
        parsed = urlparse(self.path)
        params = parse_qs(parsed.query)

        # Handle OAuth callback
        code = params.get("code", [None])[0]
        error = params.get("error", [None])[0]

        if error:
            self.send_response(400)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(f"<h1>OAuth Error: {error}</h1>".encode())
            return

        if not code:
            self.send_response(400)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(b"<h1>No authorization code received</h1>")
            return

        try:
            from google_auth_oauthlib.flow import InstalledAppFlow
            import google.auth.transport.requests

            # Build client config from env vars
            client_config = {
                "web": {
                    "client_id": os.environ.get("GOOGLE_CLIENT_ID"),
                    "client_secret": os.environ.get("GOOGLE_CLIENT_SECRET"),
                    "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                    "token_uri": "https://oauth2.googleapis.com/token",
                    "project_id": os.environ.get("GOOGLE_PROJECT_ID", "gmail-digest-app"),
                }
            }

            if not client_config["web"]["client_id"] or not client_config["web"]["client_secret"]:
                self.send_response(500)
                self.send_header("Content-Type", "text/html")
                self.end_headers()
                self.wfile.write(b"<h1>Server misconfigured: Missing Google OAuth env vars</h1>")
                return

            # Exchange code for tokens
            flow = InstalledAppFlow.from_client_config(client_config, SCOPES)
            flow.redirect_uri = f"https://{os.environ.get('VERCEL_URL', 'app-chi-one-gevrrrivo7.vercel.app')}/api/auth/callback"

            flow.fetch_token(code=code)

            # Save token to storage (PostgreSQL or filesystem)
            creds_data = {
                "token": flow.credentials.token,
                "refresh_token": flow.credentials.refresh_token,
                "token_uri": flow.credentials.token_uri,
                "client_id": flow.credentials.client_id,
                "client_secret": flow.credentials.client_secret,
                "scopes": flow.credentials.scopes,
                "expiry": flow.credentials.expiry.isoformat() if flow.credentials.expiry else None,
            }
            save_token("gmail", creds_data)

            # Success page
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(b"""
                <html><body style="font-family:system-ui; text-align:center; padding:50px;">
                <h1 style="color:#22c55e;">✅ Gmail Connected Successfully!</h1>
                <p>You can now close this tab and return to the app.</p>
                <script>window.close();</script>
                </body></html>
            """)

        except Exception as e:
            self.send_response(500)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(f"<h1>Error: {str(e)}</h1>".encode())

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()