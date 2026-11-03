from functools import lru_cache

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


@lru_cache
def get_settings() -> Settings:
    """
    Return the cached application settings instance.
    """

    return Settings()