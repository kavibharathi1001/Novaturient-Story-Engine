from app.services.image_generation_provider import (
    ImageGenerationProvider,
)
from app.services.mock_image_provider import (
    MockImageGenerationProvider,
)


def test_image_provider_interface_exists():
    assert ImageGenerationProvider is not None


def test_mock_provider_exists():
    provider = MockImageGenerationProvider()

    assert provider is not None
    assert callable(provider.generate)


def test_mock_provider_is_provider():
    provider = MockImageGenerationProvider()

    assert isinstance(
        provider,
        ImageGenerationProvider,
    )
