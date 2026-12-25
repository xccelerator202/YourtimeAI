import os
from datetime import datetime, timedelta, timezone

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build


SCOPES = ["https://www.googleapis.com/auth/calendar.events"]

# token.json dan credentials.json dicari di folder file ini,
# jadi bot bisa dijalankan dari folder mana pun.
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TOKEN_PATH = os.path.join(BASE_DIR, "token.json")
CREDENTIALS_PATH = os.path.join(BASE_DIR, "credentials.json")

# Service Google dibuat sekali lalu dipakai ulang.
_service = None


def get_calendar_service():
    global _service

    if _service is not None:
        return _service

    creds = None

    if os.path.exists(TOKEN_PATH):
        creds = Credentials.from_authorized_user_file(
            TOKEN_PATH,
            SCOPES
        )

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())

        else:
            flow = InstalledAppFlow.from_client_secrets_file(
                CREDENTIALS_PATH,
                SCOPES
            )

            creds = flow.run_local_server(port=0)

        with open(TOKEN_PATH, "w") as token:
            token.write(creds.to_json())

    _service = build(
        "calendar",
        "v3",
        credentials=creds
    )

    return _service

def create_event(title, date, start_time, duration_minutes):
    service = get_calendar_service()

    start_datetime = datetime.fromisoformat(
        f"{date}T{start_time}"
    )

    end_datetime = start_datetime + timedelta(
        minutes=duration_minutes
    )

    event = {
        "summary": title,
        "start": {
            "dateTime": start_datetime.isoformat(),
            "timeZone": "Asia/Jakarta",
        },
        "end": {
            "dateTime": end_datetime.isoformat(),
            "timeZone": "Asia/Jakarta",
        },
    }

    created_event = service.events().insert(
        calendarId="primary",
        body=event
    ).execute()

    return created_event

def get_events_for_date(date_str):
    service = get_calendar_service()

    start_of_day = datetime.fromisoformat(
        f"{date_str}T00:00:00"
    ).replace(tzinfo=timezone(timedelta(hours=7)))

    end_of_day = datetime.fromisoformat(
        f"{date_str}T23:59:59"
    ).replace(tzinfo=timezone(timedelta(hours=7)))

    events_result = service.events().list(
        calendarId="primary",
        timeMin=start_of_day.isoformat(),
        timeMax=end_of_day.isoformat(),
        singleEvents=True,
        orderBy="startTime"
    ).execute()

    return events_result.get("items", [])

def check_conflict(
    date_str,
    start_time,
    duration_minutes,
    exclude_event_id=None
):
    events = get_events_for_date(date_str)

    new_start = datetime.fromisoformat(
        f"{date_str}T{start_time}"
    )

    new_end = new_start + timedelta(
        minutes=duration_minutes
    )

    conflicts = []

    for event in events:

        if (
            exclude_event_id
            and event.get("id") == exclude_event_id
        ):
            continue

        start = event["start"].get("dateTime")
        end = event["end"].get("dateTime")

        if not start or not end:
            continue

        event_start = (
            datetime.fromisoformat(start)
            .replace(tzinfo=None)
        )

        event_end = (
            datetime.fromisoformat(end)
            .replace(tzinfo=None)
        )

        if (
            new_start < event_end
            and new_end > event_start
        ):
            conflicts.append(
                event
            )

    return conflicts

def find_next_available_slot(
    date_str,
    start_time,
    duration_minutes,
    max_days=7,
    next_day_start="08:00",
    day_end="23:59"
):
    duration = timedelta(
        minutes=duration_minutes
    )

    original_date = datetime.fromisoformat(
        date_str
    ).date()

    original_start = datetime.fromisoformat(
        f"{date_str}T{start_time}"
    )

    for day_offset in range(max_days):

        current_date = (
            original_date
            + timedelta(days=day_offset)
        )

        current_date_str = (
            current_date.isoformat()
        )

        events = get_events_for_date(
            current_date_str
        )

        # Hari pertama:
        # mulai dari jam yang user minta
        if day_offset == 0:
            candidate_start = (
                original_start
            )

        # Hari berikutnya:
        # mulai dari jam default, misalnya 08:00
        else:
            candidate_start = datetime.fromisoformat(
                f"{current_date_str}T"
                f"{next_day_start}"
            )

        end_of_day = datetime.fromisoformat(
            f"{current_date_str}T"
            f"{day_end}"
        )

        while (
            candidate_start + duration
            <= end_of_day
        ):
            candidate_end = (
                candidate_start + duration
            )

            conflict_found = False

            for event in events:
                start = event[
                    "start"
                ].get(
                    "dateTime"
                )

                end = event[
                    "end"
                ].get(
                    "dateTime"
                )

                if not start or not end:
                    continue

                event_start = (
                    datetime.fromisoformat(
                        start
                    )
                    .replace(
                        tzinfo=None
                    )
                )

                event_end = (
                    datetime.fromisoformat(
                        end
                    )
                    .replace(
                        tzinfo=None
                    )
                )

                if (
                    candidate_start < event_end
                    and candidate_end > event_start
                ):
                    # Lompat ke akhir event
                    candidate_start = (
                        event_end
                    )

                    conflict_found = True
                    break

            if not conflict_found:
                return {
                    "date": current_date_str,

                    "start_time":
                        candidate_start.strftime(
                            "%H:%M"
                        ),

                    "end_time":
                        candidate_end.strftime(
                            "%H:%M"
                        ),
                }

    return None

def find_events_by_title(
    date_str,
    title_query
):
    events = get_events_for_date(
        date_str
    )

    query = title_query.lower().strip()

    matches = []

    for event in events:
        title = event.get(
            "summary",
            ""
        ).lower()

        if query in title:
            matches.append(
                event
            )

    return matches


def delete_event(event_id):
    service = get_calendar_service()

    service.events().delete(
        calendarId="primary",
        eventId=event_id
    ).execute()

    return True

def update_event(
    event_id,
    date_str,
    start_time,
    duration_minutes
):
    service = get_calendar_service()

    start_datetime = datetime.fromisoformat(
        f"{date_str}T{start_time}"
    )

    end_datetime = start_datetime + timedelta(
        minutes=duration_minutes
    )

    event_body = {
        "start": {
            "dateTime": start_datetime.isoformat(),
            "timeZone": "Asia/Jakarta",
        },
        "end": {
            "dateTime": end_datetime.isoformat(),
            "timeZone": "Asia/Jakarta",
        },
    }

    updated_event = service.events().patch(
        calendarId="primary",
        eventId=event_id,
        body=event_body
    ).execute()

    return updated_event