"""Database initialization and access for AI Meeting Capture."""

from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA_SQL = """\
-- Projects: the core organizational unit
CREATE TABLE IF NOT EXISTS projects (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    name            TEXT NOT NULL,
    client          TEXT NOT NULL,
    description     TEXT,
    status          TEXT DEFAULT 'active',
    keywords        TEXT,
    client_domains  TEXT,
    created_at      TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at      TEXT
);

-- Tasks: always belong to a project
CREATE TABLE IF NOT EXISTS tasks (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id          INTEGER NOT NULL REFERENCES projects(id),
    title               TEXT NOT NULL,
    description         TEXT,
    status              TEXT DEFAULT 'todo',
    priority            TEXT DEFAULT 'medium',
    assigned_to         TEXT,
    mentioned_by        TEXT,
    deadline            TEXT,
    source_meeting_id   INTEGER,
    source_excerpt      TEXT,
    created_at          TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at          TEXT
);

-- Meeting metadata: captured by the Detection Daemon
CREATE TABLE IF NOT EXISTS meeting_metadata (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    meetily_recording_id    TEXT,
    audio_path              TEXT,
    subject                 TEXT,
    attendees_json          TEXT,
    join_url                TEXT,
    triggered_by            TEXT,
    started_at              TEXT NOT NULL,
    ended_at                TEXT,
    processed               INTEGER DEFAULT 0
);

-- Transcripts: produced by the transcription engine
CREATE TABLE IF NOT EXISTS transcripts (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    meeting_id          INTEGER NOT NULL REFERENCES meeting_metadata(id),
    engine              TEXT NOT NULL,
    language            TEXT,
    full_text           TEXT NOT NULL,
    segments_json       TEXT,
    speakers_json       TEXT,
    audio_events_json   TEXT,
    word_count          INTEGER,
    duration_seconds    REAL,
    created_at          TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Meeting-to-project classification
CREATE TABLE IF NOT EXISTS meeting_project_map (
    meeting_id      INTEGER NOT NULL REFERENCES meeting_metadata(id),
    project_id      INTEGER NOT NULL REFERENCES projects(id),
    confidence      REAL DEFAULT 1.0,
    classified_at   TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (meeting_id, project_id)
);

-- Cached daily digests
CREATE TABLE IF NOT EXISTS daily_digests (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    date        TEXT NOT NULL UNIQUE,
    summary     TEXT NOT NULL,
    created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);
"""


def get_db(db_path: Path) -> sqlite3.Connection:
    """Open (or create) the project-tasks database and return a connection."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db(db_path: Path) -> sqlite3.Connection:
    """Initialize the database schema and return a connection."""
    conn = get_db(db_path)
    conn.executescript(SCHEMA_SQL)
    conn.commit()
    return conn
