import time
from types import SimpleNamespace

from fastapi.testclient import TestClient

import app.services.database as database
from app.main import app
from app.orchestrator.production_pipeline import ProductionPipeline
from app.schemas.production_story import ProductionScene, ProductionStory
from app.services.job_manager import StoryJobManager
from app.services.job_repository import JobRepository
from app.services.production_repository import ProductionRepository
from app.services.story_repository import StoryRepository
from tests.test_screenplay_planner import build_sample_canonical_story


client = TestClient(app)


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
            duration_seconds=30,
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
        for i in range(1, 17)
    ]
    return ProductionStory(
        production_id=f"production_{story_id}",
        title="Kind Grandmother",
        tamil_title="அன்பான பாட்டி",
        target_duration_minutes=8,
        language="ta",
        characters=["paati"],
        scenes=scenes,
        global_visual_style="2D cartoon",
        narration_style="Warm Tamil",
        music_style="Gentle",
    )


def test_jobs_endpoints_and_sse_streaming(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "api_jobs.db")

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
                on_progress("skeleton_planned", {"scene_count": 16})
                on_progress("act_chunk_expanded", {"chunk_index": 1, "total_chunks": 1})
            return production

    class FakeFidelityAgent:
        def validate(self, story, production):
            return SimpleNamespace(valid=True, errors=[], issues=[])

    manager = StoryJobManager(
        job_repository=JobRepository(),
        production_repository=ProductionRepository(),
        source_pipeline_factory=FakeSourcePipeline,
        production_pipeline_factory=lambda: ProductionPipeline(
            screenplay_agent=FakeScreenplayAgent(),
            fidelity_agent=FakeFidelityAgent(),
        ),
    )

    monkeypatch.setattr("app.api.jobs.get_job_manager", lambda: manager)

    create_resp = client.post(
        "/api/v1/jobs",
        json={
            "source_type": "original",
            "text": "அன்பான பாட்டி கதை.",
            "rights_confirmed": True,
            "target_stage": "screenplay",
        },
    )
    assert create_resp.status_code == 202
    job_payload = create_resp.json()
    job_id = job_payload["job_id"]
    assert job_payload["target_stage"] == "screenplay"

    with client.stream("GET", f"/api/v1/jobs/{job_id}/stream") as stream_resp:
        assert stream_resp.status_code == 200
        assert stream_resp.headers["content-type"].startswith("text/event-stream")
        sse_body = "".join(stream_resp.iter_text())

    assert "event: skeleton_planned" in sse_body
    assert "event: act_chunk_expanded" in sse_body
    assert "event: job_completed" in sse_body

    deadline = time.time() + 5.0
    job_data = client.get(f"/api/v1/jobs/{job_id}").json()
    while job_data["status"] in {"queued", "running"} and time.time() < deadline:
        time.sleep(0.05)
        job_data = client.get(f"/api/v1/jobs/{job_id}").json()

    assert job_data["status"] == "completed"


def test_jobs_pdf_upload_streams_sse_and_rejects_invalid_files(tmp_path, monkeypatch):
    from app.agents.pdf_agent import ExtractedPDF
    from app.agents.screenplay_agent import ScreenplayAgent
    from tests.test_short_story_preset import ShortPresetMockLLM

    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "api_pdf_jobs.db")

    # 1. Reject non-PDF file with 422.
    bad_ext = client.post(
        "/api/v1/jobs/pdf",
        files={"file": ("story.txt", b"hello", "text/plain")},
    )
    assert bad_ext.status_code == 422

    # 2. Reject empty PDF with 422.
    empty_pdf = client.post(
        "/api/v1/jobs/pdf",
        files={"file": ("empty.pdf", b"", "application/pdf")},
    )
    assert empty_pdf.status_code == 422

    # 3. Valid PDF extraction -> 202 + SSE completion.
    story = build_sample_canonical_story()

    class FakeSourcePipeline:
        def process(self, request):
            assert "PDF extracted Tamil story" in (request.text or "")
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
    monkeypatch.setattr("app.api.jobs.get_job_manager", lambda: manager)
    monkeypatch.setattr(
        "app.api.jobs.PDFAgent.extract",
        lambda self, path: ExtractedPDF(
            text="PDF extracted Tamil story text.",
            page_count=2,
            title="PDF Story",
            author="Author",
        ),
    )

    ok_resp = client.post(
        "/api/v1/jobs/pdf",
        files={"file": ("story.pdf", b"%PDF-1.4\n%fake\n", "application/pdf")},
        data={"target_stage": "screenplay", "story_format": "short"},
    )
    assert ok_resp.status_code == 202
    payload = ok_resp.json()
    assert payload["extracted_title"] == "PDF Story"
    assert payload["page_count"] == 2
    job_id = payload["job_id"]

    with client.stream("GET", f"/api/v1/jobs/{job_id}/stream") as stream_resp:
        assert stream_resp.status_code == 200
        sse_body = "".join(stream_resp.iter_text())

    assert "event: job_completed" in sse_body
    assert job_data["production_id"] == production.production_id

    missing_resp = client.get("/api/v1/jobs/job_missing")
    assert missing_resp.status_code == 404


def test_productions_hitl_get_patch_and_rewrite_endpoints(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "api_hitl.db")

    story = build_sample_canonical_story()
    StoryRepository().save(story)

    production = make_valid_production(story.metadata.story_id)
    ProductionRepository().save(
        production=production,
        story_id=story.metadata.story_id,
        status="screenplay_ready",
    )

    get_resp = client.get(f"/api/v1/productions/{production.production_id}")
    assert get_resp.status_code == 200
    body = get_resp.json()
    assert body["production_id"] == production.production_id
    assert len(body["production"]["scenes"]) == 16

    # Live HITL patch edit (valid long Tamil narration).
    new_narration = (
        "அதிகாலையில் அன்பான பாட்டி தன் வீட்டுத் தோட்டத்திற்குச் சென்று பசுமையான செடிகளுக்கும் பூக்களுக்கும் தண்ணீர் ஊற்றினார். "
        "சிறிய சிட்டுக்குருவி ஒன்று மரக்கிளையில் இருந்து தாகத்துடன் கீழே அமைதியாகப் பார்த்தது. "
        "பாட்டி மென்மையான புன்னகையுடன் ஒரு சிறிய மண் கிண்ணத்தில் குளிர்ந்த நீர் நிரப்பி வைத்தார். "
        "தாகம் தீர்ந்த பறவை மகிழ்ச்சியோடு தண்ணீர் குடித்து சிறகுகளை அசைத்தது. "
        "பின்னர் அது நன்றியுடன் இனிய குரலில் பாடி வானில் பறந்து சென்றது."
    )
    patch_resp = client.patch(
        f"/api/v1/productions/{production.production_id}/scenes/scene_001",
        json={
            "title": "திருத்தப்பட்ட காட்சி",
            "narration": new_narration,
        },
    )
    assert patch_resp.status_code == 200
    patch_data = patch_resp.json()
    assert patch_data["scene"]["title"] == "திருத்தப்பட்ட காட்சி"
    assert patch_data["scene"]["narration"] == new_narration
    assert patch_data["validation_passed"] is True
    assert patch_data["validation_errors"] == []

    # Verify invalid short edit reports validation_passed=False cleanly.
    short_patch_resp = client.patch(
        f"/api/v1/productions/{production.production_id}/scenes/scene_002",
        json={"narration": "மிகச் சிறிய வரி."},
    )
    assert short_patch_resp.status_code == 200
    assert short_patch_resp.json()["validation_passed"] is False
    assert any(
        "NARRATION_TOO_SHORT" in err
        for err in short_patch_resp.json()["validation_errors"]
    )

    # Single-scene AI rewrite endpoint using mocked ScreenplayAgent LLM.
    class FakeRewriteLLM:
        def generate_structured(self, prompt, response_model, max_completion_tokens=1800):
            assert response_model is ProductionScene
            assert "மிகவும் மென்மையாக எழுது" in prompt
            return ProductionScene(
                scene_id="scene_002",
                order=2,
                duration_seconds=30,
                title="மறுஎழுதப்பட்ட காட்சி",
                purpose="Canonical beat",
                narration=new_narration,
                dialogue=[],
                characters=["paati", "unauthorized_extra"],
                location="Tamil village courtyard",
                character_actions=["Paati smiles warmly"],
                character_expressions=["kind"],
                camera_direction="close up",
                visual_description="Paati smiling gently.",
                transition="dissolve",
                music_mood="warm",
                sound_effects=[],
            )

    from app.agents.screenplay_agent import ScreenplayAgent

    monkeypatch.setattr(
        "app.api.productions.get_screenplay_agent",
        lambda: ScreenplayAgent(llm_provider=FakeRewriteLLM()),
    )

    rewrite_resp = client.post(
        f"/api/v1/productions/{production.production_id}/scenes/scene_002/rewrite",
        json={"instruction": "மிகவும் மென்மையாக எழுது"},
    )
    assert rewrite_resp.status_code == 200
    rewrite_data = rewrite_resp.json()
    assert rewrite_data["scene"]["scene_id"] == "scene_002"
    assert rewrite_data["scene"]["title"] == "மறுஎழுதப்பட்ட காட்சி"
    assert rewrite_data["scene"]["characters"] == ["paati"]
    assert rewrite_data["validation_passed"] is True
    assert rewrite_data["validation_errors"] == []


def test_productions_list_selective_rerender_and_safe_assets(tmp_path, monkeypatch):
    from app.agents.character_bible_agent import CharacterBibleAgent
    from app.agents.visual_consistency_agent import VisualConsistencyAgent
    from app.orchestrator.media_asset_pipeline import MediaAssetPipeline
    from app.orchestrator.media_production_pipeline import MediaProductionPipeline
    from app.schemas.audio_asset import AudioManifest, AudioManifestEntry
    from app.schemas.video_manifest import VideoManifest, VideoSceneManifestEntry
    from app.services.asset_checkpoint_service import AssetCheckpointService
    from app.services.asset_manifest_builder import AssetManifestBuilder
    from app.services.scene_asset_builder import SceneAssetBuilder
    from app.services.scene_prompt_builder import ScenePromptBuilder
    from tests.png_test_provider import PNGTestProvider

    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "api_render.db")

    story = build_sample_canonical_story()
    StoryRepository().save(story)
    production = make_valid_production(story.metadata.story_id)
    ProductionRepository().save(
        production=production,
        story_id=story.metadata.story_id,
        status="screenplay_ready",
    )

    # 1. GET /api/v1/productions lists persisted Blackboard productions.
    list_resp = client.get("/api/v1/productions")
    assert list_resp.status_code == 200
    prods = list_resp.json()["productions"]
    assert len(prods) == 1
    assert prods[0]["production_id"] == production.production_id
    assert prods[0]["tamil_title"] == "அன்பான பாட்டி"

    # 2. Selective re-render via POST /api/v1/productions/{id}/render
    generated_scene_ids = []
    base_provider = PNGTestProvider(output_dir=tmp_path / "png_assets")

    class CountingPNGProvider:
        def generate(self, asset):
            generated_scene_ids.append(asset.scene_id)
            return base_provider.generate(asset)

    checkpoint_dir = tmp_path / "asset_checkpoints"

    def make_media_pipeline(prod_id: str) -> MediaProductionPipeline:
        return MediaProductionPipeline(
            character_bible_agent=CharacterBibleAgent(),
            visual_consistency_agent=VisualConsistencyAgent(),
            scene_prompt_builder=ScenePromptBuilder(),
            scene_asset_builder=SceneAssetBuilder(),
            media_asset_pipeline=MediaAssetPipeline(
                image_provider=CountingPNGProvider(),
                checkpoint_service=AssetCheckpointService(root_dir=checkpoint_dir),
                production_id=prod_id,
            ),
            asset_manifest_builder=AssetManifestBuilder(),
        )

    manager = StoryJobManager(
        job_repository=JobRepository(),
        production_repository=ProductionRepository(),
        story_repository=StoryRepository(),
        media_production_pipeline_factory=make_media_pipeline,
    )
    monkeypatch.setattr("app.api.productions.get_job_manager", lambda: manager)
    monkeypatch.setattr("app.api.jobs.get_job_manager", lambda: manager)

    # First media render generates all 16 scenes.
    render_resp = client.post(
        f"/api/v1/productions/{production.production_id}/render",
        json={"target_stage": "media"},
    )
    assert render_resp.status_code == 202
    first_job_id = render_resp.json()["job_id"]
    with client.stream("GET", f"/api/v1/jobs/{first_job_id}/stream") as stream:
        sse_text = "".join(stream.iter_text())
    assert "event: job_completed" in sse_text
    assert len(generated_scene_ids) == 16

    # Edit only scene_003 visual description -> second render reuses 15 cached PNGs!
    patch_resp = client.patch(
        f"/api/v1/productions/{production.production_id}/scenes/scene_003",
        json={"visual_description": "Paati pouring water next to bright red hibiscus flowers."},
    )
    assert patch_resp.status_code == 200
    generated_scene_ids.clear()

    render2_resp = client.post(
        f"/api/v1/productions/{production.production_id}/render",
        json={"target_stage": "media"},
    )
    assert render2_resp.status_code == 202
    second_job_id = render2_resp.json()["job_id"]
    with client.stream("GET", f"/api/v1/jobs/{second_job_id}/stream") as stream2:
        sse_text2 = "".join(stream2.iter_text())
    assert "event: job_completed" in sse_text2
    assert generated_scene_ids == ["scene_003"]

    # 3. Safe asset serving for image & video (200 valid, 404 missing/unknown).
    img_resp = client.get(
        f"/api/v1/productions/{production.production_id}/assets/image/scene_003"
    )
    assert img_resp.status_code == 200
    assert img_resp.headers["content-type"].startswith("image/png")
    assert img_resp.content.startswith(b"\x89PNG")

    missing_img = client.get(
        f"/api/v1/productions/{production.production_id}/assets/image/scene_999"
    )
    assert missing_img.status_code == 404

    missing_prod_img = client.get(
        "/api/v1/productions/production_missing/assets/image/scene_001"
    )
    assert missing_prod_img.status_code == 404

    missing_vid = client.get(
        f"/api/v1/productions/{production.production_id}/assets/video"
    )
    assert missing_vid.status_code == 404

    # Persist a valid video manifest and verify GET .../assets/video returns 200.
    mp4_path = tmp_path / "final_story.mp4"
    mp4_path.write_bytes(b"fake-mp4-bytes")
    ProductionRepository().save(
        production=ProductionRepository().get_by_id(production.production_id).production,
        story_id=story.metadata.story_id,
        audio_manifest=AudioManifest(
            story_id=story.metadata.story_id,
            production_id=production.production_id,
            assets=[
                AudioManifestEntry(
                    asset_id="scene_001_narration",
                    story_id=story.metadata.story_id,
                    production_id=production.production_id,
                    scene_id="scene_001",
                    audio_type="narration",
                    status="generated",
                    provider="mock",
                )
            ],
        ),
        video_manifest=VideoManifest(
            story_id=story.metadata.story_id,
            production_id=production.production_id,
            status="completed",
            scenes=[
                VideoSceneManifestEntry(
                    scene_id="scene_001",
                    order=1,
                    status="generated",
                    image_path="scene_001.png",
                    video_path="scene_001.mp4",
                    duration_seconds=30.0,
                    width=1920,
                    height=1080,
                    fps=24,
                )
            ],
            final_video_path=str(mp4_path),
            total_duration_seconds=30.0,
        ),
        status="video_ready",
    )

    vid_resp = client.get(
        f"/api/v1/productions/{production.production_id}/assets/video"
    )
    assert vid_resp.status_code == 200
    assert vid_resp.headers["content-type"].startswith("video/mp4")
    assert vid_resp.content == b"fake-mp4-bytes"


def test_studio_ui_html_and_static_assets_served():
    health_resp = client.get("/health")
    assert health_resp.status_code == 200
    health_data = health_resp.json()
    assert "image_provider" in health_data
    assert "animation_provider" in health_data

    root_resp = client.get("/", follow_redirects=False)
    assert root_resp.status_code in (302, 307)
    assert root_resp.headers["location"] == "/studio"

    html_resp = client.get("/studio")
    assert html_resp.status_code == 200
    assert "text/html" in html_resp.headers["content-type"]
    assert "/static/studio/styles.css" in html_resp.text
    assert "/static/studio/app.js" in html_resp.text
    assert 'id="story-format"' in html_resp.text
    assert 'value="short" selected' in html_resp.text

    css_resp = client.get("/static/studio/styles.css")
    assert css_resp.status_code == 200
    assert "--bg:" in css_resp.text

    js_resp = client.get("/static/studio/app.js")
    assert js_resp.status_code == 200
    assert "EventSource" in js_resp.text


def test_quality_report_endpoint_returns_200_and_404(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "api_qa.db")

    missing = client.get("/api/v1/productions/production_missing/quality-report")
    assert missing.status_code == 404

    story = build_sample_canonical_story()
    StoryRepository().save(story)
    production = make_valid_production(story.metadata.story_id)
    ProductionRepository().save(
        production=production,
        story_id=story.metadata.story_id,
        status="screenplay_ready",
    )

    resp = client.get(
        f"/api/v1/productions/{production.production_id}/quality-report"
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["production_id"] == production.production_id
    assert data["story_id"] == story.metadata.story_id
    assert data["status"] in {"PASS", "WARN", "FAIL"}
    assert 0 <= data["quality_score"] <= 100
    assert data["screenplay_metrics"]["scene_count"] == 16
    assert data["screenplay_metrics"]["duration_valid"] is True


def test_jobs_short_story_preset_end_to_end(tmp_path, monkeypatch):
    from app.agents.screenplay_agent import ScreenplayAgent
    from tests.test_short_story_preset import ShortPresetMockLLM

    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "api_short_jobs.db")

    story = build_sample_canonical_story()

    class FakeSourcePipeline:
        def process(self, request):
            return SimpleNamespace(
                success=True,
                story=story,
                stage="completed",
                errors=[],
            )

    class FakeFidelityAgent:
        def validate(self, story, production):
            return SimpleNamespace(valid=True, errors=[], issues=[])

    recorded_formats = []

    def production_factory(story_format="standard"):
        recorded_formats.append(story_format)
        return ProductionPipeline(
            screenplay_agent=ScreenplayAgent(
                llm_provider=ShortPresetMockLLM(),
                story_format=story_format,
            ),
            fidelity_agent=FakeFidelityAgent(),
            story_format=story_format,
        )

    manager = StoryJobManager(
        job_repository=JobRepository(),
        production_repository=ProductionRepository(),
        source_pipeline_factory=FakeSourcePipeline,
        production_pipeline_factory=production_factory,
    )
    monkeypatch.setattr("app.api.jobs.get_job_manager", lambda: manager)

    create_resp = client.post(
        "/api/v1/jobs",
        json={
            "source_type": "original",
            "text": "அன்பான பாட்டி குறும்படக் கதை.",
            "rights_confirmed": True,
            "target_stage": "screenplay",
            "story_format": "short",
        },
    )
    assert create_resp.status_code == 202
    payload = create_resp.json()
    assert payload["story_format"] == "short"
    job_id = payload["job_id"]

    with client.stream("GET", f"/api/v1/jobs/{job_id}/stream") as stream_resp:
        assert stream_resp.status_code == 200
        sse_body = "".join(stream_resp.iter_text())

    assert "event: skeleton_planned" in sse_body
    assert "event: job_completed" in sse_body
    assert recorded_formats == ["short"]

    job_data = client.get(f"/api/v1/jobs/{job_id}").json()
    assert job_data["status"] == "completed"


def test_jobs_pdf_upload_streams_sse_and_rejects_invalid_files(tmp_path, monkeypatch):
    from app.agents.pdf_agent import ExtractedPDF
    from app.agents.screenplay_agent import ScreenplayAgent
    from tests.test_short_story_preset import ShortPresetMockLLM

    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "api_pdf_jobs.db")

    # 1. Reject non-PDF file with 422.
    bad_ext = client.post(
        "/api/v1/jobs/pdf",
        files={"file": ("story.txt", b"hello", "text/plain")},
    )
    assert bad_ext.status_code == 422

    # 2. Reject empty PDF with 422.
    empty_pdf = client.post(
        "/api/v1/jobs/pdf",
        files={"file": ("empty.pdf", b"", "application/pdf")},
    )
    assert empty_pdf.status_code == 422

    # 3. Valid PDF extraction -> 202 + SSE completion.
    story = build_sample_canonical_story()

    class FakeSourcePipeline:
        def process(self, request):
            assert "PDF extracted Tamil story" in (request.text or "")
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
    monkeypatch.setattr("app.api.jobs.get_job_manager", lambda: manager)
    monkeypatch.setattr(
        "app.api.jobs.PDFAgent.extract",
        lambda self, path: ExtractedPDF(
            text="PDF extracted Tamil story text.",
            page_count=2,
            title="PDF Story",
            author="Author",
        ),
    )

    ok_resp = client.post(
        "/api/v1/jobs/pdf",
        files={"file": ("story.pdf", b"%PDF-1.4\n%fake\n", "application/pdf")},
        data={"target_stage": "screenplay", "story_format": "short"},
    )
    assert ok_resp.status_code == 202
    payload = ok_resp.json()
    assert payload["extracted_title"] == "PDF Story"
    assert payload["page_count"] == 2
    job_id = payload["job_id"]

    with client.stream("GET", f"/api/v1/jobs/{job_id}/stream") as stream_resp:
        assert stream_resp.status_code == 200
        sse_body = "".join(stream_resp.iter_text())

    assert "event: job_completed" in sse_body
    production_id = job_data["production_id"]

    prod_resp = client.get(f"/api/v1/productions/{production_id}").json()
    assert len(prod_resp["production"]["scenes"]) == 6
    assert sum(s["duration_seconds"] for s in prod_resp["production"]["scenes"]) == 90

    qa_resp = client.get(f"/api/v1/productions/{production_id}/quality-report")
    assert qa_resp.status_code == 200
    qa_data = qa_resp.json()
    assert qa_data["screenplay_metrics"]["scene_count"] == 6
    assert qa_data["screenplay_metrics"]["scene_count_valid"] is True
    assert qa_data["screenplay_metrics"]["duration_valid"] is True


def test_character_vault_endpoints_and_pinned_job_submission(tmp_path, monkeypatch):
    from app.schemas.character_bible import CharacterVisualIdentity

    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "api_vault.db")

    identity = CharacterVisualIdentity(
        character_id="paati",
        canonical_name="Grandmother",
        tamil_name="பாட்டி",
        species="human",
        age_description="elderly",
        body_description="slender elderly build",
        face_description="warm expressive face",
        skin_or_body_color="warm brown",
        eye_description="kind eyes",
        hair_description="silver hair",
        clothing_description="green saree",
        primary_colors=["green"],
        accessories=[],
        personality_visual_cues=["warm smile"],
        expression_range=["happy"],
        distinctive_features=["jasmine flowers"],
        visual_prompt_anchor="VAULT_PINNED_PAATI_GREEN_SAREE",
    )

    save_resp = client.post(
        "/api/v1/characters/vault",
        json={"identity": identity.model_dump(mode="json"), "voice_id": "ta-IN-PallaviNeural"},
    )
    assert save_resp.status_code == 201
    saved = save_resp.json()
    vault_id = saved["vault_id"]
    assert saved["canonical_name"] == "Grandmother"

    list_resp = client.get("/api/v1/characters/vault")
    assert list_resp.status_code == 200
    assert len(list_resp.json()["characters"]) == 1

    story = build_sample_canonical_story()

    class FakeSourcePipeline:
        def process(self, request):
            return SimpleNamespace(success=True, story=story, stage="completed", errors=[])

    manager = StoryJobManager(
        job_repository=JobRepository(),
        production_repository=ProductionRepository(),
        source_pipeline_factory=FakeSourcePipeline,
    )
    monkeypatch.setattr("app.api.jobs.get_job_manager", lambda: manager)

    job_resp = client.post(
        "/api/v1/jobs",
        json={
            "source_type": "original",
            "text": "பாட்டி கதை.",
            "rights_confirmed": True,
            "target_stage": "screenplay",
            "story_format": "short",
            "pinned_character_ids": [vault_id],
        },
    )
    assert job_resp.status_code == 202

    del_resp = client.delete(f"/api/v1/characters/vault/{vault_id}")
    assert del_resp.status_code == 200
    assert del_resp.json()["deleted"] is True

    missing_del = client.delete(f"/api/v1/characters/vault/{vault_id}")
    assert missing_del.status_code == 404


def test_jobs_director_beat_approval_gate_end_to_end(tmp_path, monkeypatch):
    from app.agents.screenplay_agent import ScreenplayAgent
    from tests.test_short_story_preset import ShortPresetMockLLM

    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "api_director.db")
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
    monkeypatch.setattr("app.api.jobs.get_job_manager", lambda: manager)

    resp = client.post(
        "/api/v1/jobs",
        json={
            "source_type": "original",
            "text": "பாட்டி கதை.",
            "rights_confirmed": True,
            "target_stage": "screenplay",
            "story_format": "short",
            "pause_after_skeleton": True,
        },
    )
    assert resp.status_code == 202
    job_id = resp.json()["job_id"]

    deadline = time.time() + 5.0
    job_data = client.get(f"/api/v1/jobs/{job_id}").json()
    while job_data["status"] in {"queued", "running"} and time.time() < deadline:
        time.sleep(0.05)
        job_data = client.get(f"/api/v1/jobs/{job_id}").json()

    assert job_data["status"] == "awaiting_approval"

    approve_resp = client.post(
        f"/api/v1/jobs/{job_id}/approve-beats",
        json={"approved": True, "beats": [{"scene_id": "scene_001", "duration_seconds": 17}]},
    )
    assert approve_resp.status_code == 202

    deadline = time.time() + 5.0
    job_data = client.get(f"/api/v1/jobs/{job_id}").json()
    while job_data["status"] in {"queued", "running"} and time.time() < deadline:
        time.sleep(0.05)
        job_data = client.get(f"/api/v1/jobs/{job_id}").json()

    assert job_data["status"] == "completed"


def test_jobs_pdf_upload_streams_sse_and_rejects_invalid_files(tmp_path, monkeypatch):
    from app.agents.pdf_agent import ExtractedPDF
    from app.agents.screenplay_agent import ScreenplayAgent
    from tests.test_short_story_preset import ShortPresetMockLLM

    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "api_pdf_jobs.db")

    # 1. Reject non-PDF file with 422.
    bad_ext = client.post(
        "/api/v1/jobs/pdf",
        files={"file": ("story.txt", b"hello", "text/plain")},
    )
    assert bad_ext.status_code == 422

    # 2. Reject empty PDF with 422.
    empty_pdf = client.post(
        "/api/v1/jobs/pdf",
        files={"file": ("empty.pdf", b"", "application/pdf")},
    )
    assert empty_pdf.status_code == 422

    # 3. Valid PDF extraction -> 202 + SSE completion.
    story = build_sample_canonical_story()

    class FakeSourcePipeline:
        def process(self, request):
            assert "PDF extracted Tamil story" in (request.text or "")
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
    monkeypatch.setattr("app.api.jobs.get_job_manager", lambda: manager)
    monkeypatch.setattr(
        "app.api.jobs.PDFAgent.extract",
        lambda self, path: ExtractedPDF(
            text="PDF extracted Tamil story text.",
            page_count=2,
            title="PDF Story",
            author="Author",
        ),
    )

    ok_resp = client.post(
        "/api/v1/jobs/pdf",
        files={"file": ("story.pdf", b"%PDF-1.4\n%fake\n", "application/pdf")},
        data={"target_stage": "screenplay", "story_format": "short"},
    )
    assert ok_resp.status_code == 202
    payload = ok_resp.json()
    assert payload["extracted_title"] == "PDF Story"
    assert payload["page_count"] == 2
    job_id = payload["job_id"]

    with client.stream("GET", f"/api/v1/jobs/{job_id}/stream") as stream_resp:
        assert stream_resp.status_code == 200
        sse_body = "".join(stream_resp.iter_text())

    assert "event: job_completed" in sse_body



