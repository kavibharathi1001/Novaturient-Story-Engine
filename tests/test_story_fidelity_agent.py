from app.agents.story_fidelity_agent import (
    StoryFidelityIssue,
    StoryFidelityResult,
)


def test_fidelity_result_defaults_to_valid():
    result = StoryFidelityResult(
        valid=True,
        summary="Story faithfully preserved.",
        issues=[],
    )

    assert result.valid is True
    assert result.summary == "Story faithfully preserved."
    assert result.issues == []
    assert result.errors == []


def test_fidelity_result_exposes_only_error_issues():
    result = StoryFidelityResult(
        valid=False,
        summary="Story drift detected.",
        issues=[
            StoryFidelityIssue(
                code="INVENTED_EVENT",
                message="Generated an unsupported event.",
                severity="ERROR",
                scene_ids=[],
            ),
            StoryFidelityIssue(
                code="MINOR_EXPANSION",
                message="Minor cinematic expansion.",
                severity="WARNING",
                scene_ids=[],
            ),
        ],
    )

    assert len(result.errors) == 1
    assert result.errors[0].code == "INVENTED_EVENT"
    assert result.errors[0].severity == "ERROR"
