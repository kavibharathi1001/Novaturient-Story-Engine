from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
from typing import Any

from app.services.database import get_connection, initialize_database, run_with_db_retry


@dataclass
class JobRecord:
    job_id: str
    story_id: str | None
    production_id: str | None
    target_stage: str
    status: str
    current_stage: str
    progress_percent: int
    events: list[dict[str, Any]]
    error: str | None
    created_at: str
    updated_at: str


class JobRepository:
    """SQLite repository for asynchronous story-factory jobs and event logs."""

    def __init__(self) -> None:
        initialize_database()

    @staticmethod
    def _row_to_record(row) -> JobRecord:
        events = json.loads(row["events_json"]) if row["events_json"] else []
        return JobRecord(
            job_id=row["job_id"],
            story_id=row["story_id"],
            production_id=row["production_id"],
            target_stage=row["target_stage"],
            status=row["status"],
            current_stage=row["current_stage"],
            progress_percent=int(row["progress_percent"]),
            events=events,
            error=row["error"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def create(
        self,
        *,
        job_id: str,
        target_stage: str,
        story_id: str | None = None,
        production_id: str | None = None,
        status: str = "queued",
        current_stage: str = "queued",
        progress_percent: int = 0,
    ) -> JobRecord:
        now = datetime.now(timezone.utc).isoformat()
        def _op() -> None:
            connection = get_connection()
            try:
                connection.execute(
                    """
                    INSERT INTO story_jobs (
                        job_id,
                        story_id,
                        production_id,
                        target_stage,
                        status,
                        current_stage,
                        progress_percent,
                        events_json,
                        error,
                        created_at,
                        updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        job_id,
                        story_id,
                        production_id,
                        target_stage,
                        status,
                        current_stage,
                        progress_percent,
                        "[]",
                        None,
                        now,
                        now,
                    ),
                )
                connection.commit()
            finally:
                connection.close()

        run_with_db_retry(_op)

        created = self.get(job_id)
        assert created is not None
        return created

    def get(self, job_id: str) -> JobRecord | None:
        def _op() -> JobRecord | None:
            connection = get_connection()
            try:
                row = connection.execute(
                    """
                    SELECT *
                    FROM story_jobs
                    WHERE job_id = ?
                    """,
                    (job_id,),
                ).fetchone()
                if row is None:
                    return None
                return self._row_to_record(row)
            finally:
                connection.close()

        return run_with_db_retry(_op)

    def find_active_render_job(
        self,
        production_id: str,
        target_stage: str,
    ) -> JobRecord | None:
        def _op() -> JobRecord | None:
            connection = get_connection()
            try:
                row = connection.execute(
                    """
                    SELECT *
                    FROM story_jobs
                    WHERE production_id = ?
                      AND target_stage = ?
                      AND status IN ('queued', 'running')
                    ORDER BY created_at DESC
                    LIMIT 1
                    """,
                    (production_id, target_stage),
                ).fetchone()
                if row is None:
                    return None
                return self._row_to_record(row)
            finally:
                connection.close()

        return run_with_db_retry(_op)

    def append_event(
        self,
        job_id: str,
        event_name: str,
        payload: dict[str, Any] | None = None,
        *,
        current_stage: str | None = None,
        progress_percent: int | None = None,
        story_id: str | None = None,
        production_id: str | None = None,
    ) -> JobRecord | None:
        now = datetime.now(timezone.utc).isoformat()
        def _op() -> bool:
            connection = get_connection()
            try:
                row = connection.execute(
                    "SELECT * FROM story_jobs WHERE job_id = ?",
                    (job_id,),
                ).fetchone()
                if row is None:
                    return False

                events = json.loads(row["events_json"]) if row["events_json"] else []
                events.append(
                    {
                        "event": event_name,
                        "data": payload or {},
                        "timestamp": now,
                    }
                )

                connection.execute(
                    """
                    UPDATE story_jobs
                    SET
                        story_id = COALESCE(?, story_id),
                        production_id = COALESCE(?, production_id),
                        current_stage = COALESCE(?, current_stage),
                        progress_percent = COALESCE(?, progress_percent),
                        events_json = ?,
                        updated_at = ?
                    WHERE job_id = ?
                    """,
                    (
                        story_id,
                        production_id,
                        current_stage,
                        progress_percent,
                        json.dumps(events, ensure_ascii=False),
                        now,
                        job_id,
                    ),
                )
                connection.commit()
                return True
            finally:
                connection.close()

        if not run_with_db_retry(_op):
            return None
        return self.get(job_id)

    def update_status(
        self,
        job_id: str,
        *,
        status: str,
        current_stage: str | None = None,
        progress_percent: int | None = None,
        story_id: str | None = None,
        production_id: str | None = None,
        error: str | None = None,
    ) -> JobRecord | None:
        now = datetime.now(timezone.utc).isoformat()
        def _op() -> bool:
            connection = get_connection()
            try:
                cursor = connection.execute(
                    """
                    UPDATE story_jobs
                    SET
                        status = ?,
                        current_stage = COALESCE(?, current_stage),
                        progress_percent = COALESCE(?, progress_percent),
                        story_id = COALESCE(?, story_id),
                        production_id = COALESCE(?, production_id),
                        error = ?,
                        updated_at = ?
                    WHERE job_id = ?
                    """,
                    (
                        status,
                        current_stage,
                        progress_percent,
                        story_id,
                        production_id,
                        error,
                        now,
                        job_id,
                    ),
                )
                connection.commit()
                return cursor.rowcount > 0
            finally:
                connection.close()

        if not run_with_db_retry(_op):
            return None
        return self.get(job_id)
