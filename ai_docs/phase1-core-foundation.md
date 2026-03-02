# Phase 1: Core Foundation (Week 1–2)

## Goals

Establish the project structure, database, MCP server basics, and transcription pipeline so that Claude Desktop can interact with meeting data.

## Tasks

- [x] Initialize project repo with Python `src/` layout
- [x] Create `pyproject.toml` with all dependencies
- [x] Create YAML-based configuration system (`config.py`)
- [x] Create SQLite database schema and initialization (`db.py`)
- [x] Scaffold MCP server with tools: `list_meetings`, `get_transcript`, `list_projects`, `create_project`
- [x] Implement full MCP server with all 15+ tools, 5 resources, 3 prompts
- [x] Implement `transcribe_meeting()` with routing config (Whisper Medium / Turbo / Scribe)
- [x] Create CLI entry points: `serve`, `detect`, `transcribe`, `init-db`
- [x] Write tests for DB, config, CLI, and server tools
- [ ] Fork `qaid/meeting-minutes-autodetect`, build and test on macOS
- [ ] Locate and document Meetily's SQLite schema + audio file output location
- [ ] Register Azure AD app, configure OAuth with `Calendars.Read` + `Presence.Read`
- [ ] Register ElevenLabs account, get Scribe API key
- [ ] Install `faster-whisper` and test Whisper Medium + Large V3 Turbo on your CPU
- [ ] Wire to Claude Desktop config, test basic tool calls

## What's Done

The entire code scaffold for Phase 1 is complete:

- **Config** — YAML loading with env var expansion, all defaults for transcription/detection/graph
- **Database** — Full schema: projects, tasks, transcripts, meeting_metadata, meeting_project_map, daily_digests
- **MCP Server** — 17 tools (transcripts: 3, projects: 4, tasks: 3, detection: 3, analysis: 4), 5 resources, 3 prompts
- **Transcription** — Engine routing with fallback (whisper-medium → whisper-turbo → scribe)
- **Detection Daemon** — All 4 layers scaffolded with the orchestrator
- **CLI** — `serve`, `detect`, `init-db`, `transcribe` commands
- **Tests** — CLI parsing, DB init/insert, config loading, server tools CRUD

## What Remains

External setup that requires local machine access:

1. **Meetily fork** — Build and test the auto-detect fork
2. **Azure AD** — Register app, test Graph API OAuth flow
3. **ElevenLabs** — Get API key, test Scribe on a real audio file
4. **Whisper** — Install faster-whisper, benchmark on your i7
5. **Claude Desktop** — Wire MCP config, test end-to-end
