from app.agents.character_bible_agent import CharacterBibleAgent


def test_character_bible_agent_exists():
    agent = CharacterBibleAgent()

    assert agent is not None
    assert callable(agent.build)


def test_character_bible_rejects_none():
    agent = CharacterBibleAgent()

    try:
        agent.build(None)
        assert False, "Expected ValueError"
    except ValueError as exc:
        assert "CanonicalStory is required" in str(exc)
