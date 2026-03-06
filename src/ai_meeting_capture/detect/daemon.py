"""Detection daemon orchestrator — combines all four detection layers.

The daemon runs as a background service, polling each layer at its
configured interval and deciding when to start/stop Meetily recording.
After recording stops, the daemon runs the transcription pipeline and
stores results in the local database.
"""

from __future__ import annotations

import asyncio
import json
import logging
import sqlite3
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import Enum
from pathlib import Path
from typing import Any

from ai_meeting_capture.capture import MeetilyController
from ai_meeting_capture.config import AppConfig
from ai_meeting_capture.detect.calendar import check_upcoming_meetings
from ai_meeting_capture.detect.callrecords import check_recent_call_records
from ai_meeting_capture.detect.presence import check_presence
from ai_meeting_capture.detect.process import detect_meeting_process, is_mic_active
from ai_meeting_capture.transcribe import transcribe_meeting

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
    target = datetime.fromisoformat(iso_time).replace(tzinfo=UTC)
    delta = target - datetime.now(UTC)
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

        # Initialize Meetily controller from config
        meetily_cfg = config.meetily
        data_dir = Path(meetily_cfg.data_dir) if meetily_cfg.data_dir else None
        self.meetily = MeetilyController(
            backend_url=meetily_cfg.backend_url,
            data_dir=data_dir,
        )

    async def run(self) -> None:
        """Main event loop — runs until cancelled."""
        log.info("Detection daemon started")
        meetily_ok = await self.meetily.is_running()
        if meetily_ok:
            log.info("Meetily backend reachable at %s", self.meetily.backend_url)
        else:
            log.warning(
                "Meetily backend not reachable at %s — recording will still be "
                "attempted but transcript sync with Meetily is unavailable",
                self.meetily.backend_url,
            )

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
        self.session.started_at = datetime.now(UTC)
        self.session.triggered_by = source
        self.session.calendar_metadata = metadata
        self.session.stop_grace_ticks = 0

        meeting_name = metadata.get("subject", f"meeting-{source}")
        await self.meetily.start_recording(meeting_name=meeting_name)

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
        """Stop the Meetily recording and kick off transcription."""
        audio_path = await self.meetily.stop_recording()

        ended_at = datetime.now(UTC)
        meeting_id: int | None = None

        if self.session.started_at:
            cursor = self.db.execute(
                """
                UPDATE meeting_metadata
                SET ended_at = ?, audio_path = ?
                WHERE started_at = ? AND ended_at IS NULL
                RETURNING id
                """,
                [
                    ended_at.isoformat(),
                    audio_path,
                    self.session.started_at.isoformat(),
                ],
            )
            row = cursor.fetchone()
            if row:
                meeting_id = row[0]
            self.db.commit()

        self.session.state = RecordingState.PROCESSING
        log.info("Recording stopped — starting transcription pipeline")

        # Run transcription in the background so the daemon keeps ticking.
        if audio_path and meeting_id is not None:
            asyncio.create_task(self._process_recording(audio_path, meeting_id))
        else:
            log.warning(
                "Skipping transcription: audio_path=%s, meeting_id=%s",
                audio_path,
                meeting_id,
            )

        # Reset session for next meeting.
        self.session = MeetingSession()

    async def _process_recording(self, audio_path: str, meeting_id: int) -> None:
        """Transcribe an audio file and store the result in the database."""
        try:
            log.info("Transcribing %s for meeting %d", audio_path, meeting_id)
            result = await transcribe_meeting(audio_path, self.config)

            db_row = result.to_db_row()
            self.db.execute(
                """
                INSERT INTO transcripts
                (meeting_id, engine, language, full_text, segments_json,
                 speakers_json, audio_events_json, word_count, duration_seconds)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    meeting_id,
                    db_row["engine"],
                    db_row["language"],
                    db_row["full_text"],
                    db_row["segments_json"],
                    db_row["speakers_json"],
                    db_row["audio_events_json"],
                    db_row["word_count"],
                    db_row["duration_seconds"],
                ],
            )
            self.db.execute(
                "UPDATE meeting_metadata SET processed = 1 WHERE id = ?",
                [meeting_id],
            )
            self.db.commit()

            log.info(
                "Transcription complete for meeting %d: %d words, %.0fs",
                meeting_id,
                result.word_count or len(result.full_text.split()),
                result.duration_seconds,
            )

            # Optionally sync to Meetily backend.
            await self._sync_to_meetily(result, meeting_id)

        except Exception:
            log.exception("Transcription failed for meeting %d", meeting_id)

    async def _sync_to_meetily(self, result: Any, meeting_id: int) -> None:
        """Best-effort sync of the transcript to the Meetily backend."""
        if not await self.meetily.is_running():
            return

        try:
            row = self.db.execute(
                "SELECT subject FROM meeting_metadata WHERE id = ?",
                [meeting_id],
            ).fetchone()
            title = row["subject"] if row and row["subject"] else f"Meeting {meeting_id}"

            segments = [
                {"id": f"seg_{i}", "text": s.get("text", ""), "timestamp": s.get("start", 0)}
                for i, s in enumerate(result.segments)
            ]
            await self.meetily.save_transcript(title, segments)
            log.info("Transcript synced to Meetily backend for meeting %d", meeting_id)
        except Exception:
            log.debug("Meetily sync skipped (backend may be offline)", exc_info=True)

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
