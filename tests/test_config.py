"""Tests for the configuration module."""

from pathlib import Path

import yaml

from ai_meeting_capture.config import AppConfig, load_config


def test_default_config() -> None:
    config = AppConfig()
    assert config.transcription.default == "whisper-medium"
    assert config.transcription.fallback == "whisper-medium"
    assert config.detection.calendar_poll_seconds == 60
    assert config.detection.presence_poll_seconds == 15
    assert config.detection.process_poll_seconds == 10


def test_load_config_missing_file(tmp_path: Path) -> None:
    config = load_config(tmp_path / "nonexistent.yaml")
    # Should return defaults without error
    assert config.transcription.default == "whisper-medium"


def test_load_config_from_yaml(tmp_path: Path) -> None:
    config_data = {
        "transcription": {
            "default": "scribe",
            "scribe": {
                "api_key": "test-key",
                "keyterms": ["Acme", "NovaTech"],
            },
        },
        "detection": {
            "calendar_poll_seconds": 30,
        },
    }
    config_path = tmp_path / "config.yaml"
    with open(config_path, "w") as f:
        yaml.dump(config_data, f)

    config = load_config(config_path)
    assert config.transcription.default == "scribe"
    assert config.transcription.scribe.api_key == "test-key"
    assert config.transcription.scribe.keyterms == ["Acme", "NovaTech"]
    assert config.detection.calendar_poll_seconds == 30
    # Unchanged defaults
    assert config.detection.presence_poll_seconds == 15


def test_data_dir_from_yaml_is_path(tmp_path: Path) -> None:
    config_data = {"data_dir": str(tmp_path / "custom-data")}
    config_path = tmp_path / "config.yaml"
    with open(config_path, "w") as f:
        yaml.dump(config_data, f)

    config = load_config(config_path)
    assert isinstance(config.data_dir, Path)
    assert config.data_dir == tmp_path / "custom-data"
