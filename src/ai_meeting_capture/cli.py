"""Command-line interface for AI Meeting Capture."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ai-meeting-capture",
        description="Capture, transcribe, and summarize meetings using AI.",
    )
    parser.add_argument(
        "--config", type=Path, default=None, help="Path to config.yaml"
    )
    parser.add_argument(
        "--verbose", "-v", action="store_true", help="Enable debug logging"
    )
    subparsers = parser.add_subparsers(dest="command")

    # serve — run the MCP server (for Claude Desktop)
    subparsers.add_parser("serve", help="Run the MCP server (stdio transport)")

    # detect — run the detection daemon
    subparsers.add_parser("detect", help="Run the meeting detection daemon")

    # init-db — initialize the database
    subparsers.add_parser("init-db", help="Initialize the SQLite database")

    # transcribe — transcribe an audio file
    tp = subparsers.add_parser("transcribe", help="Transcribe an audio file")
    tp.add_argument("file", help="Path to the audio file")
    tp.add_argument(
        "--engine",
        choices=["whisper-medium", "whisper-turbo", "scribe"],
        default=None,
        help="Override the configured transcription engine",
    )

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if getattr(args, "verbose", False) else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    if args.command is None:
        parser.print_help()
        return 0

    # Lazy imports to keep startup fast
    from ai_meeting_capture.config import load_config

    config = load_config(getattr(args, "config", None))

    if args.command == "serve":
        from ai_meeting_capture.server import run_server

        run_server()
        return 0

    if args.command == "init-db":
        from ai_meeting_capture.db import init_db

        db_path = config.data_dir / "project-tasks.db"
        init_db(db_path)
        print(f"Database initialized at {db_path}")
        return 0

    if args.command == "detect":
        import asyncio

        from ai_meeting_capture.db import init_db
        from ai_meeting_capture.detect import DetectionDaemon

        db = init_db(config.data_dir / "project-tasks.db")
        if not config.graph.client_id:
            print(
                "Graph API not configured. Set graph.client_id and "
                "graph.tenant_id in your config.yaml to enable "
                "calendar and presence detection."
            )
            print("Layer 3 (OS process detection) will still work.")

        daemon = DetectionDaemon(config=config, graph_client=None, db=db)
        try:
            asyncio.run(daemon.run())
        except KeyboardInterrupt:
            print("\nDetection daemon stopped.")
        return 0

    if args.command == "transcribe":
        import asyncio

        from ai_meeting_capture.transcribe import transcribe_meeting

        if args.engine:
            config.transcription.default = args.engine
        result = asyncio.run(transcribe_meeting(args.file, config))
        print(f"Engine: {result.engine}")
        print(f"Language: {result.language}")
        print(f"Words: {result.word_count}")
        print(f"Duration: {result.duration_seconds:.1f}s")
        print(f"\n{result.full_text}")
        return 0

    print(f"Command '{args.command}' is not yet implemented.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
