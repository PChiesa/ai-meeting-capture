"""Layer 3: OS process + microphone detection for non-Teams meetings.

Catches Zoom, Google Meet, Webex, Slack huddles, and other platforms
by scanning running processes and checking microphone activity.

Polling frequency: every 10 seconds
"""

from __future__ import annotations

import logging
import platform
import subprocess

log = logging.getLogger(__name__)

MEETING_PROCESSES: dict[str, dict[str, str]] = {
    "Darwin": {
        "zoom.us": "Zoom",
        "Microsoft Teams": "Teams",
        "webex": "Webex",
        "FaceTime": "FaceTime",
        "Slack": "Slack",
    },
    "Windows": {
        "Zoom.exe": "Zoom",
        "Teams.exe": "Teams",
        "ms-teams.exe": "Teams (new)",
        "CiscoCollabHost.exe": "Webex",
        "slack.exe": "Slack",
    },
}


def detect_meeting_process() -> str | None:
    """Check if a known meeting application is running.

    Returns the display name of the detected app, or None.
    """
    system = platform.system()
    processes = MEETING_PROCESSES.get(system, {})

    try:
        if system == "Darwin":
            result = subprocess.run(
                ["ps", "aux"], capture_output=True, text=True, timeout=5
            )
            for proc_name, label in processes.items():
                if proc_name in result.stdout:
                    return label

        elif system == "Windows":
            result = subprocess.run(
                ["tasklist", "/FO", "CSV"], capture_output=True, text=True, timeout=5
            )
            for proc_name, label in processes.items():
                if proc_name in result.stdout:
                    return label

    except (subprocess.TimeoutExpired, FileNotFoundError) as e:
        log.warning("Process detection failed: %s", e)

    return None


def detect_google_meet() -> bool:
    """Check if any browser window title indicates Google Meet is active.

    Uses AppleScript on macOS to inspect window titles. On other platforms
    this detection is not implemented (rely on calendar layer instead).
    """
    if platform.system() != "Darwin":
        return False

    script = '''\
tell application "System Events"
    set meetFound to false
    repeat with proc in (every process whose background only is false)
        try
            repeat with w in (every window of proc)
                if name of w contains "Meet -" or \
                   name of w contains "meet.google.com" then
                    set meetFound to true
                end if
            end repeat
        end try
    end repeat
    return meetFound
end tell
'''
    try:
        result = subprocess.run(
            ["osascript", "-e", script],
            capture_output=True, text=True, timeout=10,
        )
        return "true" in result.stdout.lower()
    except (subprocess.TimeoutExpired, FileNotFoundError):
        return False


def is_mic_active() -> bool:
    """Check if the microphone is currently in use.

    macOS only. On other platforms returns True (assume active if process found).
    """
    if platform.system() != "Darwin":
        return True

    try:
        result = subprocess.run(
            [
                "log", "show",
                "--predicate",
                'subsystem == "com.apple.controlcenter" AND '
                'category == "MicrophoneUsage"',
                "--last", "10s",
                "--style", "compact",
            ],
            capture_output=True, text=True, timeout=10,
        )
        return "Microphone" in result.stdout
    except (subprocess.TimeoutExpired, FileNotFoundError) as e:
        log.warning("Mic detection failed: %s", e)
        return False
