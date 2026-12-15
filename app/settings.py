from dataclasses import dataclass
from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    Central application configuration.

    Environment variables are loaded from .env.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --------------------------------------------------
    # Application
    # --------------------------------------------------

    app_env: str = "development"

    # --------------------------------------------------
    # Database
    # --------------------------------------------------

    database_url: str = (
        "sqlite:///./data/kadhai_koodu.db"
    )

    # --------------------------------------------------
    # LLM
    # --------------------------------------------------

    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-20b"

    # --------------------------------------------------
    # Image generation
    # --------------------------------------------------

    image_provider: str = "mock"

    image_output_dir: str = (
        "data/temp/api_assets"
    )

    # --------------------------------------------------
    # Hugging Face
    # --------------------------------------------------

    hf_token: str = ""

    hf_image_model: str = (
        "black-forest-labs/FLUX.1-schnell"
    )

    hf_image_provider: str = "auto"

    # --------------------------------------------------
    # Pollinations & Cartoon Style
    # --------------------------------------------------

    pollinations_api_key: str | None = None
    pollinations_base_url: str = "https://gen.pollinations.ai"
    pollinations_model: str = "black-forest-labs/flux.1-schnell"
    cartoon_style_preset: Literal["pixar_3d", "ghibli_2d", "indian_storybook"] = "ghibli_2d"

    # --------------------------------------------------
    # NVIDIA NIM Image Generation
    # --------------------------------------------------

    nvidia_api_key: str | None = None
    nvidia_nim_api_key: str | None = None
    nvidia_nim_enabled: bool = False
    nvidia_nim_image_url: str = (
        "https://ai.api.nvidia.com/v1/genai/black-forest-labs/flux-3-image-klein"
    )
    nvidia_nim_steps: int = 30
    nvidia_nim_cfg_scale: float = 3.5

    # --------------------------------------------------
    # Groq proactive TPM pacer
    # --------------------------------------------------

    groq_tpm_budget: int = 0
    groq_tpm_window_seconds: float = 60.0
    groq_tpm_soft_limit_ratio: float = 0.90

    # --------------------------------------------------
    # Video animation
    # --------------------------------------------------

    animation_provider: Literal["static", "ffmpeg_motion", "colab_wan"] = "static"
    colab_wan_url: str | None = None
    colab_wan_api_key: str | None = None
    colab_wan_queue_dir: str | None = None

    # --------------------------------------------------
    # Video transitions & audio mixing
    # --------------------------------------------------

    video_transition_style: Literal["cut", "xfade"] = "cut"
    video_transition_duration: float = 0.5
    background_music_dir: str | None = None
    background_music_volume: float = 0.14

    # --------------------------------------------------
    # Story format preset
    # --------------------------------------------------

    story_format: Literal["standard", "short"] = "standard"
    short_aspect_ratio: Literal["9:16", "16:9"] = "9:16"


@dataclass(frozen=True)
class StoryFormatProfile:
    name: Literal["standard", "short"]
    min_scenes: int
    max_scenes: int
    target_scenes: int
    min_duration: int
    max_duration: int
    target_duration: int
    target_minutes: int
    scene_duration_min: int
    scene_duration_max: int
    scene_duration_guidance: str
    width: int
    height: int
    aspect_ratio: Literal["16:9", "9:16"]


def get_story_format_profile(
    story_format: str | None = None,
    *,
    short_aspect_ratio: str | None = None,
) -> StoryFormatProfile:
    """Return bounded scene, duration, and resolution settings for a story preset."""
    normalized = (
        story_format.strip().lower()
        if story_format is not None
        else Settings().story_format
    )
    if normalized == "standard":
        return StoryFormatProfile(
            name="standard",
            min_scenes=16,
            max_scenes=20,
            target_scenes=18,
            min_duration=420,
            max_duration=540,
            target_duration=500,
            target_minutes=8,
            scene_duration_min=20,
            scene_duration_max=40,
            scene_duration_guidance="most scenes 25-35 seconds",
            width=1920,
            height=1080,
            aspect_ratio="16:9",
        )
    if normalized == "short":
        ratio = (
            short_aspect_ratio.strip()
            if short_aspect_ratio is not None
            else Settings().short_aspect_ratio
        )
        if ratio == "16:9":
            width, height, aspect = 1920, 1080, "16:9"
        else:
            width, height, aspect = 1080, 1920, "9:16"
        return StoryFormatProfile(
            name="short",
            min_scenes=5,
            max_scenes=8,
            target_scenes=6,
            min_duration=60,
            max_duration=120,
            target_duration=90,
            target_minutes=2,
            scene_duration_min=10,
            scene_duration_max=24,
            scene_duration_guidance="most scenes 12-20 seconds",
            width=width,
            height=height,
            aspect_ratio=aspect,
        )
    raise ValueError(f"Unsupported story_format: {story_format!r}")


@lru_cache
def get_settings() -> Settings:
    """
    Return the cached application settings instance.
    """

    return Settings()