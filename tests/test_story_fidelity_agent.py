from app.agents.screenplay_agent import ScreenplayAgent
from app.agents.story_fidelity_agent import (
    StoryFidelityAgent,
    StoryFidelityIssue,
    StoryFidelityResult,
)
from tests.test_screenplay_planner import build_sample_canonical_story
from tests.test_short_story_preset import ShortPresetMockLLM


def test_story_fidelity_agent_uses_1800_tokens_and_compact_briefs():
    story = build_sample_canonical_story()
    production = ScreenplayAgent(
        llm_provider=ShortPresetMockLLM(),
        story_format="short",
    ).generate(story)

    captured = {}

    class RecordingLLM:
        def generate_structured(self, prompt, response_model, max_completion_tokens=4000):
            captured["prompt"] = prompt
            captured["max_completion_tokens"] = max_completion_tokens
            return StoryFidelityResult(valid=True, summary="Faithful", issues=[])

    agent = StoryFidelityAgent(llm_provider=RecordingLLM())
    assert agent.MAX_COMPLETION_TOKENS >= 1800
    res = agent.validate(story, production)
    assert res.valid is True
    assert captured["max_completion_tokens"] >= 1800
    assert "ENDING:" in captured["prompt"]


def test_story_fidelity_agent_splits_checks_on_length_error():
    story = build_sample_canonical_story()
    production = ScreenplayAgent(
        llm_provider=ShortPresetMockLLM(),
        story_format="short",
    ).generate(story)

    class SplitFallbackLLM:
        def __init__(self):
            self.calls = 0

        def generate_structured(self, prompt, response_model, max_completion_tokens=4000):
            self.calls += 1
            if self.calls == 1:
                raise RuntimeError(
                    "Groq returned an incomplete response because it reached the completion-token limit."
                )
            if self.calls == 2:
                return StoryFidelityResult(
                    valid=True,
                    summary="Characters and ending match.",
                    issues=[],
                )
            return StoryFidelityResult(
                valid=False,
                summary="One event missing.",
                issues=[
                    StoryFidelityIssue(
                        code="MISSING_CANONICAL_EVENT",
                        message="Missing beat.",
                        severity="ERROR",
                        scene_ids=["scene_002"],
                    )
                ],
            )

    llm = SplitFallbackLLM()
    res = StoryFidelityAgent(llm_provider=llm).validate(story, production)
    assert llm.calls == 3
    assert res.valid is False
    assert len(res.issues) == 1
    assert res.issues[0].code == "MISSING_CANONICAL_EVENT"
