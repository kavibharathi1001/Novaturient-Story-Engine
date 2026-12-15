from collections.abc import Callable
from typing import Any

from app.llm.groq_client import GroqProvider

from app.schemas.production_story import (
    ActScenesBatch,
    ProductionScene,
    ProductionStory,
    SceneBeatOutline,
    SceneSkeleton,
)
from app.schemas.story import CanonicalStory
from app.settings import StoryFormatProfile, get_story_format_profile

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
    PLANNER_MAX_COMPLETION_TOKENS = 2200
    WORKER_MAX_COMPLETION_TOKENS = 2600
    DEFAULT_ACT_CHUNK_SIZE = 3
    NARRATION_SAFETY_WORD_BUFFER = 6
    REPAIR_BATCH_SIZE = 3

    def __init__(
        self,
        llm_provider=None,
        chunked: bool = True,
        story_format: str = "standard",
    ):
        self.llm = llm_provider or GroqProvider()
        self.chunked = chunked
        self.story_format = (story_format or "standard").strip().lower()

    def _get_profile(
        self,
        story_format: str | None = None,
    ) -> StoryFormatProfile:
        return get_story_format_profile(story_format or self.story_format)

    # =========================================================
    # INITIAL GENERATION
    # =========================================================

    def plan_skeleton(
        self,
        story: CanonicalStory,
        story_format: str | None = None,
    ) -> SceneSkeleton:
        """Stage A: Plan and deterministically normalize a SceneSkeleton."""
        if not story:
            raise ValueError("CanonicalStory is required.")
        profile = self._get_profile(story_format)
        skeleton = self._plan_scene_skeleton(story, profile=profile)
        return self._normalize_skeleton(skeleton, story, profile=profile)

    def expand_from_skeleton(
        self,
        story: CanonicalStory,
        skeleton: SceneSkeleton,
        on_progress: Callable[[str, dict[str, Any]], None] | None = None,
        story_format: str | None = None,
    ) -> ProductionStory:
        """Stage B: Expand an approved SceneSkeleton into a ProductionStory."""
        if not story:
            raise ValueError("CanonicalStory is required.")
        profile = self._get_profile(story_format)
        skeleton = self._normalize_skeleton(skeleton, story, profile=profile)

        total_duration = sum(
            beat.duration_seconds for beat in skeleton.scenes
        )
        self._emit_progress(
            on_progress,
            "skeleton_planned",
            {
                "production_id": skeleton.production_id,
                "scene_count": len(skeleton.scenes),
                "scene_ids": [beat.scene_id for beat in skeleton.scenes],
                "total_duration_seconds": total_duration,
                "story_format": profile.name,
            },
        )

        character_catalog = self._build_character_catalog(story)
        production_brief = self._build_production_brief(story)

        chunks = [
            skeleton.scenes[i:i + self.DEFAULT_ACT_CHUNK_SIZE]
            for i in range(0, len(skeleton.scenes), self.DEFAULT_ACT_CHUNK_SIZE)
        ]
        total_chunks = len(chunks)

        expanded_scenes: list[ProductionScene] = []
        continuity_tail: dict[str, Any] | None = None

        for chunk_index, beat_chunk in enumerate(chunks, start=1):
            normalized_chunk, continuity_tail = (
                self._expand_beat_chunk_with_bisection(
                    story=story,
                    skeleton=skeleton,
                    beat_chunk=beat_chunk,
                    chunk_index=chunk_index,
                    total_chunks=total_chunks,
                    character_catalog=character_catalog,
                    production_brief=production_brief,
                    continuity_tail=continuity_tail,
                )
            )
            expanded_scenes.extend(normalized_chunk)

            self._emit_progress(
                on_progress,
                "act_chunk_expanded",
                {
                    "chunk_index": chunk_index,
                    "total_chunks": total_chunks,
                    "scene_count": len(normalized_chunk),
                    "scene_ids": [
                        scene.scene_id for scene in normalized_chunk
                    ],
                    "scenes": [
                        scene.model_dump(mode="json")
                        for scene in normalized_chunk
                    ],
                    "global_visual_style": skeleton.global_visual_style,
                },
            )

        total_seconds = sum(
            scene.duration_seconds for scene in expanded_scenes
        )
        return ProductionStory(
            production_id=skeleton.production_id,
            title=skeleton.title,
            tamil_title=skeleton.tamil_title,
            target_duration_minutes=(total_seconds + 59) // 60,
            language="ta",
            characters=list(skeleton.characters),
            scenes=expanded_scenes,
            global_visual_style=skeleton.global_visual_style,
            narration_style=skeleton.narration_style,
            music_style=skeleton.music_style,
        )

    def generate(
        self,
        story: CanonicalStory,
        on_progress: Callable[[str, dict[str, Any]], None] | None = None,
        chunked: bool | None = None,
        story_format: str | None = None,
    ) -> ProductionStory:
        if not story:
            raise ValueError("CanonicalStory is required.")

        profile = self._get_profile(story_format)
        use_chunked = self.chunked if chunked is None else chunked
        if not use_chunked:
            return self._generate_single_shot(story, profile=profile)

        skeleton = self.plan_skeleton(story, story_format=profile.name)
        return self.expand_from_skeleton(
            story,
            skeleton,
            on_progress=on_progress,
            story_format=profile.name,
        )

    @staticmethod
    def _emit_progress(
        on_progress: Callable[[str, dict[str, Any]], None] | None,
        event: str,
        payload: dict[str, Any],
    ) -> None:
        if on_progress is not None:
            on_progress(event, payload)

    @staticmethod
    def _extract_last_narration_line(narration: str) -> str:
        text = (narration or "").strip()
        if not text:
            return ""

        sentences = [
            part.strip()
            for part in re.split(r"(?<=[.!?।])\s+|\n+", text)
            if part.strip()
        ]
        if sentences:
            return sentences[-1][:240]

        return text[-240:]

    @staticmethod
    def _is_completion_length_error(exc: Exception) -> bool:
        msg = str(exc).lower()
        return (
            "completion-token limit" in msg
            or "finish_reason=length" in msg
            or "incomplete response" in msg
        )

    def _expand_beat_chunk_with_bisection(
        self,
        *,
        story: CanonicalStory,
        skeleton: SceneSkeleton,
        beat_chunk: list[SceneBeatOutline],
        chunk_index: int,
        total_chunks: int,
        character_catalog: str,
        production_brief: str,
        continuity_tail: dict[str, Any] | None,
    ) -> tuple[list[ProductionScene], dict[str, Any] | None]:
        try:
            batch = self._expand_act_chunk(
                story=story,
                skeleton=skeleton,
                beat_chunk=beat_chunk,
                chunk_index=chunk_index,
                total_chunks=total_chunks,
                character_catalog=character_catalog,
                production_brief=production_brief,
                continuity_tail=continuity_tail,
            )
            normalized_chunk = self._reconcile_act_chunk(
                beat_chunk=beat_chunk,
                batch=batch,
                story=story,
            )
            last_scene = normalized_chunk[-1]
            last_beat = beat_chunk[-1]
            next_tail = {
                "scene_id": last_scene.scene_id,
                "order": last_scene.order,
                "title": last_scene.title,
                "last_narration_line": self._extract_last_narration_line(
                    last_scene.narration
                ),
                "emotional_tone": last_beat.emotional_tone,
                "transition": last_scene.transition,
            }
            return normalized_chunk, next_tail
        except Exception as exc:
            if len(beat_chunk) > 1 and self._is_completion_length_error(exc):
                mid = len(beat_chunk) // 2
                left_scenes, left_tail = self._expand_beat_chunk_with_bisection(
                    story=story,
                    skeleton=skeleton,
                    beat_chunk=beat_chunk[:mid],
                    chunk_index=chunk_index,
                    total_chunks=total_chunks,
                    character_catalog=character_catalog,
                    production_brief=production_brief,
                    continuity_tail=continuity_tail,
                )
                right_scenes, right_tail = self._expand_beat_chunk_with_bisection(
                    story=story,
                    skeleton=skeleton,
                    beat_chunk=beat_chunk[mid:],
                    chunk_index=chunk_index,
                    total_chunks=total_chunks,
                    character_catalog=character_catalog,
                    production_brief=production_brief,
                    continuity_tail=left_tail,
                )
                return left_scenes + right_scenes, right_tail
            raise

    def _plan_scene_skeleton(
        self,
        story: CanonicalStory,
        profile: StoryFormatProfile | None = None,
    ) -> SceneSkeleton:
        """Stage A: Plan a compact SceneSkeleton before expanding acts."""
        profile = profile or self._get_profile()
        character_catalog = self._build_character_catalog(story)
        production_brief = self._build_production_brief(story)

        prompt = f"""
You are the Kadhai Koodu Basic Edition Beat Planner.

Plan a structured SceneSkeleton (scene-by-scene beat outline, WITHOUT full narration)
for a LINEAR Tamil children's cartoon screenplay based strictly on the canonical story.

==================================================
NON-NEGOTIABLE PRODUCTION TARGET
==================================================

- Plan EXACTLY {profile.target_scenes} meaningful beats (minimum {profile.min_scenes}, maximum {profile.max_scenes}).
- Total duration_seconds MUST be between {profile.min_duration} and {profile.max_duration} seconds
  (target approximately {profile.target_duration} seconds; {profile.scene_duration_guidance}).
- Use continuous order 1..N and unique scene_id values (e.g., "scene_001", "scene_002", ...).
- Preserve all canonical characters, locations, objects, chronological events, and the exact ending.
- Assign EVERY major canonical event—especially any obstacle/rescue and the ending resolution—to a specific scene so no canonical beat is omitted.
- Do NOT invent characters, subplots, quizzes, choices, or branching paths.
- Every scene—including the final scene—must include emotional_tone and transition_hint (use "fade_out" for the last scene).
- language MUST be "ta".

==================================================
CANONICAL CHARACTER IDs
==================================================

Only these CHARACTER_ID values may appear in scene.characters:

{character_catalog}

==================================================
CANONICAL STORY
==================================================

{production_brief}

Return ONLY valid SceneSkeleton JSON. No Markdown or explanations.
"""

        return self.llm.generate_structured(
            prompt=prompt,
            response_model=SceneSkeleton,
            max_completion_tokens=self.PLANNER_MAX_COMPLETION_TOKENS,
        )

    def _normalize_skeleton(
        self,
        skeleton: SceneSkeleton,
        story: CanonicalStory,
        profile: StoryFormatProfile | None = None,
    ) -> SceneSkeleton:
        """Deterministically normalize scene IDs, ordering, characters, and durations."""
        profile = profile or self._get_profile()
        metadata = getattr(story, "metadata", None)
        story_id = getattr(metadata, "story_id", "story")
        story_title = getattr(metadata, "title", None) or skeleton.title
        story_tamil_title = (
            getattr(metadata, "tamil_title", None)
            or skeleton.tamil_title
            or story_title
        )

        valid_character_ids = {
            character.character_id
            for character in (getattr(story, "characters", None) or [])
        }

        seen_ids: set[str] = set()
        normalized_beats: list[SceneBeatOutline] = []
        default_scene_duration = 15 if profile.name == "short" else 28

        for index, beat in enumerate(skeleton.scenes, start=1):
            candidate_id = (beat.scene_id or "").strip() or f"scene_{index:03d}"
            if candidate_id in seen_ids:
                candidate_id = f"scene_{index:03d}"
                suffix = 1
                while candidate_id in seen_ids:
                    candidate_id = f"scene_{index:03d}_{suffix}"
                    suffix += 1
            seen_ids.add(candidate_id)

            duration = (
                beat.duration_seconds
                if beat.duration_seconds > 0
                else default_scene_duration
            )

            if valid_character_ids:
                beat_chars = list(
                    dict.fromkeys(
                        cid for cid in beat.characters if cid in valid_character_ids
                    )
                )
            else:
                beat_chars = list(dict.fromkeys(beat.characters))

            normalized_beats.append(
                beat.model_copy(
                    update={
                        "scene_id": candidate_id,
                        "order": index,
                        "duration_seconds": duration,
                        "characters": beat_chars,
                    }
                )
            )

        normalized_beats = self._rebalance_beat_durations(
            normalized_beats,
            profile=profile,
        )

        total_seconds = sum(
            beat.duration_seconds for beat in normalized_beats
        )

        if valid_character_ids:
            top_chars = [
                character.character_id
                for character in story.characters
            ]
        else:
            top_chars = list(dict.fromkeys(skeleton.characters))

        return skeleton.model_copy(
            update={
                "production_id": f"production_{story_id}",
                "title": story_title,
                "tamil_title": story_tamil_title,
                "target_duration_minutes": (total_seconds + 59) // 60,
                "language": "ta",
                "characters": top_chars,
                "scenes": normalized_beats,
            }
        )

    def _rebalance_beat_durations(
        self,
        beats: list[SceneBeatOutline],
        profile: StoryFormatProfile | None = None,
    ) -> list[SceneBeatOutline]:
        if not beats:
            return beats

        profile = profile or self._get_profile()
        durations = [max(1, beat.duration_seconds) for beat in beats]
        total = sum(durations)

        if profile.min_duration <= total <= profile.max_duration:
            return beats

        if len(beats) < profile.min_scenes:
            return beats

        min_scene = profile.scene_duration_min
        max_scene = profile.scene_duration_max
        scale = profile.target_duration / total
        scaled = [
            max(min_scene, min(max_scene, int(round(duration * scale))))
            for duration in durations
        ]

        current_total = sum(scaled)
        idx = 0
        while current_total < profile.min_duration and idx < len(scaled) * 20:
            pos = idx % len(scaled)
            if scaled[pos] < max_scene:
                scaled[pos] += 1
                current_total += 1
            idx += 1

        idx = 0
        while current_total > profile.max_duration and idx < len(scaled) * 20:
            pos = idx % len(scaled)
            if scaled[pos] > min_scene:
                scaled[pos] -= 1
                current_total -= 1
            idx += 1

        return [
            beat.model_copy(update={"duration_seconds": dur})
            for beat, dur in zip(beats, scaled)
        ]

    def _expand_act_chunk(
        self,
        *,
        story: CanonicalStory,
        skeleton: SceneSkeleton,
        beat_chunk: list[SceneBeatOutline],
        chunk_index: int,
        total_chunks: int,
        character_catalog: str,
        production_brief: str,
        continuity_tail: dict[str, Any] | None,
    ) -> ActScenesBatch:
        """Stage B: Expand one chunk of up to 3 SceneBeatOutline beats into ProductionScenes."""
        beat_lines = []
        for beat in beat_chunk:
            minimum_words = (beat.duration_seconds * 3 + 1) // 2
            target_words = minimum_words + self.NARRATION_SAFETY_WORD_BUFFER
            beat_lines.append(
                "\n".join([
                    f"- scene_id: {beat.scene_id}",
                    f"  order: {beat.order}",
                    f"  duration_seconds: {beat.duration_seconds}",
                    f"  minimum_narration_words: {minimum_words}",
                    f"  target_narration_words: {target_words}",
                    f"  title: {beat.title}",
                    f"  purpose: {beat.purpose}",
                    f"  location: {beat.location}",
                    f"  characters: {beat.characters}",
                    f"  beat_summary: {beat.beat_summary}",
                    f"  emotional_tone: {beat.emotional_tone}",
                    f"  transition_hint: {beat.transition_hint}",
                ])
            )

        if continuity_tail is None:
            continuity_block = "None (this is the opening act)."
        else:
            continuity_block = "\n".join([
                f"previous_scene_id: {continuity_tail['scene_id']}",
                f"previous_title: {continuity_tail['title']}",
                f"previous_last_narration_line: {continuity_tail['last_narration_line']}",
                f"previous_emotional_tone: {continuity_tail['emotional_tone']}",
                f"previous_transition: {continuity_tail['transition']}",
            ])

        prompt = f"""
You are an Act-Chunk Screenplay Writer for Kadhai Koodu Basic Edition.

Expand ONLY the {len(beat_chunk)} beat outlines below (Chunk {chunk_index} of {total_chunks})
into complete ProductionScene objects in natural, expressive child-friendly Tamil.

==================================================
STYLE & GLOBAL CONTEXT
==================================================

TITLE: {skeleton.title} ({skeleton.tamil_title})
GLOBAL VISUAL STYLE: {skeleton.global_visual_style}
NARRATION STYLE: {skeleton.narration_style}
MUSIC STYLE: {skeleton.music_style}

==================================================
CANONICAL CHARACTER IDs
==================================================

Only these CHARACTER_ID values may appear in scene.characters:

{character_catalog}

==================================================
ROLLING CONTINUITY TAIL FROM PREVIOUS ACT
==================================================

{continuity_block}

==================================================
BEATS TO EXPAND IN THIS CHUNK
==================================================

{chr(10).join(beat_lines)}

==================================================
STRICT RULES FOR THIS CHUNK
==================================================

1. Return ONLY an ActScenesBatch JSON object containing a "scenes" list with EXACTLY {len(beat_chunk)} scenes.
2. Preserve each beat's exact scene_id, order, duration_seconds, and canonical characters list.
3. NARRATION LENGTH IS MANDATORY:
   - Write natural Tamil narration (suitable for Tamil TTS) meeting or exceeding
     each beat's target_narration_words (never below minimum_narration_words).
   - Expand only canonical actions, sensory atmosphere, and character emotions
     supported by the story. Do NOT invent new plot events or characters.
4. Keep story linear: no quizzes, choices, or branching.
5. LANGUAGE SEPARATION: Write title, narration, and dialogue in natural Tamil; write visual_description, location, camera_direction, character_actions, and character_expressions in concise, vivid English for accurate AI image generation.
6. dialogue must be [] when unused; sound_effects must be [] when unused; music_mood may be null.

==================================================
CANONICAL STORY REFERENCE
==================================================

{production_brief}

Return ONLY valid ActScenesBatch JSON. No Markdown or explanations.
"""

        return self.llm.generate_structured(
            prompt=prompt,
            response_model=ActScenesBatch,
            max_completion_tokens=self.WORKER_MAX_COMPLETION_TOKENS,
        )

    @staticmethod
    def _reconcile_act_chunk(
        *,
        beat_chunk: list[SceneBeatOutline],
        batch: ActScenesBatch,
        story: CanonicalStory,
    ) -> list[ProductionScene]:
        returned_scenes = list(batch.scenes or [])
        by_id = {scene.scene_id: scene for scene in returned_scenes}
        valid_character_ids = {
            character.character_id
            for character in (getattr(story, "characters", None) or [])
        }

        reconciled: list[ProductionScene] = []
        for idx, beat in enumerate(beat_chunk):
            scene = by_id.get(beat.scene_id)
            if scene is None and idx < len(returned_scenes):
                scene = returned_scenes[idx]

            if scene is None:
                raise ValueError(
                    f"Act chunk worker omitted scene '{beat.scene_id}'."
                )

            if valid_character_ids:
                chars = list(
                    dict.fromkeys(
                        cid
                        for cid in (scene.characters or beat.characters)
                        if cid in valid_character_ids
                    )
                )
            else:
                chars = list(dict.fromkeys(scene.characters or beat.characters))

            reconciled.append(
                scene.model_copy(
                    update={
                        "scene_id": beat.scene_id,
                        "order": beat.order,
                        "duration_seconds": beat.duration_seconds,
                        "characters": chars,
                    }
                )
            )

        return reconciled

    def _generate_single_shot(
        self,
        story: CanonicalStory,
        profile: StoryFormatProfile | None = None,
    ) -> ProductionStory:
        if not story:
            raise ValueError("CanonicalStory is required.")

        profile = profile or self._get_profile()
        character_catalog = self._build_character_catalog(story)
        production_brief = self._build_production_brief(story)

        prompt = f"""
You are the Kadhai Koodu Basic Edition Screenplay Agent.

Convert the canonical Tamil children's story below into a
production-ready LINEAR Tamil cartoon screenplay.

==================================================
NON-NEGOTIABLE PRODUCTION TARGET
==================================================

Generate EXACTLY {profile.target_scenes} meaningful scenes.

Target total duration: {profile.target_duration} seconds.

Allowed total duration: {profile.min_duration}-{profile.max_duration} seconds.

Each scene should normally be {profile.scene_duration_guidance}.

NARRATION LENGTH IS A REAL AUDIO REQUIREMENT:
- Write enough natural Tamil narration for the declared scene duration.
- Write complete, expressive child-friendly Tamil sentences that describe only canonical
  events, character reactions, atmosphere, and emotional detail supported by
  the story. Do not repeat sentences or add unrelated plot to inflate duration.
- Keep the narration detailed enough to be spoken naturally for each scene's duration.

The screenplay is incomplete unless it contains at least
{profile.min_scenes} scenes (and at most {profile.max_scenes} scenes).

The preferred output is exactly {profile.target_scenes} scenes.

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
        story_format: str | None = None,
    ) -> ProductionStory:
        """Repair short narration in grouped batches with single-scene fallback."""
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

            batch_size = self.REPAIR_BATCH_SIZE
            max_attempts_per_batch = 3

            for batch_start in range(0, len(ordered_targets), batch_size):
                batch_ids = ordered_targets[
                    batch_start:batch_start + batch_size
                ]

                self._repair_narration_batch(
                    batch_ids=batch_ids,
                    candidate_scenes=candidate_scenes,
                    previous=previous,
                    max_attempts_per_batch=max_attempts_per_batch,
                    allow_fallback=True,
                    story_format=story_format,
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
            story_format=story_format,
        )

    def _fallback_single_scene_repairs(
        self,
        *,
        batch_ids: list[str],
        candidate_scenes: dict[str, ProductionScene],
        previous: ProductionStory,
        max_attempts_per_batch: int,
        story_format: str | None = None,
    ) -> None:
        """Fall back to batch_size=1 for scenes still below minimum words."""
        for scene_id in batch_ids:
            scene = candidate_scenes[scene_id]
            minimum_words = (scene.duration_seconds * 3 + 1) // 2
            actual_words = len((scene.narration or "").split())
            if actual_words >= minimum_words:
                continue

            self._repair_narration_batch(
                batch_ids=[scene_id],
                candidate_scenes=candidate_scenes,
                previous=previous,
                max_attempts_per_batch=max_attempts_per_batch,
                allow_fallback=False,
                story_format=story_format,
            )

    def _repair_narration_batch(
        self,
        *,
        batch_ids: list[str],
        candidate_scenes: dict[str, ProductionScene],
        previous: ProductionStory,
        max_attempts_per_batch: int,
        allow_fallback: bool,
        story_format: str | None = None,
    ) -> None:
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
                return

            scene_context = []

            profile = self._get_profile(story_format)
            for scene, minimum_words, actual_words in pending:
                target_words = (
                    minimum_words + 8
                    if profile.name == "short"
                    else max(minimum_words + 8, 50)
                )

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

            try:
                result = self.llm.generate_structured(
                    prompt=prompt,
                    response_model=_NarrationRepairResponse,
                    max_completion_tokens=(
                        2400 if len(pending) > 1 else 1800
                    ),
                )
            except Exception:
                if allow_fallback and len(batch_ids) > 1:
                    self._fallback_single_scene_repairs(
                        batch_ids=batch_ids,
                        candidate_scenes=candidate_scenes,
                        previous=previous,
                        max_attempts_per_batch=max_attempts_per_batch,
                        story_format=story_format,
                    )
                    return
                raise

            returned_ids = [item.scene_id for item in result.repairs]
            expected_ids = {scene.scene_id for scene, _, _ in pending}
            duplicate_ids = {
                scene_id
                for scene_id in returned_ids
                if returned_ids.count(scene_id) > 1
            }
            unexpected_ids = set(returned_ids) - expected_ids

            if duplicate_ids or unexpected_ids:
                if allow_fallback and len(batch_ids) > 1:
                    self._fallback_single_scene_repairs(
                        batch_ids=batch_ids,
                        candidate_scenes=candidate_scenes,
                        previous=previous,
                        max_attempts_per_batch=max_attempts_per_batch,
                        story_format=story_format,
                    )
                    return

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
                return

            if allow_fallback and len(batch_ids) > 1:
                self._fallback_single_scene_repairs(
                    batch_ids=batch_ids,
                    candidate_scenes=candidate_scenes,
                    previous=previous,
                    max_attempts_per_batch=max_attempts_per_batch,
                )
                return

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

    def _regenerate_full_with_validation_errors(
        self,
        story: CanonicalStory,
        previous: ProductionStory,
        errors: list[str],
        story_format: str | None = None,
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

        profile = self._get_profile(story_format)
        example_duration = 15 if profile.name == "short" else 28
        example_min_words = (example_duration * 3 + 1) // 2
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

Generate EXACTLY {profile.target_scenes} meaningful scenes.

Total duration MUST be between
{profile.min_duration} and {profile.max_duration} seconds.

Target approximately {profile.target_duration} seconds.

Do NOT return fewer than {profile.min_scenes} scenes.

Use meaningful cinematic beats from the canonical story.
Do not create unrelated filler.

==================================================
CINEMATIC EXPANSION RULE
==================================================

The goal is EXACTLY {profile.target_scenes} production scenes and
approximately {profile.target_duration} seconds.

If the canonical story contains fewer than {profile.target_scenes} natural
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

NEVER invent a new event simply to reach {profile.target_scenes} scenes
or {profile.target_duration} seconds.

DURATION STRATEGY:

Use cinematic expansion to reach the target duration.

Keep scene pacing natural ({profile.scene_duration_guidance}).

NARRATION LENGTH:
- For every scene, write narration long enough for its declared duration.
- Minimum words per scene: (duration_seconds * 3 + 1) // 2 words (e.g., at least {example_min_words} Tamil words for a {example_duration}s scene).
- Expand descriptions, reactions, and emotional beats already supported by
  the canonical story; never invent plot or repeat filler.
- Short narration that cannot plausibly fill the scene duration is invalid.

Target:
- {profile.min_scenes}-{profile.max_scenes} scenes (target {profile.target_scenes})
- approximately {profile.target_duration} seconds
- acceptable total: {profile.min_duration}-{profile.max_duration} seconds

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
- order 1 through {profile.target_scenes} ({profile.min_scenes}-{profile.max_scenes} scenes)
- positive durations
- narration must not be empty
- characters must always be an array
- characters must contain canonical character_id values ONLY (e.g., C1, C2; NEVER Tamil or English display names)
- assign every major canonical event (especially obstacle/rescue and ending) to a scene
- narration must meet or exceed (duration_seconds * 3 + 1) // 2 words per scene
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

Use natural child-friendly Tamil for title, narration, and dialogue; write visual_description, location, camera_direction, character_actions, and character_expressions in concise, vivid English for AI image generation.

==================================================
FINAL SELF-CHECK
==================================================

Before returning JSON:

1. Count scenes.
2. Confirm {profile.min_scenes}-{profile.max_scenes} scenes (target {profile.target_scenes}).
3. Sum duration_seconds.
4. Confirm total is {profile.min_duration}-{profile.max_duration}.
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

    # =========================================================
    # SINGLE-SCENE HITL REWRITE
    # =========================================================

    def rewrite_scene(
        self,
        story: CanonicalStory | None,
        production: ProductionStory,
        scene_id: str,
        instruction: str,
    ) -> ProductionScene:
        """Rewrite a single ProductionScene per user HITL instruction."""
        if production is None:
            raise ValueError("ProductionStory is required.")

        clean_instruction = (instruction or "").strip()
        if not clean_instruction:
            raise ValueError("Rewrite instruction cannot be empty.")

        ordered_scenes = sorted(
            production.scenes,
            key=lambda item: item.order,
        )
        target_index = next(
            (
                idx
                for idx, scene in enumerate(ordered_scenes)
                if scene.scene_id == scene_id
            ),
            None,
        )
        if target_index is None:
            raise ValueError(
                f"Scene '{scene_id}' not found in production "
                f"'{production.production_id}'."
            )

        target_scene = ordered_scenes[target_index]
        prev_scene = (
            ordered_scenes[target_index - 1]
            if target_index > 0
            else None
        )
        next_scene = (
            ordered_scenes[target_index + 1]
            if target_index + 1 < len(ordered_scenes)
            else None
        )

        if story is not None and getattr(story, "characters", None):
            character_catalog = self._build_character_catalog(story)
            valid_character_ids = {
                character.character_id for character in story.characters
            }
        else:
            character_catalog = ", ".join(production.characters) or "None"
            valid_character_ids = set(production.characters)

        prev_context = (
            f"Previous scene ({prev_scene.scene_id}): {prev_scene.title} | "
            f"narration={self._extract_last_narration_line(prev_scene.narration)}"
            if prev_scene is not None
            else "None (this is the opening scene)."
        )
        next_context = (
            f"Next scene ({next_scene.scene_id}): {next_scene.title} | "
            f"purpose={next_scene.purpose}"
            if next_scene is not None
            else "None (this is the closing scene)."
        )

        minimum_words = (
            (target_scene.duration_seconds * 3 + 1) // 2
            if target_scene.duration_seconds >= 15
            else 1
        )
        target_words = max(
            minimum_words + self.NARRATION_SAFETY_WORD_BUFFER,
            minimum_words,
        )

        prompt = f"""
You are the Kadhai Koodu Basic Edition Scene Rewrite Assistant.

Rewrite ONLY the single ProductionScene below according to the user's instruction,
preserving story continuity, canonical characters, and Tamil children's style.

STORY TITLE: {production.tamil_title or production.title}
GLOBAL VISUAL STYLE: {production.global_visual_style}
NARRATION STYLE: {production.narration_style}

CANONICAL CHARACTER IDs (ONLY these may appear in scene.characters):
{character_catalog}

SURROUNDING CONTINUITY:
- {prev_context}
- {next_context}

CURRENT SCENE TO REWRITE:
{target_scene.model_dump_json(ensure_ascii=False, indent=2)}

USER INSTRUCTION:
{clean_instruction}

RULES:
1. Return ONLY a valid ProductionScene JSON object.
2. Keep scene_id="{target_scene.scene_id}" and order={target_scene.order}.
3. Keep duration_seconds positive (default {target_scene.duration_seconds}s unless instruction asks to adjust).
4. Write natural, child-friendly Tamil narration of at least {minimum_words} words
   (aim for ~{target_words} words if duration_seconds >= 15).
5. Preserve canonical character IDs only and keep the story linear (no quizzes/choices).
"""

        rewritten = self.llm.generate_structured(
            prompt=prompt,
            response_model=ProductionScene,
            max_completion_tokens=1800,
        )

        if valid_character_ids:
            chars = list(
                dict.fromkeys(
                    cid
                    for cid in (rewritten.characters or target_scene.characters)
                    if cid in valid_character_ids
                )
            )
        else:
            chars = list(
                dict.fromkeys(rewritten.characters or target_scene.characters)
            )

        duration = (
            rewritten.duration_seconds
            if rewritten.duration_seconds > 0
            else target_scene.duration_seconds
        )

        return rewritten.model_copy(
            update={
                "scene_id": target_scene.scene_id,
                "order": target_scene.order,
                "duration_seconds": duration,
                "characters": chars,
            }
        )


