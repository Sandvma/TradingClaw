import json
from datetime import datetime, timedelta
from pathlib import Path

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

TOKEN_FILE = Path('google_token.json')

SCOPES = [
    'https://www.googleapis.com/auth/calendar.readonly',
]

if not TOKEN_FILE.exists():
    raise SystemExit('Missing google_token.json. Run google_auth_init.py first.')

creds = Credentials.from_authorized_user_file(str(TOKEN_FILE), SCOPES)

service = build('calendar', 'v3', credentials=creds)

# Week range: today -> next 7 days
now = datetime.now().astimezone()
start = now.replace(hour=0, minute=0, second=0, microsecond=0)
end = start + timedelta(days=7)

result = service.events().list(
    calendarId='primary',
    timeMin=start.isoformat(),
    timeMax=end.isoformat(),
    singleEvents=True,
    orderBy='startTime',
    maxResults=50,
).execute()

events = result.get('items', [])

out = {
    'range': {
        'start': start.isoformat(),
        'end': end.isoformat(),
    },
    'count': len(events),
    'events': [],
}

for ev in events:
    s = ev.get('start', {})
    e = ev.get('end', {})
    start_dt = s.get('dateTime') or s.get('date')
    end_dt = e.get('dateTime') or e.get('date')
    out['events'].append({
        'summary': ev.get('summary', '(sin título)'),
        'start': start_dt,
        'end': end_dt,
        'location': ev.get('location'),
        'htmlLink': ev.get('htmlLink'),
    })

print(json.dumps(out, ensure_ascii=False, indent=2))
