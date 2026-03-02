# MCP Server Reference — project-task-mcp

## Overview

The MCP server is the bridge between all data sources and Claude Desktop. It runs as a stdio-based MCP server and provides tools for managing projects, tasks, transcripts, and meeting analysis.

## Tools

### Transcript Tools

#### `list_meetings`
List meetings, optionally filtered by date or processing status.
- `date_str` (optional): Filter to this date (YYYY-MM-DD). Defaults to today.
- `unprocessed_only` (optional): If true, only return unprocessed meetings.

#### `get_transcript`
Get the full transcript for a meeting.
- `meeting_id`: The meeting_metadata ID.

#### `search_transcripts`
Search across all transcripts for a keyword or phrase.
- `query`: The search term.
- `limit` (optional): Maximum results (default 10).

### Project Tools

#### `list_projects`
List all projects, optionally filtered by status.
- `status` (optional): 'active', 'paused', or 'completed'.

#### `create_project`
Create a new project.
- `name`: Project name (e.g. "Acme Website Redesign").
- `client`: Client name (e.g. "Acme Corp").
- `description` (optional): Project scope description.
- `keywords` (optional): Comma-separated keywords for meeting classification.
- `client_domains` (optional): Comma-separated email domains (e.g. "acmecorp.com,acme.io").

#### `update_project`
Update an existing project's fields.
- `project_id`: The project ID.
- All other fields optional: `name`, `client`, `description`, `status`, `keywords`, `client_domains`.

#### `get_project`
Get a project by ID with task counts.
- `project_id`: The project ID.

### Task Tools

#### `create_task`
Create a task linked to a project.
- `project_id`: The project this task belongs to.
- `title`: Short task title.
- Optional: `description`, `priority` (low/medium/high), `assigned_to`, `mentioned_by`, `deadline`, `source_meeting_id`, `source_excerpt`.

#### `list_tasks`
List tasks with optional filters.
- Optional: `project_id`, `status` (todo/in_progress/done), `priority` (low/medium/high).
- Results ordered by priority (high first), then by creation date.

#### `update_task`
Update a task's fields.
- `task_id`: The task ID.
- Optional: `title`, `description`, `status`, `priority`, `assigned_to`, `deadline`.

### Detection / Calendar Tools

#### `get_meeting_metadata`
Get calendar metadata for a meeting. If no meeting_id, returns the most recent.
- `meeting_id` (optional): Specific meeting ID.

#### `get_upcoming_meetings`
Get meetings for the rest of today from cached calendar data.

#### `get_calendar_context`
Get meeting metadata + transcript + project registry for classification. This is the primary tool for project classification.
- `meeting_id`: The meeting to classify.

### Analysis Tools

#### `classify_meeting_project`
Classify a meeting as belonging to a project.
- `meeting_id`: The meeting to classify.
- `project_id`: The project to associate.
- `confidence` (optional): 0.0 to 1.0 (default 1.0).

#### `extract_tasks_from_meeting`
Get full context for task extraction from a meeting transcript.
- `meeting_id`: The meeting to extract tasks from.

#### `get_project_context`
Get full context for a project — details, recent tasks, related meetings.
- `project_id`: The project ID.

#### `get_daily_digest`
Get or generate a daily digest of meetings, tasks, and activity.
- `date_str` (optional): YYYY-MM-DD, defaults to today.

## Resources

| URI | Description |
|---|---|
| `projects://registry` | All active projects |
| `tasks://pending` | All pending (todo) tasks |
| `meetings://recent` | Today's meetings |
| `calendar://today` | Today's calendar |
| `detection://status` | Detection daemon status |

## Prompts

### `/process-meetings`
Process all unprocessed meetings from today. For each meeting:
1. Get calendar context
2. Get transcript
3. Classify to project
4. Extract action items, decisions, follow-ups
5. Create tasks
6. Summarize

### `/daily-digest`
Generate a daily digest organized by project:
- New tasks from meetings
- Tasks due today or overdue
- Upcoming meetings
- Top 3–5 priority focus list

### `/weekly-review`
Weekly review across all projects:
- Meetings held per project
- Tasks completed vs created
- Outstanding items and blockers
- Key decisions
- Next week outlook

## Claude Desktop Configuration

Add to `claude_desktop_config.json`:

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
