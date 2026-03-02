# CLAUDE.md

## Project Overview

AI Meeting Capture — a Python CLI tool for capturing, transcribing, and summarizing meetings using AI.

## Build & Run

```bash
pip install -e ".[dev]"          # Install with dev dependencies
ai-meeting-capture --help        # Run CLI
```

## Test Commands

```bash
pytest                           # Run all tests
pytest tests/test_cli.py -v      # Run specific test file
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
