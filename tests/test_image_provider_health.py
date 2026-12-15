from app.services.image_provider_health import ImageProviderHealthService


def test_mock_provider_health(monkeypatch):
    monkeypatch.setenv("IMAGE_PROVIDER", "mock")
    monkeypatch.setenv("IMAGE_OUTPUT_DIR", "data/test-assets")

    health = ImageProviderHealthService.check()

    assert health.provider == "mock"
    assert health.configured is True
    assert health.available is True


def test_invalid_provider_health(monkeypatch):
    monkeypatch.setenv("IMAGE_PROVIDER", "invalid-provider")

    health = ImageProviderHealthService.check()

    assert health.configured is False
    assert health.available is False


def test_storybook_provider_health(monkeypatch):
    monkeypatch.setenv("IMAGE_PROVIDER", "storybook")
    monkeypatch.setenv("IMAGE_OUTPUT_DIR", "data/test-assets")

    health = ImageProviderHealthService.check()

    assert health.provider == "storybook"
    assert health.configured is True
    assert health.available is True
