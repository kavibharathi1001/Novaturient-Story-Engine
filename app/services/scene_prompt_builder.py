from dataclasses import dataclass

from app.schemas.character_bible import CharacterVisualIdentity
from app.schemas.production_story import ProductionStory


DEFAULT_NEGATIVE_PROMPT = (
    "inconsistent character design, character outfit change, "
    "different clothing, different colors, hair or fur color change, "
    "different hairstyle, different age, missing accessories, "
    "distorted face, deformed hands, extra limbs, duplicate characters, "
    "embedded text, subtitles, watermark, split panels, collage"
)


@dataclass
class SceneVisualPrompt:
    scene_id: str
    prompt: str
    character_ids: list[str]
    negative_prompt: str = DEFAULT_NEGATIVE_PROMPT


class ScenePromptBuilder:
    """
    Converts validated production scenes and the Character Bible
    into structured 5-layer Narrative-to-Visual image prompts:

    1. Narrative Context (purpose, preceding-scene continuity, transition mood)
    2. Character Identity Lock (verbatim visual_prompt_anchor + wardrobe/colors)
    3. Emotional & Action Context (actions, expressions, music mood)
    4. Cinematic Visual Framing (location, camera_direction, lighting, global style)
    5. Negative Prompt Hygiene (anti-drift, no text/watermark, no split panels)
    """

    def build(
        self,
        production: ProductionStory,
        character_bible: list[CharacterVisualIdentity],
    ) -> list[SceneVisualPrompt]:

        if production is None:
            raise ValueError("ProductionStory is required.")

        if character_bible is None:
            raise ValueError("Character Bible is required.")

        bible_map = {
            character.character_id: character
            for character in character_bible
        }

        ordered_scenes = sorted(
            production.scenes,
            key=lambda item: item.order,
        )
        previous_by_scene_id: dict[str, object | None] = {}
        prev_scene = None
        for scene in ordered_scenes:
            previous_by_scene_id[scene.scene_id] = prev_scene
            prev_scene = scene

        results: list[SceneVisualPrompt] = []

        for scene in production.scenes:

            character_descriptions: list[str] = []

            for character_id in scene.characters:

                character = bible_map.get(character_id)

                if character is None:
                    raise ValueError(
                        f"Unknown character '{character_id}' "
                        f"in scene '{scene.scene_id}'."
                    )

                character_descriptions.append(
                    self._build_character_block(character)
                )

            prompt = self._build_scene_prompt(
                production=production,
                scene=scene,
                character_descriptions=character_descriptions,
                previous_scene=previous_by_scene_id.get(scene.scene_id),
            )

            results.append(
                SceneVisualPrompt(
                    scene_id=scene.scene_id,
                    prompt=prompt,
                    character_ids=list(scene.characters),
                    negative_prompt=DEFAULT_NEGATIVE_PROMPT,
                )
            )

        return results

    # =========================================================
    # CHARACTER IDENTITY
    # =========================================================

    @staticmethod
    def _build_character_block(
        character: CharacterVisualIdentity,
    ) -> str:

        primary_colors = (
            ", ".join(character.primary_colors)
            if character.primary_colors
            else "none specified"
        )

        accessories = (
            ", ".join(character.accessories)
            if character.accessories
            else "none specified"
        )

        personality_cues = (
            ", ".join(character.personality_visual_cues)
            if character.personality_visual_cues
            else "natural child-friendly body language"
        )

        expressions = (
            ", ".join(character.expression_range)
            if character.expression_range
            else "natural expression"
        )

        distinctive_features = (
            "; ".join(character.distinctive_features)
            if character.distinctive_features
            else "none specified"
        )

        return f"""
CHARACTER ID: {character.character_id}
NAME: {character.canonical_name}
TAMIL NAME: {character.tamil_name or character.canonical_name}

IDENTITY:
- Species: {character.species}
- Age: {character.age_description}
- Body: {character.body_description}
- Face: {character.face_description}
- Hair: {character.hair_description}
- Skin/body color: {character.skin_or_body_color}
- Eyes: {character.eye_description}

CLOTHING:
- Clothing: {character.clothing_description}
- Primary colors: {primary_colors}
- Accessories: {accessories}

PERSONALITY / BODY LANGUAGE:
{personality_cues}

EXPRESSION RANGE:
{expressions}

DISTINCTIVE FEATURES:
{distinctive_features}

VISUAL PROMPT ANCHOR:
{character.visual_prompt_anchor}
""".strip()

    # =========================================================
    # SCENE PROMPT
    # =========================================================

    @staticmethod
    def _build_scene_prompt(
        production: ProductionStory,
        scene,
        character_descriptions: list[str],
        previous_scene=None,
    ) -> str:

        characters = (
            "\n\n".join(character_descriptions)
            if character_descriptions
            else "NO CHARACTERS — ENVIRONMENT / OBJECT FOCUSED SCENE"
        )

        actions = (
            "; ".join(scene.character_actions)
            if scene.character_actions
            else "No character actions specified."
        )

        expressions = (
            "; ".join(scene.character_expressions)
            if scene.character_expressions
            else "No character expressions specified."
        )

        sound_effects = (
            "; ".join(scene.sound_effects)
            if scene.sound_effects
            else "None specified."
        )

        music_mood = (
            scene.music_mood
            if scene.music_mood
            else "neutral"
        )

        if previous_scene is not None:
            continuity_cue = (
                f"Continues from scene {previous_scene.scene_id} "
                f"(order {previous_scene.order}: '{previous_scene.title}', "
                f"location='{previous_scene.location}', "
                f"transition='{previous_scene.transition}')."
            )
        else:
            continuity_cue = "Opening scene — establish the story world clearly."

        return f"""
PRODUCTION IMAGE PROMPT
=======================

Create a single cohesive production frame for a Tamil children's animated story.
Represent ONLY this established story scene without extra characters or text.

--------------------------------------------------
1. NARRATIVE CONTEXT
--------------------------------------------------
Scene ID: {scene.scene_id} (Order {scene.order})
Scene title: {scene.title}
Story purpose: {scene.purpose}
Continuity cue: {continuity_cue}
Transition mood: {scene.transition}

--------------------------------------------------
2. CHARACTER IDENTITY LOCK
--------------------------------------------------
Preserve every canonical character's exact clothing, primary colors,
hair/fur, eyes, and signature accessories verbatim:

{characters}

--------------------------------------------------
3. EMOTIONAL & ACTION CONTEXT
--------------------------------------------------
Character actions: {actions}
Character expressions: {expressions}
Music mood atmosphere: {music_mood}
Sound effects context: {sound_effects}

--------------------------------------------------
4. CINEMATIC VISUAL FRAMING
--------------------------------------------------
Location: {scene.location}
Camera direction: {scene.camera_direction}
Global visual style: {production.global_visual_style}
Scene visual description: {scene.visual_description}
Lighting & composition: Child-friendly Tamil cultural storytelling lighting
appropriate to location and mood; strong silhouette readability; clear
foreground, middle ground, and background separation.

--------------------------------------------------
5. NEGATIVE PROMPT HYGIENE
--------------------------------------------------
{DEFAULT_NEGATIVE_PROMPT}
""".strip()