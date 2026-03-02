# AI Meeting Capture

Capture, transcribe, and summarize meetings using AI.

## Features

- **Audio Capture** — Record meeting audio from microphone or system audio
- **Transcription** — Convert speech to text using AI speech-to-text models
- **Summarization** — Generate concise meeting summaries with key action items
- **Speaker Identification** — Distinguish between different speakers
- **Export** — Save transcripts and summaries in multiple formats (Markdown, JSON, plain text)

## Getting Started

### Prerequisites

- Python 3.11+

### Installation

```bash
# Clone the repository
git clone https://github.com/PChiesa/ai-meeting-capture.git
cd ai-meeting-capture

# Install in development mode
pip install -e ".[dev]"
```

### Usage

```bash
# Start capturing a meeting
ai-meeting-capture record

# Transcribe an audio file
ai-meeting-capture transcribe path/to/audio.wav

# Summarize a transcript
ai-meeting-capture summarize path/to/transcript.json
```

## Development

```bash
# Install dev dependencies
pip install -e ".[dev]"

# Run tests
pytest

# Run linter
ruff check src/

# Run type checker
mypy src/
```

## Project Structure

```
ai-meeting-capture/
├── src/
│   └── ai_meeting_capture/
│       ├── __init__.py
│       ├── cli.py          # CLI entry point
│       ├── capture.py      # Audio capture
│       ├── transcribe.py   # Speech-to-text transcription
│       └── summarize.py    # Meeting summarization
├── tests/
│   ├── __init__.py
│   └── test_cli.py
├── pyproject.toml
└── README.md
```

## License

MIT
