"""Detection daemon orchestrator — combines all four detection layers.

The daemon runs as a background service, polling each layer at its
configured interval and deciding when to start/stop Meetily recording.
"""

from __future__ import annotations

import asyncio
import json
import logging
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any

from ai_meeting_capture.config import AppConfig
from ai_meeting_capture.detect.calendar import check_upcoming_meetings
from ai_meeting_capture.detect.callrecords import check_recent_call_records
from ai_meeting_capture.detect.presence import check_presence
from ai_meeting_capture.detect.process import detect_meeting_process, is_mic_active

log = logging.getLogger(__name__)


class RecordingState(Enum):
    IDLE = "idle"
    RECORDING = "recording"
    PROCESSING = "processing"


@dataclass
class MeetingSession:
    state: RecordingState = RecordingState.IDLE
    started_at: datetime | None = None
    triggered_by: str | None = None
    calendar_metadata: dict[str, Any] = field(default_factory=dict)
    stop_grace_ticks: int = 0


def _minutes_until(iso_time: str) -> float:
    """Return minutes until the given ISO datetime string."""
    target = datetime.fromisoformat(iso_time).replace(tzinfo=timezone.utc)
    delta = target - datetime.now(timezone.utc)
    return delta.total_seconds() / 60


class DetectionDaemon:
    """Main detection loop that orchestrates all four layers."""

    def __init__(
        self,
        config: AppConfig,
        graph_client: Any,
        db: sqlite3.Connection,
    ) -> None:
        self.config = config
        self.graph = graph_client
        self.db = db
        self.session = MeetingSession()
        self._tick_count = 0
        self._processed_call_records: set[str] = set()

        det = config.detection
        self._tick_interval = min(
            det.calendar_poll_seconds,
            det.presence_poll_seconds,
            det.process_poll_seconds,
        )

    async def run(self) -> None:
        """Main event loop — runs until cancelled."""
        log.info("Detection daemon started")

        while True:
            try:
                await self._tick()
            except Exception:
                log.exception("Detection tick failed")

            self._tick_count += 1
            await asyncio.sleep(self._tick_interval)

    async def _tick(self) -> None:
        """Single detection cycle — gather signals and decide."""
        det = self.config.detection
        ti = self._tick_interval

        # Gather signals at their respective intervals
        upcoming: list[dict[str, Any]] = []
        presence: dict[str, Any] = {"in_meeting": False}
        meeting_process: str | None = None
        mic_active = False

        # Layer 1: Calendar (every calendar_poll_seconds)
        if self._tick_count % max(1, det.calendar_poll_seconds // ti) == 0:
            upcoming = await check_upcoming_meetings(self.graph)

        # Layer 2: Presence (every presence_poll_seconds)
        if self._tick_count % max(1, det.presence_poll_seconds // ti) == 0:
            presence = await check_presence(self.graph)

        # Layer 3: OS process + mic (every process_poll_seconds)
        if self._tick_count % max(1, det.process_poll_seconds // ti) == 0:
            meeting_process = detect_meeting_process()
            if meeting_process:
                mic_active = is_mic_active()

        # Layer 4: Call records (every 2 minutes)
        if self._tick_count % max(1, 120 // ti) == 0:
            await self._check_call_records()

        # --- Decision: should we be recording? ---
        should_record = False
        trigger_source = None
        metadata: dict[str, Any] = {}

        # Layer 1: Calendar — meeting starts within pre_start window
        for event in upcoming:
            minutes_until = _minutes_until(event["start"])
            if minutes_until <= det.pre_start_seconds / 60:
                should_record = True
                trigger_source = "calendar"
                metadata = {
                    "subject": event["subject"],
                    "attendees": event["attendees"],
                    "join_url": event["join_url"],
                }
                break

        # Layer 2: Presence (if calendar didn't trigger)
        if not should_record and presence["in_meeting"]:
            should_record = True
            trigger_source = "presence"

        # Layer 3: OS process + mic (for non-Teams)
        if not should_record and meeting_process and mic_active:
            should_record = True
            trigger_source = f"process:{meeting_process}"

        # --- Act on decision ---
        grace_ticks = det.stop_grace_seconds // ti

        if should_record and self.session.state == RecordingState.IDLE:
            await self._start_recording(trigger_source or "unknown", metadata)

        elif not should_record and self.session.state == RecordingState.RECORDING:
            self.session.stop_grace_ticks += 1
            if self.session.stop_grace_ticks >= grace_ticks:
                await self._stop_recording()

        elif should_record and self.session.state == RecordingState.RECORDING:
            self.session.stop_grace_ticks = 0

    async def _start_recording(self, source: str, metadata: dict[str, Any]) -> None:
        """Start a Meetily recording and store meeting metadata."""
        self.session.state = RecordingState.RECORDING
        self.session.started_at = datetime.now(timezone.utc)
        self.session.triggered_by = source
        self.session.calendar_metadata = metadata
        self.session.stop_grace_ticks = 0

        # TODO: integrate with Meetily CLI to actually start recording
        # await self.meetily.start_recording()

        if metadata:
            self.db.execute(
                """
                INSERT INTO meeting_metadata
                (started_at, subject, attendees_json, join_url, triggered_by)
                VALUES (?, ?, ?, ?, ?)
                """,
                [
                    self.session.started_at.isoformat(),
                    metadata.get("subject"),
                    json.dumps(metadata.get("attendees", [])),
                    metadata.get("join_url"),
                    source,
                ],
            )
            self.db.commit()

        log.info("Recording started (triggered by %s)", source)

    async def _stop_recording(self) -> None:
        """Stop the Meetily recording and move to processing state."""
        # TODO: integrate with Meetily CLI to actually stop recording
        # await self.meetily.stop_recording()

        ended_at = datetime.now(timezone.utc)
        if self.session.started_at:
            self.db.execute(
                """
                UPDATE meeting_metadata
                SET ended_at = ?
                WHERE started_at = ? AND ended_at IS NULL
                """,
                [ended_at.isoformat(), self.session.started_at.isoformat()],
            )
            self.db.commit()

        self.session.state = RecordingState.PROCESSING
        log.info("Recording stopped — transcript processing pending")

        # Reset session
        self.session = MeetingSession()

    async def _check_call_records(self) -> None:
        """Layer 4: Check for recently ended call records."""
        records = await check_recent_call_records(self.graph)
        current_ids: set[str] = set()
        for record in records:
            record_id = record.get("id")
            if not record_id:
                continue
            current_ids.add(record_id)
            if record_id not in self._processed_call_records:
                self._processed_call_records.add(record_id)
                log.info("Call record ended: %s", record_id)
                if record.get("end"):
                    self.db.execute(
                        """
                        UPDATE meeting_metadata
                        SET ended_at = ?
                        WHERE ended_at IS NULL AND started_at <= ?
                        """,
                        [record["end"], record["end"]],
                    )
                    self.db.commit()

        # Prune IDs no longer in the query window to prevent unbounded growth
        self._processed_call_records &= current_ids
