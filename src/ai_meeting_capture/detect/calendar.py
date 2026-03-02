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


async def check_upcoming_meetings(
    graph_client: Any,
    window_minutes: int = 5,
) -> list[dict[str, Any]]:
    """Check for calendar events starting within the next N minutes.

    Returns a list of meeting dicts with subject, start, end, attendees,
    join_url, and is_teams flag.
    """
    now = datetime.now(timezone.utc)
    window_end = now + timedelta(minutes=window_minutes)

    try:
        events = await graph_client.me.calendar_view.get(
            request_configuration=lambda c: c.query_parameters.update({
                "startDateTime": now.isoformat(),
                "endDateTime": window_end.isoformat(),
                "$select": "subject,start,end,attendees,onlineMeeting,body",
                "$orderby": "start/dateTime",
            })
        )
    except Exception as e:
        log.warning("Calendar poll failed: %s", e)
        return []

    upcoming: list[dict[str, Any]] = []
    for event in events.value or []:
        upcoming.append({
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
        })

    return upcoming


async def get_todays_events(graph_client: Any) -> list[dict[str, Any]]:
    """Get all calendar events for the rest of today."""
    now = datetime.now(timezone.utc)
    end_of_day = now.replace(hour=23, minute=59, second=59)

    try:
        events = await graph_client.me.calendar_view.get(
            request_configuration=lambda c: c.query_parameters.update({
                "startDateTime": now.isoformat(),
                "endDateTime": end_of_day.isoformat(),
                "$select": "subject,start,end,attendees,onlineMeeting",
                "$orderby": "start/dateTime",
            })
        )
    except Exception as e:
        log.warning("Calendar fetch failed: %s", e)
        return []

    return [
        {
            "subject": event.subject,
            "start": event.start.date_time,
            "end": event.end.date_time,
            "attendees": [
                a.email_address.address for a in (event.attendees or [])
            ],
            "join_url": (
                event.online_meeting.join_url if event.online_meeting else None
            ),
        }
        for event in (events.value or [])
    ]
