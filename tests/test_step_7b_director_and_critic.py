import time
from pathlib import Path
from types import SimpleNamespace

from PIL import Image, ImageDraw

from app.agents.character_bible_agent import CharacterBibleAgent
from app.agents.screenplay_agent import ScreenplayAgent
from app.orchestrator.media_asset_pipeline import MediaAssetPipeline
from app.orchestrator.media_production_pipeline import MediaProductionPipeline
from app.orchestrator.production_pipeline import ProductionPipeline
from app.schemas.media_asset import SceneAssetSpec
from app.schemas.production_story import ProductionScene, ProductionStory
from app.schemas.source_request import SourceRequest
from app.services.asset_checkpoint_service import AssetCheckpointService
import app.services.database as database
from app.services.image_generation_provider import ImageGenerationProvider
from app.services.job_manager import StoryJobManager
from app.services.job_repository import JobRepository
from app.services.production_qa_service import ProductionQAService
from app.services.production_repository import ProductionRecord, ProductionRepository
from app.services.visual_critic_service import VisualCriticService
from tests.test_production_qa_service import _make_record
from tests.test_screenplay_planner import build_sample_canonical_story
from tests.test_short_story_preset import ShortPresetMockLLM


def _draw_detailed_png(path: Path, width: int = 256, height: int = 256) -> None:
    img = Image.new("RGB", (width, height), color=(240, 210, 170))
    draw = ImageDraw.Draw(img)
    draw.rectangle([20, 20, width - 20, height - 20], outline=(30, 120, 60), width=6)
    draw.ellipse([60, 60, width - 60, height - 60], fill=(80, 150, 200))
    img.save(path, format="PNG")


def test_visual_critic_passes_detailed_png_and_flags_blank_png(tmp_path):
    critic = VisualCriticService()
    spec = SceneAssetSpec(
        asset_id="asset_scene_001",
        scene_id="scene_001",
        asset_type="image",
        prompt="Village scene",
        character_ids=["paati"],
        width=256,
        height=256,
        aspect_ratio="1:1",
        visual_style="2D",
    )

    good_path = tmp_path / "good.png"
    _draw_detailed_png(good_path)
    good_res = critic.evaluate_scene_image(good_path, spec)
    assert good_res.passed is True
    assert good_res.continuity_score >= 90
    assert good_res.issues == []

    blank_path = tmp_path / "blank.png"
    Image.new("RGB", (256, 256), color=(255, 255, 255)).save(blank_path, format="PNG")
    blank_res = critic.evaluate_scene_image(blank_path, spec)
    assert blank_res.passed is False
    assert any("BLANK_OR_SOLID_IMAGE" in i for i in blank_res.issues)


def test_media_production_pipeline_self_heals_blank_image(tmp_path):
    story = build_sample_canonical_story()
    production = ScreenplayAgent(
        llm_provider=ShortPresetMockLLM(),
        story_format="short",
    ).generate(story)
    production.scenes = production.scenes[:1]

    class BlankThenGoodProvider(ImageGenerationProvider):
        name = "heal_test"

        def __init__(self, out_dir: Path) -> None:
            self.out_dir = out_dir
            self.out_dir.mkdir(parents=True, exist_ok=True)
            self.calls = 0

        def generate(self, asset: SceneAssetSpec) -> str:
            self.calls += 1
            p = self.out_dir / f"{asset.asset_id}_{self.calls}.png"
            if self.calls == 1:
                Image.new("RGB", (asset.width, asset.height), color=(250, 250, 250)).save(p)
            else:
                _draw_detailed_png(p, asset.width, asset.height)
            return str(p)

    provider = BlankThenGoodProvider(tmp_path / "imgs")
    ckpt = AssetCheckpointService(root_dir=tmp_path / "ckpt")
    asset_pipe = MediaAssetPipeline(
        image_provider=provider,
        checkpoint_service=ckpt,
        production_id=production.production_id,
    )
    pipeline = MediaProductionPipeline(
        character_bible_agent=CharacterBibleAgent(),
        media_asset_pipeline=asset_pipe,
        story_format="short",
    )

    events = []
    res = pipeline.process(
        story,
        production,
        on_progress=lambda evt, payload: events.append((evt, payload)),
    )
    assert res.success is True
    assert provider.calls == 2
    assert res.visual_continuity_score is not None and res.visual_continuity_score >= 90
    assert any(e == "visual_critic_flagged" for e, _ in events)
    completed_evt = next(p for e, p in events if e == "visual_critic_completed")
    assert completed_evt["healed_count"] == 1


def test_qa_service_reports_visual_continuity_score():
    record = _make_record(scene_count=16)
    report = ProductionQAService().evaluate(record)
    assert "visual_continuity_score" in report.visual_metrics
    assert report.visual_metrics["visual_continuity_score"] == 100


def test_director_beat_approval_gate_pauses_and_resumes_with_edits(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "director_gate.db")
    story = build_sample_canonical_story()

    class FakeSourcePipeline:
        def process(self, request):
            return SimpleNamespace(success=True, story=story, stage="completed", errors=[])

    class FakeFidelityAgent:
        def validate(self, story, production):
            return SimpleNamespace(valid=True, errors=[], issues=[])

    manager = StoryJobManager(
        job_repository=JobRepository(),
        production_repository=ProductionRepository(),
        source_pipeline_factory=FakeSourcePipeline,
        production_pipeline_factory=lambda story_format="short": ProductionPipeline(
            screenplay_agent=ScreenplayAgent(
                llm_provider=ShortPresetMockLLM(),
                story_format=story_format,
            ),
            fidelity_agent=FakeFidelityAgent(),
            story_format=story_format,
        ),
    )

    req = SourceRequest(
        source_type="original",
        text="பாட்டி கதை.",
        rights_confirmed=True,
    )
    job = manager.submit_job(
        req,
        target_stage="screenplay",
        story_format="short",
        pause_after_skeleton=True,
    )

    deadline = time.time() + 5.0
    cur = manager.get_job(job.job_id)
    while cur.status in {"queued", "running"} and time.time() < deadline:
        time.sleep(0.05)
        cur = manager.get_job(job.job_id)

    assert cur.status == "awaiting_approval"
    assert any(e["event"] == "awaiting_beat_approval" for e in cur.events)

    manager.approve_beats(
        job.job_id,
        beats=[{"scene_id": "scene_001", "title": "இயக்குநர் திருத்திய காட்சி", "duration_seconds": 16}],
        approved=True,
    )

    deadline = time.time() + 5.0
    cur = manager.get_job(job.job_id)
    while cur.status in {"queued", "running"} and time.time() < deadline:
        time.sleep(0.05)
        cur = manager.get_job(job.job_id)

    assert cur.status == "completed"
    saved_prod = ProductionRepository().get_by_id(cur.production_id)
    assert saved_prod is not None
    assert saved_prod.production.scenes[0].duration_seconds == 16
