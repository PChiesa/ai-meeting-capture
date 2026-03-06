"""Configuration loading and defaults for AI Meeting Capture."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


def _default_data_dir() -> Path:
    """Return the default data directory (~/.ai-meeting-capture)."""
    return Path.home() / ".ai-meeting-capture"


@dataclass
class ScribeConfig:
    api_key: str = ""
    zero_retention: bool = True
    keyterms: list[str] = field(default_factory=list)


@dataclass
class WhisperConfig:
    model: str = "large-v3-turbo"
    compute_type: str = "int8"
    cpu_threads: int = 8
    vad_filter: bool = True
    vad_min_silence_ms: int = 1000


@dataclass
class TranscriptionConfig:
    default: str = "whisper-medium"
    fallback: str = "whisper-medium"
    scribe: ScribeConfig = field(default_factory=ScribeConfig)
    whisper: WhisperConfig = field(default_factory=WhisperConfig)


@dataclass
class GraphConfig:
    client_id: str = ""
    tenant_id: str = ""
    scopes: list[str] = field(
        default_factory=lambda: [
            "Calendars.Read",
            "Presence.Read",
            "User.Read",
        ]
    )


@dataclass
class DetectionConfig:
    calendar_poll_seconds: int = 60
    presence_poll_seconds: int = 15
    process_poll_seconds: int = 10
    stop_grace_seconds: int = 60
    pre_start_seconds: int = 120


@dataclass
class MeetilyConfig:
    backend_url: str = "http://localhost:5167"
    data_dir: str = ""  # Empty means auto-detect per platform


@dataclass
class AppConfig:
    data_dir: Path = field(default_factory=_default_data_dir)
    transcription: TranscriptionConfig = field(default_factory=TranscriptionConfig)
    graph: GraphConfig = field(default_factory=GraphConfig)
    detection: DetectionConfig = field(default_factory=DetectionConfig)
    meetily: MeetilyConfig = field(default_factory=MeetilyConfig)


def _expand_env(value: str) -> str:
    """Expand ${ENV_VAR} references in string values."""
    if "${" in value:
        return re.sub(
            r"\$\{([^}]+)\}",
            lambda m: os.environ.get(m.group(1), m.group(0)),
            value,
        )
    return value


def _apply_dict(target: Any, data: dict[str, Any]) -> None:
    """Recursively apply a dict of values onto a dataclass instance."""
    for key, value in data.items():
        if not hasattr(target, key):
            continue
        current = getattr(target, key)
        if isinstance(value, dict) and hasattr(current, "__dataclass_fields__"):
            _apply_dict(current, value)
        elif isinstance(value, str) and isinstance(current, Path):
            setattr(target, key, Path(_expand_env(value)))
        elif isinstance(value, str):
            setattr(target, key, _expand_env(value))
        else:
            setattr(target, key, value)


def load_config(path: Path | None = None) -> AppConfig:
    """Load configuration from a YAML file, falling back to defaults.

    Searches for config in this order:
    1. Explicit path argument
    2. $AI_MEETING_CAPTURE_CONFIG environment variable
    3. ~/.ai-meeting-capture/config.yaml
    """
    config = AppConfig()

    if path is None:
        env_path = os.environ.get("AI_MEETING_CAPTURE_CONFIG")
        if env_path:
            path = Path(env_path)
        else:
            path = config.data_dir / "config.yaml"

    try:
        with open(path) as f:
            data = yaml.safe_load(f) or {}
        _apply_dict(config, data)
    except FileNotFoundError:
        pass  # No config file — use defaults

    # Ensure data directory exists
    config.data_dir.mkdir(parents=True, exist_ok=True)

    return config
