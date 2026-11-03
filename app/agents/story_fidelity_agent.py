from pydantic import BaseModel, ConfigDict, Field

from app.llm.groq_client import GroqProvider
from app.schemas.production_story import ProductionStory
from app.schemas.story import CanonicalStory


class StoryFidelityIssue(BaseModel):
    model_config = ConfigDict(
        extra="forbid"
    )

    code: str
    message: str
    severity: str
    scene_ids: list[str]


class StoryFidelityResult(BaseModel):
    model_config = ConfigDict(
        extra="forbid"
    )

    valid: bool
    summary: str
    issues: list[StoryFidelityIssue]

    @property
    def errors(self) -> list[StoryFidelityIssue]:
        return [
            issue
            for issue in self.issues
            if issue.severity == "ERROR"
        ]


class StoryFidelityAgent:
    """
    Semantic story-fidelity gate.

    Verifies that a generated ProductionStory remains faithful
    to the CanonicalStory.

    Basic Edition:
    - no invented major events
    - no changed ending
    - no invented characters
    - no unsupported locations
    - no major canonical events omitted
    - no unrelated filler
    - linear story preservation

    This is intentionally separate from ProductionValidationAgent.
    ProductionValidationAgent handles structural correctness.
    StoryFidelityAgent handles semantic correctness.
    """

    MAX_COMPLETION_TOKENS = 900

    def __init__(self, llm_provider=None):
        self.llm = llm_provider or GroqProvider()

    def validate(
        self,
        story: CanonicalStory,
        production: ProductionStory,
    ) -> StoryFidelityResult:

        if story is None:
            raise ValueError("CanonicalStory is required.")

        if production is None:
            raise ValueError("ProductionStory is required.")

        canonical = self._build_canonical_brief(story)
        screenplay = self._build_screenplay_brief(production)

        prompt = f"""
You are the Story Fidelity Gate for Kadhai Koodu.

Your job is to determine whether the generated screenplay
faithfully represents the canonical story.

This is NOT a writing task.

Do NOT rewrite the story.

Do NOT improve the story.

Do NOT judge writing quality.

Only detect semantic story drift.

==================================================
CANONICAL STORY — AUTHORITATIVE
==================================================

{canonical}

==================================================
GENERATED SCREENPLAY
==================================================

{screenplay}

==================================================
CHECK THESE RULES
==================================================

1. IMPORTANT CANONICAL EVENTS

Every major canonical event should remain represented
in the screenplay.

Minor details may be compressed.

Do NOT require one-to-one scene matching.

2. INVENTED EVENTS

Reject major events that are not supported by the
canonical story.

Small cinematic transitions are allowed.

New plot events are NOT allowed.

3. ENDING

The original canonical ending must be preserved.

A newly invented ending is a failure.

4. CHARACTERS

Do not allow major invented characters.

The structural validator already checks character IDs,
but check semantic character usage as well.

5. LOCATIONS

Do not introduce major unsupported locations that
create new story events.

6. RELATIONSHIPS

Do not change important established relationships.

7. OBJECTS

Important story objects must retain their original role.

8. STORY ORDER

The screenplay must preserve the meaningful causal
progression of the canonical story.

9. FILLER

Scenes added only to increase duration are failures
when they introduce unsupported plot events.

Splitting one canonical event into multiple cinematic
scenes is allowed.

10. BASIC EDITION

There are:
- no quizzes
- no learning activities
- no choices
- no branching

==================================================
IMPORTANT DISTINCTION
==================================================

These are VALID:

- splitting one event into two scenes
- adding cinematic establishing shots
- adding natural dialogue consistent with the event
- adding emotional reactions
- adding transitions
- expanding an existing canonical event

These are INVALID:

- inventing a new conflict
- inventing a new rescue
- inventing a new antagonist
- inventing a new ending
- inventing a new major journey
- inventing a new relationship
- inventing a new major location to support a new event

==================================================
DECISION
==================================================

Set valid=true ONLY when the screenplay is materially
faithful to the canonical story.

If there is major semantic drift:

valid=false

Return concise issues.

Use these issue codes when applicable:

MISSING_CANONICAL_EVENT
INVENTED_EVENT
ENDING_CHANGED
INVENTED_CHARACTER
RELATIONSHIP_CHANGED
UNSUPPORTED_LOCATION
UNSUPPORTED_OBJECT
STORY_ORDER_CHANGED
FILLER_PLOT_EVENT

Do not fail merely because the screenplay expands
or divides an existing canonical event.

Return ONLY structured JSON matching StoryFidelityResult.
"""

        return self.llm.generate_structured(
            prompt=prompt,
            response_model=StoryFidelityResult,
            max_completion_tokens=self.MAX_COMPLETION_TOKENS,
        )

    @staticmethod
    def _build_canonical_brief(
        story: CanonicalStory,
    ) -> str:

        lines = [
            f"TITLE: {story.metadata.title}",
            f"TAMIL_TITLE: "
            f"{story.metadata.tamil_title or story.metadata.title}",
            "",
            "CANONICAL CHARACTERS:",
        ]

        for character in story.characters:
            lines.append(
                f"- {character.character_id}: "
                f"{character.name} | "
                f"role={character.role}"
            )

        lines.append("")
        lines.append("CANONICAL EVENTS:")

        for scene in story.scenes:
            dialogue = " | ".join(
                f"{item.character_id}: {item.text}"
                for item in scene.dialogue
            )

            lines.append(
                f"{scene.order}. "
                f"{scene.title} | "
                f"summary={scene.summary or ''} | "
                f"narration={scene.narration or ''} | "
                f"dialogue={dialogue} | "
                f"visual={scene.visual_description or ''}"
            )

        return "\n".join(lines)

    @staticmethod
    def _build_screenplay_brief(
        production: ProductionStory,
    ) -> str:

        lines = [
            f"TITLE: {production.title}",
            "",
            "SCREENPLAY SCENES:",
        ]

        for scene in production.scenes:
            dialogue = " | ".join(scene.dialogue)

            lines.append(
                f"{scene.order}. "
                f"{scene.title} | "
                f"purpose={scene.purpose} | "
                f"narration={scene.narration} | "
                f"dialogue={dialogue} | "
                f"characters={scene.characters} | "
                f"location={scene.location} | "
                f"actions={'; '.join(scene.character_actions)} | "
                f"visual={scene.visual_description}"
            )

        return "\n".join(lines)