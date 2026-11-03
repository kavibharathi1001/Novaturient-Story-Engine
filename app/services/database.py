from pathlib import Path
import sqlite3


DATABASE_PATH = (
    Path(__file__).resolve().parents[2]
    / "data"
    / "kadhai_koodu.db"
)


def get_connection() -> sqlite3.Connection:
    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row

    return connection


def initialize_database() -> None:
    connection = get_connection()

    try:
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

        connection.commit()

    finally:
        connection.close()