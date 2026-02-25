import json
import os
from pathlib import Path

from google_auth_oauthlib.flow import InstalledAppFlow

CLIENT_FILE = Path(os.environ.get("GOOGLE_CLIENT_FILE", "google_oauth_client.json")).resolve()
TOKEN_FILE = Path(os.environ.get("GOOGLE_TOKEN_FILE", "google_token.json")).resolve()

# Default to read-only scopes (safer). You can extend later.
DEFAULT_SCOPES = [
    "https://www.googleapis.com/auth/calendar.readonly",
    "https://www.googleapis.com/auth/gmail.readonly",
]

scopes_env = os.environ.get("GOOGLE_SCOPES", "").strip()
if scopes_env:
    SCOPES = [s.strip() for s in scopes_env.split(",") if s.strip()]
else:
    SCOPES = DEFAULT_SCOPES

if not CLIENT_FILE.exists():
    raise SystemExit(f"Missing client file: {CLIENT_FILE}")

print("Using client:", CLIENT_FILE)
print("Saving token to:", TOKEN_FILE)
print("Scopes:")
for s in SCOPES:
    print(" -", s)

flow = InstalledAppFlow.from_client_secrets_file(str(CLIENT_FILE), SCOPES)

# Opens a local server and the user's browser.
creds = flow.run_local_server(port=0)

TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")
print("\n✅ OAuth complete. Token saved.")
