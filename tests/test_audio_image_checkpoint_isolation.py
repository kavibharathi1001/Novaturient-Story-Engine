from app.services.asset_checkpoint_service import AssetCheckpointService


def test_audio_and_image_checkpoints_use_separate_directories(tmp_path):
    image_service = AssetCheckpointService(
        root_dir=tmp_path / "assets"
    )

    audio_service = AssetCheckpointService(
        root_dir=tmp_path / "audio_assets"
    )

    assert image_service.root_dir != audio_service.root_dir

    assert image_service.root_dir.name == "assets"
    assert audio_service.root_dir.name == "audio_assets"