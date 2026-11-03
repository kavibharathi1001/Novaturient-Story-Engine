from pathlib import Path

from huggingface_hub import InferenceClient

from app.schemas.media_asset import SceneAssetSpec
from app.services.image_generation_provider import (
    ImageGenerationProvider,
)


class HuggingFaceImageGenerationProvider(
    ImageGenerationProvider
):
    """
    Hugging Face hosted text-to-image provider.

    The provider converts SceneAssetSpec into a text-to-image
    request and stores the returned image locally.

    This implementation does not change the rest of the
    Kadhai Koodu media pipeline.
    """

    def __init__(
        self,
        api_key: str,
        model: str = "black-forest-labs/FLUX.1-schnell",
        output_dir: str = "data/processed/assets",
        provider: str = "auto",
        num_inference_steps: int | None = None,
        guidance_scale: float | None = None,
    ):
        if not api_key or not api_key.strip():
            raise ValueError(
                "Hugging Face API key is required."
            )

        if not model or not model.strip():
            raise ValueError(
                "Hugging Face model is required."
            )

        self.api_key = api_key.strip()
        self.model = model.strip()
        self.output_dir = Path(output_dir)
        self.provider = provider

        self.num_inference_steps = (
            num_inference_steps
        )

        self.guidance_scale = guidance_scale

        self.client = InferenceClient(
            provider=self.provider,
            api_key=self.api_key,
        )

    def generate(
        self,
        asset: SceneAssetSpec,
    ) -> str:

        if asset is None:
            raise ValueError(
                "SceneAssetSpec is required."
            )

        if not asset.prompt.strip():
            raise ValueError(
                f"Empty prompt for asset "
                f"'{asset.asset_id}'."
            )

        self.output_dir.mkdir(
            parents=True,
            exist_ok=True,
        )

        image = self.client.text_to_image(
            prompt=asset.prompt,
            model=self.model,
            negative_prompt=asset.negative_prompt,
            width=asset.width,
            height=asset.height,
            num_inference_steps=(
                self.num_inference_steps
            ),
            guidance_scale=(
                self.guidance_scale
            ),
        )

        output_path = (
            self.output_dir
            / f"{asset.asset_id}.png"
        )

        image.save(output_path)

        if not output_path.exists():
            raise RuntimeError(
                f"Image provider completed generation "
                f"but output file was not created for "
                f"asset '{asset.asset_id}'."
            )

        if output_path.stat().st_size == 0:
            raise RuntimeError(
                f"Generated image is empty for "
                f"asset '{asset.asset_id}'."
            )

        return str(output_path)