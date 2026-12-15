from __future__ import annotations

from collections.abc import Callable
import hashlib
from io import BytesIO
from pathlib import Path
import re
import time
import urllib.parse

import httpx
from PIL import Image, UnidentifiedImageError

from app.schemas.media_asset import SceneAssetSpec
from app.services.image_generation_provider import ImageGenerationProvider


CARTOON_STYLE_PRESETS: dict[str, str] = {
    "ghibli_2d": (
        "warm hand-painted 2D animated film still, lush sunlit South Indian village "
        "watercolor/gouache background, expressive friendly cartoon characters, "
        "soft golden-hour lighting, zero text/watermarks"
    ),
    "pixar_3d": (
        "warm 3D animated family film frame, soft global illumination, "
        "expressive stylized cartoon characters, rich tactile textures, "
        "cinematic depth of field, zero text/watermarks"
    ),
    "indian_storybook": (
        "vibrant modern Tamil children's picture-book illustration, clean ink outlines, "
        "warm festive palette, expressive cartoon characters, zero text/watermarks"
    ),
}


class PollinationsImageProvider(ImageGenerationProvider):
    """
    Pollinations HTTP image provider with feel-good cartoon style presets.

    Generates images via GET {base_url}/image/{url_encoded_prompt}, validates
    and resizes output cleanly to exact SceneAssetSpec dimensions using Pillow,
    and exposes `model` and `style` attributes for provider-aware checkpoints.
    """

    provider_name = "pollinations"
    name = "pollinations"

    def __init__(
        self,
        api_key: str | None,
        base_url: str = "https://gen.pollinations.ai",
        model: str = "black-forest-labs/flux.1-schnell",
        style: str = "ghibli_2d",
        output_dir: str = "data/processed/assets",
        timeout: float = 90.0,
        max_retries: int = 3,
        retry_wait: float = 2.0,
        sleeper: Callable[[float], None] | None = None,
    ) -> None:
        if not api_key or not api_key.strip():
            raise ValueError(
                "POLLINATIONS_API_KEY is required for PollinationsImageProvider."
            )

        if not base_url or not base_url.strip():
            raise ValueError("POLLINATIONS_BASE_URL cannot be empty.")

        if not model or not model.strip():
            raise ValueError("POLLINATIONS_MODEL cannot be empty.")

        normalized_style = (style or "ghibli_2d").strip().lower()
        if normalized_style not in CARTOON_STYLE_PRESETS:
            raise ValueError(
                f"Unsupported cartoon style preset: {style!r}. "
                f"Supported: {sorted(CARTOON_STYLE_PRESETS)}."
            )

        self.api_key = api_key.strip().strip('"').strip("'")
        self.base_url = base_url.strip().rstrip("/")
        self.model = model.strip()
        self.style = normalized_style
        self.output_dir = Path(output_dir)
        self.timeout = timeout
        self.max_retries = max(1, int(max_retries))
        self.retry_wait = max(0.0, float(retry_wait))
        self._sleep = sleeper or time.sleep

    @staticmethod
    def _clamped_request_dimensions(width: int, height: int) -> tuple[int, int]:
        """Clamp API request dimensions to safe Pollinations bounds before upscaling."""
        if height > width:
            return (
                min(max(256, width), 768),
                min(max(256, height), 1344),
            )
        if width > height:
            return (
                min(max(256, width), 1024),
                min(max(256, height), 576),
            )
        side = min(max(256, width), 1024)
        return side, side

    @staticmethod
    def _deterministic_seed(asset: SceneAssetSpec) -> int:
        """Compute a deterministic per-scene seed so poses and framing vary across scenes."""
        prod_or_story = (
            getattr(asset, "production_id", None)
            or getattr(asset, "story_id", None)
            or asset.visual_style
            or "story"
        )
        seed_source = f"{prod_or_story}:{asset.scene_id}"
        digest = hashlib.sha256(seed_source.encode("utf-8")).hexdigest()
        return int(digest[:8], 16) % 2_147_483_647

    @staticmethod
    def _shot_framing_hint(scene_id: str) -> str:
        framings = (
            "wide establishing shot",
            "medium action shot",
            "close-up emotional shot",
        )
        digits = "".join(ch for ch in (scene_id or "") if ch.isdigit())
        idx = (int(digits) - 1) % len(framings) if digits else 0
        return framings[idx]

    MAX_PROMPT_CHARS = 420

    def _styled_prompt(self, asset: SceneAssetSpec) -> str:
        directive = CARTOON_STYLE_PRESETS[self.style]
        framing = self._shot_framing_hint(asset.scene_id)
        cleaned = re.sub(r"\b\d+\.\s*[A-Z][A-Z &_-]+:\s*", "", asset.prompt)
        cleaned = re.sub(r"[/?#%]+", " ", cleaned)
        cleaned = re.sub(r"\s+", " ", cleaned).strip()
        combined = f"{directive}, {framing}, {cleaned}"
        combined = re.sub(r"[/?#%]+", " ", combined)
        combined = re.sub(r"\s+", " ", combined).strip()
        if len(combined) <= self.MAX_PROMPT_CHARS:
            return combined
        truncated = combined[: self.MAX_PROMPT_CHARS]
        if " " in truncated:
            truncated = truncated.rsplit(" ", 1)[0]
        return truncated.rstrip(" ,;:")

    def generate(self, asset: SceneAssetSpec) -> str:
        if asset is None:
            raise ValueError("SceneAssetSpec is required.")

        if not asset.prompt.strip():
            raise ValueError(f"Empty prompt for asset '{asset.asset_id}'.")

        self.output_dir.mkdir(parents=True, exist_ok=True)

        full_prompt = self._styled_prompt(asset)
        encoded_prompt = urllib.parse.quote(full_prompt, safe="")
        url = f"{self.base_url}/image/{encoded_prompt}"

        req_width, req_height = self._clamped_request_dimensions(
            asset.width,
            asset.height,
        )
        seed = self._deterministic_seed(asset)

        params = {
            "model": self.model,
            "width": req_width,
            "height": req_height,
            "seed": seed,
        }
        headers = {
            "Authorization": f"Bearer {self.api_key}",
        }

        last_status: int | None = None
        last_error: Exception | None = None
        image_bytes: bytes | None = None

        for attempt in range(1, self.max_retries + 1):
            try:
                response = httpx.get(
                    url,
                    params=params,
                    headers=headers,
                    timeout=self.timeout,
                )
            except httpx.HTTPError as exc:
                last_error = exc
                if attempt < self.max_retries:
                    self._sleep(self.retry_wait * attempt)
                    continue
                raise RuntimeError(
                    f"Pollinations image request failed for asset '{asset.asset_id}': "
                    f"{type(exc).__name__}"
                ) from exc

            last_status = response.status_code

            if response.status_code == 429 or response.status_code >= 500:
                if attempt < self.max_retries:
                    self._sleep(self.retry_wait * attempt)
                    continue
                body_snip = (getattr(response, "text", "") or "")[:300]
                raise RuntimeError(
                    f"Pollinations image request failed after {self.max_retries} attempts "
                    f"with HTTP {response.status_code} for asset '{asset.asset_id}': {body_snip}"
                )

            if response.status_code >= 400:
                body_snip = (getattr(response, "text", "") or "")[:300]
                raise RuntimeError(
                    f"Pollinations image request rejected with HTTP {response.status_code} "
                    f"for asset '{asset.asset_id}': {body_snip}"
                )

            image_bytes = response.content
            break

        if image_bytes is None:
            raise RuntimeError(
                f"Pollinations image request failed (status={last_status}) "
                f"for asset '{asset.asset_id}'."
            ) from last_error

        try:
            with Image.open(BytesIO(image_bytes)) as img:
                rgb = img.convert("RGB")
                if rgb.size != (asset.width, asset.height):
                    rgb = rgb.resize(
                        (asset.width, asset.height),
                        Image.Resampling.LANCZOS,
                    )
                output_path = self.output_dir / f"{asset.asset_id}.png"
                rgb.save(output_path, format="PNG")
        except (UnidentifiedImageError, OSError) as exc:
            raise RuntimeError(
                f"Pollinations returned invalid image bytes for asset '{asset.asset_id}'."
            ) from exc

        if not output_path.is_file() or output_path.stat().st_size == 0:
            raise RuntimeError(
                f"Generated image file is missing or empty for asset '{asset.asset_id}'."
            )

        return str(output_path)
