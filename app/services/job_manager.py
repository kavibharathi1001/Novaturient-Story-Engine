from __future__ import annotations

from collections.abc import Callable, Iterator
import inspect
import json
import queue
import sqlite3
import threading
from typing import Any, Literal
import uuid

from app.agents.character_bible_agent import CharacterBibleAgent
from app.agents.visual_consistency_agent import VisualConsistencyAgent
from app.orchestrator.media_asset_pipeline import MediaAssetPipeline
from app.orchestrator.media_production_pipeline import MediaProductionPipeline
from app.orchestrator.production_pipeline import ProductionPipeline
from app.orchestrator.source_pipeline import SourcePipeline
from app.orchestrator.story_video_pipeline import StoryVideoPipeline
from app.schemas.character import Character
from app.schemas.production_story import ProductionStory
from app.schemas.rights import RightsInfo
from app.schemas.source import SourceInfo
from app.schemas.source_request import SourceRequest
from app.schemas.story import CanonicalStory, LearningInfo, StoryMetadata
from app.services.asset_checkpoint_service import AssetCheckpointService
from app.services.asset_manifest_builder import AssetManifestBuilder
from app.services.audio_provider_factory import AudioProviderFactory
from app.services.character_vault_repository import CharacterVaultRepository
from app.services.image_provider_factory import ImageProviderFactory
from app.services.job_repository import JobRecord, JobRepository
from app.services.production_repository import ProductionRepository
from app.services.scene_asset_builder import SceneAssetBuilder
from app.services.scene_prompt_builder import ScenePromptBuilder
from app.services.speculative_prefetch import SpeculativeMediaPrefetcher
from app.services.story_repository import StoryRepository
from app.settings import Settings


TargetStage = Literal["screenplay", "media", "video"]


def _format_sse(event: str, data: dict[str, Any]) -> str:
    serialized = json.dumps(data, ensure_ascii=False)
    return f"event: {event}\ndata: {serialized}\n\n"


def _default_production_pipeline(story_format: str = "standard") -> ProductionPipeline:
    return ProductionPipeline(story_format=story_format)


def _default_media_pipeline(
    production_id: str,
    story_format: str = "standard",
) -> MediaProductionPipeline:
    asset_pipeline = MediaAssetPipeline(
        image_provider=ImageProviderFactory.create(),
        checkpoint_service=AssetCheckpointService(),
        production_id=production_id,
    )
    return MediaProductionPipeline(
        character_bible_agent=CharacterBibleAgent(),
        visual_consistency_agent=VisualConsistencyAgent(),
        scene_prompt_builder=ScenePromptBuilder(),
        scene_asset_builder=SceneAssetBuilder(story_format=story_format),
        media_asset_pipeline=asset_pipeline,
        asset_manifest_builder=AssetManifestBuilder(),
        story_format=story_format,
    )


def _default_video_pipeline(
    media_pipeline: MediaProductionPipeline,
    story_format: str = "standard",
) -> StoryVideoPipeline:
    return StoryVideoPipeline(
        media_pipeline=media_pipeline,
        story_format=story_format,
    )


def _accepts_kwarg(fn: Any, kwarg_name: str) -> bool:
    try:
        signature = inspect.signature(fn)
    except (TypeError, ValueError):
        return False
    for param in signature.parameters.values():
        if (
            param.name == kwarg_name
            or param.kind == inspect.Parameter.VAR_KEYWORD
        ):
            return True
    return False


class StoryJobManager:
    """Thread-backed async job runner with SQLite persistence and live SSE queues."""

    def __init__(
        self,
        *,
        job_repository: JobRepository | None = None,
        production_repository: ProductionRepository | None = None,
        story_repository: StoryRepository | None = None,
        source_pipeline_factory: Callable[[], SourcePipeline] | None = None,
        production_pipeline_factory: Callable[[], ProductionPipeline] | None = None,
        media_production_pipeline_factory: Callable[[str], MediaProductionPipeline] | None = None,
        story_video_pipeline_factory: Callable[[MediaProductionPipeline], StoryVideoPipeline] | None = None,
    ) -> None:
        self.job_repository = job_repository or JobRepository()
        self.production_repository = (
            production_repository or ProductionRepository()
        )
        self.story_repository = story_repository or StoryRepository()
        self.source_pipeline_factory = (
            source_pipeline_factory or SourcePipeline
        )
        self.production_pipeline_factory = (
            production_pipeline_factory or _default_production_pipeline
        )
        self.media_production_pipeline_factory = (
            media_production_pipeline_factory or _default_media_pipeline
        )
        self.story_video_pipeline_factory = (
            story_video_pipeline_factory or _default_video_pipeline
        )

        self._lock = threading.Lock()
        self._subscribers: dict[str, list[queue.Queue[dict[str, Any]]]] = {}
        self._pending_approvals: dict[str, dict[str, Any]] = {}

    @staticmethod
    def _infer_render_story_format(record) -> str:
        scenes = getattr(record.production, "scenes", []) or []
        total_seconds = sum(getattr(s, "duration_seconds", 0) for s in scenes)
        target_minutes = getattr(record.production, "target_duration_minutes", 8)
        if 5 <= len(scenes) <= 8 and total_seconds <= 180 and target_minutes <= 3:
            return "short"
        image_manifest = getattr(record, "image_manifest", None)
        if image_manifest is not None:
            for asset in getattr(image_manifest, "assets", []) or []:
                if getattr(asset, "aspect_ratio", None) == "9:16":
                    return "short"
        return "standard"

    def submit_job(
        self,
        request: SourceRequest,
        target_stage: TargetStage = "media",
        story_format: Literal["standard", "short"] | None = None,
        pinned_character_ids: list[str] | None = None,
        pause_after_skeleton: bool = False,
    ) -> JobRecord:
        active_format = (
            story_format.strip().lower()
            if story_format is not None
            else Settings().story_format
        )
        job_id = f"job_{uuid.uuid4().hex[:16]}"
        record = self.job_repository.create(
            job_id=job_id,
            target_stage=target_stage,
            status="queued",
            current_stage="queued",
            progress_percent=0,
        )

        worker = threading.Thread(
            target=self._run_job,
            args=(
                job_id,
                request,
                target_stage,
                active_format,
                list(pinned_character_ids or []),
                pause_after_skeleton,
            ),
            daemon=True,
            name=f"story-job-{job_id}",
        )
        worker.start()
        return record

    def submit_render_job(
        self,
        production_id: str,
        target_stage: Literal["media", "video"] = "media",
    ) -> JobRecord:
        record = self.production_repository.get_by_id(production_id)
        if record is None:
            raise KeyError(f"Production '{production_id}' not found.")

        with self._lock:
            existing = self.job_repository.find_active_render_job(
                production_id,
                target_stage,
            )
            if existing is not None:
                return existing

            job_id = f"job_{uuid.uuid4().hex[:16]}"
            job = self.job_repository.create(
                job_id=job_id,
                story_id=record.story_id,
                production_id=production_id,
                target_stage=target_stage,
                status="queued",
                current_stage="queued",
                progress_percent=0,
            )

        worker = threading.Thread(
            target=self._run_render_job,
            args=(job_id, production_id, target_stage),
            daemon=True,
            name=f"story-render-{job_id}",
        )
        worker.start()
        return job

    def get_job(self, job_id: str) -> JobRecord | None:
        return self.job_repository.get(job_id)

    def _subscribe(self, job_id: str) -> queue.Queue[dict[str, Any]]:
        sub_queue: queue.Queue[dict[str, Any]] = queue.Queue()
        with self._lock:
            self._subscribers.setdefault(job_id, []).append(sub_queue)
        return sub_queue

    def _unsubscribe(
        self,
        job_id: str,
        sub_queue: queue.Queue[dict[str, Any]],
    ) -> None:
        with self._lock:
            subs = self._subscribers.get(job_id)
            if not subs:
                return
            if sub_queue in subs:
                subs.remove(sub_queue)
            if not subs:
                self._subscribers.pop(job_id, None)

    def _publish(
        self,
        job_id: str,
        event_name: str,
        payload: dict[str, Any],
        *,
        current_stage: str | None = None,
        progress_percent: int | None = None,
        story_id: str | None = None,
        production_id: str | None = None,
    ) -> None:
        self.job_repository.append_event(
            job_id,
            event_name,
            payload,
            current_stage=current_stage,
            progress_percent=progress_percent,
            story_id=story_id,
            production_id=production_id,
        )
        message = {"event": event_name, "data": payload}
        with self._lock:
            subscribers = list(self._subscribers.get(job_id, []))
        for sub_queue in subscribers:
            sub_queue.put(message)

    def _fail_job(
        self,
        job_id: str,
        *,
        stage: str,
        errors: list[str],
        story_id: str | None = None,
        production_id: str | None = None,
    ) -> None:
        error_summary = "; ".join(errors) if errors else f"Failed at stage: {stage}"
        self.job_repository.update_status(
            job_id,
            status="failed",
            current_stage=stage,
            story_id=story_id,
            production_id=production_id,
            error=error_summary,
        )
        self._publish(
            job_id,
            "job_failed",
            {
                "job_id": job_id,
                "stage": stage,
                "errors": errors,
                "story_id": story_id,
                "production_id": production_id,
            },
            current_stage=stage,
            story_id=story_id,
            production_id=production_id,
        )

    def _complete_job(
        self,
        job_id: str,
        *,
        story_id: str,
        production_id: str,
        target_stage: TargetStage,
        extra: dict[str, Any] | None = None,
    ) -> None:
        self.job_repository.update_status(
            job_id,
            status="completed",
            current_stage="completed",
            progress_percent=100,
            story_id=story_id,
            production_id=production_id,
            error=None,
        )
        payload = {
            "job_id": job_id,
            "story_id": story_id,
            "production_id": production_id,
            "target_stage": target_stage,
            **(extra or {}),
        }
        self._publish(
            job_id,
            "job_completed",
            payload,
            current_stage="completed",
            progress_percent=100,
            story_id=story_id,
            production_id=production_id,
        )

    def _run_job(
        self,
        job_id: str,
        request: SourceRequest,
        target_stage: TargetStage,
        story_format: str = "standard",
        pinned_character_ids: list[str] | None = None,
        pause_after_skeleton: bool = False,
    ) -> None:
        story_id: str | None = None
        production_id: str | None = None
        prefetcher: SpeculativeMediaPrefetcher | None = None

        try:
            self.job_repository.update_status(
                job_id,
                status="running",
                current_stage="source",
                progress_percent=5,
            )
            self._publish(
                job_id,
                "stage_changed",
                {"stage": "source", "job_id": job_id},
                current_stage="source",
                progress_percent=5,
            )

            # 1. Source pipeline
            source_result = self.source_pipeline_factory().process(request)
            if not source_result.success or source_result.story is None:
                self._fail_job(
                    job_id,
                    stage=getattr(source_result, "stage", "source"),
                    errors=list(getattr(source_result, "errors", []) or []),
                )
                return

            story = source_result.story
            story_id = story.metadata.story_id
            self._publish(
                job_id,
                "source_completed",
                {"story_id": story_id, "title": story.metadata.title},
                current_stage="screenplay",
                progress_percent=25,
                story_id=story_id,
            )

            # Resolve pinned Character Vault identities (if any).
            pinned_vault_identities = []
            if pinned_character_ids:
                vault_repo = CharacterVaultRepository()
                for vid in pinned_character_ids:
                    rec = vault_repo.get_by_id(vid)
                    if rec is not None:
                        pinned_vault_identities.append(rec.identity)

            # Initialize speculative media prefetcher for media/video jobs.
            if target_stage in {"media", "video"}:
                try:
                    bible = CharacterBibleAgent().build(
                        story,
                        pinned_vault_identities=pinned_vault_identities or None,
                    )
                    img_prov = ImageProviderFactory.create()
                    aud_prov = (
                        AudioProviderFactory.create()
                        if target_stage == "video"
                        else None
                    )
                    prefetcher = SpeculativeMediaPrefetcher(
                        story=story,
                        character_bible=bible,
                        story_format=story_format,
                        image_provider=img_prov,
                        audio_provider=aud_prov,
                        on_scene_ready=lambda p: self._publish(
                            job_id,
                            "scene_asset_ready",
                            p,
                            story_id=story_id,
                            production_id=production_id,
                        ),
                    )
                except Exception:
                    prefetcher = None

            # 2. Screenplay production pipeline
            production_progress = {"percent": 30}

            def on_production_progress(event_name: str, payload: dict[str, Any]) -> None:
                stage_name = None
                if event_name == "stage_changed":
                    stage_name = payload.get("stage")
                    stage_map = {
                        "story_quality": 28,
                        "screenplay": 32,
                        "validation": 58,
                        "story_fidelity": 62,
                        "completed": 65,
                    }
                    production_progress["percent"] = max(
                        production_progress["percent"],
                        stage_map.get(stage_name, production_progress["percent"]),
                    )
                elif event_name == "skeleton_planned":
                    production_progress["percent"] = max(
                        production_progress["percent"], 38
                    )
                elif event_name == "act_chunk_expanded":
                    chunk_index = int(payload.get("chunk_index", 1))
                    total_chunks = max(1, int(payload.get("total_chunks", 1)))
                    pct = 38 + int((chunk_index / total_chunks) * 18)
                    production_progress["percent"] = max(
                        production_progress["percent"], pct
                    )
                    if prefetcher is not None and payload.get("scenes"):
                        prefetcher.submit_scenes(
                            payload["scenes"],
                            global_visual_style=payload.get("global_visual_style"),
                        )

                self._publish(
                    job_id,
                    event_name,
                    payload,
                    current_stage=stage_name,
                    progress_percent=production_progress["percent"],
                    story_id=story_id,
                    production_id=production_id,
                )

            if _accepts_kwarg(self.production_pipeline_factory, "story_format"):
                production_pipeline = self.production_pipeline_factory(
                    story_format=story_format
                )
            else:
                production_pipeline = self.production_pipeline_factory()

            if pause_after_skeleton:
                skeleton = production_pipeline.screenplay_agent.plan_skeleton(
                    story,
                    story_format=story_format,
                )
                with self._lock:
                    self._pending_approvals[job_id] = {
                        "story": story,
                        "skeleton": skeleton,
                        "target_stage": target_stage,
                        "story_format": story_format,
                        "pinned_vault_identities": pinned_vault_identities,
                        "production_pipeline": production_pipeline,
                        "prefetcher": prefetcher,
                    }
                self._publish(
                    job_id,
                    "awaiting_beat_approval",
                    {
                        "job_id": job_id,
                        "story_id": story_id,
                        "skeleton": skeleton.model_dump(mode="json"),
                    },
                    current_stage="awaiting_approval",
                    progress_percent=38,
                    story_id=story_id,
                )
                self.job_repository.update_status(
                    job_id,
                    status="awaiting_approval",
                    current_stage="awaiting_approval",
                    progress_percent=38,
                    story_id=story_id,
                )
                return

            production_result = production_pipeline.process(
                story,
                on_progress=on_production_progress,
            )
            if prefetcher is not None:
                prefetcher.shutdown(wait=True)
                prefetcher = None

            if (
                not production_result.success
                or production_result.production is None
            ):
                self._fail_job(
                    job_id,
                    stage=getattr(production_result, "stage", "production"),
                    errors=list(getattr(production_result, "errors", []) or []),
                    story_id=story_id,
                )
                return

            production = production_result.production
            production_id = production.production_id

            self.production_repository.save(
                production=production,
                story_id=story_id,
                status="screenplay_ready",
            )

            if target_stage == "screenplay":
                self._complete_job(
                    job_id,
                    story_id=story_id,
                    production_id=production_id,
                    target_stage=target_stage,
                )
                return

            # 3. Media or Video stage
            self._execute_media_or_video(
                job_id=job_id,
                story=story,
                production=production,
                story_id=story_id,
                production_id=production_id,
                target_stage=target_stage,
                story_format=story_format,
                pinned_vault_identities=pinned_vault_identities or None,
            )

        except Exception as exc:
            if prefetcher is not None:
                prefetcher.shutdown(wait=False)
            self._fail_job(
                job_id,
                stage="internal_error",
                errors=[str(exc)],
                story_id=story_id,
                production_id=production_id,
            )

    def approve_beats(
        self,
        job_id: str,
        *,
        beats: list[dict[str, Any]] | None = None,
        approved: bool = True,
    ) -> JobRecord:
        job = self.job_repository.get(job_id)
        if job is None:
            raise KeyError(f"Job '{job_id}' not found.")

        with self._lock:
            pending = self._pending_approvals.pop(job_id, None)

        if pending is None or job.status != "awaiting_approval":
            raise ValueError(f"Job '{job_id}' is not awaiting beat approval.")

        if not approved:
            self._fail_job(
                job_id,
                stage="beat_approval",
                errors=["Director rejected the planned beats."],
                story_id=job.story_id,
            )
            updated = self.job_repository.get(job_id)
            assert updated is not None
            return updated

        skeleton = pending["skeleton"]
        if beats:
            by_id = {b.get("scene_id"): b for b in beats if isinstance(b, dict)}
            updated_scenes = []
            for idx, beat in enumerate(skeleton.scenes):
                patch = by_id.get(beat.scene_id) or (
                    beats[idx] if idx < len(beats) and isinstance(beats[idx], dict) else None
                )
                if patch:
                    allowed = {
                        k: v
                        for k, v in patch.items()
                        if k in {
                            "title",
                            "duration_seconds",
                            "purpose",
                            "location",
                            "beat_summary",
                            "emotional_tone",
                            "transition_hint",
                        }
                        and v is not None
                    }
                    updated_scenes.append(beat.model_copy(update=allowed))
                else:
                    updated_scenes.append(beat)
            skeleton = skeleton.model_copy(update={"scenes": updated_scenes})

        self.job_repository.update_status(
            job_id,
            status="running",
            current_stage="screenplay",
            progress_percent=40,
            story_id=job.story_id,
        )
        worker = threading.Thread(
            target=self._resume_after_approval,
            args=(job_id, pending, skeleton),
            daemon=True,
            name=f"story-approve-{job_id}",
        )
        worker.start()
        resumed = self.job_repository.get(job_id)
        assert resumed is not None
        return resumed

    def _resume_after_approval(
        self,
        job_id: str,
        pending: dict[str, Any],
        skeleton,
    ) -> None:
        story = pending["story"]
        story_id = story.metadata.story_id
        target_stage = pending["target_stage"]
        story_format = pending["story_format"]
        pinned_vault_identities = pending["pinned_vault_identities"]
        production_pipeline = pending["production_pipeline"]
        prefetcher = pending["prefetcher"]
        production_id: str | None = None

        try:
            def on_progress(event_name: str, payload: dict[str, Any]) -> None:
                if (
                    event_name == "act_chunk_expanded"
                    and prefetcher is not None
                    and payload.get("scenes")
                ):
                    prefetcher.submit_scenes(
                        payload["scenes"],
                        global_visual_style=payload.get("global_visual_style"),
                    )
                self._publish(
                    job_id,
                    event_name,
                    payload,
                    story_id=story_id,
                    production_id=production_id,
                )

            production = production_pipeline.screenplay_agent.expand_from_skeleton(
                story,
                skeleton,
                on_progress=on_progress,
                story_format=story_format,
            )
            if prefetcher is not None:
                prefetcher.shutdown(wait=True)
                prefetcher = None

            production = production_pipeline._normalize_production(
                production=production,
                story=story,
            )
            validation = production_pipeline._validate_production(
                production=production,
                story=story,
            )
            if not production_pipeline._validation_passed(validation):
                self._fail_job(
                    job_id,
                    stage="production_validation",
                    errors=production_pipeline._get_validation_errors(validation),
                    story_id=story_id,
                )
                return

            production_id = production.production_id
            self.production_repository.save(
                production=production,
                story_id=story_id,
                status="screenplay_ready",
            )

            if target_stage == "screenplay":
                self._complete_job(
                    job_id,
                    story_id=story_id,
                    production_id=production_id,
                    target_stage=target_stage,
                )
                return

            self._execute_media_or_video(
                job_id=job_id,
                story=story,
                production=production,
                story_id=story_id,
                production_id=production_id,
                target_stage=target_stage,
                story_format=story_format,
                pinned_vault_identities=pinned_vault_identities or None,
            )
        except Exception as exc:
            if prefetcher is not None:
                prefetcher.shutdown(wait=False)
            self._fail_job(
                job_id,
                stage="internal_error",
                errors=[str(exc)],
                story_id=story_id,
                production_id=production_id,
            )

    @staticmethod
    def _fallback_story_for_render(
        story_id: str,
        production: ProductionStory,
    ) -> CanonicalStory:
        characters = [
            Character(
                character_id=cid,
                name=cid,
                tamil_name=None,
                role="protagonist" if idx == 0 else "supporting",
                species="human",
                age_description=None,
                personality=[],
                appearance=None,
                abilities=[],
                relationships=[],
                voice_notes=None,
            )
            for idx, cid in enumerate(production.characters)
        ]
        return CanonicalStory(
            metadata=StoryMetadata(
                story_id=story_id,
                title=production.title,
                tamil_title=production.tamil_title,
                language=production.language,
                age_group="6-8",
                category="original",
                tags=[],
                estimated_duration_minutes=max(
                    1, production.target_duration_minutes
                ),
            ),
            source=SourceInfo(
                source_id=f"src_{story_id}",
                source_type="original",
                url=None,
                title=production.title,
                author=None,
                publisher=None,
                language="ta",
                fetched_at=None,
                content_hash=None,
            ),
            rights=RightsInfo(
                status="ALLOWED",
                reason="Blackboard render fallback",
                license_name=None,
                attribution_required=False,
                attribution_text=None,
                human_review_required=False,
            ),
            characters=characters,
            scenes=[],
            learning=LearningInfo(
                moral=None,
                values=[],
                vocabulary=[],
                quiz=[],
            ),
            content_warnings=[],
            created_by="Kadhai Koodu Story Factory",
            schema_version="1.0.0",
        )

    def _run_render_job(
        self,
        job_id: str,
        production_id: str,
        target_stage: Literal["media", "video"],
    ) -> None:
        story_id: str | None = None
        try:
            record = self.production_repository.get_by_id(production_id)
            if record is None:
                self._fail_job(
                    job_id,
                    stage="render_lookup",
                    errors=[f"Production '{production_id}' not found."],
                    production_id=production_id,
                )
                return

            story_id = record.story_id
            story = self.story_repository.get(story_id)
            if story is None:
                story = self._fallback_story_for_render(
                    story_id,
                    record.production,
                )

            self.job_repository.update_status(
                job_id,
                status="running",
                current_stage=target_stage,
                progress_percent=15,
                story_id=story_id,
                production_id=production_id,
            )
            self._publish(
                job_id,
                "stage_changed",
                {"stage": target_stage, "job_id": job_id, "re_render": True},
                current_stage=target_stage,
                progress_percent=15,
                story_id=story_id,
                production_id=production_id,
            )

            render_format = self._infer_render_story_format(record)
            self._execute_media_or_video(
                job_id=job_id,
                story=story,
                production=record.production,
                story_id=story_id,
                production_id=production_id,
                target_stage=target_stage,
                story_format=render_format,
            )
        except Exception as exc:
            self._fail_job(
                job_id,
                stage="internal_error",
                errors=[str(exc)],
                story_id=story_id,
                production_id=production_id,
            )

    def _execute_media_or_video(
        self,
        *,
        job_id: str,
        story: CanonicalStory,
        production: ProductionStory,
        story_id: str,
        production_id: str,
        target_stage: Literal["media", "video"],
        story_format: str = "standard",
        pinned_vault_identities=None,
    ) -> None:
        if _accepts_kwarg(self.media_production_pipeline_factory, "story_format"):
            media_pipeline = self.media_production_pipeline_factory(
                production_id,
                story_format=story_format,
            )
        else:
            media_pipeline = self.media_production_pipeline_factory(production_id)
        asset_pipe = getattr(media_pipeline, "media_asset_pipeline", None)
        if asset_pipe is not None and hasattr(asset_pipe, "production_id"):
            asset_pipe.production_id = production_id

        def on_media_video_progress(event_name: str, payload: dict[str, Any]) -> None:
            pct_map = {
                "character_bible_built": 72,
                "images_completed": 85 if target_stage == "video" else 95,
                "audio_completed": 92,
                "video_completed": 98,
            }
            stage_name = (
                payload.get("stage")
                if event_name == "stage_changed"
                else None
            )
            self._publish(
                job_id,
                event_name,
                payload,
                current_stage=stage_name,
                progress_percent=pct_map.get(event_name),
                story_id=story_id,
                production_id=production_id,
            )

        if target_stage == "media":
            self._publish(
                job_id,
                "stage_changed",
                {"stage": "media"},
                current_stage="media",
                progress_percent=68,
                story_id=story_id,
                production_id=production_id,
            )
            media_kwargs: dict[str, Any] = {
                "on_progress": on_media_video_progress,
            }
            if pinned_vault_identities is not None and _accepts_kwarg(
                media_pipeline.process, "pinned_vault_identities"
            ):
                media_kwargs["pinned_vault_identities"] = pinned_vault_identities
            media_result = media_pipeline.process(
                story,
                production,
                **media_kwargs,
            )
            self.production_repository.save(
                production=production,
                story_id=story_id,
                character_bible=getattr(media_result, "character_bible", None),
                image_manifest=getattr(media_result, "manifest", None),
                status="media_ready" if media_result.success else "media_failed",
            )
            if not media_result.success:
                self._fail_job(
                    job_id,
                    stage=getattr(media_result, "stage", "media"),
                    errors=list(getattr(media_result, "errors", []) or []),
                    story_id=story_id,
                    production_id=production_id,
                )
                return

            self._complete_job(
                job_id,
                story_id=story_id,
                production_id=production_id,
                target_stage=target_stage,
            )
            return

        # target_stage == "video"
        if _accepts_kwarg(self.story_video_pipeline_factory, "story_format"):
            story_video_pipeline = self.story_video_pipeline_factory(
                media_pipeline,
                story_format=story_format,
            )
        else:
            story_video_pipeline = self.story_video_pipeline_factory(media_pipeline)
        video_result = story_video_pipeline.process(
            story,
            production,
            on_progress=on_media_video_progress,
        )
        self.production_repository.save(
            production=production,
            story_id=story_id,
            character_bible=getattr(video_result, "character_bible", None),
            image_manifest=getattr(video_result, "image_manifest", None),
            audio_manifest=getattr(video_result, "audio_manifest", None),
            video_manifest=getattr(video_result, "video_manifest", None),
            status="video_ready" if video_result.success else "video_failed",
        )
        if not video_result.success:
            self._fail_job(
                job_id,
                stage="video",
                errors=list(getattr(video_result, "errors", []) or []),
                story_id=story_id,
                production_id=production_id,
            )
            return

        video_manifest = getattr(video_result, "video_manifest", None)
        self._complete_job(
            job_id,
            story_id=story_id,
            production_id=production_id,
            target_stage=target_stage,
            extra={
                "final_video_path": getattr(
                    video_manifest, "final_video_path", None
                )
            },
        )

    def stream_events(
        self,
        job_id: str,
        *,
        poll_timeout: float = 1.0,
    ) -> Iterator[str] | None:
        if self.job_repository.get(job_id) is None:
            return None

        sub_queue = self._subscribe(job_id)

        def iterator() -> Iterator[str]:
            sent_count = 0
            try:
                snapshot = self.job_repository.get(job_id)
                if snapshot is None:
                    return

                for item in snapshot.events:
                    sent_count += 1
                    yield _format_sse(item["event"], item["data"])
                    if item["event"] in {"job_completed", "job_failed"}:
                        return

                if snapshot.status in {"completed", "failed"}:
                    return

                while True:
                    try:
                        message = sub_queue.get(timeout=poll_timeout)
                    except queue.Empty:
                        try:
                            latest = self.job_repository.get(job_id)
                        except sqlite3.OperationalError:
                            yield ": keepalive\n\n"
                            continue
                        if latest is None:
                            return
                        if len(latest.events) > sent_count:
                            for item in latest.events[sent_count:]:
                                sent_count += 1
                                yield _format_sse(item["event"], item["data"])
                                if item["event"] in {"job_completed", "job_failed"}:
                                    return
                        if latest.status in {"completed", "failed"}:
                            return
                        yield ": keepalive\n\n"
                        continue

                    sent_count += 1
                    yield _format_sse(message["event"], message["data"])
                    if message["event"] in {"job_completed", "job_failed"}:
                        return
            finally:
                self._unsubscribe(job_id, sub_queue)

        return iterator()


_DEFAULT_JOB_MANAGER: StoryJobManager | None = None
_JOB_MANAGER_LOCK = threading.Lock()


def get_job_manager() -> StoryJobManager:
    global _DEFAULT_JOB_MANAGER
    with _JOB_MANAGER_LOCK:
        if _DEFAULT_JOB_MANAGER is None:
            _DEFAULT_JOB_MANAGER = StoryJobManager()
        return _DEFAULT_JOB_MANAGER
