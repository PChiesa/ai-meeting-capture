"""Tests for the MCP server tools."""

import json
from pathlib import Path

from ai_meeting_capture.db import init_db
from ai_meeting_capture import server


def _setup_db(tmp_path: Path) -> None:
    """Initialize server with a test database."""
    db_path = tmp_path / "test.db"
    conn = init_db(db_path)
    server._db = conn
    server._config = None


def test_create_and_list_projects(tmp_path: Path) -> None:
    _setup_db(tmp_path)

    result = json.loads(server.create_project(
        name="Acme Redesign",
        client="Acme Corp",
        description="Website redesign project",
        keywords="redesign,website",
        client_domains="acmecorp.com",
    ))
    assert result["name"] == "Acme Redesign"
    assert result["client"] == "Acme Corp"
    assert result["status"] == "active"

    projects = json.loads(server.list_projects())
    assert len(projects) == 1
    assert projects[0]["name"] == "Acme Redesign"


def test_create_and_list_tasks(tmp_path: Path) -> None:
    _setup_db(tmp_path)

    project = json.loads(server.create_project(
        name="Test Project", client="Test Client"
    ))

    task = json.loads(server.create_task(
        project_id=project["id"],
        title="Send wireframes",
        priority="high",
        assigned_to="me",
        deadline="2026-03-07",
    ))
    assert task["title"] == "Send wireframes"
    assert task["priority"] == "high"

    tasks = json.loads(server.list_tasks(project_id=project["id"]))
    assert len(tasks) == 1
    assert tasks[0]["title"] == "Send wireframes"


def test_update_task(tmp_path: Path) -> None:
    _setup_db(tmp_path)

    project = json.loads(server.create_project(name="P", client="C"))
    task = json.loads(server.create_task(
        project_id=project["id"], title="Do thing"
    ))

    updated = json.loads(server.update_task(
        task_id=task["id"], status="done", priority="high"
    ))
    assert updated["status"] == "done"
    assert updated["priority"] == "high"


def test_update_project(tmp_path: Path) -> None:
    _setup_db(tmp_path)

    project = json.loads(server.create_project(name="P", client="C"))
    updated = json.loads(server.update_project(
        project_id=project["id"],
        status="paused",
        keywords="new,keywords",
    ))
    assert updated["status"] == "paused"
    assert updated["keywords"] == "new,keywords"


def test_get_project_with_task_counts(tmp_path: Path) -> None:
    _setup_db(tmp_path)

    project = json.loads(server.create_project(name="P", client="C"))
    server.create_task(project_id=project["id"], title="T1")
    server.create_task(project_id=project["id"], title="T2")

    result = json.loads(server.get_project(project["id"]))
    assert result["task_counts"]["todo"] == 2


def test_search_transcripts_empty(tmp_path: Path) -> None:
    _setup_db(tmp_path)
    results = json.loads(server.search_transcripts("nothing"))
    assert results == []


def test_list_meetings_empty(tmp_path: Path) -> None:
    _setup_db(tmp_path)
    results = json.loads(server.list_meetings())
    assert results == []


def test_get_meeting_metadata_none(tmp_path: Path) -> None:
    _setup_db(tmp_path)
    result = json.loads(server.get_meeting_metadata())
    assert result is None


def test_daily_digest_empty(tmp_path: Path) -> None:
    _setup_db(tmp_path)
    result = json.loads(server.get_daily_digest())
    assert result["cached"] is False
    assert result["meetings"] == []
