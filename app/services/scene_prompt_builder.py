from dataclasses import dataclass

from app.schemas.character_bible import CharacterVisualIdentity
from app.schemas.production_story import ProductionStory


@dataclass
class SceneVisualPrompt:
    scene_id: str
    prompt: str
    character_ids: list[str]


class ScenePromptBuilder:
    """
    Converts a validated production scene and Character Bible
    into a deterministic, production-ready visual-generation prompt.

    Design principles:
    - Canonical character identity is preserved.
    - Scene-specific actions are separated from identity.
    - Environment-only scenes do not invent characters.
    - Prompts remain deterministic and provider-independent.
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
            )

            results.append(
                SceneVisualPrompt(
                    scene_id=scene.scene_id,
                    prompt=prompt,
                    character_ids=list(scene.characters),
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

        return f"""
PRODUCTION IMAGE PROMPT
=======================

Create a production-ready frame for a Tamil children's animated
story.

The generated image must represent ONLY this established story scene.
Do not add unrelated characters, objects, locations, or events.

--------------------------------------------------
GLOBAL VISUAL STYLE
--------------------------------------------------

{production.global_visual_style}

Language / cultural context:
Tamil children's storytelling.

Visual direction:
Clean, polished, expressive children's animation.
Strong silhouette readability.
Clear foreground, middle ground, and background separation.
Readable composition suitable for later video animation.

--------------------------------------------------
SCENE IDENTITY
--------------------------------------------------

Scene ID:
{scene.scene_id}

Scene number:
{scene.order}

Scene title:
{scene.title}

Scene purpose:
{scene.purpose}

Location:
{scene.location}

--------------------------------------------------
SCENE CONTENT
--------------------------------------------------

Visual description:
{scene.visual_description}

Character actions:
{actions}

Character expressions:
{expressions}

--------------------------------------------------
CHARACTERS
--------------------------------------------------

{characters}

--------------------------------------------------
CAMERA
--------------------------------------------------

{scene.camera_direction}

Composition:
Use a visually balanced cinematic composition.
Keep important characters and story objects clearly visible.
Avoid unnecessary visual clutter.

--------------------------------------------------
LIGHTING AND ATMOSPHERE
--------------------------------------------------

Create lighting appropriate to the established location,
time, mood, and story context.

Music mood:
{music_mood}

Sound effects context:
{sound_effects}

--------------------------------------------------
TRANSITION
--------------------------------------------------

{scene.transition}

--------------------------------------------------
CHARACTER CONSISTENCY — HARD RULES
--------------------------------------------------

For every listed character:

1. Preserve the exact canonical character identity.
2. Preserve the established age.
3. Preserve the established species.
4. Preserve the established body design.
5. Preserve the established face.
6. Preserve the established hair.
7. Preserve the established eye appearance.
8. Preserve the established skin/body color.
9. Preserve the established clothing.
10. Preserve the established clothing colors.
11. Preserve all signature accessories.
12. Preserve distinctive identifying features.
13. Preserve the established visual prompt anchor.
14. Do not redesign the character for this scene.
15. Do not change the character's apparent age.
16. Do not change clothing between scenes unless the
    canonical story explicitly establishes a change.

--------------------------------------------------
SCENE INTEGRITY — HARD RULES
--------------------------------------------------

1. Do not invent characters.
2. Do not remove listed characters.
3. Do not replace one character with another.
4. Do not create unnamed background characters
   unless they are explicitly required by the scene.
5. Do not introduce unrelated objects.
6. Do not change the established location.
7. Do not change the story event.
8. Do not contradict the production screenplay.
9. Keep the composition child-friendly.
10. Preserve continuity with surrounding scenes.

--------------------------------------------------
ENVIRONMENT-ONLY SCENE RULE
--------------------------------------------------

If no characters are listed:

- Do not invent characters.
- Focus on the location, environment, objects,
  atmosphere, lighting, and story context.
- Treat the frame as an intentional environment-focused shot.

--------------------------------------------------
FINAL VISUAL REQUIREMENT
--------------------------------------------------

The final frame should look like part of the SAME animated film
as every other scene.

Maintain consistent:
- character design
- proportions
- color palette
- animation style
- visual language
- cinematic quality
- cultural setting
""".strip()