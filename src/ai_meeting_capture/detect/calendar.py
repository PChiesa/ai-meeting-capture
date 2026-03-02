"""Layer 1: Calendar pre-scheduling via Microsoft Graph API.

Polls Outlook/Teams calendar to know about meetings before they happen.
This is the highest-value layer — calendar events contain the subject,
attendee list, and join URL, enabling pre-classification to projects.

Graph permission: Calendars.Read (delegated)
Polling frequency: every 60 seconds
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any

log = logging.getLogger(__name__)


def _event_to_dict(event: Any) -> dict[str, Any]:
    """Convert a Graph API event object to a plain dict."""
    return {
        "subject": event.subject,
        "start": event.start.date_time,
        "end": event.end.date_time,
        "attendees": [
            a.email_address.address for a in (event.attendees or [])
        ],
        "join_url": (
            event.online_meeting.join_url if event.online_meeting else None
        ),
        "is_teams": event.online_meeting is not None,
    }


async def _fetch_calendar_events(
    graph_client: Any,
    start: datetime,
    end: datetime,
) -> list[dict[str, Any]]:
    """Fetch calendar events in a time window from Graph API."""
    try:
        events = await graph_client.me.calendar_view.get(
            request_configuration=lambda c: c.query_parameters.update({
                "startDateTime": start.isoformat(),
                "endDateTime": end.isoformat(),
                "$select": "subject,start,end,attendees,onlineMeeting,body",
                "$orderby": "start/dateTime",
            })
        )
    except Exception as e:
        log.warning("Calendar poll failed: %s", e)
        return []

    return [_event_to_dict(event) for event in (events.value or [])]


async def check_upcoming_meetings(
    graph_client: Any,
    window_minutes: int = 5,
) -> list[dict[str, Any]]:
    """Check for calendar events starting within the next N minutes."""
    now = datetime.now(timezone.utc)
    return await _fetch_calendar_events(
        graph_client, now, now + timedelta(minutes=window_minutes)
    )


async def get_todays_events(graph_client: Any) -> list[dict[str, Any]]:
    """Get all calendar events for the rest of today."""
    now = datetime.now(timezone.utc)
    end_of_day = now.replace(hour=23, minute=59, second=59)
    return await _fetch_calendar_events(graph_client, now, end_of_day)
