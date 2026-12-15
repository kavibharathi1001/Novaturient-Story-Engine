from dataclasses import dataclass

from app.schemas.character import Character
from app.schemas.character_bible import CharacterVisualIdentity
from app.schemas.story import CanonicalStory


@dataclass
class CharacterBible:
    story_id: str
    characters: list[CharacterVisualIdentity]


class CharacterBibleAgent:
    """
    Converts canonical story characters into deterministic,
    production-ready visual identities.

    The canonical Character remains the source of truth.
    This layer derives stable visual information for
    image/video generation without changing story identity.
    """

    def build(
        self,
        story: CanonicalStory,
        pinned_vault_identities: list[CharacterVisualIdentity] | None = None,
    ) -> CharacterBible:
        if story is None:
            raise ValueError("CanonicalStory is required.")

        pinned_by_name: dict[str, CharacterVisualIdentity] = {}
        for pinned in pinned_vault_identities or []:
            if pinned.canonical_name and pinned.canonical_name.strip():
                pinned_by_name[pinned.canonical_name.strip().lower()] = pinned
            if pinned.tamil_name and pinned.tamil_name.strip():
                pinned_by_name[pinned.tamil_name.strip().lower()] = pinned

        characters: list[CharacterVisualIdentity] = []
        for character in story.characters:
            matched: CharacterVisualIdentity | None = None
            for candidate_name in (character.name, character.tamil_name):
                if candidate_name and candidate_name.strip():
                    matched = pinned_by_name.get(candidate_name.strip().lower())
                    if matched is not None:
                        break
            if matched is not None:
                characters.append(
                    matched.model_copy(update={"character_id": character.character_id})
                )
            else:
                characters.append(self._build_visual_identity(character))

        return CharacterBible(
            story_id=story.metadata.story_id,
            characters=characters,
        )

    @staticmethod
    def _build_visual_identity(
        character: Character,
    ) -> CharacterVisualIdentity:

        species = character.species or "human"
        age = character.age_description or "age unspecified"

        appearance = (
            character.appearance
            or "canonical appearance not specified"
        )

        personality = list(character.personality or [])
        abilities = list(character.abilities or [])

        # ---------------------------------------------------------
        # VISUAL EXTRACTION
        # ---------------------------------------------------------

        skin_or_body_color = (
            CharacterBibleAgent._infer_body_color(appearance)
        )

        eye_description = (
            CharacterBibleAgent._infer_eye_description(appearance)
        )

        hair_description = (
            CharacterBibleAgent._infer_hair_description(
                appearance,
                species,
            )
        )

        clothing_description = (
            CharacterBibleAgent._infer_clothing_description(
                appearance,
                species,
            )
        )

        primary_colors = (
            CharacterBibleAgent._infer_colors(appearance)
        )

        accessories = (
            CharacterBibleAgent._infer_accessories(character)
        )

        personality_visual_cues = (
            CharacterBibleAgent._build_personality_visual_cues(
                personality
            )
        )

        expression_range = (
            CharacterBibleAgent._build_expression_range(
                personality
            )
        )

        distinctive_features = (
            CharacterBibleAgent._build_distinctive_features(
                appearance,
                personality,
                accessories,
            )
        )

        visual_prompt_anchor = (
            CharacterBibleAgent._build_visual_prompt_anchor(
                character=character,
                species=species,
                age=age,
                appearance=appearance,
                skin_or_body_color=skin_or_body_color,
                eye_description=eye_description,
                hair_description=hair_description,
                clothing_description=clothing_description,
                primary_colors=primary_colors,
                accessories=accessories,
                distinctive_features=distinctive_features,
            )
        )

        return CharacterVisualIdentity(
            character_id=character.character_id,
            canonical_name=character.name,
            tamil_name=character.tamil_name,
            species=species,
            age_description=age,

            body_description=appearance,

            face_description=(
                CharacterBibleAgent._infer_face_description(
                    appearance
                )
            ),

            hair_description=hair_description,

            skin_or_body_color=skin_or_body_color,

            eye_description=eye_description,

            clothing_description=clothing_description,

            primary_colors=primary_colors,

            accessories=accessories,

            personality_visual_cues=personality_visual_cues,

            expression_range=expression_range,

            distinctive_features=distinctive_features,

            visual_prompt_anchor=visual_prompt_anchor,
        )

    # =============================================================
    # FACE
    # =============================================================

    @staticmethod
    def _infer_face_description(appearance: str) -> str:
        text = appearance.lower()

        descriptors = []

        keywords = {
            "round expressive face": "round expressive face",
            "round face": "round face",
            "மென்மையான முகம்": "soft gentle face",
            "அழகான": "pleasant facial appearance",
            "கூர்மையான": "sharp facial features",
            "expressive": "expressive face",
        }

        for keyword, value in keywords.items():
            if keyword in text:
                descriptors.append(value)

        if not descriptors:
            return "face based on canonical appearance"

        return ", ".join(dict.fromkeys(descriptors))

    # =============================================================
    # HAIR
    # =============================================================

    @staticmethod
    def _infer_hair_description(
        appearance: str,
        species: str,
    ) -> str:

        text = appearance.lower()

        keywords = {
            "short black hair": "short black hair",
            "long hair": "long hair",
            "long black hair": "long black hair",
            "black hair": "black hair",
            "white hair": "white hair",
            "முடி வெள்ளை": "white hair",
            "நீண்ட முடி": "long hair",
            "குறுகிய முடி": "short hair",
        }

        detected = []

        for keyword, value in keywords.items():
            if keyword in text:
                detected.append(value)

        if detected:
            return ", ".join(dict.fromkeys(detected))

        if species.lower() not in {"human", "மனிதன்"}:
            return "species-appropriate natural features"

        return "hair based on canonical appearance"

    # =============================================================
    # EYES
    # =============================================================

    @staticmethod
    def _infer_eye_description(appearance: str) -> str:
        text = appearance.lower()

        keywords = {
            "large brown eyes": "large brown eyes",
            "brown eyes": "brown eyes",
            "black eyes": "black eyes",
            "blue eyes": "blue eyes",
            "green eyes": "green eyes",
            "கண்கள் கூர்மையான": "sharp expressive eyes",
            "கண்கள்": "eyes based on canonical appearance",
        }

        for keyword, value in keywords.items():
            if keyword in text:
                return value

        return "eyes based on canonical appearance"

    # =============================================================
    # BODY COLOR
    # =============================================================

    @staticmethod
    def _infer_body_color(appearance: str) -> str:
        text = appearance.lower()

        colors = {
            "வெள்ளை": "white",
            "கருப்பு": "black",
            "சிவப்பு": "red",
            "பழுப்பு": "brown",
            "மஞ்சள்": "yellow",
            "gold": "gold",
            "தங்க": "gold",
            "வெள்ளி": "silver",
            "silver": "silver",
            "brown": "brown",
            "black": "black",
            "white": "white",
        }

        detected = []

        for keyword, value in colors.items():
            if keyword in text and value not in detected:
                detected.append(value)

        if detected:
            return ", ".join(detected)

        return "canonical body color"

    # =============================================================
    # CLOTHING
    # =============================================================

    @staticmethod
    def _infer_clothing_description(
        appearance: str,
        species: str,
    ) -> str:

        text = appearance.lower()

        clothing_keywords = [
            "shirt",
            "shorts",
            "dress",
            "saree",
            "robe",
            "coat",
            "pants",
            "trousers",
            "uniform",
            "உடை",
            "சட்டை",
            "கால்சட்டை",
            "சேலை",
            "அங்கி",
        ]

        detected = []

        for keyword in clothing_keywords:
            if keyword in text:
                detected.append(keyword)

        if detected:
            return ", ".join(dict.fromkeys(detected))

        if species.lower() not in {"human", "மனிதன்"}:
            return "species-appropriate child-friendly design"

        return "clothing based on canonical appearance"

    # =============================================================
    # COLORS
    # =============================================================

    @staticmethod
    def _infer_colors(appearance: str) -> list[str]:
        text = appearance.lower()

        known_colors = {
            "வெள்ளை": "white",
            "கருப்பு": "black",
            "சிவப்பு": "red",
            "நீலம்": "blue",
            "பச்சை": "green",
            "மஞ்சள்": "yellow",
            "ஆரஞ்சு": "orange",
            "ஊதா": "purple",
            "பழுப்பு": "brown",
            "தங்க": "gold",
            "gold": "gold",
            "வெள்ளி": "silver",
            "silver": "silver",
            "brown": "brown",
            "black": "black",
            "white": "white",
            "blue": "blue",
            "green": "green",
            "yellow": "yellow",
            "red": "red",
        }

        detected = []

        for source, normalized in known_colors.items():
            if source in text and normalized not in detected:
                detected.append(normalized)

        if not detected:
            return ["canonical colors"]

        return detected

    # =============================================================
    # ACCESSORIES
    # =============================================================

    @staticmethod
    def _infer_accessories(
        character: Character,
    ) -> list[str]:

        text = " ".join(
            [
                character.appearance or "",
                character.name or "",
                " ".join(character.abilities or []),
            ]
        ).lower()

        keyword_map = {
            "மோதிர": "bronze ring",
            "ring": "ring",
            "கிரீட": "crown",
            "crown": "crown",
            "வாள்": "sword",
            "sword": "sword",
            "புத்தகம்": "book",
            "book": "book",
            "பை": "travel bag",
            "bag": "travel bag",
            "bracelet": "bracelet",
            "காப்பு": "bracelet",
            "thread bracelet": "thread bracelet",
        }

        accessories = []

        for keyword, accessory in keyword_map.items():
            if keyword in text and accessory not in accessories:
                accessories.append(accessory)

        return accessories

    # =============================================================
    # PERSONALITY → VISUAL CUES
    # =============================================================

    @staticmethod
    def _build_personality_visual_cues(
        personality: list[str],
    ) -> list[str]:

        cues = []

        mapping = {
            "curious": "alert curious posture",
            "cheerful": "bright energetic presence",
            "happy": "warm cheerful presence",
            "அன்பான": "warm gentle presence",
            "அறிவாளி": "thoughtful intelligent expression",
            "துணிவான": "confident courageous posture",
            "பொறாமையான": "guarded competitive expression",
            "மர்மமான": "mysterious composed presence",
            "பொறுமையான": "calm patient expression",
            "தன்னம்பிக்கை": "confident posture",
        }

        for trait in personality:
            normalized = trait.lower().strip()

            if normalized in mapping:
                cues.append(mapping[normalized])
            else:
                cues.append(f"{trait} personality cue")

        if not cues:
            cues.append("child-friendly natural body language")

        return list(dict.fromkeys(cues))

    # =============================================================
    # EXPRESSION RANGE
    # =============================================================

    @staticmethod
    def _build_expression_range(
        personality: list[str],
    ) -> list[str]:

        expressions = [
            "neutral",
            "happy",
            "curious",
            "surprised",
            "concerned",
        ]

        personality_text = " ".join(personality).lower()

        if any(
            word in personality_text
            for word in [
                "cheerful",
                "happy",
                "அன்பான",
                "மகிழ்ச்சி",
            ]
        ):
            expressions.append("joyful")

        if any(
            word in personality_text
            for word in [
                "brave",
                "துணிவான",
                "confident",
                "தன்னம்பிக்கை",
            ]
        ):
            expressions.append("determined")

        return list(dict.fromkeys(expressions))

    # =============================================================
    # DISTINCTIVE FEATURES
    # =============================================================

    @staticmethod
    def _build_distinctive_features(
        appearance: str,
        personality: list[str],
        accessories: list[str],
    ) -> list[str]:

        features = []

        if appearance:
            features.append(
                f"canonical appearance: {appearance}"
            )

        if accessories:
            features.extend(
                f"signature accessory: {item}"
                for item in accessories
            )

        if personality:
            features.extend(
                f"personality cue: {trait}"
                for trait in personality[:2]
            )

        if not features:
            features.append(
                "recognizable canonical appearance"
            )

        return features

    # =============================================================
    # VISUAL PROMPT ANCHOR
    # =============================================================

    @staticmethod
    def _build_visual_prompt_anchor(
        *,
        character: Character,
        species: str,
        age: str,
        appearance: str,
        skin_or_body_color: str,
        eye_description: str,
        hair_description: str,
        clothing_description: str,
        primary_colors: list[str],
        accessories: list[str],
        distinctive_features: list[str],
    ) -> str:

        colors = ", ".join(primary_colors)

        accessory_text = (
            ", ".join(accessories)
            if accessories
            else "none"
        )

        distinctive_text = "; ".join(
            distinctive_features
        )

        return (
            f"{character.character_id} | "
            f"{character.name} | "
            f"species={species} | "
            f"age={age} | "
            f"appearance={appearance} | "
            f"body_color={skin_or_body_color} | "
            f"eyes={eye_description} | "
            f"hair={hair_description} | "
            f"clothing={clothing_description} | "
            f"colors={colors} | "
            f"accessories={accessory_text} | "
            f"distinctive_features={distinctive_text}"
        )