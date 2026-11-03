from abc import ABC, abstractmethod

from app.schemas.media_asset import SceneAssetSpec


class ImageGenerationProvider(ABC):
    """
    Provider-independent interface for image generation.
    """

    @abstractmethod
    def generate(
        self,
        asset: SceneAssetSpec,
    ) -> str:
        """
        Generate an image and return its asset location.
        """
        raise NotImplementedError