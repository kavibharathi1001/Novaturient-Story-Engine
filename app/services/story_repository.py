import json
from datetime import datetime, timezone

from app.schemas.story import CanonicalStory
from app.services.database import (
    get_connection,
    initialize_database,
)


class StoryRepository:

    def __init__(self):
        initialize_database()

    def save(self, story: CanonicalStory) -> None:

        story_json = story.model_dump_json(
            ensure_ascii=False
        )

        created_at = datetime.now(
            timezone.utc
        ).isoformat()

        connection = get_connection()

        try:
            connection.execute(
                """
                INSERT INTO stories (
                    story_id,
                    title,
                    tamil_title,
                    language,
                    age_group,
                    category,
                    story_json,
                    created_by,
                    schema_version,
                    created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)

                ON CONFLICT(story_id)
                DO UPDATE SET
                    title = excluded.title,
                    tamil_title = excluded.tamil_title,
                    language = excluded.language,
                    age_group = excluded.age_group,
                    category = excluded.category,
                    story_json = excluded.story_json,
                    created_by = excluded.created_by,
                    schema_version = excluded.schema_version
                """,
                (
                    story.metadata.story_id,
                    story.metadata.title,
                    story.metadata.tamil_title,
                    story.metadata.language,
                    story.metadata.age_group,
                    story.metadata.category,
                    story_json,
                    story.created_by,
                    story.schema_version,
                    created_at,
                ),
            )

            connection.commit()

        finally:
            connection.close()

    def get(
        self,
        story_id: str,
    ) -> CanonicalStory | None:

        connection = get_connection()

        try:
            row = connection.execute(
                """
                SELECT story_json
                FROM stories
                WHERE story_id = ?
                """,
                (story_id,),
            ).fetchone()

            if row is None:
                return None

            data = json.loads(
                row["story_json"]
            )

            return CanonicalStory.model_validate(
                data
            )

        finally:
            connection.close()

    def list_stories(self) -> list[CanonicalStory]:

        connection = get_connection()

        try:
            rows = connection.execute(
                """
                SELECT story_json
                FROM stories
                ORDER BY created_at DESC
                """
            ).fetchall()

            return [
                CanonicalStory.model_validate(
                    json.loads(row["story_json"])
                )
                for row in rows
            ]

        finally:
            connection.close()

    def delete(
        self,
        story_id: str,
    ) -> bool:

        connection = get_connection()

        try:
            cursor = connection.execute(
                """
                DELETE FROM stories
                WHERE story_id = ?
                """,
                (story_id,),
            )

            connection.commit()

            return cursor.rowcount > 0

        finally:
            connection.close()