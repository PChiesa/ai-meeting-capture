"""MCP Server — 'project-task-mcp'.

The bridge between all data sources and Claude Desktop. Exposes tools
for managing projects, tasks, transcripts, and meeting metadata.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import date, datetime, timezone
from typing import Any

from mcp.server.fastmcp import FastMCP

from ai_meeting_capture.config import AppConfig, load_config
from ai_meeting_capture.db import init_db
from ai_meeting_capture.summarize import truncate_transcript

# ---------------------------------------------------------------------------
# Server setup
# ---------------------------------------------------------------------------

mcp = FastMCP(
    "project-task-mcp",
    instructions="AI Meeting Capture — project-centric meeting task extraction",
)

_config: AppConfig | None = None
_db: sqlite3.Connection | None = None


def _get_config() -> AppConfig:
    global _config
    if _config is None:
        _config = load_config()
    return _config


def _get_db() -> sqlite3.Connection:
    global _db
    if _db is None:
        cfg = _get_config()
        _db = init_db(cfg.data_dir / "project-tasks.db")
    return _db


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _dynamic_update(
    table: str,
    row_id: int,
    fields: list[tuple[str, Any]],
) -> dict[str, Any] | None:
    """Build and execute a dynamic UPDATE for the given fields.

    Returns the refreshed row as a dict, or None if no fields to update.
    """
    db = _get_db()
    updates: list[str] = []
    params: list[Any] = []

    for field_name, value in fields:
        if value is not None:
            updates.append(f"{field_name} = ?")
            params.append(value)

    if not updates:
        return None

    updates.append("updated_at = ?")
    params.append(_now_iso())
    params.append(row_id)

    db.execute(f"UPDATE {table} SET {', '.join(updates)} WHERE id = ?", params)
    db.commit()
    row = db.execute(f"SELECT * FROM {table} WHERE id = ?", [row_id]).fetchone()
    return dict(row) if row else None


# ---------------------------------------------------------------------------
# Internal helpers — return Python dicts (no JSON serialization)
# ---------------------------------------------------------------------------


def _get_meeting_metadata_dict(meeting_id: int | None = None) -> dict[str, Any] | None:
    db = _get_db()
    if meeting_id:
        row = db.execute(
            "SELECT * FROM meeting_metadata WHERE id = ?", [meeting_id]
        ).fetchone()
    else:
        row = db.execute(
            "SELECT * FROM meeting_metadata ORDER BY started_at DESC LIMIT 1"
        ).fetchone()
    return dict(row) if row else None


def _get_transcript_dict(meeting_id: int) -> dict[str, Any] | None:
    db = _get_db()
    row = db.execute(
        "SELECT * FROM transcripts WHERE meeting_id = ? ORDER BY created_at DESC LIMIT 1",
        [meeting_id],
    ).fetchone()
    return dict(row) if row else None


def _list_projects_dicts(status: str | None = None) -> list[dict[str, Any]]:
    db = _get_db()
    if status:
        rows = db.execute(
            "SELECT * FROM projects WHERE status = ? ORDER BY name", [status]
        ).fetchall()
    else:
        rows = db.execute("SELECT * FROM projects ORDER BY name").fetchall()
    return [dict(r) for r in rows]


# ---------------------------------------------------------------------------
# TOOLS — Transcripts
# ---------------------------------------------------------------------------


@mcp.tool()
def list_meetings(
    date_str: str | None = None,
    unprocessed_only: bool = False,
) -> str:
    """List meetings, optionally filtered by date or processing status.

    Args:
        date_str: Filter to this date (YYYY-MM-DD). Defaults to today.
        unprocessed_only: If true, only return meetings not yet processed.
    """
    db = _get_db()
    target_date = date_str or date.today().isoformat()

    query = "SELECT * FROM meeting_metadata WHERE DATE(started_at) = ?"
    params: list[str | int] = [target_date]

    if unprocessed_only:
        query += " AND processed = 0"

    query += " ORDER BY started_at"
    rows = db.execute(query, params).fetchall()
    return json.dumps([dict(r) for r in rows], default=str)


@mcp.tool()
def get_transcript(meeting_id: int) -> str:
    """Get the full transcript for a meeting.

    Args:
        meeting_id: The meeting_metadata ID.
    """
    row = _get_transcript_dict(meeting_id)
    if row is None:
        return json.dumps({"error": "No transcript found for this meeting"})
    return json.dumps(row, default=str)


@mcp.tool()
def search_transcripts(query: str, limit: int = 10) -> str:
    """Search across all transcripts for a keyword or phrase.

    Args:
        query: The search term.
        limit: Maximum results to return (default 10).
    """
    db = _get_db()
    rows = db.execute(
        """
        SELECT t.id, t.meeting_id, t.engine, t.language,
               substr(t.full_text, max(1, instr(t.full_text, ?) - 100), 300) as excerpt,
               m.subject, m.started_at
        FROM transcripts t
        JOIN meeting_metadata m ON t.meeting_id = m.id
        WHERE t.full_text LIKE ?
        ORDER BY m.started_at DESC
        LIMIT ?
        """,
        [query, f"%{query}%", limit],
    ).fetchall()
    return json.dumps([dict(r) for r in rows], default=str)


# ---------------------------------------------------------------------------
# TOOLS — Projects
# ---------------------------------------------------------------------------


@mcp.tool()
def list_projects(status: str | None = None) -> str:
    """List all projects, optionally filtered by status.

    Args:
        status: Filter by status — 'active', 'paused', or 'completed'.
    """
    return json.dumps(_list_projects_dicts(status), default=str)


@mcp.tool()
def create_project(
    name: str,
    client: str,
    description: str = "",
    keywords: str = "",
    client_domains: str = "",
) -> str:
    """Create a new project.

    Args:
        name: Project name (e.g. 'Acme Website Redesign').
        client: Client name (e.g. 'Acme Corp').
        description: Brief description of the project scope.
        keywords: Comma-separated keywords to help classify meetings.
        client_domains: Comma-separated email domains (e.g. 'acmecorp.com,acme.io').
    """
    db = _get_db()
    cursor = db.execute(
        """
        INSERT INTO projects (name, client, description, keywords, client_domains, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        [name, client, description, keywords, client_domains, _now_iso()],
    )
    db.commit()
    row = db.execute("SELECT * FROM projects WHERE id = ?", [cursor.lastrowid]).fetchone()
    return json.dumps(dict(row), default=str)


@mcp.tool()
def update_project(
    project_id: int,
    name: str | None = None,
    client: str | None = None,
    description: str | None = None,
    status: str | None = None,
    keywords: str | None = None,
    client_domains: str | None = None,
) -> str:
    """Update an existing project's fields.

    Args:
        project_id: The project ID to update.
        name: New project name.
        client: New client name.
        description: New description.
        status: New status ('active', 'paused', 'completed').
        keywords: New comma-separated keywords.
        client_domains: New comma-separated client domains.
    """
    result = _dynamic_update("projects", project_id, [
        ("name", name),
        ("client", client),
        ("description", description),
        ("status", status),
        ("keywords", keywords),
        ("client_domains", client_domains),
    ])
    if result is None:
        return json.dumps({"error": "No fields to update"})
    return json.dumps(result, default=str)


@mcp.tool()
def get_project(project_id: int) -> str:
    """Get a single project by ID with its task count.

    Args:
        project_id: The project ID.
    """
    db = _get_db()
    row = db.execute("SELECT * FROM projects WHERE id = ?", [project_id]).fetchone()
    if row is None:
        return json.dumps({"error": "Project not found"})

    project = dict(row)
    task_counts = db.execute(
        """
        SELECT status, COUNT(*) as count
        FROM tasks WHERE project_id = ?
        GROUP BY status
        """,
        [project_id],
    ).fetchall()
    project["task_counts"] = {r["status"]: r["count"] for r in task_counts}
    return json.dumps(project, default=str)


# ---------------------------------------------------------------------------
# TOOLS — Tasks
# ---------------------------------------------------------------------------


@mcp.tool()
def create_task(
    project_id: int,
    title: str,
    description: str = "",
    priority: str = "medium",
    assigned_to: str = "",
    mentioned_by: str = "",
    deadline: str = "",
    source_meeting_id: int | None = None,
    source_excerpt: str = "",
) -> str:
    """Create a task linked to a project.

    Args:
        project_id: The project this task belongs to.
        title: Short task title.
        description: Detailed description.
        priority: 'low', 'medium', or 'high'.
        assigned_to: Person responsible.
        mentioned_by: Who mentioned/requested this task.
        deadline: Due date (YYYY-MM-DD or free text like 'end of Q1').
        source_meeting_id: Meeting where this task was identified.
        source_excerpt: Relevant transcript quote.
    """
    db = _get_db()
    cursor = db.execute(
        """
        INSERT INTO tasks
        (project_id, title, description, priority, assigned_to,
         mentioned_by, deadline, source_meeting_id, source_excerpt, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            project_id, title, description, priority, assigned_to,
            mentioned_by, deadline, source_meeting_id, source_excerpt,
            _now_iso(),
        ],
    )
    db.commit()
    row = db.execute("SELECT * FROM tasks WHERE id = ?", [cursor.lastrowid]).fetchone()
    return json.dumps(dict(row), default=str)


@mcp.tool()
def list_tasks(
    project_id: int | None = None,
    status: str | None = None,
    priority: str | None = None,
) -> str:
    """List tasks, optionally filtered by project, status, or priority.

    Args:
        project_id: Filter to a specific project.
        status: Filter by status — 'todo', 'in_progress', 'done'.
        priority: Filter by priority — 'low', 'medium', 'high'.
    """
    db = _get_db()
    conditions: list[str] = []
    params: list[str | int] = []

    if project_id is not None:
        conditions.append("t.project_id = ?")
        params.append(project_id)
    if status:
        conditions.append("t.status = ?")
        params.append(status)
    if priority:
        conditions.append("t.priority = ?")
        params.append(priority)

    where = f"WHERE {' AND '.join(conditions)}" if conditions else ""

    rows = db.execute(
        f"""
        SELECT t.*, p.name as project_name, p.client as project_client
        FROM tasks t
        JOIN projects p ON t.project_id = p.id
        {where}
        ORDER BY
            CASE t.priority WHEN 'high' THEN 0 WHEN 'medium' THEN 1 ELSE 2 END,
            t.created_at DESC
        """,
        params,
    ).fetchall()
    return json.dumps([dict(r) for r in rows], default=str)


@mcp.tool()
def update_task(
    task_id: int,
    title: str | None = None,
    description: str | None = None,
    status: str | None = None,
    priority: str | None = None,
    assigned_to: str | None = None,
    deadline: str | None = None,
) -> str:
    """Update a task's fields.

    Args:
        task_id: The task ID to update.
        title: New title.
        description: New description.
        status: New status ('todo', 'in_progress', 'done').
        priority: New priority ('low', 'medium', 'high').
        assigned_to: New assignee.
        deadline: New deadline.
    """
    result = _dynamic_update("tasks", task_id, [
        ("title", title),
        ("description", description),
        ("status", status),
        ("priority", priority),
        ("assigned_to", assigned_to),
        ("deadline", deadline),
    ])
    if result is None:
        return json.dumps({"error": "No fields to update"})
    return json.dumps(result, default=str)


@mcp.tool()
def get_daily_digest(date_str: str | None = None) -> str:
    """Get or generate a daily digest of meetings, tasks, and activity.

    Args:
        date_str: The date to get digest for (YYYY-MM-DD). Defaults to today.
    """
    db = _get_db()
    target_date = date_str or date.today().isoformat()

    # Check for cached digest
    cached = db.execute(
        "SELECT * FROM daily_digests WHERE date = ?", [target_date]
    ).fetchone()
    if cached:
        return json.dumps(dict(cached), default=str)

    # Build a fresh digest from raw data
    meetings = db.execute(
        """
        SELECT m.*, t.full_text IS NOT NULL as has_transcript
        FROM meeting_metadata m
        LEFT JOIN transcripts t ON t.meeting_id = m.id
        WHERE DATE(m.started_at) = ?
        ORDER BY m.started_at
        """,
        [target_date],
    ).fetchall()

    tasks_created = db.execute(
        """
        SELECT t.*, p.name as project_name
        FROM tasks t
        JOIN projects p ON t.project_id = p.id
        WHERE DATE(t.created_at) = ?
        ORDER BY t.created_at
        """,
        [target_date],
    ).fetchall()

    tasks_due = db.execute(
        """
        SELECT t.*, p.name as project_name
        FROM tasks t
        JOIN projects p ON t.project_id = p.id
        WHERE t.deadline = ? AND t.status != 'done'
        ORDER BY
            CASE t.priority WHEN 'high' THEN 0 WHEN 'medium' THEN 1 ELSE 2 END
        """,
        [target_date],
    ).fetchall()

    return json.dumps({
        "date": target_date,
        "meetings": [dict(r) for r in meetings],
        "tasks_created_today": [dict(r) for r in tasks_created],
        "tasks_due_today": [dict(r) for r in tasks_due],
        "cached": False,
    }, default=str)


# ---------------------------------------------------------------------------
# TOOLS — Detection / Calendar
# ---------------------------------------------------------------------------


@mcp.tool()
def get_meeting_metadata(meeting_id: int | None = None) -> str:
    """Get calendar metadata for a meeting.

    If no meeting_id is given, returns metadata for the most recent meeting.

    Args:
        meeting_id: Specific meeting ID, or None for the latest.
    """
    row = _get_meeting_metadata_dict(meeting_id)
    return json.dumps(row, default=str) if row else json.dumps(None)


@mcp.tool()
def get_upcoming_meetings() -> str:
    """Get meetings for the rest of today from cached calendar data."""
    db = _get_db()
    today = date.today().isoformat()
    rows = db.execute(
        """
        SELECT * FROM meeting_metadata
        WHERE DATE(started_at) = ?
        ORDER BY started_at
        """,
        [today],
    ).fetchall()
    return json.dumps([dict(r) for r in rows], default=str)


@mcp.tool()
def get_calendar_context(meeting_id: int) -> str:
    """Get meeting metadata + transcript + project registry for classification.

    This is the primary tool for classifying which project a meeting belongs to.
    It returns calendar metadata, a transcript preview, and the active projects
    list so the LLM can match based on subject, attendees, and content.

    Args:
        meeting_id: The meeting to classify.
    """
    metadata = _get_meeting_metadata_dict(meeting_id)
    transcript = _get_transcript_dict(meeting_id)
    projects = _list_projects_dicts(status="active")

    transcript_preview = None
    if transcript:
        full_text = transcript.get("full_text", "")
        if full_text:
            transcript_preview = truncate_transcript(full_text, max_chars=2000)

    return json.dumps({
        "calendar_metadata": metadata,
        "transcript_preview": transcript_preview,
        "active_projects": projects,
        "instruction": (
            "Use the calendar metadata (subject, attendees) as the PRIMARY "
            "signal for project classification. The transcript content is "
            "SECONDARY confirmation. If the subject mentions a client name "
            "or project name that matches an existing project, classify there. "
            "If attendee email domains match a project's client_domains, "
            "that's a strong signal too."
        ),
    }, default=str)


# ---------------------------------------------------------------------------
# TOOLS — Analysis
# ---------------------------------------------------------------------------


@mcp.tool()
def classify_meeting_project(meeting_id: int, project_id: int, confidence: float = 1.0) -> str:
    """Classify a meeting as belonging to a project.

    Args:
        meeting_id: The meeting to classify.
        project_id: The project to associate it with.
        confidence: Classification confidence (0.0 to 1.0).
    """
    db = _get_db()
    db.execute(
        """
        INSERT OR REPLACE INTO meeting_project_map
        (meeting_id, project_id, confidence, classified_at)
        VALUES (?, ?, ?, ?)
        """,
        [meeting_id, project_id, confidence, _now_iso()],
    )
    db.execute(
        "UPDATE meeting_metadata SET processed = 1 WHERE id = ?",
        [meeting_id],
    )
    db.commit()
    return json.dumps({"meeting_id": meeting_id, "project_id": project_id, "confidence": confidence})


@mcp.tool()
def extract_tasks_from_meeting(meeting_id: int) -> str:
    """Get meeting transcript and metadata to help extract tasks.

    Returns the full context needed for task extraction: transcript,
    meeting metadata, and the classified project (if any).

    Args:
        meeting_id: The meeting to extract tasks from.
    """
    db = _get_db()
    metadata = _get_meeting_metadata_dict(meeting_id)
    transcript = _get_transcript_dict(meeting_id)
    classification = db.execute(
        """
        SELECT mp.*, p.name as project_name, p.client
        FROM meeting_project_map mp
        JOIN projects p ON mp.project_id = p.id
        WHERE mp.meeting_id = ?
        """,
        [meeting_id],
    ).fetchone()

    return json.dumps({
        "metadata": metadata,
        "transcript": transcript,
        "classification": dict(classification) if classification else None,
        "instruction": (
            "Extract all action items, decisions, and follow-ups from this "
            "transcript. For each item, identify: title, description, who it's "
            "assigned to, who mentioned it, priority (high/medium/low), and "
            "deadline if mentioned. Use create_task() to store each item."
        ),
    }, default=str)


@mcp.tool()
def get_project_context(project_id: int) -> str:
    """Get full context for a project — details, recent tasks, related meetings.

    Args:
        project_id: The project ID.
    """
    db = _get_db()
    project = db.execute(
        "SELECT * FROM projects WHERE id = ?", [project_id]
    ).fetchone()
    if project is None:
        return json.dumps({"error": "Project not found"})

    recent_tasks = db.execute(
        """
        SELECT * FROM tasks
        WHERE project_id = ?
        ORDER BY created_at DESC LIMIT 20
        """,
        [project_id],
    ).fetchall()

    recent_meetings = db.execute(
        """
        SELECT m.*
        FROM meeting_metadata m
        JOIN meeting_project_map mp ON mp.meeting_id = m.id
        WHERE mp.project_id = ?
        ORDER BY m.started_at DESC LIMIT 10
        """,
        [project_id],
    ).fetchall()

    return json.dumps({
        "project": dict(project),
        "recent_tasks": [dict(r) for r in recent_tasks],
        "recent_meetings": [dict(r) for r in recent_meetings],
    }, default=str)


# ---------------------------------------------------------------------------
# RESOURCES
# ---------------------------------------------------------------------------


@mcp.resource("projects://registry")
def resource_projects_registry() -> str:
    """All active projects with their metadata."""
    return list_projects(status="active")


@mcp.resource("tasks://pending")
def resource_tasks_pending() -> str:
    """All pending (todo) tasks across all projects."""
    return list_tasks(status="todo")


@mcp.resource("meetings://recent")
def resource_meetings_recent() -> str:
    """Meetings from today."""
    return list_meetings()


@mcp.resource("calendar://today")
def resource_calendar_today() -> str:
    """Today's calendar — upcoming meetings and metadata."""
    return get_upcoming_meetings()


@mcp.resource("detection://status")
def resource_detection_status() -> str:
    """Current detection daemon status."""
    db = _get_db()
    latest = db.execute(
        "SELECT * FROM meeting_metadata ORDER BY started_at DESC LIMIT 1"
    ).fetchone()
    unprocessed = db.execute(
        "SELECT COUNT(*) as count FROM meeting_metadata WHERE processed = 0"
    ).fetchone()
    return json.dumps({
        "latest_meeting": dict(latest) if latest else None,
        "unprocessed_count": unprocessed["count"] if unprocessed else 0,
    }, default=str)


# ---------------------------------------------------------------------------
# PROMPTS
# ---------------------------------------------------------------------------


@mcp.prompt()
def process_meetings() -> str:
    """Process all unprocessed meetings from today — /process-meetings."""
    return (
        "Process all meetings from today that haven't been analyzed yet. "
        "For each meeting:\n\n"
        "1. Call get_meeting_metadata() to get calendar context\n"
        "2. Call get_transcript() to get the full transcript\n"
        "3. Call get_calendar_context() to match to a project\n"
        "4. Classify the meeting to the best-matching project "
        "(or suggest creating a new one)\n"
        "5. Extract all action items, decisions, and follow-ups\n"
        "6. Call create_task() for each item, linked to the project\n"
        "7. Provide a summary of what was extracted\n\n"
        "Be thorough but prioritize clear action items over general "
        "discussion points. If someone says 'I'll do X' or 'can you "
        "do Y by Friday', that's a task. If a decision was made, "
        "note it. If a deadline was mentioned, capture it."
    )


@mcp.prompt()
def daily_digest() -> str:
    """Generate a daily digest organized by project — /daily-digest."""
    return (
        "Generate a daily digest by:\n\n"
        "1. Call get_daily_digest() for today's date\n"
        "2. Call list_tasks(status='todo') to get open items\n"
        "3. Call get_upcoming_meetings() to see what's ahead\n\n"
        "Organize by project. For each project with activity today:\n"
        "- New tasks extracted from meetings\n"
        "- Tasks due today or overdue\n"
        "- Upcoming meetings related to this project\n\n"
        "End with a prioritized 'focus list' of the top 3-5 things "
        "I should tackle first."
    )


@mcp.prompt()
def weekly_review() -> str:
    """Generate a weekly review across all projects — /weekly-review."""
    return (
        "Generate a weekly review by:\n\n"
        "1. Get all tasks created this week (last 7 days)\n"
        "2. Get all tasks completed this week\n"
        "3. Get all meetings from this week\n"
        "4. List overdue tasks\n\n"
        "Organize by project. For each active project:\n"
        "- Summary of meetings held\n"
        "- Tasks completed vs created\n"
        "- Outstanding items and blockers\n"
        "- Key decisions made\n\n"
        "End with a 'next week outlook' — what meetings are coming, "
        "what deadlines are approaching, and recommended priorities."
    )


# ---------------------------------------------------------------------------
# Server entry point
# ---------------------------------------------------------------------------


def run_server() -> None:
    """Run the MCP server (stdio transport for Claude Desktop)."""
    mcp.run()
