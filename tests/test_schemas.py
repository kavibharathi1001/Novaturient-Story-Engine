from app.schemas.story import CanonicalStory


def test_canonical_story_creation():
    story = CanonicalStory(
        metadata={
            "story_id": "story_001",
            "title": "The Clever Rabbit",
            "tamil_title": "சாமர்த்தியமான முயல்",
            "language": "ta",
            "age_group": "6-8",
            "category": "animals",
            "tags": ["friendship", "courage"],
            "estimated_duration_minutes": 5,
        },
        source={
            "source_id": "original_001",
            "source_type": "original",
            "url": None,
            "title": None,
            "author": None,
            "publisher": None,
            "language": "ta",
            "fetched_at": None,
            "content_hash": None,
        },
        rights={
            "status": "ALLOWED",
            "reason": "Original user-created content",
            "license_name": None,
            "attribution_required": False,
            "attribution_text": None,
            "human_review_required": False,
        },
        characters=[],
        scenes=[],
        learning={
            "moral": "அறிவால் சிக்கலை தீர்க்கலாம்",
            "values": ["courage", "intelligence"],
            "vocabulary": [],
            "quiz": [],
        },
        content_warnings=[],
        created_by="story_factory",
        schema_version="1.0.0",
    )

    assert story.metadata.story_id == "story_001"
    assert story.metadata.language == "ta"
    assert story.schema_version == "1.0.0"
