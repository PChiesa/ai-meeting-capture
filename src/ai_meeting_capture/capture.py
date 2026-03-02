"""Audio capture integration with Meetily.

Meetily handles actual audio recording (system + mic capture).
This module provides the interface to control Meetily's recording
via its CLI or Tauri commands.
"""

from __future__ import annotations

import logging

log = logging.getLogger(__name__)


class MeetilyController:
    """Interface to control Meetily recording start/stop."""

    def __init__(self, meetily_path: str | None = None) -> None:
        self.meetily_path = meetily_path

    async def start_recording(self) -> None:
        """Start Meetily audio capture."""
        # TODO: Implement via Meetily CLI or Tauri IPC
        log.info("START_RECORDING signal sent to Meetily")

    async def stop_recording(self) -> str | None:
        """Stop Meetily audio capture and return the WAV file path."""
        # TODO: Implement via Meetily CLI or Tauri IPC
        log.info("STOP_RECORDING signal sent to Meetily")
        return None
