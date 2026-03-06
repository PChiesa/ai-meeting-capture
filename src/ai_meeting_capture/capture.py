"""Audio capture integration with Meetily.

Meetily handles actual audio recording (system + mic capture).
This module provides the interface to control Meetily's recording
via its backend HTTP API and discover recorded audio files from
Meetily's data directory.

Integration points:
  - Backend API (default http://localhost:5167): meeting CRUD, transcript
    saving, summary processing.
  - File system: audio files stored under Meetily's app data directory
    (platform-specific).
  - Tauri IPC bridge: recording start/stop via the desktop app.
"""

from __future__ import annotations

import json
import logging
import platform
import sys
from dataclasses import dataclass
from pathlib import Path

import httpx

log = logging.getLogger(__name__)

# Timeout for health-check style requests.
_SHORT_TIMEOUT = 5.0
# Timeout for data requests.
_DATA_TIMEOUT = 30.0


@dataclass
class MeetilyMeeting:
    """A meeting record retrieved from the Meetily backend."""

    id: str
    title: str
    created_at: str
    folder_path: str | None = None


def _meetily_data_dir() -> Path:
    """Return the platform-specific Meetily data directory."""
    system = platform.system()
    if system == "Darwin":
        return Path.home() / "Library" / "Application Support" / "Meetily"
    if system == "Windows":
        appdata = Path(sys.getenv("APPDATA", Path.home() / "AppData" / "Roaming"))
        return appdata / "Meetily"
    # Linux / other
    return Path.home() / ".config" / "Meetily"


class MeetilyController:
    """Interface to control Meetily recording and retrieve meeting data.

    Communicates with the Meetily FastAPI backend over HTTP and reads
    recorded audio files from the local data directory.
    """

    def __init__(
        self,
        backend_url: str = "http://localhost:5167",
        data_dir: Path | None = None,
    ) -> None:
        self.backend_url = backend_url.rstrip("/")
        self.data_dir = data_dir or _meetily_data_dir()
        self._recording_meeting_name: str | None = None

    # ------------------------------------------------------------------
    # Health / status
    # ------------------------------------------------------------------

    async def is_running(self) -> bool:
        """Return True if the Meetily backend is reachable."""
        try:
            async with httpx.AsyncClient(timeout=_SHORT_TIMEOUT) as client:
                resp = await client.get(f"{self.backend_url}/get-meetings")
                return resp.status_code == 200
        except httpx.HTTPError:
            return False

    # ------------------------------------------------------------------
    # Recording control
    # ------------------------------------------------------------------

    async def start_recording(self, meeting_name: str | None = None) -> None:
        """Signal Meetily to start recording.

        Currently relies on the Meetily desktop app being open.  The backend
        API does not expose a start-recording endpoint, so we store the
        meeting name for later association and log the intent.  Future
        versions can use Tauri deep-links or a sidecar IPC channel.
        """
        self._recording_meeting_name = meeting_name
        log.info(
            "START_RECORDING signal — meeting_name=%s  (Meetily desktop must be running)",
            meeting_name,
        )

    async def stop_recording(self) -> str | None:
        """Signal Meetily to stop recording and return the audio file path.

        Discovers the most recently created audio file in Meetily's meetings
        directory.  Returns ``None`` if no new recording is found.
        """
        log.info("STOP_RECORDING signal — scanning for new audio files")
        audio_path = self._find_latest_audio()
        if audio_path:
            log.info("Found recording: %s", audio_path)
        else:
            log.warning("No new Meetily recording found in %s", self.data_dir)
        self._recording_meeting_name = None
        return audio_path

    # ------------------------------------------------------------------
    # Audio file discovery
    # ------------------------------------------------------------------

    def _meetings_dir(self) -> Path:
        """Return the directory where Meetily stores per-meeting folders."""
        return self.data_dir / "meetings"

    def _find_latest_audio(self) -> str | None:
        """Return the path to the most recently modified audio.wav in Meetily's data."""
        meetings_dir = self._meetings_dir()
        if not meetings_dir.is_dir():
            return None

        candidates: list[Path] = []
        for folder in meetings_dir.iterdir():
            if not folder.is_dir():
                continue
            wav = folder / "audio.wav"
            if wav.exists():
                candidates.append(wav)

        if not candidates:
            return None

        # Most recently modified file wins.
        candidates.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        return str(candidates[0])

    def list_recordings(self) -> list[dict[str, str]]:
        """List all Meetily recordings on disk with metadata."""
        meetings_dir = self._meetings_dir()
        if not meetings_dir.is_dir():
            return []

        results: list[dict[str, str]] = []
        for folder in sorted(meetings_dir.iterdir(), reverse=True):
            if not folder.is_dir():
                continue
            audio = folder / "audio.wav"
            meta_file = folder / "metadata.json"
            entry: dict[str, str] = {"folder": str(folder)}
            if audio.exists():
                entry["audio_path"] = str(audio)
            if meta_file.exists():
                try:
                    meta = json.loads(meta_file.read_text())
                    entry["meeting_name"] = meta.get("meeting_name", folder.name)
                    entry["created_at"] = meta.get("created_at", "")
                    entry["status"] = meta.get("status", "unknown")
                except (json.JSONDecodeError, OSError):
                    entry["meeting_name"] = folder.name
            else:
                entry["meeting_name"] = folder.name
            results.append(entry)
        return results

    # ------------------------------------------------------------------
    # Backend API — meeting data
    # ------------------------------------------------------------------

    async def get_meetings(self) -> list[MeetilyMeeting]:
        """Fetch all meetings from the Meetily backend."""
        async with httpx.AsyncClient(timeout=_DATA_TIMEOUT) as client:
            resp = await client.get(f"{self.backend_url}/get-meetings")
            resp.raise_for_status()

        meetings: list[MeetilyMeeting] = []
        for item in resp.json():
            meetings.append(
                MeetilyMeeting(
                    id=item["id"],
                    title=item.get("title", ""),
                    created_at=item.get("created_at", ""),
                    folder_path=item.get("folder_path"),
                )
            )
        return meetings

    async def get_meeting(self, meeting_id: str) -> dict | None:
        """Fetch a single meeting's details (including transcripts)."""
        async with httpx.AsyncClient(timeout=_DATA_TIMEOUT) as client:
            resp = await client.get(f"{self.backend_url}/get-meeting/{meeting_id}")
            if resp.status_code == 404:
                return None
            resp.raise_for_status()
        return resp.json()

    async def save_transcript(
        self,
        meeting_title: str,
        transcripts: list[dict],
        folder_path: str | None = None,
    ) -> str | None:
        """Save transcript segments to Meetily and return the meeting_id."""
        payload = {
            "meeting_title": meeting_title,
            "transcripts": transcripts,
        }
        if folder_path:
            payload["folder_path"] = folder_path

        async with httpx.AsyncClient(timeout=_DATA_TIMEOUT) as client:
            resp = await client.post(
                f"{self.backend_url}/save-transcript",
                json=payload,
            )
            resp.raise_for_status()

        data = resp.json()
        return data.get("meeting_id")

    async def process_transcript(
        self,
        meeting_id: str,
        text: str,
        model: str = "claude",
        model_name: str = "claude-sonnet-4-20250514",
    ) -> str | None:
        """Trigger LLM summary processing in Meetily and return the process_id."""
        payload = {
            "text": text,
            "model": model,
            "model_name": model_name,
            "meeting_id": meeting_id,
        }
        async with httpx.AsyncClient(timeout=_DATA_TIMEOUT) as client:
            resp = await client.post(
                f"{self.backend_url}/process-transcript",
                json=payload,
            )
            resp.raise_for_status()

        data = resp.json()
        return data.get("process_id")

    async def get_summary(self, meeting_id: str) -> dict | None:
        """Poll for a meeting's summary.  Returns the full response dict."""
        async with httpx.AsyncClient(timeout=_DATA_TIMEOUT) as client:
            resp = await client.get(f"{self.backend_url}/get-summary/{meeting_id}")
            if resp.status_code == 404:
                return None
            resp.raise_for_status()
        return resp.json()
