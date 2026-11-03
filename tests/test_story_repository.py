from app.services.story_repository import StoryRepository


def create_story():
    from tests.test_validation_agent import create_valid_story

    return create_valid_story()


def test_story_can_be_saved_and_retrieved(
    tmp_path,
    monkeypatch,
):
    import app.services.database as database

    test_database = tmp_path / "test.db"

    monkeypatch.setattr(
        database,
        "DATABASE_PATH",
        test_database,
    )

    repository = StoryRepository()

    story = create_story()

    repository.save(story)

    retrieved = repository.get(
        story.metadata.story_id
    )

    assert retrieved is not None

    assert (
        retrieved.metadata.story_id
        == story.metadata.story_id
    )

    assert (
        retrieved.metadata.title
        == story.metadata.title
    )


def test_story_update_does_not_create_duplicate(
    tmp_path,
    monkeypatch,
):
    import app.services.database as database

    test_database = tmp_path / "test.db"

    monkeypatch.setattr(
        database,
        "DATABASE_PATH",
        test_database,
    )

    repository = StoryRepository()

    story = create_story()

    repository.save(story)
    repository.save(story)

    stories = repository.list_stories()

    assert len(stories) == 1


def test_missing_story_returns_none(
    tmp_path,
    monkeypatch,
):
    import app.services.database as database

    test_database = tmp_path / "test.db"

    monkeypatch.setattr(
        database,
        "DATABASE_PATH",
        test_database,
    )

    repository = StoryRepository()

    result = repository.get(
        "does-not-exist"
    )

    assert result is None


def test_delete_story(
    tmp_path,
    monkeypatch,
):
    import app.services.database as database

    test_database = tmp_path / "test.db"

    monkeypatch.setattr(
        database,
        "DATABASE_PATH",
        test_database,
    )

    repository = StoryRepository()

    story = create_story()

    repository.save(story)

    deleted = repository.delete(
        story.metadata.story_id
    )

    assert deleted is True

    assert (
        repository.get(
            story.metadata.story_id
        )
        is None
    )
