from __future__ import annotations

import base64
from collections.abc import Callable
import hashlib
from io import BytesIO
from pathlib import Path
import time
from typing import Any

import httpx
from PIL import Image, ImageOps, UnidentifiedImageError

from app.schemas.media_asset import SceneAssetSpec
from app.services.image_generation_provider import ImageGenerationProvider
from app.services.pollinations_image_provider import CARTOON_STYLE_PRESETS


class NvidiaNimImageProvider(ImageGenerationProvider):
    """
    NVIDIA NIM image generation provider using `black-forest-labs/flux-3-image-klein`.

    Sends 1024x1024 JSON requests with centered cartoon framing directives,
    decodes base64 NIM artifacts, fits cleanly to SceneAssetSpec aspect ratios via
    PIL.ImageOps.fit (without stretching), and exposes model/style metadata for
    provider-aware SHA-256 checkpointing.
    """

    provider_name = "nvidia_nim"
    name = "nvidia_nim"
    DEFAULT_MODEL = "black-forest-labs/flux-3-image-klein"
    DEFAULT_URL = (
        "https://ai.api.nvidia.com/v1/genai/black-forest-labs/flux-3-image-klein"
    )
    MAX_PROMPT_CHARS = 1950

    def __init__(
        self,
        api_key: str | None,
        image_url: str = DEFAULT_URL,
        model: str = DEFAULT_MODEL,
        style: str = "ghibli_2d",
        steps: int = 30,
        cfg_scale: float = 3.5,
        output_dir: str = "data/processed/assets",
        timeout: float = 120.0,
        max_retries: int = 3,
        retry_wait: float = 2.0,
        sleeper: Callable[[float], None] | None = None,
    ) -> None:
        if not api_key or not api_key.strip():
            raise ValueError(
                "NVIDIA_API_KEY is required for NvidiaNimImageProvider."
            )

        if not image_url or not image_url.strip():
            raise ValueError("NVIDIA_NIM_IMAGE_URL cannot be empty.")

        normalized_style = (style or "ghibli_2d").strip().lower()
        if normalized_style not in CARTOON_STYLE_PRESETS:
            raise ValueError(
                f"Unsupported cartoon style preset: {style!r}. "
                f"Supported: {sorted(CARTOON_STYLE_PRESETS)}."
            )

        self.api_key = api_key.strip()
        self.image_url = image_url.strip()
        self.model = (model or self.DEFAULT_MODEL).strip()
        self.style = normalized_style
        self.steps = max(1, min(50, int(steps)))
        self.cfg_scale = float(cfg_scale)
        self.num_inference_steps = self.steps
        self.guidance_scale = self.cfg_scale
        self.output_dir = Path(output_dir)
        self.timeout = timeout
        self.max_retries = max(1, int(max_retries))
        self.retry_wait = max(0.0, float(retry_wait))
        self._sleep = sleeper or time.sleep

    @staticmethod
    def _deterministic_seed(asset: SceneAssetSpec) -> int:
        seed_context = (
            getattr(asset, "production_id", None)
            or getattr(asset, "story_id", None)
            or asset.visual_style
            or ""
        )
        seed_input = f"{asset.asset_id}:{seed_context}"
        digest = hashlib.sha256(seed_input.encode("utf-8")).hexdigest()
        return int(digest[:8], 16) % (2**31)

    def _build_prompt(self, asset: SceneAssetSpec) -> str:
        directive = CARTOON_STYLE_PRESETS[self.style]
        framing_note = (
            "centered main subject framing suitable for vertical 9:16 and "
            "widescreen 16:9 cropping, zero text/watermarks"
        )
        suffix = f", {directive}, {framing_note}"
        base = asset.prompt.strip()
        available_base = max(40, self.MAX_PROMPT_CHARS - len(suffix))
        if len(base) > available_base:
            base = base[: available_base - 3].rstrip() + "..."
        return f"{base}{suffix}"[: self.MAX_PROMPT_CHARS]

    @staticmethod
    def _extract_image_bytes(payload: Any, asset_id: str) -> bytes:
        if not isinstance(payload, dict):
            raise RuntimeError(
                f"NVIDIA NIM returned non-object JSON payload for asset '{asset_id}'."
            )

        b64_value: str | None = None

        artifacts = payload.get("artifacts")
        if isinstance(artifacts, list) and artifacts:
            first = artifacts[0]
            if isinstance(first, dict):
                b64_value = first.get("base64") or first.get("b64_json")

        if not b64_value:
            data = payload.get("data")
            if isinstance(data, list) and data:
                first = data[0]
                if isinstance(first, dict):
                    b64_value = first.get("b64_json") or first.get("base64")

        if not b64_value:
            b64_value = payload.get("image") or payload.get("base64") or payload.get("b64_json")

        if not isinstance(b64_value, str) or not b64_value.strip():
            raise RuntimeError(
                f"NVIDIA NIM response did not contain base64 image data for asset '{asset_id}'."
            )

        cleaned = b64_value.strip()
        if cleaned.startswith("data:") and "," in cleaned:
            cleaned = cleaned.split(",", 1)[1]

        try:
            return base64.b64decode(cleaned)
        except Exception as exc:
            raise RuntimeError(
                f"NVIDIA NIM returned invalid base64 image data for asset '{asset_id}'."
            ) from exc

    def generate(self, asset: SceneAssetSpec) -> str:
        if asset is None:
            raise ValueError("SceneAssetSpec is required.")

        if not asset.prompt.strip():
            raise ValueError(f"Empty prompt for asset '{asset.asset_id}'.")

        self.output_dir.mkdir(parents=True, exist_ok=True)

        payload = {
            "prompt": self._build_prompt(asset),
            "width": 1024,
            "height": 1024,
            "seed": self._deterministic_seed(asset),
            "steps": self.steps,
            "cfg_scale": self.cfg_scale,
            "samples": 1,
        }
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Accept": "application/json",
            "Content-Type": "application/json",
        }

        response_payload: Any = None
        last_status: int | None = None
        last_error: Exception | None = None

        for attempt in range(1, self.max_retries + 1):
            try:
                response = httpx.post(
                    self.image_url,
                    json=payload,
                    headers=headers,
                    timeout=self.timeout,
                )
            except httpx.HTTPError as exc:
                last_error = exc
                if attempt < self.max_retries:
                    self._sleep(self.retry_wait * attempt)
                    continue
                raise RuntimeError(
                    f"NVIDIA NIM image request failed for asset '{asset.asset_id}': "
                    f"{type(exc).__name__}"
                ) from exc

            last_status = response.status_code

            if response.status_code == 429 or response.status_code >= 500:
                if attempt < self.max_retries:
                    self._sleep(self.retry_wait * attempt)
                    continue
                raise RuntimeError(
                    f"NVIDIA NIM image request failed after {self.max_retries} attempts "
                    f"with HTTP {response.status_code} for asset '{asset.asset_id}'."
                )

            if response.status_code >= 400:
                raise RuntimeError(
                    f"NVIDIA NIM image request rejected with HTTP {response.status_code} "
                    f"for asset '{asset.asset_id}'."
                )

            response_payload = response.json()
            break

        if response_payload is None:
            raise RuntimeError(
                f"NVIDIA NIM image request failed (status={last_status}) "
                f"for asset '{asset.asset_id}'."
            ) from last_error

        image_bytes = self._extract_image_bytes(response_payload, asset.asset_id)

        try:
            with Image.open(BytesIO(image_bytes)) as img:
                rgb = img.convert("RGB")
                fitted = ImageOps.fit(
                    rgb,
                    (asset.width, asset.height),
                    method=Image.Resampling.LANCZOS,
                    centering=(0.5, 0.45),
                )
                output_path = self.output_dir / f"{asset.asset_id}.png"
                fitted.save(output_path, format="PNG")
        except (UnidentifiedImageError, OSError) as exc:
            raise RuntimeError(
                f"NVIDIA NIM returned invalid image bytes for asset '{asset.asset_id}'."
            ) from exc

        if not output_path.is_file() or output_path.stat().st_size == 0:
            raise RuntimeError(
                f"Generated image file is missing or empty for asset '{asset.asset_id}'."
            )

        return str(output_path)
