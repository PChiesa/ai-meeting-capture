"""Tests for the database module."""

import sqlite3
from pathlib import Path

from ai_meeting_capture.db import get_db, init_db


def test_init_db_creates_tables(tmp_path: Path) -> None:
    db_path = tmp_path / "test.db"
    conn = init_db(db_path)

    tables = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
    ).fetchall()
    table_names = {row["name"] for row in tables}

    assert "projects" in table_names
    assert "tasks" in table_names
    assert "meeting_metadata" in table_names
    assert "transcripts" in table_names
    assert "meeting_project_map" in table_names
    assert "daily_digests" in table_names
    conn.close()


def test_init_db_is_idempotent(tmp_path: Path) -> None:
    db_path = tmp_path / "test.db"
    conn1 = init_db(db_path)
    conn1.close()
    # Should not raise
    conn2 = init_db(db_path)
    conn2.close()


def test_get_db_enables_wal(tmp_path: Path) -> None:
    db_path = tmp_path / "test.db"
    conn = get_db(db_path)
    mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
    assert mode == "wal"
    conn.close()


def test_get_db_enables_foreign_keys(tmp_path: Path) -> None:
    db_path = tmp_path / "test.db"
    conn = get_db(db_path)
    fk = conn.execute("PRAGMA foreign_keys").fetchone()[0]
    assert fk == 1
    conn.close()


def test_insert_project_and_task(tmp_path: Path) -> None:
    db_path = tmp_path / "test.db"
    conn = init_db(db_path)

    conn.execute(
        "INSERT INTO projects (name, client, created_at) VALUES (?, ?, datetime('now'))",
        ["Test Project", "Test Client"],
    )
    conn.commit()

    project = conn.execute("SELECT * FROM projects WHERE name = ?", ["Test Project"]).fetchone()
    assert project["client"] == "Test Client"
    assert project["status"] == "active"

    conn.execute(
        "INSERT INTO tasks (project_id, title, created_at) VALUES (?, ?, datetime('now'))",
        [project["id"], "Test Task"],
    )
    conn.commit()

    task = conn.execute("SELECT * FROM tasks WHERE project_id = ?", [project["id"]]).fetchone()
    assert task["title"] == "Test Task"
    assert task["status"] == "todo"
    assert task["priority"] == "medium"
    conn.close()
