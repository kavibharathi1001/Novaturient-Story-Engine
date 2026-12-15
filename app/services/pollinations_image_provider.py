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

    MAX_PROMPT_CHARS = 480
    SHORT_STYLE_TAGS = {
        "ghibli_2d": "Ghibli 2D anime cartoon still, vibrant warm lighting",
        "pixar_3d": "Pixar 3D animated family film frame, warm soft lighting",
        "indian_storybook": "Vibrant Tamil children's storybook illustration, warm palette",
    }

    @staticmethod
    def _clean_segment(text: str) -> str:
        cleaned = re.sub(r"\b\d+\.\s*[A-Z][A-Z &_-]+:\s*", "", text)
        cleaned = re.sub(r"[/?#%]+", " ", cleaned)
        return re.sub(r"\s+", " ", cleaned).strip(" ,;:")

    @staticmethod
    def _fit_words(text: str, budget: int) -> str:
        if len(text) <= budget:
            return text
        truncated = text[:budget]
        if " " in truncated:
            truncated = truncated.rsplit(" ", 1)[0]
        return truncated.rstrip(" ,;:")

    @staticmethod
    def _extract_field(prompt: str, labels: tuple[str, ...]) -> str:
        for label in labels:
            pattern = rf"(?im){re.escape(label)}\s*:\s*([^\n.;]+)"
            match = re.search(pattern, prompt)
            if match:
                return match.group(1).strip()
        return ""

    def _styled_prompt(self, asset: SceneAssetSpec) -> str:
        style_tag = self.SHORT_STYLE_TAGS.get(self.style, self.SHORT_STYLE_TAGS["ghibli_2d"])
        framing = self._shot_framing_hint(asset.scene_id)

        camera = self._clean_segment(self._extract_field(asset.prompt, ("Camera", "Camera Direction")))
        location = self._clean_segment(self._extract_field(asset.prompt, ("Location", "Setting")))
        visual_desc = self._clean_segment(
            self._extract_field(asset.prompt, ("Visual Description", "Scene", "Visual"))
        )
        actions = self._clean_segment(
            self._extract_field(asset.prompt, ("Actions", "Character Actions"))
        )

        scene_parts = [p for p in (camera or framing, location, visual_desc, actions) if p]
        if not any((location, visual_desc, actions)):
            scene_parts.append(self._clean_segment(asset.prompt))
        scene_block = self._fit_words(", ".join(scene_parts), 220)

        char_cues = self._clean_segment(
            ", ".join(
                p
                for p in (
                    self._extract_field(asset.prompt, ("Clothing", "Appearance", "Character Identity")),
                    self._extract_field(asset.prompt, ("Primary Colors", "Colors")),
                )
                if p
            )
        )
        char_block = self._fit_words(char_cues, 160) if char_cues else ""

        ending = "no text, vertical 9:16 framing" if asset.height > asset.width else "no text"
        parts = [style_tag, scene_block]
        if char_block:
            parts.append(char_block)
        parts.append(ending)

        combined = re.sub(r"[/?#%]+", " ", ", ".join(parts))
        combined = re.sub(r"\s+", " ", combined).strip()
        return self._fit_words(combined, self.MAX_PROMPT_CHARS)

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
