"""Read-only Google Calendar access for the weekly report app.

Requires a credentials.json (OAuth "Desktop app" client) next to this file;
see README.md for the one-time Google Cloud setup. The first fetch opens a
browser window for consent and caches the token in token.json.
"""

import datetime
import os

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

SCOPES = ["https://www.googleapis.com/auth/calendar.readonly"]
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CREDENTIALS_FILE = os.path.join(BASE_DIR, "credentials.json")
TOKEN_FILE = os.path.join(BASE_DIR, "token.json")


class CalendarNotConfigured(Exception):
    pass


def _get_service():
    creds = None
    if os.path.exists(TOKEN_FILE):
        creds = Credentials.from_authorized_user_file(TOKEN_FILE, SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not os.path.exists(CREDENTIALS_FILE):
                raise CalendarNotConfigured(
                    "credentials.json not found. Follow the Google Calendar "
                    "setup steps in README.md, then retry."
                )
            flow = InstalledAppFlow.from_client_secrets_file(
                CREDENTIALS_FILE, SCOPES
            )
            creds = flow.run_local_server(port=0)
        with open(TOKEN_FILE, "w") as fh:
            fh.write(creds.to_json())
    return build("calendar", "v3", credentials=creds)


def fetch_events(start_date, end_date):
    """Return events between two inclusive YYYY-MM-DD dates (local time)."""
    tz = datetime.datetime.now().astimezone().tzinfo
    start = datetime.datetime.strptime(start_date, "%Y-%m-%d").replace(tzinfo=tz)
    end = datetime.datetime.strptime(end_date, "%Y-%m-%d").replace(
        tzinfo=tz
    ) + datetime.timedelta(days=1)

    service = _get_service()
    result = (
        service.events()
        .list(
            calendarId="primary",
            timeMin=start.isoformat(),
            timeMax=end.isoformat(),
            singleEvents=True,
            orderBy="startTime",
            maxResults=250,
        )
        .execute()
    )

    events = []
    for item in result.get("items", []):
        if item.get("status") == "cancelled":
            continue
        start_info = item.get("start", {})
        all_day = "date" in start_info and "dateTime" not in start_info
        attendees = item.get("attendees", [])
        declined = any(
            a.get("self") and a.get("responseStatus") == "declined"
            for a in attendees
        )
        events.append(
            {
                "id": item.get("id"),
                "summary": item.get("summary", "(no title)"),
                "start": start_info.get("dateTime", start_info.get("date", "")),
                "all_day": all_day,
                "attendee_count": len(attendees),
                "organizer": item.get("organizer", {}).get("email", ""),
                "declined": declined,
            }
        )
    return events
