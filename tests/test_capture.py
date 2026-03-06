"""Tests for the Meetily capture integration module."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ai_meeting_capture.capture import MeetilyController, MeetilyMeeting, _meetily_data_dir


def test_meetily_data_dir_returns_path() -> None:
    result = _meetily_data_dir()
    assert isinstance(result, Path)
    # Should contain "Meetily" somewhere in the path
    assert "Meetily" in str(result) or "meetily" in str(result).lower()


def test_controller_defaults() -> None:
    ctrl = MeetilyController()
    assert ctrl.backend_url == "http://localhost:5167"
    assert ctrl.data_dir == _meetily_data_dir()


def test_controller_custom_config() -> None:
    ctrl = MeetilyController(
        backend_url="http://localhost:9999",
        data_dir=Path("/tmp/test-meetily"),
    )
    assert ctrl.backend_url == "http://localhost:9999"
    assert ctrl.data_dir == Path("/tmp/test-meetily")


def test_backend_url_trailing_slash_stripped() -> None:
    ctrl = MeetilyController(backend_url="http://localhost:5167/")
    assert ctrl.backend_url == "http://localhost:5167"


def test_find_latest_audio_empty_dir(tmp_path: Path) -> None:
    ctrl = MeetilyController(data_dir=tmp_path)
    assert ctrl._find_latest_audio() is None


def test_find_latest_audio_no_meetings_dir(tmp_path: Path) -> None:
    ctrl = MeetilyController(data_dir=tmp_path)
    # meetings dir doesn't exist
    assert ctrl._find_latest_audio() is None


def test_find_latest_audio_picks_newest(tmp_path: Path) -> None:
    meetings = tmp_path / "meetings"
    meetings.mkdir()

    # Create two meeting folders with audio files
    older = meetings / "Meeting 2026-01-01"
    older.mkdir()
    older_wav = older / "audio.wav"
    older_wav.write_bytes(b"old audio")

    newer = meetings / "Meeting 2026-03-06"
    newer.mkdir()
    newer_wav = newer / "audio.wav"
    newer_wav.write_bytes(b"new audio")

    ctrl = MeetilyController(data_dir=tmp_path)
    result = ctrl._find_latest_audio()
    assert result is not None
    # Should pick the newest by mtime — since newer_wav was written last
    assert result == str(newer_wav)


def test_find_latest_audio_skips_folders_without_wav(tmp_path: Path) -> None:
    meetings = tmp_path / "meetings"
    meetings.mkdir()

    # Folder without audio.wav
    empty = meetings / "no-audio"
    empty.mkdir()

    # Folder with audio.wav
    with_audio = meetings / "has-audio"
    with_audio.mkdir()
    wav = with_audio / "audio.wav"
    wav.write_bytes(b"audio data")

    ctrl = MeetilyController(data_dir=tmp_path)
    result = ctrl._find_latest_audio()
    assert result == str(wav)


def test_list_recordings_empty(tmp_path: Path) -> None:
    ctrl = MeetilyController(data_dir=tmp_path)
    assert ctrl.list_recordings() == []


def test_list_recordings_with_metadata(tmp_path: Path) -> None:
    meetings = tmp_path / "meetings"
    meetings.mkdir()

    folder = meetings / "Team Standup 2026-03-06"
    folder.mkdir()
    (folder / "audio.wav").write_bytes(b"data")
    (folder / "metadata.json").write_text(
        json.dumps(
            {
                "meeting_name": "Team Standup",
                "created_at": "2026-03-06T10:00:00Z",
                "status": "completed",
            }
        )
    )

    ctrl = MeetilyController(data_dir=tmp_path)
    recordings = ctrl.list_recordings()
    assert len(recordings) == 1
    assert recordings[0]["meeting_name"] == "Team Standup"
    assert recordings[0]["status"] == "completed"
    assert "audio_path" in recordings[0]


def test_list_recordings_without_metadata(tmp_path: Path) -> None:
    meetings = tmp_path / "meetings"
    meetings.mkdir()

    folder = meetings / "some-meeting"
    folder.mkdir()
    (folder / "audio.wav").write_bytes(b"data")

    ctrl = MeetilyController(data_dir=tmp_path)
    recordings = ctrl.list_recordings()
    assert len(recordings) == 1
    assert recordings[0]["meeting_name"] == "some-meeting"


def test_list_recordings_bad_metadata_json(tmp_path: Path) -> None:
    meetings = tmp_path / "meetings"
    meetings.mkdir()

    folder = meetings / "bad-meta"
    folder.mkdir()
    (folder / "audio.wav").write_bytes(b"data")
    (folder / "metadata.json").write_text("not valid json{{{")

    ctrl = MeetilyController(data_dir=tmp_path)
    recordings = ctrl.list_recordings()
    assert len(recordings) == 1
    # Falls back to folder name
    assert recordings[0]["meeting_name"] == "bad-meta"


@pytest.mark.asyncio
async def test_start_recording_stores_meeting_name() -> None:
    ctrl = MeetilyController()
    await ctrl.start_recording(meeting_name="Sprint Planning")
    assert ctrl._recording_meeting_name == "Sprint Planning"


@pytest.mark.asyncio
async def test_stop_recording_clears_meeting_name(tmp_path: Path) -> None:
    ctrl = MeetilyController(data_dir=tmp_path)
    ctrl._recording_meeting_name = "Test Meeting"
    await ctrl.stop_recording()
    assert ctrl._recording_meeting_name is None


@pytest.mark.asyncio
async def test_stop_recording_returns_audio_path(tmp_path: Path) -> None:
    meetings = tmp_path / "meetings"
    meetings.mkdir()
    folder = meetings / "test"
    folder.mkdir()
    wav = folder / "audio.wav"
    wav.write_bytes(b"audio")

    ctrl = MeetilyController(data_dir=tmp_path)
    result = await ctrl.stop_recording()
    assert result == str(wav)


def test_meetily_meeting_dataclass() -> None:
    m = MeetilyMeeting(id="meeting-123", title="Standup", created_at="2026-03-06")
    assert m.id == "meeting-123"
    assert m.folder_path is None
