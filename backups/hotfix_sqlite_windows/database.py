from pathlib import Path
import sqlite3
import threading
import time
from typing import Callable, TypeVar

T = TypeVar("T")

DB_LOCK = threading.RLock()


DATABASE_PATH = (
    Path(__file__).resolve().parents[2]
    / "data"
    / "kadhai_koodu.db"
)


def get_connection() -> sqlite3.Connection:
    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(
        DATABASE_PATH,
        timeout=30.0,
        check_same_thread=False,
    )
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA busy_timeout = 30000;")
    connection.execute("PRAGMA synchronous = NORMAL;")

    return connection


def run_with_db_retry(
    operation: Callable[[], T],
    *,
    retries: int = 3,
    delay_seconds: float = 0.05,
) -> T:
    last_exc: sqlite3.OperationalError | None = None
    for attempt in range(retries):
        try:
            with DB_LOCK:
                return operation()
        except sqlite3.OperationalError as exc:
            last_exc = exc
            if attempt < retries - 1:
                time.sleep(delay_seconds * (attempt + 1))
    assert last_exc is not None
    raise last_exc


def initialize_database() -> None:
    connection = get_connection()

    try:
        try:
            connection.execute("PRAGMA journal_mode = TRUNCATE;")
        except sqlite3.DatabaseError:
            pass

        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS stories (
                story_id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                tamil_title TEXT,
                language TEXT NOT NULL,
                age_group TEXT NOT NULL,
                category TEXT NOT NULL,
                story_json TEXT NOT NULL,
                created_by TEXT NOT NULL,
                schema_version TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )

        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS productions (
                production_id TEXT PRIMARY KEY,
                story_id TEXT NOT NULL,
                production_json TEXT NOT NULL,
                character_bible_json TEXT,
                image_manifest_json TEXT,
                audio_manifest_json TEXT,
                video_manifest_json TEXT,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )

        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS story_jobs (
                job_id TEXT PRIMARY KEY,
                story_id TEXT,
                production_id TEXT,
                target_stage TEXT NOT NULL,
                status TEXT NOT NULL,
                current_stage TEXT NOT NULL,
                progress_percent INTEGER NOT NULL,
                events_json TEXT NOT NULL,
                error TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )

        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS character_vault (
                vault_id TEXT PRIMARY KEY,
                canonical_name TEXT NOT NULL,
                tamil_name TEXT,
                voice_id TEXT,
                identity_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )

        connection.commit()

    finally:
        connection.close()