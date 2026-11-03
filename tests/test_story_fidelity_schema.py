from app.agents.story_fidelity_agent import (
    StoryFidelityIssue,
    StoryFidelityResult,
)


def test_story_fidelity_issue_schema_is_strict():
    schema = StoryFidelityIssue.model_json_schema()

    assert schema["additionalProperties"] is False


def test_story_fidelity_result_schema_is_strict():
    schema = StoryFidelityResult.model_json_schema()

    assert schema["additionalProperties"] is False


def test_story_fidelity_nested_issue_schema_is_strict():
    schema = StoryFidelityResult.model_json_schema()

    issue_schema = schema["$defs"]["StoryFidelityIssue"]

    assert issue_schema["additionalProperties"] is False
