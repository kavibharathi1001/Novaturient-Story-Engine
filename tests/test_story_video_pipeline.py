from app.orchestrator.story_video_pipeline import StoryVideoPipeline


class FakeMediaPipeline:
    def process(self, story, production):
        return None


class FakeAudioProvider:
    name = "fake"

    def generate(self, asset):
        raise NotImplementedError(
            "Audio generation is not part of this construction test."
        )


def test_story_video_pipeline_can_be_created():
    pipeline = StoryVideoPipeline(
        media_pipeline=FakeMediaPipeline(),
        audio_provider=FakeAudioProvider(),
    )

    assert pipeline is not None
    assert pipeline.media_pipeline is not None
    assert pipeline.audio_pipeline is not None
    assert pipeline.video_pipeline is not None
    assert pipeline.audio_asset_builder is not None
    assert pipeline.audio_manifest_builder is not None


def test_story_id_normalization():
    pipeline = StoryVideoPipeline(
        media_pipeline=FakeMediaPipeline(),
        audio_provider=FakeAudioProvider(),
    )

    class Production:
        production_id = "production_test_story"

    assert pipeline._story_id(Production()) == "test_story"


def test_story_id_without_prefix():
    pipeline = StoryVideoPipeline(
        media_pipeline=FakeMediaPipeline(),
        audio_provider=FakeAudioProvider(),
    )

    class Production:
        production_id = "test_story"

    assert pipeline._story_id(Production()) == "test_story"


def test_short_video_duration_guard_accepts_67_2s_while_standard_keeps_0_85(tmp_path):
    import wave
    from types import SimpleNamespace
    from unittest.mock import Mock

    from app.schemas.audio_asset import AudioAssetSpec

    img_file = tmp_path / "img.png"
    img_file.write_bytes(b"png")
    wav_file = tmp_path / "narration.wav"
    with wave.open(str(wav_file), "wb") as wav_fp:
        wav_fp.setnchannels(1)
        wav_fp.setsampwidth(2)
        wav_fp.setframerate(8000)
        wav_fp.writeframes(b"\x00\x00" * (8000 * 15))
    mp4_file = tmp_path / "final.mp4"
    mp4_file.write_bytes(b"mp4")

    def run_with_durations(scene_count: int, scene_duration: int, final_duration: float, story_format: str):
        scenes = [
            SimpleNamespace(scene_id=f"scene_{i:03d}", order=i, duration_seconds=scene_duration)
            for i in range(1, scene_count + 1)
        ]
        production = SimpleNamespace(
            production_id="production_dur_test",
            scenes=scenes,
        )
        media_pipeline = Mock()
        media_pipeline.process.return_value = SimpleNamespace(
            success=True,
            manifest=SimpleNamespace(
                assets=[
                    SimpleNamespace(
                        scene_id=s.scene_id,
                        status="generated",
                        file_path=str(img_file),
                    )
                    for s in scenes
                ]
            ),
            errors=[],
            character_bible=None,
        )
        audio_builder = Mock()
        audio_builder.build.return_value = [
            AudioAssetSpec(
                asset_id=f"{s.scene_id}_narration",
                story_id="dur_test",
                production_id="production_dur_test",
                scene_id=s.scene_id,
                audio_type="narration",
                text="தமிழ் கதை வரி.",
                language="ta",
                duration_seconds=float(scene_duration),
            )
            for s in scenes
        ]
        audio_provider = Mock()
        audio_provider.name = "mock"
        audio_provider.provider_name = "mock"
        audio_provider.model_path = None
        audio_provider.generate.return_value = str(wav_file)

        checkpoint = Mock()
        checkpoint.load_asset.return_value = None
        checkpoint.validate_asset_file.return_value = True

        video_pipeline = Mock()
        video_pipeline.process.return_value = SimpleNamespace(
            status="completed",
            final_video_path=str(mp4_file),
            total_duration_seconds=final_duration,
        )

        pipeline = StoryVideoPipeline(
            media_pipeline=media_pipeline,
            audio_provider=audio_provider,
            video_pipeline=video_pipeline,
            audio_asset_builder=audio_builder,
            audio_checkpoint_service=checkpoint,
            story_format=story_format,
        )
        return pipeline.process(story=SimpleNamespace(), production=production)

    # 90s short screenplay with 67.2s final MP4 (>= max(45.0, 90 * 0.65) = 58.5s) succeeds.
    short_ok = run_with_durations(6, 15, 67.2, "short")
    assert short_ok.success is True, short_ok.errors

    # 420s standard screenplay with 350.0s final MP4 (< 420 * 0.85 = 357.0s) is rejected.
    standard_too_short = run_with_durations(20, 21, 350.0, "standard")
    assert standard_too_short.success is False
    assert "Final MP4 is too short" in standard_too_short.errors[0]