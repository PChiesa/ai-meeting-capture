# Architecture — AI Meeting Capture v3

## Vision

A **project-centric** AI assistant that passively captures meeting content through a **layered detection system**, exposes data to **Claude Desktop via MCP**, and uses the LLM to classify findings into the correct project context — extracting tasks, decisions, and follow-ups organized by client/project.

Every extracted item belongs to a **project** (with a client name, description, and context). The LLM uses the project registry plus meeting metadata (calendar subject, attendees) to intelligently route findings — often before the meeting even ends.

## System Diagram

```
┌──────────────────────────────────────────────────────────────────┐
│                     YOUR DESKTOP (macOS / Windows)                │
│                                                                   │
│  ┌──────────────────────────────────────────────────────────────┐│
│  │              MEETING DETECTION DAEMON                         ││
│  │              (Python background service)                      ││
│  │                                                               ││
│  │  Layer 1: Calendar Pre-scheduling (Graph API, 60s poll)       ││
│  │  Layer 2: Teams Presence API (Graph API, 15s poll)            ││
│  │  Layer 3: OS Process + Mic Detection (local, 10s poll)        ││
│  │  Layer 4: Post-Meeting Trigger (Graph API callRecords, 2m)    ││
│  │                                                               ││
│  │  Outputs: START/STOP_RECORDING, MEETING_METADATA,             ││
│  │           PROCESS_TRANSCRIPT                                  ││
│  └──────────┬──────────────────────────────┬─────────────────────┘│
│             │ controls                     │ metadata              │
│             ▼                              ▼                      │
│  ┌──────────────────┐     ┌────────────────────────────────────┐ │
│  │  Meetily (audio)  │     │         Claude Desktop App         │ │
│  │  • Sys + mic      │     │  "process today's meetings"        │ │
│  │  • Local WAV      │     │  "what tasks for Acme?"            │ │
│  └────────┬──────────┘     └──────────┬────────────────────────┘ │
│           │ WAV files                 │ MCP (stdio)               │
│           ▼                           ▼                           │
│  ┌──────────────────┐                                             │
│  │  Transcription    │                                             │
│  │  A) Whisper Med   │                                             │
│  │  B) Whisper Turbo │                                             │
│  │  C) Scribe v2     │                                             │
│  └────────┬──────────┘                                             │
│           │                                                        │
│           ▼                           ▼                           │
│  ┌────────────────────────────────────────────────────────────┐   │
│  │           MCP Server — "project-task-mcp"                   │   │
│  │                                                             │   │
│  │  TOOLS:  list_meetings, get_transcript, search_transcripts  │   │
│  │          list_projects, create_project, update_project      │   │
│  │          create_task, list_tasks, update_task               │   │
│  │          get_meeting_metadata, get_upcoming_meetings        │   │
│  │          get_calendar_context, classify_meeting_project     │   │
│  │          extract_tasks_from_meeting, get_project_context    │   │
│  │          get_daily_digest                                   │   │
│  │                                                             │   │
│  │  RESOURCES: projects://registry, tasks://pending,           │   │
│  │             meetings://recent, calendar://today,            │   │
│  │             detection://status                              │   │
│  │                                                             │   │
│  │  PROMPTS: /process-meetings, /daily-digest, /weekly-review  │   │
│  └────────────────────────┬────────────────────────────────────┘   │
│                           ▼                                        │
│  ┌────────────────────────────────────────────────────────────┐   │
│  │                   Local SQLite Databases                    │   │
│  │                                                             │   │
│  │  project-tasks.db: projects, tasks, transcripts,            │   │
│  │    meeting_metadata, meeting_project_map, daily_digests      │   │
│  └────────────────────────────────────────────────────────────┘   │
└───────────────────────────────────────────────────────────────────┘
```

## Detection Daemon — Priority Stack

The daemon uses a "first signal wins" approach:

1. **Calendar Pre-scheduling** — Highest value. Contains subject, attendees, join URL. Enables pre-classification to projects before the meeting starts.
2. **Teams Presence API** — Catches ad-hoc Teams calls not on calendar.
3. **OS Process + Mic** — Catches Zoom, Google Meet, Webex, etc.
4. **Post-Meeting Trigger** — Fires after meeting ends to trigger transcript processing.

### Orchestrator Logic

```
EVERY tick_interval:
  Gather signals from all layers

  IF calendar says meeting starting within 2 min → should_record = true
  ELIF presence says InACall/InAMeeting → should_record = true
  ELIF meeting process + mic active → should_record = true

  IF should_record AND state == IDLE → START_RECORDING
  IF !should_record AND state == RECORDING → increment grace counter
    IF grace counter >= threshold → STOP_RECORDING
  IF should_record AND state == RECORDING → reset grace counter
```

## Transcription Strategy

| | Whisper Medium | Whisper L-v3-Turbo | ElevenLabs Scribe |
|---|---|---|---|
| English WER | ~5–8% | ~3–5% | ~3.3% |
| Portuguese WER | ~12–18% | ~8–12% | ≤5% |
| Speed (1hr audio) | ~20–35 min | ~25–45 min | Seconds |
| Speaker diarization | No | No | Built-in (32) |
| Privacy | Fully local | Fully local | Cloud (zero-ret.) |
| Cost | Free | Free | ~$0.28–0.40/hr |

## Project Classification Flow

```
Meeting detected → Calendar says:
  Subject: "Acme Website Redesign — Sprint Review"
  Attendees: sarah@acmecorp.com, mike@acmecorp.com

Claude receives get_calendar_context() which includes:
  - The above metadata
  - Active projects list, including:
    Project #3: "Acme Website Redesign"
      client: "Acme Corp"
      client_domains: "acmecorp.com"

Claude's reasoning:
  "Subject matches Project #3. Attendee domains match. Confidence: 0.99."
  → Tasks filed under Project #3
```

## Database Schema

See `src/ai_meeting_capture/db.py` for the full CREATE TABLE statements.

**Tables:**
- `projects` — Core organizational unit (name, client, keywords, domains)
- `tasks` — Always linked to a project (title, priority, assignee, deadline)
- `meeting_metadata` — Calendar context captured by the daemon
- `transcripts` — Produced by the transcription engine
- `meeting_project_map` — Meeting-to-project classification with confidence
- `daily_digests` — Cached digest summaries

## Graph API Permissions

| Permission | Type | Layer | Purpose |
|---|---|---|---|
| `Calendars.Read` | Delegated | L1 | Read calendar events |
| `Presence.Read` | Delegated | L2 | Detect active Teams calls |
| `CallRecords.Read.All` | Application | L4 | Post-meeting notifications |
| `User.Read` | Delegated | All | Basic user profile |
