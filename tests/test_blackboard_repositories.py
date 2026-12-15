import app.services.database as database
from app.schemas.asset_manifest import AssetManifest, AssetManifestEntry
from app.schemas.audio_asset import AudioManifest, AudioManifestEntry
from app.schemas.character_bible import (
    CharacterBibleSchema,
    CharacterVisualIdentity,
)
from app.schemas.production_story import ProductionScene, ProductionStory
from app.schemas.video_manifest import VideoManifest, VideoSceneManifestEntry
from app.services.job_repository import JobRepository
from app.services.production_repository import ProductionRepository


def make_production(production_id: str = "production_story_bb_001") -> ProductionStory:
    scenes = [
        ProductionScene(
            scene_id=f"scene_{i:03d}",
            order=i,
            duration_seconds=30,
            title=f"காட்சி {i}",
            purpose="Story beat",
            narration="முத்து மகிழ்ச்சியாகத் தோட்டத்தில் நடந்தான்.",
            dialogue=[],
            characters=["C1"],
            location="Tamil village",
            character_actions=["walks"],
            character_expressions=["happy"],
            camera_direction="medium shot",
            visual_description="Village morning scene.",
            transition="fade",
            music_mood="gentle",
            sound_effects=[],
        )
        for i in range(1, 4)
    ]
    return ProductionStory(
        production_id=production_id,
        title="Blackboard Story",
        tamil_title="கருப்பலகை கதை",
        target_duration_minutes=2,
        language="ta",
        characters=["C1"],
        scenes=scenes,
        global_visual_style="2D cartoon",
        narration_style="Warm Tamil",
        music_style="Gentle",
    )


def test_production_repository_round_trip_and_update_scene(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "blackboard.db")

    repo = ProductionRepository()
    production = make_production()

    bible = CharacterBibleSchema(
        story_id="story_bb_001",
        characters=[
            CharacterVisualIdentity(
                character_id="C1",
                canonical_name="Muthu",
                tamil_name="முத்து",
                species="human",
                age_description="8-year-old boy",
                body_description="small boy",
                face_description="round face",
                hair_description="short black hair",
                skin_or_body_color="brown",
                eye_description="brown eyes",
                clothing_description="yellow shirt",
                primary_colors=["yellow"],
                accessories=[],
                personality_visual_cues=["cheerful"],
                expression_range=["happy"],
                distinctive_features=["smile"],
                visual_prompt_anchor="C1 | Muthu",
            )
        ],
    )
    image_manifest = AssetManifest(
        story_id="story_bb_001",
        production_id=production.production_id,
        assets=[
            AssetManifestEntry(
                asset_id="asset_scene_001",
                story_id="story_bb_001",
                scene_id="scene_001",
                asset_type="image",
                status="completed",
                provider="StorybookImageProvider",
                prompt="Village scene",
                file_path="scene_001.png",
                width=1920,
                height=1080,
                aspect_ratio="16:9",
                character_ids=["C1"],
                consistency_version="v1",
            )
        ],
    )
    audio_manifest = AudioManifest(
        story_id="story_bb_001",
        production_id=production.production_id,
        assets=[
            AudioManifestEntry(
                asset_id="scene_001_narration",
                story_id="story_bb_001",
                production_id=production.production_id,
                scene_id="scene_001",
                audio_type="narration",
                status="generated",
                provider="piper",
                text="வணக்கம்",
                duration_seconds=3.2,
                file_path="scene_001.wav",
            )
        ],
    )
    video_manifest = VideoManifest(
        story_id="story_bb_001",
        production_id=production.production_id,
        status="completed",
        scenes=[
            VideoSceneManifestEntry(
                scene_id="scene_001",
                order=1,
                status="generated",
                image_path="scene_001.png",
                audio_path="scene_001.wav",
                video_path="scene_001.mp4",
                duration_seconds=3.2,
                width=1920,
                height=1080,
                fps=24,
            )
        ],
        final_video_path="final.mp4",
        total_duration_seconds=3.2,
    )

    repo.save(
        production=production,
        story_id="story_bb_001",
        character_bible=bible,
        image_manifest=image_manifest,
        status="media_ready",
    )
    # Subsequent save with only audio & video manifests preserves existing bible/images.
    repo.save(
        production=production,
        audio_manifest=audio_manifest,
        video_manifest=video_manifest,
        status="video_ready",
    )

    loaded = repo.get_by_id(production.production_id)
    assert loaded is not None
    assert loaded.story_id == "story_bb_001"
    assert loaded.status == "video_ready"
    assert loaded.character_bible is not None
    assert loaded.character_bible.characters[0].character_id == "C1"
    assert loaded.image_manifest is not None
    assert loaded.audio_manifest is not None
    assert loaded.video_manifest is not None
    assert loaded.video_manifest.final_video_path == "final.mp4"

    listed = repo.list_by_story_id("story_bb_001")
    assert len(listed) == 1

    edited_scene = production.scenes[1].model_copy(
        update={"title": "புதிய தலைப்பு", "duration_seconds": 35}
    )
    updated = repo.update_scene(production.production_id, edited_scene)
    assert updated is not None
    assert updated.production.scenes[1].title == "புதிய தலைப்பு"
    assert updated.production.scenes[1].duration_seconds == 35
    # Existing manifests are still intact after scene edit.
    assert updated.image_manifest is not None


def test_job_repository_create_append_event_and_update_status(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "jobs.db")

    repo = JobRepository()
    created = repo.create(job_id="job_abc123", target_stage="media")
    assert created.status == "queued"
    assert created.progress_percent == 0
    assert created.events == []

    repo.append_event(
        "job_abc123",
        "skeleton_planned",
        {"scene_count": 18},
        current_stage="screenplay",
        progress_percent=40,
        story_id="story_001",
        production_id="production_story_001",
    )
    repo.update_status(
        "job_abc123",
        status="completed",
        current_stage="completed",
        progress_percent=100,
    )

    loaded = repo.get("job_abc123")
    assert loaded is not None
    assert loaded.status == "completed"
    assert loaded.progress_percent == 100
    assert loaded.story_id == "story_001"
    assert loaded.production_id == "production_story_001"
    assert len(loaded.events) == 1
    assert loaded.events[0]["event"] == "skeleton_planned"
    assert loaded.events[0]["data"]["scene_count"] == 18
