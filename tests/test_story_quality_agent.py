from app.agents.story_quality_agent import StoryQualityAgent


def test_story_quality_agent_exists():
    agent = StoryQualityAgent()

    assert agent is not None


def test_story_quality_agent_has_validate():
    agent = StoryQualityAgent()

    assert callable(agent.validate)
