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


def test_visual_consistency_agent_is_unified_across_pipelines():
    from app.agents.visual_consistency_agent import (
        VisualConsistencyAgent as ThoroughVisualConsistencyAgent,
    )
    from app.orchestrator.media_production_pipeline import MediaProductionPipeline
    from app.orchestrator.story_production_orchestrator import (
        StoryProductionOrchestrator,
    )

    assert VisualConsistencyAgent is ThoroughVisualConsistencyAgent
    assert isinstance(
        MediaProductionPipeline().visual_consistency_agent,
        ThoroughVisualConsistencyAgent,
    )
    assert isinstance(
        StoryProductionOrchestrator()
        .media_production_pipeline
        .visual_consistency_agent,
        ThoroughVisualConsistencyAgent,
    )
