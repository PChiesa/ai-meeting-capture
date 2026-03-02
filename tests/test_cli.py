"""Tests for the CLI module."""

from ai_meeting_capture.cli import build_parser, main


def test_no_command_prints_help() -> None:
    result = main([])
    assert result == 0


def test_build_parser_has_subcommands() -> None:
    parser = build_parser()
    assert parser.prog == "ai-meeting-capture"


def test_parser_serve_command() -> None:
    parser = build_parser()
    args = parser.parse_args(["serve"])
    assert args.command == "serve"


def test_parser_detect_command() -> None:
    parser = build_parser()
    args = parser.parse_args(["detect"])
    assert args.command == "detect"


def test_parser_init_db_command() -> None:
    parser = build_parser()
    args = parser.parse_args(["init-db"])
    assert args.command == "init-db"


def test_parser_transcribe_command() -> None:
    parser = build_parser()
    args = parser.parse_args(["transcribe", "audio.wav"])
    assert args.command == "transcribe"
    assert args.file == "audio.wav"


def test_parser_transcribe_with_engine() -> None:
    parser = build_parser()
    args = parser.parse_args(["transcribe", "audio.wav", "--engine", "scribe"])
    assert args.engine == "scribe"
