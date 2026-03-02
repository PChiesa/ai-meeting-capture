# AI Meeting Capture

A **project-centric** AI assistant that passively captures meeting content through a layered detection system, exposes data to Claude Desktop via MCP, and uses the LLM to classify findings into the correct project context — extracting tasks, decisions, and follow-ups organized by client/project.

## Features

- **Layered Meeting Detection** — Calendar pre-scheduling, Teams presence, OS process scanning, and post-meeting triggers
- **Multi-Engine Transcription** — Whisper Medium (local/fast), Whisper Large V3 Turbo (local/accurate), or ElevenLabs Scribe (cloud/best)
- **MCP Server for Claude Desktop** — Full tool suite for projects, tasks, transcripts, and meeting analysis
- **Project Classification** — LLM-powered routing of meetings to projects using calendar metadata and content analysis
- **Task Extraction** — Automatic identification of action items, decisions, and follow-ups from transcripts

## Getting Started

### Prerequisites

- Python 3.11+
- Claude Desktop (for MCP integration)
- Microsoft 365 account (for calendar/presence detection, optional)
- ElevenLabs API key (for Scribe transcription, optional)

### Installation

```bash
git clone https://github.com/PChiesa/ai-meeting-capture.git
cd ai-meeting-capture
pip install -e ".[dev]"
```

### Setup

```bash
# Copy and edit config
cp config.example.yaml ~/.ai-meeting-capture/config.yaml

# Initialize the database
ai-meeting-capture init-db
```

### Claude Desktop Integration

Add to your Claude Desktop MCP config (`claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "project-task-mcp": {
      "command": "ai-meeting-capture",
      "args": ["serve"]
    }
  }
}
```

### Usage

```bash
# Run the MCP server (for Claude Desktop)
ai-meeting-capture serve

# Run the meeting detection daemon
ai-meeting-capture detect

# Transcribe an audio file directly
ai-meeting-capture transcribe path/to/audio.wav
ai-meeting-capture transcribe path/to/audio.wav --engine scribe
```

In Claude Desktop:
- `/process-meetings` — process all unprocessed meetings from today
- `/daily-digest` — generate a daily digest organized by project
- `/weekly-review` — weekly review across all projects

## Architecture

See [ai_docs/architecture.md](ai_docs/architecture.md) for the full architecture document.

```
Detection Daemon ──→ Meetily (audio) ──→ Transcription Engine ──→ SQLite
       │                                                              │
       └── Calendar/Presence/Process/CallRecords layers               │
                                                                      ▼
                                              Claude Desktop ←── MCP Server
```

### Components

1. **Detection Daemon** — Background service with 4 detection layers (calendar, presence, OS process, call records)
2. **Transcription Engine** — Configurable STT with Whisper (local) or ElevenLabs Scribe (cloud)
3. **MCP Server** — 15+ tools, 5 resources, 3 prompts for Claude Desktop
4. **SQLite Database** — Projects, tasks, transcripts, meeting metadata, classifications

## Development

```bash
pip install -e ".[dev]"
pytest                           # Run all tests
ruff check src/                  # Lint
ruff format --check src/ tests/  # Format check
mypy src/                        # Type check
```

## Project Structure

```
ai-meeting-capture/
├── src/ai_meeting_capture/
│   ├── __init__.py
│   ├── cli.py              # CLI entry point (serve, detect, transcribe, init-db)
│   ├── config.py           # YAML config loading
│   ├── db.py               # SQLite schema and access
│   ├── server.py           # MCP server (tools, resources, prompts)
│   ├── capture.py          # Meetily integration
│   ├── transcribe.py       # Multi-engine transcription routing
│   ├── summarize.py        # Transcript pre-processing helpers
│   └── detect/
│       ├── __init__.py
│       ├── daemon.py       # Orchestrator — combines all detection layers
│       ├── calendar.py     # Layer 1: Calendar pre-scheduling (Graph API)
│       ├── presence.py     # Layer 2: Teams presence (Graph API)
│       ├── process.py      # Layer 3: OS process + mic detection
│       └── callrecords.py  # Layer 4: Post-meeting trigger (Graph API)
├── tests/
├── ai_docs/                # Architecture and phase documentation
├── config.example.yaml     # Configuration template
├── pyproject.toml
└── CLAUDE.md
```

## License

MIT
