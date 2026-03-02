# CLAUDE.md

## Project Overview

AI Meeting Capture — a project-centric AI assistant that captures meeting content through a layered detection system, exposes data via MCP to Claude Desktop, and uses the LLM to classify meetings into projects and extract tasks.

## Build & Run

```bash
pip install -e ".[dev]"          # Install with dev dependencies
ai-meeting-capture --help        # Run CLI
ai-meeting-capture serve         # Run MCP server
ai-meeting-capture detect        # Run detection daemon
ai-meeting-capture init-db       # Initialize database
```

## Test Commands

```bash
pytest                           # Run all tests
pytest tests/test_server.py -v   # Run specific test file
pytest -k "test_create"          # Run tests matching pattern
```

## Lint & Type Check

```bash
ruff check src/                  # Lint
ruff format --check src/ tests/  # Format check
mypy src/                        # Type check
```

## Code Style

- Python 3.11+, strict mypy, ruff for linting/formatting
- Line length: 100 characters
- Use `src/` layout — all source code lives under `src/ai_meeting_capture/`
- Tests go in `tests/` and mirror the source structure
- Use type annotations on all public functions
- Use `from __future__ import annotations` for modern type syntax

## Architecture

- **MCP Server** (`server.py`): FastMCP-based server with tools, resources, and prompts
- **Detection Daemon** (`detect/`): 4-layer meeting detection (calendar → presence → process → callrecords)
- **Transcription** (`transcribe.py`): Routes to Whisper (local) or ElevenLabs Scribe (cloud)
- **Database** (`db.py`): SQLite with tables for projects, tasks, transcripts, meetings
- **Config** (`config.py`): YAML-based config with env var expansion

## Key Dependencies

- `mcp` — MCP server framework
- `msgraph-sdk` — Microsoft Graph API client
- `azure-identity` — Azure AD OAuth
- `faster-whisper` — Local Whisper inference
- `httpx` — Async HTTP client for ElevenLabs API
- `pyyaml` — Config file parsing
