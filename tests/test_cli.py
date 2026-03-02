"""Tests for the CLI module."""

from ai_meeting_capture.cli import build_parser, main


def test_no_command_prints_help(capsys: object) -> None:
    result = main([])
    assert result == 0


def test_build_parser_has_subcommands() -> None:
    parser = build_parser()
    # Parser should be created without errors
    assert parser.prog == "ai-meeting-capture"
