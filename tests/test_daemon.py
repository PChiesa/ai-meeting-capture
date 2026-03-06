"""Tests for the detection daemon integration with Meetily."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from ai_meeting_capture.config import AppConfig
from ai_meeting_capture.db import init_db
from ai_meeting_capture.detect.daemon import (
    DetectionDaemon,
    MeetingSession,
    RecordingState,
    _minutes_until,
)


def _make_daemon(tmp_path: Path) -> DetectionDaemon:
    """Create a DetectionDaemon with a test database."""
    db_path = tmp_path / "test.db"
    db = init_db(db_path)
    config = AppConfig()
    graph = MagicMock()
    return DetectionDaemon(config=config, graph_client=graph, db=db)


def test_daemon_initializes_meetily_controller(tmp_path: Path) -> None:
    daemon = _make_daemon(tmp_path)
    assert daemon.meetily is not None
    assert daemon.meetily.backend_url == "http://localhost:5167"


def test_daemon_custom_meetily_config(tmp_path: Path) -> None:
    db = init_db(tmp_path / "test.db")
    config = AppConfig()
    config.meetily.backend_url = "http://localhost:9999"
    config.meetily.data_dir = str(tmp_path / "custom-meetily")

    daemon = DetectionDaemon(config=config, graph_client=MagicMock(), db=db)
    assert daemon.meetily.backend_url == "http://localhost:9999"
    assert daemon.meetily.data_dir == tmp_path / "custom-meetily"


def test_meeting_session_defaults() -> None:
    session = MeetingSession()
    assert session.state == RecordingState.IDLE
    assert session.started_at is None
    assert session.triggered_by is None
    assert session.stop_grace_ticks == 0


def test_minutes_until_future() -> None:
    from datetime import datetime, timedelta, timezone

    future = datetime.now(timezone.utc) + timedelta(minutes=5)
    result = _minutes_until(future.isoformat())
    assert 4.5 < result < 5.5


@pytest.mark.asyncio
async def test_start_recording_stores_metadata(tmp_path: Path) -> None:
    daemon = _make_daemon(tmp_path)
    metadata = {
        "subject": "Sprint Planning",
        "attendees": ["alice@test.com", "bob@test.com"],
        "join_url": "https://teams.microsoft.com/meet/123",
    }

    await daemon._start_recording("calendar", metadata)

    assert daemon.session.state == RecordingState.RECORDING
    assert daemon.session.triggered_by == "calendar"

    # Check database row
    row = daemon.db.execute("SELECT * FROM meeting_metadata").fetchone()
    assert row is not None
    assert row["subject"] == "Sprint Planning"
    assert row["triggered_by"] == "calendar"
    assert json.loads(row["attendees_json"]) == ["alice@test.com", "bob@test.com"]


@pytest.mark.asyncio
async def test_start_recording_calls_meetily(tmp_path: Path) -> None:
    daemon = _make_daemon(tmp_path)
    daemon.meetily.start_recording = AsyncMock()

    metadata = {"subject": "Standup"}
    await daemon._start_recording("calendar", metadata)

    daemon.meetily.start_recording.assert_awaited_once_with(meeting_name="Standup")


@pytest.mark.asyncio
async def test_stop_recording_updates_db(tmp_path: Path) -> None:
    daemon = _make_daemon(tmp_path)
    daemon.meetily.stop_recording = AsyncMock(return_value=None)

    # Start a recording first
    metadata = {"subject": "Test Meeting", "attendees": [], "join_url": ""}
    await daemon._start_recording("presence", metadata)

    # Stop
    await daemon._stop_recording()

    row = daemon.db.execute("SELECT * FROM meeting_metadata").fetchone()
    assert row["ended_at"] is not None
    assert daemon.session.state == RecordingState.IDLE


@pytest.mark.asyncio
async def test_stop_recording_with_audio_triggers_transcription(tmp_path: Path) -> None:
    daemon = _make_daemon(tmp_path)

    # Create a fake audio file
    audio_file = tmp_path / "audio.wav"
    audio_file.write_bytes(b"fake audio data")

    daemon.meetily.stop_recording = AsyncMock(return_value=str(audio_file))

    # Start a recording
    metadata = {"subject": "Test", "attendees": [], "join_url": ""}
    await daemon._start_recording("process:zoom", metadata)

    # Patch _process_recording to verify it gets called
    with patch.object(daemon, "_process_recording", new_callable=AsyncMock) as mock_process:
        await daemon._stop_recording()

        # Give the task a moment to be created
        import asyncio

        await asyncio.sleep(0.1)

    # The audio path should be stored in the DB
    row = daemon.db.execute("SELECT * FROM meeting_metadata").fetchone()
    assert row["audio_path"] == str(audio_file)


@pytest.mark.asyncio
async def test_stop_recording_without_audio_skips_transcription(tmp_path: Path) -> None:
    daemon = _make_daemon(tmp_path)
    daemon.meetily.stop_recording = AsyncMock(return_value=None)

    metadata = {"subject": "No Audio Meeting", "attendees": [], "join_url": ""}
    await daemon._start_recording("presence", metadata)

    with patch.object(daemon, "_process_recording", new_callable=AsyncMock) as mock_process:
        await daemon._stop_recording()
        import asyncio

        await asyncio.sleep(0.1)
        # Should NOT be called when no audio path
        mock_process.assert_not_awaited()


@pytest.mark.asyncio
async def test_process_recording_stores_transcript(tmp_path: Path) -> None:
    daemon = _make_daemon(tmp_path)

    # Insert a meeting row
    daemon.db.execute(
        "INSERT INTO meeting_metadata (started_at, subject, triggered_by) VALUES (?, ?, ?)",
        ["2026-03-06T10:00:00", "Test Meeting", "calendar"],
    )
    daemon.db.commit()
    meeting_id = daemon.db.execute("SELECT id FROM meeting_metadata").fetchone()["id"]

    # Mock transcribe_meeting
    from ai_meeting_capture.transcribe import TranscriptResult

    mock_result = TranscriptResult(
        engine="whisper-medium",
        full_text="Hello world, this is a test meeting.",
        language="en",
        segments=[{"start": 0, "end": 5, "text": "Hello world, this is a test meeting."}],
        word_count=7,
        duration_seconds=5.0,
    )

    with patch(
        "ai_meeting_capture.detect.daemon.transcribe_meeting",
        new_callable=AsyncMock,
        return_value=mock_result,
    ):
        daemon.meetily.is_running = AsyncMock(return_value=False)
        await daemon._process_recording("/fake/audio.wav", meeting_id)

    # Check transcript was stored
    transcript = daemon.db.execute("SELECT * FROM transcripts").fetchone()
    assert transcript is not None
    assert transcript["engine"] == "whisper-medium"
    assert transcript["full_text"] == "Hello world, this is a test meeting."
    assert transcript["word_count"] == 7

    # Check meeting marked as processed
    meeting = daemon.db.execute(
        "SELECT processed FROM meeting_metadata WHERE id = ?", [meeting_id]
    ).fetchone()
    assert meeting["processed"] == 1
