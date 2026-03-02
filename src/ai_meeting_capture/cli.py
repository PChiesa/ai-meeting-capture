"""Command-line interface for AI Meeting Capture."""

import argparse
import sys


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ai-meeting-capture",
        description="Capture, transcribe, and summarize meetings using AI.",
    )
    subparsers = parser.add_subparsers(dest="command")

    # record
    subparsers.add_parser("record", help="Record meeting audio")

    # transcribe
    tp = subparsers.add_parser("transcribe", help="Transcribe an audio file")
    tp.add_argument("file", help="Path to the audio file")

    # summarize
    sp = subparsers.add_parser("summarize", help="Summarize a transcript")
    sp.add_argument("file", help="Path to the transcript file")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command is None:
        parser.print_help()
        return 0

    print(f"Command '{args.command}' is not yet implemented.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
