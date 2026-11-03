from app.services.visual_consistency_agent import (
    VisualConsistencyAgent,
)


def test_visual_consistency_agent_exists():
    agent = VisualConsistencyAgent()

    assert agent is not None
    assert callable(agent.validate)


def test_visual_consistency_requires_production():
    agent = VisualConsistencyAgent()

    result = agent.validate(
        production=None,
        character_bible=[],
    )

    assert result.valid is False
    assert result.errors


def test_visual_consistency_requires_character_bible():
    agent = VisualConsistencyAgent()

    result = agent.validate(
        production=None,
        character_bible=None,
    )

    assert result.valid is False
    assert result.errors
