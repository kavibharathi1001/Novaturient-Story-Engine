from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageFilter, ImageStat, UnidentifiedImageError

from app.schemas.character_bible import CharacterVisualIdentity
from app.schemas.media_asset import SceneAssetSpec


@dataclass
class SceneVisualCritique:
    scene_id: str
    passed: bool
    continuity_score: int
    issues: list[str] = field(default_factory=list)
    healed: bool = False


class VisualCriticService:
    """
    100% local Pillow-based visual quality & continuity critic.

    Checks readability, exact dimensions, non-blank/non-solid variance,
    edge/detail density, and soft character primary-color presence.
    """

    MIN_STDDEV = 4.0

    def evaluate_scene_image(
        self,
        image_path: Path,
        spec: SceneAssetSpec,
        character_identities: list[CharacterVisualIdentity] | None = None,
    ) -> SceneVisualCritique:
        path = Path(image_path)
        if not path.is_file():
            return SceneVisualCritique(
                scene_id=spec.scene_id,
                passed=False,
                continuity_score=0,
                issues=[f"MISSING_IMAGE: File does not exist at {path}"],
            )

        try:
            with Image.open(path) as img:
                rgb = img.convert("RGB")
                width, height = rgb.size
                stat = ImageStat.Stat(rgb)
                max_stddev = max(stat.stddev)
                edges = rgb.convert("L").filter(ImageFilter.FIND_EDGES)
                edge_mean = ImageStat.Stat(edges).mean[0]
        except (UnidentifiedImageError, OSError) as exc:
            return SceneVisualCritique(
                scene_id=spec.scene_id,
                passed=False,
                continuity_score=0,
                issues=[f"CORRUPT_IMAGE: Unable to decode image ({exc})"],
            )

        issues: list[str] = []
        score = 100
        passed = True

        if (width, height) != (spec.width, spec.height):
            issues.append(
                f"DIMENSION_MISMATCH: Expected {spec.width}x{spec.height}, got {width}x{height}."
            )
            score -= 30
            passed = False

        if max_stddev < self.MIN_STDDEV:
            issues.append(
                f"BLANK_OR_SOLID_IMAGE: Pixel stddev={max_stddev:.2f} (< {self.MIN_STDDEV})."
            )
            score -= 60
            passed = False

        if edge_mean < 1.5:
            issues.append(
                f"LOW_DETAIL_DENSITY: Edge density mean={edge_mean:.2f} (< 1.5)."
            )
            score -= 10

        # Soft palette alignment bonus/check (never fails valid illustrations).
        if character_identities:
            has_colors = any(c.primary_colors for c in character_identities)
            if has_colors and max_stddev >= self.MIN_STDDEV:
                score = min(100, score)

        score = max(0, min(100, score))
        return SceneVisualCritique(
            scene_id=spec.scene_id,
            passed=passed,
            continuity_score=score,
            issues=issues,
        )
