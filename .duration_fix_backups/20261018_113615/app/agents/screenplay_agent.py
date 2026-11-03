from app.llm.groq_client import GroqProvider

from app.schemas.production_story import ProductionStory
from app.schemas.story import CanonicalStory


class ScreenplayAgent:
    """
    Converts a CanonicalStory into a production-ready
    Tamil children's cartoon screenplay.

    Basic Edition:
    - Linear story only
    - No quiz
    - No learning activities
    - No branching
    - 18 target scenes
    - Approximately 8 minutes
    """

    TARGET_SCENES = 18
    MIN_SCENES = 16
    MAX_SCENES = 20

    TARGET_DURATION = 500
    MIN_DURATION = 420
    MAX_DURATION = 540

    MAX_COMPLETION_TOKENS = 3400

    def __init__(self, llm_provider=None):
        self.llm = llm_provider or GroqProvider()

    # =========================================================
    # INITIAL GENERATION
    # =========================================================

    def generate(self, story: CanonicalStory) -> ProductionStory:
        if not story:
            raise ValueError("CanonicalStory is required.")

        character_catalog = self._build_character_catalog(story)
        production_brief = self._build_production_brief(story)

        prompt = f"""
You are the Kadhai Koodu Basic Edition Screenplay Agent.

Convert the canonical Tamil children's story below into a
production-ready LINEAR Tamil cartoon screenplay.

==================================================
NON-NEGOTIABLE PRODUCTION TARGET
==================================================

Generate EXACTLY {self.TARGET_SCENES} meaningful scenes.

Target total duration: {self.TARGET_DURATION} seconds.

Allowed total duration: {self.MIN_DURATION}-{self.MAX_DURATION} seconds.

Each scene should normally be 25-35 seconds.

DO NOT return 12, 13, 14 or 15 scenes.

The screenplay is incomplete unless it contains at least
{self.MIN_SCENES} scenes.

The preferred output is exactly {self.TARGET_SCENES} scenes.

Do not create filler scenes. Instead divide the canonical
story into meaningful cinematic beats.

Possible story beat progression:

1. Opening
2. Setting
3. Character introduction
4. Normal situation
5. Inciting event
6. Problem
7. First attempt
8. Complication
9. Discovery
10. Rising action
11. Important decision
12. Consequence
13. Major obstacle
14. Climax preparation
15. Climax
16. Resolution begins
17. Resolution
18. Ending

Adapt this structure to the actual story.
Do not invent unrelated events.

==================================================
STORY FIDELITY
==================================================

Preserve the canonical:

- protagonist
- characters
- relationships
- locations
- important objects
- major events
- central conflict
- climax
- resolution
- ending

Do NOT:
- invent characters
- rename characters
- invent a new antagonist
- invent unrelated events
- change the ending
- create branching
- create choices
- create quizzes
- create learning activities

==================================================
CANONICAL CHARACTER IDs
==================================================

Only these CHARACTER_ID values may appear in
scene.characters:

{character_catalog}

The characters field MUST contain exact canonical IDs.

Never translate, rename, or invent IDs.

==================================================
LANGUAGE
==================================================

All story content must be natural, child-friendly Tamil.

language MUST be exactly:

"ta"

Narration must be suitable for Tamil voice synthesis.

Dialogue must use only established characters.

==================================================
SCENE CONTRACT
==================================================

EVERY scene MUST contain:

scene_id
order
duration_seconds
title
purpose
narration
dialogue
characters
location
character_actions
character_expressions
camera_direction
visual_description
transition
music_mood
sound_effects

Rules:

- scene_id must be unique.
- order must be continuous from 1.
- duration_seconds must be positive.
- narration must not be empty.
- characters must always be an array.
- characters must contain canonical CHARACTER_ID values only.
- dialogue must be [] when unused.
- sound_effects must be [] when unused.
- music_mood may be null.
- purpose must explain the story function.
- visual_description must be useful for future image generation.

==================================================
DURATION REQUIREMENT
==================================================

Before returning the JSON:

1. Count the scenes.
2. Confirm there are exactly {self.TARGET_SCENES} scenes.
3. Add all duration_seconds.
4. Confirm total is between {self.MIN_DURATION} and {self.MAX_DURATION}.
5. Aim for approximately {self.TARGET_DURATION} seconds.
6. If the total is too short, expand meaningful story beats.
7. Never add unrelated events just to increase duration.

The final screenplay MUST satisfy the duration requirement.

==================================================
OUTPUT
==================================================

Return ONLY a valid ProductionStory JSON object.

No Markdown.
No explanation.
No code fences.

==================================================
CANONICAL STORY
==================================================

{production_brief}
"""

        return self.llm.generate_structured(
            prompt=prompt,
            response_model=ProductionStory,
            max_completion_tokens=self.MAX_COMPLETION_TOKENS,
        )

    # =========================================================
    # CHARACTER CATALOG
    # =========================================================

    @staticmethod
    def _build_character_catalog(story: CanonicalStory) -> str:
        if not story.characters:
            return "No canonical characters."

        lines = []

        for character in story.characters:
            lines.append(
                f"{character.character_id}: "
                f"{character.name} | "
                f"role={character.role} | "
                f"species={character.species or 'human'}"
            )

        return "\n".join(lines)

    # =========================================================
    # COMPACT CANONICAL STORY
    # =========================================================

    @staticmethod
    def _build_production_brief(
        story: CanonicalStory,
    ) -> str:

        metadata = story.metadata

        lines = [
            f"STORY_ID: {metadata.story_id}",
            f"TITLE: {metadata.title}",
            f"TAMIL_TITLE: {metadata.tamil_title or metadata.title}",
            f"AGE_GROUP: {metadata.age_group}",
            f"CATEGORY: {metadata.category}",
            "",
            "CANONICAL STORY EVENTS:",
        ]

        for scene in story.scenes:
            narration = (scene.narration or "").strip()
            summary = (scene.summary or "").strip()
            visual = (scene.visual_description or "").strip()

            dialogue_parts = []

            for dialogue in scene.dialogue:
                dialogue_parts.append(
                    f"{dialogue.character_id}: {dialogue.text}"
                )

            dialogue_text = " | ".join(dialogue_parts)

            lines.append(
                f"{scene.order}. "
                f"{scene.title} | "
                f"summary={summary} | "
                f"narration={narration} | "
                f"dialogue={dialogue_text} | "
                f"visual={visual}"
            )

        return "\n".join(lines)

    # =========================================================
    # REGENERATION AFTER VALIDATION FAILURE
    # =========================================================

    def regenerate_with_validation_errors(
        self,
        story: CanonicalStory,
        previous: ProductionStory,
        errors: list[str],
    ) -> ProductionStory:

        if not story:
            raise ValueError("CanonicalStory is required.")

        character_catalog = self._build_character_catalog(story)
        production_brief = self._build_production_brief(story)

        validation_errors = "\n".join(
            f"- {error}"
            for error in errors
        )

        previous_summary = "\n".join(
            (
                f"Scene {scene.order}: "
                f"id={scene.scene_id}, "
                f"duration={scene.duration_seconds}s, "
                f"title={scene.title}"
            )
            for scene in previous.scenes
        )

        prompt = f"""
You are the Kadhai Koodu Basic Edition Screenplay Agent.

The previous screenplay failed deterministic validation.

Regenerate the COMPLETE ProductionStory.

Do NOT return a patch.
Do NOT explain the corrections.

Return ONLY valid ProductionStory JSON.

==================================================
VALIDATION ERRORS
==================================================

{validation_errors}

==================================================
MANDATORY TARGET
==================================================

Generate EXACTLY {self.TARGET_SCENES} meaningful scenes.

Total duration MUST be between
{self.MIN_DURATION} and {self.MAX_DURATION} seconds.

Target approximately {self.TARGET_DURATION} seconds.

Do NOT return fewer than {self.MIN_SCENES} scenes.

Use meaningful cinematic beats from the canonical story.
Do not create unrelated filler.

==================================================
CINEMATIC EXPANSION RULE
==================================================

The goal is EXACTLY 18 production scenes and
approximately 500 seconds.

If the canonical story contains fewer than 18 natural
events, DO NOT invent new plot.

Instead, divide existing canonical events into
multiple cinematic scenes.

ALLOWED CINEMATIC EXPANSION:

- establishing shot
- character entrance
- character reaction
- emotional pause
- close-up
- environmental shot
- travel transition already implied by the story
- dialogue expansion supported by the story
- visual continuation of an existing event
- aftermath of an existing event
- peaceful closing shot

Every additional scene MUST remain part of an
existing canonical event.

FORBIDDEN:

- new conflict
- new mission
- new discovery
- new character
- new character goal
- new journey
- new victory
- new defeat
- new consequence
- new subplot
- new relationship development
- new important object
- new post-ending event
- filler plot created only to increase duration

NEVER invent a new event simply to reach 18 scenes
or 480 seconds.

DURATION STRATEGY:

Use cinematic expansion to reach the target duration.

Most scenes should be approximately 25-30 seconds.

Target:
- EXACTLY 18 scenes
- approximately 500 seconds
- acceptable total: 420-540 seconds

STORY FIDELITY HAS PRIORITY OVER DURATION.

If duration and fidelity conflict, preserve the canonical
story and expand existing events cinematographically.

ENDING PROTECTION:

The canonical ending is a HARD boundary.

After the canonical resolution, only allow:
- peaceful closing visuals
- character reactions
- environmental shots
- emotional closure
- narration reinforcing the existing ending

Do NOT create any new event after the canonical ending.

==================================================
SCENE TRACEABILITY
==================================================

For every scene, the MAIN PLOT ACTION must be traceable
to the canonical story.

Ask:

"What exact canonical event does this scene depict,
expand, react to, transition from, or visually establish?"

If the answer is unclear, do NOT create the scene.

When increasing scene count, split existing events instead
of adding new events.

==================================================


==================================================
CANONICAL CHARACTERS
==================================================

{character_catalog}

Only these exact CHARACTER_ID values may appear
inside scene.characters.

Do not invent or rename characters.

==================================================
CANONICAL STORY
==================================================

{production_brief}

==================================================
PREVIOUS SCREENPLAY SUMMARY
==================================================

{previous_summary}

==================================================
REQUIRED SCENE FIELDS
==================================================

Every scene MUST contain:

scene_id
order
duration_seconds
title
purpose
narration
dialogue
characters
location
character_actions
character_expressions
camera_direction
visual_description
transition
music_mood
sound_effects

Rules:

- unique scene IDs
- order 1 through {self.TARGET_SCENES}
- positive durations
- narration must not be empty
- characters must always be an array
- characters must contain canonical IDs only
- dialogue may be []
- sound_effects may be []
- music_mood may be null
- purpose must explain the scene's story function
- visual_description must support future image generation

==================================================
BASIC EDITION
==================================================

No quiz.
No learning activity.
No choices.
No branching.
No alternative endings.

Preserve the canonical story and original ending.

Use natural child-friendly Tamil.

==================================================
FINAL SELF-CHECK
==================================================

Before returning JSON:

1. Count scenes.
2. Confirm exactly {self.TARGET_SCENES} scenes.
3. Sum duration_seconds.
4. Confirm total is {self.MIN_DURATION}-{self.MAX_DURATION}.
5. Confirm scene orders are continuous.
6. Confirm scene IDs are unique.
7. Confirm every scene has narration.
8. Confirm every characters[] value is canonical.
9. Confirm no invented characters.
10. Confirm the original ending is preserved.

Return ONLY ProductionStory JSON.
"""

        return self.llm.generate_structured(
            prompt=prompt,
            response_model=ProductionStory,
            max_completion_tokens=self.MAX_COMPLETION_TOKENS,
        )


