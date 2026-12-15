from app.schemas.asset_manifest import AssetManifest, AssetManifestEntry
from app.schemas.audio_asset import AudioManifest, AudioManifestEntry
from app.schemas.character_bible import (
    CharacterBibleSchema,
    CharacterVisualIdentity,
)
from app.schemas.production_story import ProductionScene, ProductionStory
from app.schemas.video_manifest import VideoManifest, VideoSceneManifestEntry
from app.services.production_qa_service import ProductionQAService
from app.services.production_repository import ProductionRecord


def _long_narration() -> str:
    return (
        "அழகான தமிழ் கிராமத்தில் அன்பான பாட்டி தன் வீட்டின் முன்பிருந்த பசுமையான தோட்டத்தில் செடிகளுக்குத் தண்ணீர் ஊற்றினார். "
        "வண்ணமயமான மலர்கள் காலைக் காற்றில் மென்மையாக அசைந்தன மற்றும் மரக்கிளைகளில் பறவைகள் இனிமையாகப் பாடின. "
        "தாகத்தால் வாடிய ஒரு சிறிய பறவையைப் பாட்டி அன்போடு கவனித்தார். "
        "உடனே ஒரு சிறிய பாத்திரத்தில் குளிர்ந்த தண்ணீர் ஊற்றி அதன் அருகில் கனிவுடன் வைத்தார். "
        "தண்ணீர் குடித்த பறவை மகிழ்ச்சியுடன் சிறகுகளை விரித்து வானில் பறந்தது. "
        "கிராமத்துக் குழந்தைகளும் இதைக் கண்டு மகிழ்ச்சியுடன் பறவைகளுக்கு உதவத் தொடங்கினார்கள்."
    )


def _make_record(scene_count: int = 16, short_scene_ids: set[str] | None = None) -> ProductionRecord:
    short_ids = short_scene_ids or set()
    scenes = []
    image_entries = []
    audio_entries = []
    video_entries = []

    for i in range(1, scene_count + 1):
        sid = f"scene_{i:03d}"
        narration = "குறுகிய வரி." if sid in short_ids else _long_narration()
        scenes.append(
            ProductionScene(
                scene_id=sid,
                order=i,
                duration_seconds=30,
                title=f"காட்சி {i}",
                purpose="Beat",
                narration=narration,
                dialogue=[],
                characters=["paati"],
                location="Village",
                character_actions=["walks"],
                character_expressions=["happy"],
                camera_direction="wide shot",
                visual_description="Paati in village garden.",
                transition="fade",
                music_mood="gentle",
                sound_effects=[],
            )
        )
        image_entries.append(
            AssetManifestEntry(
                asset_id=f"asset_{sid}",
                story_id="story_qa",
                scene_id=sid,
                asset_type="image",
                status="completed",
                provider="StorybookImageProvider",
                prompt="prompt",
                file_path=f"{sid}.png",
                width=1920,
                height=1080,
                aspect_ratio="16:9",
                character_ids=["paati"],
                consistency_version="v1",
            )
        )
        audio_entries.append(
            AudioManifestEntry(
                asset_id=f"{sid}_narration",
                story_id="story_qa",
                production_id="production_story_qa",
                scene_id=sid,
                audio_type="narration",
                status="generated",
                provider="piper",
                text=narration,
                duration_seconds=26.0,
                file_path=f"{sid}.wav",
            )
        )
        video_entries.append(
            VideoSceneManifestEntry(
                scene_id=sid,
                order=i,
                status="generated",
                image_path=f"{sid}.png",
                audio_path=f"{sid}.wav",
                video_path=f"{sid}.mp4",
                duration_seconds=26.0,
                width=1920,
                height=1080,
                fps=24,
            )
        )

    production = ProductionStory(
        production_id="production_story_qa",
        title="QA Story",
        tamil_title="தர சோதனை",
        target_duration_minutes=8,
        language="ta",
        characters=["paati"],
        scenes=scenes,
        global_visual_style="2D",
        narration_style="Warm",
        music_style="Gentle",
    )

    bible = CharacterBibleSchema(
        story_id="story_qa",
        characters=[
            CharacterVisualIdentity(
                character_id="paati",
                canonical_name="Paati",
                tamil_name="பாட்டி",
                species="human",
                age_description="elderly",
                body_description="elderly woman",
                face_description="kind",
                hair_description="silver bun",
                skin_or_body_color="brown",
                eye_description="brown",
                clothing_description="green saree",
                primary_colors=["green"],
                accessories=[],
                personality_visual_cues=["warm"],
                expression_range=["happy"],
                distinctive_features=["bun"],
                visual_prompt_anchor="paati | green saree",
            )
        ],
    )

    return ProductionRecord(
        production_id="production_story_qa",
        story_id="story_qa",
        production=production,
        character_bible=bible,
        image_manifest=AssetManifest(
            story_id="story_qa",
            production_id="production_story_qa",
            assets=image_entries,
        ),
        audio_manifest=AudioManifest(
            story_id="story_qa",
            production_id="production_story_qa",
            assets=audio_entries,
        ),
        video_manifest=VideoManifest(
            story_id="story_qa",
            production_id="production_story_qa",
            status="completed",
            scenes=video_entries,
            final_video_path="final.mp4",
            total_duration_seconds=float(scene_count * 26),
        ),
        status="video_ready",
        created_at="2026-12-08T00:00:00Z",
        updated_at="2026-12-08T00:00:00Z",
    )


def test_qa_service_scores_healthy_production_as_pass():
    record = _make_record(scene_count=16)
    report = ProductionQAService().evaluate(record)

    assert report.status == "PASS"
    assert report.quality_score == 100
    assert report.issues == []
    assert report.recommended_repairs == []
    assert report.screenplay_metrics["scene_count_valid"] is True
    assert report.screenplay_metrics["duration_valid"] is True
    assert report.visual_metrics["completed_image_count"] == 16
    assert report.audio_metrics["narration_generated_count"] == 16
    assert report.video_metrics["has_final_video"] is True


def test_qa_service_flags_short_narration_and_missing_assets():
    record = _make_record(scene_count=10, short_scene_ids={"scene_002", "scene_005"})
    record.image_manifest.assets[0].status = "failed"
    record.video_manifest = None

    report = ProductionQAService().evaluate(record)

    assert report.status == "FAIL"
    assert report.quality_score < 60
    assert any("scene_002" in issue for issue in report.issues)
    assert any("scene_005" in issue for issue in report.issues)
    assert any("SCENE_COUNT_OUT_OF_RANGE" in issue for issue in report.issues)
    assert any("FAILED_IMAGES" in issue for issue in report.issues)
    assert any("scene_002" in r for r in report.recommended_repairs)
