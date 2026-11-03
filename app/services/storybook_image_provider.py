from __future__ import annotations

import hashlib
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from app.schemas.media_asset import SceneAssetSpec
from app.services.image_generation_provider import (
    ImageGenerationProvider,
)


class StorybookImageProvider(ImageGenerationProvider):
    """
    Offline illustration provider for Kadhai Koodu.

    Produces real PNG illustrations using Pillow.

    No external API, API token, GPU, or inference credits
    are required.

    This provider creates illustrated placeholders suitable
    for development and offline video production. It is not
    a generative AI image model.
    """

    name = "storybook"

    def __init__(
        self,
        output_dir: str = "data/processed/assets",
        background_color: tuple[int, int, int] = (250, 240, 220),
    ) -> None:
        self.output_dir = Path(output_dir)
        self.background_color = background_color

    def generate(self, asset: SceneAssetSpec) -> str:
        if asset is None:
            raise ValueError("SceneAssetSpec is required.")

        if not asset.asset_id.strip():
            raise ValueError("Asset ID cannot be empty.")

        if not asset.prompt.strip():
            raise ValueError(
                f"Prompt cannot be empty for '{asset.asset_id}'."
            )

        if asset.width < 64 or asset.height < 64:
            raise ValueError(
                "Image dimensions must be at least 64x64."
            )

        if asset.width * asset.height > 16_000_000:
            raise ValueError(
                "Requested image dimensions exceed the "
                "offline provider's 16-megapixel limit."
            )

        self.output_dir.mkdir(
            parents=True,
            exist_ok=True,
        )

        # Draw at a fixed working resolution for predictable
        # shapes, then resize to the requested output dimensions.
        image = Image.new(
            "RGB",
            (1280, 720),
            self.background_color,
        )

        draw = ImageDraw.Draw(image)

        prompt = asset.prompt.lower()
        seed = int(
            hashlib.sha256(
                asset.asset_id.encode("utf-8")
            ).hexdigest()[:8],
            16,
        )

        is_night = any(
            word in prompt
            for word in (
                "night",
                "moonlight",
                "stars",
                "midnight",
            )
        )

        is_forest = any(
            word in prompt
            for word in (
                "forest",
                "woods",
                "jungle",
            )
        )

        is_river = any(
            word in prompt
            for word in (
                "river",
                "lake",
                "waterfall",
                "pond",
            )
        )

        is_village = any(
            word in prompt
            for word in (
                "village",
                "house",
                "home",
                "hut",
                "courtyard",
                "grandmother",
                "grandfather",
                "paati",
                "thatha",
            )
        )

        # -------------------------------------------------
        # Sky
        # -------------------------------------------------

        sky_top = (
            (28, 43, 92)
            if is_night
            else (118, 199, 244)
        )

        sky_bottom = (
            (81, 91, 139)
            if is_night
            else (228, 244, 247)
        )

        for y in range(720):
            ratio = y / 719

            color = tuple(
                int(
                    sky_top[channel] * (1 - ratio)
                    + sky_bottom[channel] * ratio
                )
                for channel in range(3)
            )

            draw.line(
                (0, y, 1279, y),
                fill=color,
            )

        # -------------------------------------------------
        # Sun or moon
        # -------------------------------------------------

        if is_night:
            draw.ellipse(
                (1000, 65, 1090, 155),
                fill=(255, 246, 204),
            )

            # Small decorative stars.
            for index in range(24):
                x = (seed + index * 137) % 1240
                y = 25 + (
                    (seed // 3 + index * 71) % 300
                )

                draw.ellipse(
                    (x, y, x + 4, y + 4),
                    fill=(255, 255, 224),
                )

        else:
            draw.ellipse(
                (1000, 60, 1110, 170),
                fill=(255, 204, 92),
                outline=(255, 174, 63),
                width=5,
            )

        # -------------------------------------------------
        # Clouds
        # -------------------------------------------------

        if not is_night:
            for x, y in (
                (120, 115),
                (460, 85),
                (790, 160),
            ):
                draw.ellipse(
                    (x, y + 20, x + 95, y + 75),
                    fill=(255, 255, 255),
                )

                draw.ellipse(
                    (x + 30, y, x + 95, y + 65),
                    fill=(255, 255, 255),
                )

                draw.ellipse(
                    (x + 65, y + 20, x + 135, y + 75),
                    fill=(255, 255, 255),
                )

        # -------------------------------------------------
        # Background hills
        # -------------------------------------------------

        hill_color = (
            (47, 70, 92)
            if is_night
            else (121, 187, 135)
        )

        draw.polygon(
            [
                (0, 390),
                (180, 250),
                (360, 395),
                (570, 235),
                (800, 390),
                (1030, 260),
                (1280, 385),
                (1280, 720),
                (0, 720),
            ],
            fill=hill_color,
        )

        # -------------------------------------------------
        # Ground
        # -------------------------------------------------

        ground_color = (
            (44, 83, 71)
            if is_night
            else (91, 168, 91)
        )

        draw.rectangle(
            (0, 430, 1280, 720),
            fill=ground_color,
        )

        # Foreground grass.
        for index in range(90):
            x = (seed + index * 97) % 1280
            y = 450 + (
                (seed // 7 + index * 53) % 250
            )

            draw.line(
                (x, y, x - 4, y - 12),
                fill=(58, 139, 73),
                width=3,
            )

        # -------------------------------------------------
        # River or forest variation
        # -------------------------------------------------

        if is_river:
            draw.polygon(
                [
                    (0, 510),
                    (260, 490),
                    (430, 550),
                    (680, 530),
                    (850, 600),
                    (1100, 580),
                    (1280, 610),
                    (1280, 720),
                    (0, 720),
                ],
                fill=(69, 172, 213),
            )

            for index in range(12):
                x = 50 + index * 98
                y = 600 + (index % 3) * 24

                draw.line(
                    (x, y, x + 48, y - 3),
                    fill=(196, 235, 245),
                    width=3,
                )

        # -------------------------------------------------
        # Trees
        # -------------------------------------------------

        tree_count = 7 if is_forest else 4

        for index in range(tree_count):
            x = 35 + (
                (seed + index * 283) % 1160
            )

            base_y = 525 + (index % 3) * 35
            trunk_width = 20 if is_forest else 15

            draw.rectangle(
                (
                    x,
                    base_y - 100,
                    x + trunk_width,
                    base_y,
                ),
                fill=(112, 72, 48),
            )

            foliage = (
                (35, 102, 76)
                if is_night
                else (
                    37 + index % 3 * 8,
                    125 + index % 4 * 7,
                    65,
                )
            )

            draw.ellipse(
                (
                    x - 45,
                    base_y - 175,
                    x + 65,
                    base_y - 70,
                ),
                fill=foliage,
                outline=(43, 104, 59),
                width=3,
            )

            draw.ellipse(
                (
                    x - 24,
                    base_y - 205,
                    x + 50,
                    base_y - 115,
                ),
                fill=foliage,
            )

        # -------------------------------------------------
        # Tamil village house
        # -------------------------------------------------

        if is_village:
            house_x = 420
            house_y = 330

            # House wall.
            draw.rectangle(
                (
                    house_x,
                    house_y + 65,
                    house_x + 330,
                    house_y + 250,
                ),
                fill=(245, 211, 157),
                outline=(111, 75, 53),
                width=5,
            )

            # Roof.
            draw.polygon(
                [
                    (house_x - 35, house_y + 70),
                    (house_x + 165, house_y - 50),
                    (house_x + 365, house_y + 70),
                ],
                fill=(160, 70, 49),
                outline=(104, 54, 43),
            )

            # Door.
            draw.rounded_rectangle(
                (
                    house_x + 125,
                    house_y + 145,
                    house_x + 205,
                    house_y + 315,
                ),
                radius=12,
                fill=(111, 67, 44),
                outline=(80, 49, 34),
                width=4,
            )

            draw.ellipse(
                (
                    house_x + 184,
                    house_y + 220,
                    house_x + 195,
                    house_y + 231,
                ),
                fill=(255, 211, 91),
            )

            # Window.
            draw.rectangle(
                (
                    house_x + 28,
                    house_y + 105,
                    house_x + 92,
                    house_y + 165,
                ),
                fill=(114, 190, 219),
                outline=(111, 75, 53),
                width=4,
            )

            draw.line(
                (
                    house_x + 60,
                    house_y + 105,
                    house_x + 60,
                    house_y + 165,
                ),
                fill=(111, 75, 53),
                width=4,
            )

            draw.line(
                (
                    house_x + 28,
                    house_y + 135,
                    house_x + 92,
                    house_y + 135,
                ),
                fill=(111, 75, 53),
                width=4,
            )

        # -------------------------------------------------
        # Cartoon grandmother
        # -------------------------------------------------

        has_grandmother = any(
            word in prompt
            for word in (
                "grandmother",
                "grandma",
                "paati",
                "elderly woman",
            )
        )

        has_grandfather = any(
            word in prompt
            for word in (
                "grandfather",
                "grandpa",
                "thatha",
                "elderly man",
            )
        )

        if has_grandmother or has_grandfather:
            self._draw_elderly_character(
                draw=draw,
                x=240,
                y=390,
                is_grandfather=has_grandfather,
            )

        # -------------------------------------------------
        # Small flowers
        # -------------------------------------------------

        flower_colors = [
            (255, 123, 151),
            (255, 224, 102),
            (239, 239, 255),
            (185, 144, 231),
        ]

        for index in range(28):
            x = (seed + index * 79) % 1270
            y = 475 + (
                (seed // 11 + index * 37) % 230
            )

            color = flower_colors[
                index % len(flower_colors)
            ]

            draw.ellipse(
                (x, y, x + 7, y + 7),
                fill=color,
            )

        # -------------------------------------------------
        # Final output
        # -------------------------------------------------

        image = image.resize(
            (asset.width, asset.height),
            Image.Resampling.LANCZOS,
        )

        output_path = (
            self.output_dir
            / f"{asset.asset_id}.png"
        )

        image.save(
            output_path,
            format="PNG",
            optimize=True,
        )

        # Verify the file can actually be decoded.
        with Image.open(output_path) as generated:
            generated.verify()

        return str(output_path)

    @staticmethod
    def _draw_elderly_character(
        draw: ImageDraw.ImageDraw,
        x: int,
        y: int,
        is_grandfather: bool = False,
    ) -> None:
        """
        Draw a simple cartoon elderly character.

        Coordinates represent the head position.
        """

        outline = (76, 53, 47)
        skin = (224, 171, 126)

        # Body / clothing.
        draw.polygon(
            [
                (x - 65, y + 85),
                (x + 65, y + 85),
                (x + 105, y + 260),
                (x - 100, y + 260),
            ],
            fill=(
                (101, 145, 93)
                if is_grandfather
                else (45, 145, 91)
            ),
            outline=outline,
        )

        # Head.
        draw.ellipse(
            (
                x - 53,
                y - 65,
                x + 53,
                y + 65,
            ),
            fill=skin,
            outline=outline,
            width=4,
        )

        # Hair.
        draw.arc(
            (
                x - 53,
                y - 75,
                x + 53,
                y + 35,
            ),
            start=180,
            end=360,
            fill=(232, 230, 220),
            width=15,
        )

        if not is_grandfather:
            # Hair bun.
            draw.ellipse(
                (
                    x + 30,
                    y - 70,
                    x + 67,
                    y - 30,
                ),
                fill=(232, 230, 220),
                outline=outline,
                width=3,
            )

        # Eyes.
        for eye_x in (x - 19, x + 19):
            draw.ellipse(
                (
                    eye_x - 5,
                    y - 5,
                    eye_x + 5,
                    y + 7,
                ),
                fill=(54, 42, 38),
            )

        # Smile.
        draw.arc(
            (
                x - 23,
                y + 5,
                x + 23,
                y + 37,
            ),
            start=5,
            end=175,
            fill=(120, 49, 44),
            width=4,
        )

        # Saree drape for grandmother.
        if not is_grandfather:
            draw.line(
                (
                    x - 45,
                    y + 100,
                    x + 45,
                    y + 205,
                ),
                fill=(236, 190, 79),
                width=12,
            )

        # Hands.
        draw.ellipse(
            (
                x - 100,
                y + 170,
                x - 65,
                y + 205,
            ),
            fill=skin,
            outline=outline,
            width=3,
        )

        draw.ellipse(
            (
                x + 65,
                y + 170,
                x + 100,
                y + 205,
            ),
            fill=skin,
            outline=outline,
            width=3,
        )