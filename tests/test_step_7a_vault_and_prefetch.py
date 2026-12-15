from pathlib import Path
import wave

from PIL import Image

from app.agents.character_bible_agent import CharacterBibleAgent
from app.orchestrator.audio_asset_pipeline import AudioAssetPipeline
from app.orchestrator.media_asset_pipeline import MediaAssetPipeline
from app.schemas.character_bible import CharacterVisualIdentity
from app.schemas.production_story import ProductionScene, ProductionStory
from app.services.asset_checkpoint_service import AssetCheckpointService
from app.services.audio_asset_builder import AudioAssetBuilder
from app.services.character_vault_repository import CharacterVaultRepository
import app.services.database as database
from app.services.image_generation_provider import ImageGenerationProvider
from app.services.scene_asset_builder import SceneAssetBuilder
from app.services.scene_prompt_builder import ScenePromptBuilder
from app.services.speculative_prefetch import SpeculativeMediaPrefetcher
from tests.test_screenplay_planner import build_sample_canonical_story


def test_character_vault_repository_crud_and_bible_pinning(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "vault.db")
    repo = CharacterVaultRepository()

    pinned = CharacterVisualIdentity(
        character_id="old_paati_id",
        canonical_name="Grandmother",
        tamil_name="பாட்டி",
        species="human",
        age_description="elderly",
        body_description="slender elderly build",
        face_description="warm expressive face",
        skin_or_body_color="warm brown",
        eye_description="kind dark eyes",
        hair_description="silver bun with jasmine",
        clothing_description="emerald silk saree",
        primary_colors=["emerald", "gold"],
        accessories=["round glasses"],
        personality_visual_cues=["gentle smile"],
        expression_range=["happy", "kind"],
        distinctive_features=["jasmine garland in silver hair"],
        visual_prompt_anchor="PINNED_ANCHOR_GRANDMOTHER_EMERALD_SAREE_JASMINE",
    )

    saved = repo.save_character(pinned, voice_id="ta-IN-PallaviNeural")
    assert saved.vault_id.startswith("vault_")
    assert saved.voice_id == "ta-IN-PallaviNeural"

    listed = repo.list_characters()
    assert len(listed) == 1
    assert repo.get_by_id(saved.vault_id) is not None
    assert repo.find_by_name("grandmother") is not None
    assert repo.find_by_name("பாட்டி") is not None

    # Build CharacterBible for a new story using pinned identity.
    story = build_sample_canonical_story()
    bible = CharacterBibleAgent().build(
        story,
        pinned_vault_identities=[saved.identity],
    )
    paati_identity = next(c for c in bible.characters if c.character_id == "paati")
    assert paati_identity.visual_prompt_anchor == "PINNED_ANCHOR_GRANDMOTHER_EMERALD_SAREE_JASMINE"

    assert repo.delete_character(saved.vault_id) is True
    assert repo.delete_character(saved.vault_id) is False
    assert repo.get_by_id(saved.vault_id) is None


def test_speculative_prefetch_hits_sha256_checkpoints_with_zero_duplicate_calls(tmp_path):
    story = build_sample_canonical_story()
    bible = CharacterBibleAgent().build(story)

    class CountingImageProvider(ImageGenerationProvider):
        name = "counting_img"

        def __init__(self, out_dir: Path) -> None:
            self.out_dir = out_dir
            self.out_dir.mkdir(parents=True, exist_ok=True)
            self.calls: list[str] = []

        def generate(self, asset) -> str:
            self.calls.append(asset.asset_id)
            p = self.out_dir / f"{asset.asset_id}.png"
            Image.new("RGB", (64, 64), color=(240, 200, 150)).save(p, format="PNG")
            return str(p)

    class CountingAudioProvider:
        name = "counting_audio"

        def __init__(self, out_dir: Path) -> None:
            self.out_dir = out_dir
            self.out_dir.mkdir(parents=True, exist_ok=True)
            self.calls: list[str] = []

        def generate(self, asset) -> str:
            self.calls.append(asset.asset_id)
            p = self.out_dir / f"{asset.asset_id}.wav"
            with wave.open(str(p), "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(8000)
                wf.writeframes(b"\x00\x00" * 8000)
            return str(p)

    img_provider = CountingImageProvider(tmp_path / "img_out")
    aud_provider = CountingAudioProvider(tmp_path / "aud_out")
    img_ckpt = AssetCheckpointService(root_dir=tmp_path / "img_ckpt")
    aud_ckpt = AssetCheckpointService(root_dir=tmp_path / "aud_ckpt")

    ready_events = []
    production_id = f"production_{story.metadata.story_id}"

    prefetcher = SpeculativeMediaPrefetcher(
        story=story,
        character_bible=bible,
        global_visual_style="2D Tamil storybook",
        story_format="short",
        production_id=production_id,
        image_provider=img_provider,
        audio_provider=aud_provider,
        image_checkpoint_service=img_ckpt,
        audio_checkpoint_service=aud_ckpt,
        on_scene_ready=ready_events.append,
        max_workers=2,
    )

    scene = ProductionScene(
        scene_id="scene_001",
        order=1,
        duration_seconds=15,
        title="காட்சி 1",
        purpose="Opening beat",
        narration="அழகான தமிழ் கிராமத்தில் பாட்டி செடிகளுக்குத் தண்ணீர் ஊற்றினார்.",
        dialogue=[],
        characters=["paati"],
        location="Village garden",
        character_actions=["Paati waters plants"],
        character_expressions=["happy"],
        camera_direction="Medium shot",
        visual_description="Paati in sunlit garden.",
        transition="fade",
        music_mood="gentle",
        sound_effects=[],
    )

    prefetcher.submit_scenes([scene.model_dump(mode="json")])
    prefetcher.shutdown(wait=True)

    assert len(ready_events) == 1
    assert ready_events[0] == {
        "scene_id": "scene_001",
        "has_image": True,
        "has_audio": True,
    }
    assert img_provider.calls == ["asset_scene_001"]
    assert aud_provider.calls == ["scene_001_narration"]

    # Subsequent MediaAssetPipeline & AudioAssetPipeline runs hit SHA-256 checkpoints with 0 calls.
    prod = ProductionStory(
        production_id=production_id,
        title=story.metadata.title,
        tamil_title=story.metadata.tamil_title or story.metadata.title,
        target_duration_minutes=1,
        language="ta",
        characters=["paati"],
        scenes=[scene],
        global_visual_style="2D Tamil storybook",
        narration_style="Warm",
        music_style="Gentle",
    )
    prompts = ScenePromptBuilder().build(prod, bible.characters)
    img_specs = SceneAssetBuilder(story_format="short").build(prod, prompts)
    media_res = MediaAssetPipeline(
        image_provider=img_provider,
        checkpoint_service=img_ckpt,
        production_id=production_id,
    ).process(img_specs)
    assert media_res.success is True
    assert img_provider.calls == ["asset_scene_001"]

    aud_specs = AudioAssetBuilder().build(prod)
    audio_res = AudioAssetPipeline(
        audio_provider=aud_provider,
        checkpoint_service=aud_ckpt,
    ).process(aud_specs)
    assert audio_res.success is True
    assert aud_provider.calls == ["scene_001_narration"]
