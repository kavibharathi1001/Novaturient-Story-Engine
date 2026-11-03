from app.llm.groq_client import GroqProvider

from app.schemas.production_story import ProductionStory
from app.schemas.story import CanonicalStory

import re
from pydantic import BaseModel, ConfigDict


class _NarrationRepairItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scene_id: str
    narration: str


class _NarrationRepairResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    repairs: list[_NarrationRepairItem]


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

    MAX_COMPLETION_TOKENS = 6000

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

NARRATION LENGTH IS A REAL AUDIO REQUIREMENT:
- Write enough natural Tamil narration for the declared scene duration.
- For scenes of 25-35 seconds, aim for approximately 40-55 whitespace-separated
  Tamil words in narration (dialogue is additional, not a substitute).
- Use complete, expressive child-friendly sentences that describe only canonical
  events, character reactions, atmosphere, and emotional detail supported by
  the story. Do not repeat sentences or add unrelated plot to inflate duration.
- A scene with a 28-second duration must not contain only one or two short
  sentences. Keep the narration detailed enough to be spoken naturally for the
  scene's duration.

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
        """Repair short narration in small, independently validated batches."""
        if errors and all("NARRATION_TOO_SHORT" in error for error in errors):
            target_ids = set()

            for error in errors:
                match = re.search(
                    r"Scene\s+([A-Za-z0-9_-]+)\s+declares",
                    error,
                    re.IGNORECASE,
                )
                if match:
                    target_ids.add(match.group(1))

            existing_ids = {scene.scene_id for scene in previous.scenes}

            if not target_ids or not target_ids.issubset(existing_ids):
                raise ValueError(
                    "Could not safely identify all scenes requiring narration "
                    "repair; screenplay was not changed."
                )

            # Work exclusively on deep copies. The original screenplay is
            # returned untouched if any scene cannot be repaired.
            candidate_scenes = {
                scene.scene_id: scene.model_copy(deep=True)
                for scene in previous.scenes
            }

            ordered_targets = [
                scene.scene_id
                for scene in sorted(previous.scenes, key=lambda item: item.order)
                if scene.scene_id in target_ids
            ]

            batch_size = 1
            max_attempts_per_batch = 3

            for batch_start in range(0, len(ordered_targets), batch_size):
                batch_ids = ordered_targets[
                    batch_start:batch_start + batch_size
                ]

                feedback = ""

                for attempt in range(1, max_attempts_per_batch + 1):
                    pending = []

                    for scene_id in batch_ids:
                        scene = candidate_scenes[scene_id]
                        minimum_words = (scene.duration_seconds * 3 + 1) // 2
                        actual_words = len((scene.narration or "").split())

                        if actual_words < minimum_words:
                            pending.append(
                                (scene, minimum_words, actual_words)
                            )

                    if not pending:
                        break

                    scene_context = []

                    for scene, minimum_words, actual_words in pending:
                        target_words = max(minimum_words + 8, 50)

                        scene_context.append(
                            f"SCENE_ID: {scene.scene_id}\n"
                            f"ORDER: {scene.order}\n"
                            f"DURATION_SECONDS: {scene.duration_seconds}\n"
                            f"TITLE: {scene.title}\n"
                            f"PURPOSE: {scene.purpose}\n"
                            f"CURRENT_NARRATION: {scene.narration}\n"
                            f"CURRENT_WORD_COUNT: {actual_words}\n"
                            f"MINIMUM_WORDS: {minimum_words}\n"
                            f"TARGET_WORDS: {target_words}\n"
                            f"CHARACTERS: {scene.characters}\n"
                            f"LOCATION: {scene.location}\n"
                            f"ACTIONS: {scene.character_actions}\n"
                            f"EXPRESSIONS: {scene.character_expressions}\n"
                            f"DIALOGUE: {scene.dialogue}\n"
                            f"VISUAL_DESCRIPTION: {scene.visual_description}\n"
                        )

                    prompt = "\n".join([
                        "TASK: Repair Tamil narration for a children's cartoon.",
                        f"STORY_TITLE: {previous.tamil_title or previous.title}",
                        f"ATTEMPT: {attempt} of {max_attempts_per_batch}",
                        "Return exactly one repair for every supplied scene ID.",
                        "Return only scene_id and narration in the structured response.",
                        "Write natural, expressive, child-friendly Tamil suitable for narration and TTS.",
                        "Write the narration entirely in natural Tamil.",
                        "Write 6 complete, meaningful sentences for each scene.",
                        "Aim for 8 to 12 whitespace-separated Tamil words per sentence.",
                        "The total narration MUST contain at least MINIMUM_WORDS.",
                        "Aim for TARGET_WORDS or slightly more, never below MINIMUM_WORDS.",
                        "Before returning, count the words using whitespace separation.",
                        "Do not return a summary, title, explanation, or short description.",
                        "Use natural Tamil punctuation and child-friendly spoken language.",
                        "Expand only the supplied scene's existing events, actions, emotions, and visible details.",
                        "Do not invent events, characters, objects, relationships, dialogue, motives, or outcomes.",
                        "Do not pad with repeated phrases, generic morals, or unrelated details.",
                        "Preserve each scene's existing meaning and the overall plot.",
                        feedback,
                        "SCENES TO REPAIR:",
                        "\n".join(scene_context),
                    ])

                    result = self.llm.generate_structured(
                        prompt=prompt,
                        response_model=_NarrationRepairResponse,
                        max_completion_tokens=1800,
                    )

                    returned_ids = [item.scene_id for item in result.repairs]
                    expected_ids = {scene.scene_id for scene, _, _ in pending}
                    duplicate_ids = {
                        scene_id
                        for scene_id in returned_ids
                        if returned_ids.count(scene_id) > 1
                    }
                    unexpected_ids = set(returned_ids) - expected_ids

                    if duplicate_ids or unexpected_ids:
                        feedback = (
                            "The previous response had invalid scene IDs. "
                            f"Duplicate IDs: {sorted(duplicate_ids)}. "
                            f"Unexpected IDs: {sorted(unexpected_ids)}. "
                            "Return exactly one repair for each requested ID."
                        )
                        continue

                    returned_by_id = {
                        item.scene_id: item for item in result.repairs
                    }

                    for scene, minimum_words, _ in pending:
                        item = returned_by_id.get(scene.scene_id)

                        if item is None:
                            continue

                        narration = (item.narration or "").strip()

                        if not narration:
                            continue

                        word_count = len(narration.split())

                        if word_count >= minimum_words:
                            candidate_scenes[scene.scene_id] = (
                                candidate_scenes[scene.scene_id].model_copy(
                                    update={"narration": narration}
                                )
                            )

                    still_short = []

                    for scene_id in batch_ids:
                        scene = candidate_scenes[scene_id]
                        minimum_words = (
                            scene.duration_seconds * 3 + 1
                        ) // 2
                        actual_words = len(
                            (scene.narration or "").split()
                        )

                        if actual_words < minimum_words:
                            still_short.append(
                                f"{scene_id}: {actual_words}/{minimum_words} words"
                            )

                    if not still_short:
                        break

                    feedback = (
                        "STRICT REPAIR REQUIRED. The previous narration "
                        "was rejected by the word-count validator. "
                        + "; ".join(still_short)
                        + ". Rewrite ONLY the rejected scene. "
                        "Produce 6 complete Tamil sentences, each containing "
                        "approximately 8 to 12 whitespace-separated words. "
                        "Meet or exceed the exact minimum word count. "
                        "Expand only the existing scene events, actions, "
                        "emotions and visual details. Do not invent events. "
                        "Do not return a short summary."
                    )

                # Do not silently accept an incomplete batch.
                unresolved = []

                for scene_id in batch_ids:
                    scene = candidate_scenes[scene_id]
                    minimum_words = (
                        scene.duration_seconds * 3 + 1
                    ) // 2
                    actual_words = len((scene.narration or "").split())

                    if actual_words < minimum_words:
                        unresolved.append(
                            f"{scene_id}: {actual_words}/{minimum_words} words"
                        )

                if unresolved:
                    raise ValueError(
                        "Narration repair failed after "
                        f"{max_attempts_per_batch} attempts for batch "
                        f"{batch_ids}: " + "; ".join(unresolved)
                        + ". The original screenplay was not changed."
                    )

            repaired_scenes = [
                candidate_scenes[scene.scene_id]
                for scene in previous.scenes
            ]

            candidate = previous.model_copy(
                update={"scenes": repaired_scenes},
                deep=True,
            )

            return ProductionStory.model_validate(candidate.model_dump())

        # Keep existing full-screenplay regeneration for other errors.
        return self._regenerate_full_with_validation_errors(
            story=story,
            previous=previous,
            errors=errors,
        )

    def _regenerate_full_with_validation_errors(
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

NARRATION LENGTH:
- For every scene, write narration long enough for its declared duration.
- Estimate at least 1.5 Tamil words per second of narration, aiming for
  approximately 40-55 words for a 25-35 second scene.
- Expand descriptions, reactions, and emotional beats already supported by
  the canonical story; never invent plot or repeat filler.
- Short narration that cannot plausibly fill the scene duration is invalid.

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


