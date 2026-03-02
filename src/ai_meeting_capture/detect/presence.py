"""Layer 2: Teams Presence API via Microsoft Graph.

Detects when the user is actively in a Teams call, including ad-hoc
calls that aren't on the calendar.

Graph permission: Presence.Read (delegated)
Polling frequency: every 15 seconds
"""

from __future__ import annotations

import logging
from typing import Any

log = logging.getLogger(__name__)

IN_MEETING_ACTIVITIES = frozenset({
    "InACall",
    "InAMeeting",
    "InAConferenceCall",
})


async def check_presence(graph_client: Any) -> dict[str, Any]:
    """Check current Teams presence status.

    Returns a dict with availability, activity, and a boolean in_meeting flag.
    """
    try:
        presence = await graph_client.me.presence.get()
        return {
            "availability": presence.availability,
            "activity": presence.activity,
            "in_meeting": presence.activity in IN_MEETING_ACTIVITIES,
        }
    except Exception as e:
        log.warning("Presence check failed: %s", e)
        return {
            "availability": "Unknown",
            "activity": "Unknown",
            "in_meeting": False,
        }
