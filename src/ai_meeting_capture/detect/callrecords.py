"""Layer 4: Post-meeting trigger via Graph API callRecords.

Fires after a Teams meeting ends, providing a definitive "meeting is done"
signal with rich metadata. This layer triggers transcript processing.

Graph permission: CallRecords.Read.All (application — requires admin consent)
Polling frequency: every 2 minutes
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any

log = logging.getLogger(__name__)


async def check_recent_call_records(
    graph_client: Any,
    window_minutes: int = 5,
) -> list[dict[str, Any]]:
    """Poll for call records that ended in the last N minutes.

    Returns a list of call record dicts.
    """
    cutoff = (
        datetime.now(timezone.utc) - timedelta(minutes=window_minutes)
    ).isoformat()

    try:
        records = await graph_client.communications.call_records.get(
            request_configuration=lambda c: c.query_parameters.update({
                "$filter": f"endDateTime ge {cutoff}",
                "$orderby": "endDateTime desc",
                "$top": 5,
            })
        )
        return [
            {
                "id": r.id,
                "start": r.start_date_time.isoformat() if r.start_date_time else None,
                "end": r.end_date_time.isoformat() if r.end_date_time else None,
                "type": r.type,
            }
            for r in (records.value or [])
        ]
    except Exception as e:
        log.warning("Call records poll failed: %s", e)
        return []
