import time
from types import SimpleNamespace

import app.services.database as database
from app.orchestrator.production_pipeline import ProductionPipeline
from app.schemas.production_story import ProductionScene, ProductionStory
from app.services.job_manager import StoryJobManager
from app.services.job_repository import JobRepository
from app.services.production_repository import ProductionRepository
from tests.test_screenplay_planner import build_sample_canonical_story
from app.schemas.source_request import SourceRequest


def make_valid_production(story_id: str) -> ProductionStory:
    narration = (
        "அழகான தமிழ் கிராமத்தில் அன்பான பாட்டி தன் வீட்டின் முன்பிருந்த பசுமையான தோட்டத்தில் செடிகளுக்குத் தண்ணீர் ஊற்றினார். "
        "வண்ணமயமான மலர்கள் காலைக் காற்றில் மென்மையாக அசைந்தன மற்றும் மரக்கிளைகளில் பறவைகள் இனிமையாகப் பாடின. "
        "தாகத்தால் வாடிய ஒரு சிறிய பறவையைப் பாட்டி அன்போடு கவனித்தார். "
        "உடனே ஒரு சிறிய பாத்திரத்தில் குளிர்ந்த தண்ணீர் ஊற்றி அதன் அருகில் கனிவுடன் வைத்தார். "
        "தண்ணீர் குடித்த பறவை மகிழ்ச்சியுடன் சிறகுகளை விரித்து வானில் பறந்தது. "
        "கிராமத்துக் குழந்தைகளும் இதைக் கண்டு மகிழ்ச்சியுடன் பறவைகளுக்கு உதவத் தொடங்கினார்கள்."
    )
    scenes = [
        ProductionScene(
            scene_id=f"scene_{i:03d}",
            order=i,
            duration_seconds=28,
            title=f"காட்சி {i}",
            purpose="Canonical beat",
            narration=narration,
            dialogue=[],
            characters=["paati"],
            location="Tamil village",
            character_actions=["Paati waters plants"],
            character_expressions=["happy"],
            camera_direction="medium shot",
            visual_description="Village garden scene.",
            transition="fade",
            music_mood="gentle",
            sound_effects=[],
        )
        for i in range(1, 19)
    ]
    return ProductionStory(
        production_id=f"production_{story_id}",
        title="Kind Grandmother",
        tamil_title="அன்பான பாட்டி",
        target_duration_minutes=9,
        language="ta",
        characters=["paati"],
        scenes=scenes,
        global_visual_style="2D cartoon",
        narration_style="Warm Tamil",
        music_style="Gentle",
    )


def test_job_manager_runs_async_job_persists_blackboard_and_emits_ordered_events(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "job_mgr.db")

    story = build_sample_canonical_story()
    production = make_valid_production(story.metadata.story_id)

    class FakeSourcePipeline:
        def process(self, request):
            return SimpleNamespace(
                success=True,
                story=story,
                stage="completed",
                errors=[],
            )

    class FakeScreenplayAgent:
        def generate(self, story, on_progress=None):
            if on_progress:
                on_progress(
                    "skeleton_planned",
                    {"scene_count": 18, "scene_ids": [s.scene_id for s in production.scenes]},
                )
                on_progress(
                    "act_chunk_expanded",
                    {"chunk_index": 1, "total_chunks": 2, "scene_count": 9},
                )
                on_progress(
                    "act_chunk_expanded",
                    {"chunk_index": 2, "total_chunks": 2, "scene_count": 9},
                )
            return production

    class FakeFidelityAgent:
        def validate(self, story, production):
            return SimpleNamespace(valid=True, errors=[], issues=[])

    job_repo = JobRepository()
    prod_repo = ProductionRepository()
    manager = StoryJobManager(
        job_repository=job_repo,
        production_repository=prod_repo,
        source_pipeline_factory=FakeSourcePipeline,
        production_pipeline_factory=lambda: ProductionPipeline(
            screenplay_agent=FakeScreenplayAgent(),
            fidelity_agent=FakeFidelityAgent(),
        ),
    )

    job = manager.submit_job(
        SourceRequest(
            source_type="original",
            text="அன்பான பாட்டி கதை.",
            rights_confirmed=True,
        ),
        target_stage="screenplay",
    )
    assert job.status == "queued"

    stream = manager.stream_events(job.job_id, poll_timeout=2.0)
    assert stream is not None
    sse_frames = list(stream)

    deadline = time.time() + 5.0
    final_job = manager.get_job(job.job_id)
    while final_job and final_job.status in {"queued", "running"} and time.time() < deadline:
        time.sleep(0.05)
        final_job = manager.get_job(job.job_id)

    assert final_job is not None
    assert final_job.status == "completed", final_job.error
    assert final_job.progress_percent == 100
    assert final_job.production_id == production.production_id

    event_names = [item["event"] for item in final_job.events]
    assert "stage_changed" in event_names
    assert "skeleton_planned" in event_names
    assert "act_chunk_expanded" in event_names
    assert event_names[-1] == "job_completed"

    assert event_names.index("stage_changed") < event_names.index("skeleton_planned")
    assert event_names.index("skeleton_planned") < event_names.index("act_chunk_expanded")
    assert event_names.index("act_chunk_expanded") < event_names.index("job_completed")

    # SSE frames contain the terminal job_completed event.
    assert any("event: job_completed" in frame for frame in sse_frames)

    # SQLite Blackboard persisted the production.
    persisted = prod_repo.get_by_id(production.production_id)
    assert persisted is not None
    assert persisted.status == "screenplay_ready"
    assert len(persisted.production.scenes) == 18
