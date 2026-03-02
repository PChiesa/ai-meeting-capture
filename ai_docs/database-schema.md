# Database Schema — project-tasks.db

## Overview

All data is stored in a single SQLite database (`~/.ai-meeting-capture/project-tasks.db`). SQLite is configured with WAL mode for concurrent read access and foreign keys enabled.

## Entity Relationship

```
projects ──< tasks
    │
    └──< meeting_project_map >── meeting_metadata ──< transcripts
                                       │
                                       └── (audio_path, calendar data)
```

## Tables

### projects

The core organizational unit. Every task and meeting classification ties back to a project.

| Column | Type | Description |
|---|---|---|
| id | INTEGER PK | Auto-increment ID |
| name | TEXT NOT NULL | Project name (e.g. "Acme Website Redesign") |
| client | TEXT NOT NULL | Client name (e.g. "Acme Corp") |
| description | TEXT | Project scope description |
| status | TEXT | 'active' (default), 'paused', 'completed' |
| keywords | TEXT | Comma-separated keywords for LLM matching |
| client_domains | TEXT | Comma-separated email domains (e.g. "acmecorp.com") |
| created_at | TEXT | ISO 8601 timestamp |
| updated_at | TEXT | ISO 8601 timestamp |

### tasks

Action items always linked to a project. Can reference the meeting they came from.

| Column | Type | Description |
|---|---|---|
| id | INTEGER PK | Auto-increment ID |
| project_id | INTEGER FK | References projects(id) |
| title | TEXT NOT NULL | Short task description |
| description | TEXT | Detailed description |
| status | TEXT | 'todo' (default), 'in_progress', 'done' |
| priority | TEXT | 'low', 'medium' (default), 'high' |
| assigned_to | TEXT | Person responsible |
| mentioned_by | TEXT | Who mentioned/requested this |
| deadline | TEXT | Due date or free text |
| source_meeting_id | INTEGER | FK to meeting_metadata(id) |
| source_excerpt | TEXT | Relevant transcript quote |
| created_at | TEXT | ISO 8601 timestamp |
| updated_at | TEXT | ISO 8601 timestamp |

### meeting_metadata

Calendar context captured by the Detection Daemon when a meeting is detected.

| Column | Type | Description |
|---|---|---|
| id | INTEGER PK | Auto-increment ID |
| meetily_recording_id | TEXT | FK to Meetily's recordings |
| audio_path | TEXT | Path to WAV file |
| subject | TEXT | Calendar event subject |
| attendees_json | TEXT | JSON array of email addresses |
| join_url | TEXT | Teams/Zoom/Meet join URL |
| triggered_by | TEXT | "calendar", "presence", "process:Zoom" |
| started_at | TEXT NOT NULL | ISO 8601 timestamp |
| ended_at | TEXT | ISO 8601 timestamp |
| processed | INTEGER | 0=pending, 1=processed by Claude |

### transcripts

Produced by the transcription engine (Whisper or Scribe).

| Column | Type | Description |
|---|---|---|
| id | INTEGER PK | Auto-increment ID |
| meeting_id | INTEGER FK | References meeting_metadata(id) |
| engine | TEXT NOT NULL | "whisper-medium", "whisper-turbo", "scribe" |
| language | TEXT | Detected language code |
| full_text | TEXT NOT NULL | Complete transcript |
| segments_json | TEXT | JSON: [{speaker, start, end, text}, ...] |
| speakers_json | TEXT | JSON: speaker labels from diarization |
| audio_events_json | TEXT | JSON: non-speech events (Scribe only) |
| word_count | INTEGER | Total word count |
| duration_seconds | REAL | Audio duration |
| created_at | TEXT | ISO 8601 timestamp |

### meeting_project_map

Links meetings to projects with confidence scores. Supports multi-project meetings.

| Column | Type | Description |
|---|---|---|
| meeting_id | INTEGER FK | References meeting_metadata(id) |
| project_id | INTEGER FK | References projects(id) |
| confidence | REAL | 0.0 to 1.0 (default 1.0) |
| classified_at | TEXT | ISO 8601 timestamp |
| PRIMARY KEY | (meeting_id, project_id) | Composite key |

### daily_digests

Cached daily digest summaries.

| Column | Type | Description |
|---|---|---|
| id | INTEGER PK | Auto-increment ID |
| date | TEXT UNIQUE | YYYY-MM-DD |
| summary | TEXT NOT NULL | Generated digest text |
| created_at | TEXT | ISO 8601 timestamp |
