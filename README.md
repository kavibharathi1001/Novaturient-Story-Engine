<div align="center">
  <img src="app/static/studio/novaturient-logo.png" alt="Novaturient Story Engine" width="92" />
  <h1>Novaturient Story Engine</h1>
  <p><strong>A Tamil-First Multi-Agent Story Understanding &amp; Animated Production Engine</strong></p>
  <p>
    <img src="https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white" alt="Python 3.13" />
    <img src="https://img.shields.io/badge/FastAPI-SSE%20%2B%20REST-009688?logo=fastapi&logoColor=white" alt="FastAPI" />
    <img src="https://img.shields.io/badge/SQLite-Blackboard%20State-003B57?logo=sqlite&logoColor=white" alt="SQLite Blackboard" />
    <img src="https://img.shields.io/badge/Tests-273%20Passing-22c55e" alt="273 Passing Tests" />
    <img src="https://img.shields.io/badge/Runtime-CPU%20Friendly%20(8GB%20RAM)-f59e0b" alt="CPU Friendly" />
  </p>
</div>

---

## Executive Summary

**Novaturient Story Engine** is an end-to-end, provider-independent AI storytelling and cartoon production system that transforms raw text, web articles, or `.pdf` storybooks into structured, culturally grounded **Tamil animated videos**—supporting both **60–120s YouTube Shorts** (`6 scenes`) and **7–9 minute Standard episodes** (`16–20 scenes`).

Most generative storytelling demos fail in production for five predictable engineering reasons:
1. **Single-shot LLM truncation & drift:** Asking one prompt for an entire multi-scene screenplay triggers `finish_reason=length`, weak pacing, and dropped plot endings.
2. **Character identity collapse:** Generating isolated text-to-image prompts causes characters to change clothes, age, and appearance every scene.
3. **Brittle rate-limit & schema crashes:** Free/low-tier LLM endpoints reject deeply nested strict JSON schemas or fail under tight TPM (tokens-per-minute) windows.
4. **Non-resumable, wasteful renders:** Editing one line of dialogue forces the entire production—all images, audio, and video—to regenerate from scratch.
5. **Regional-language neglect:** Treating Tamil as a literal post-hoc translation breaks natural spoken narration, grammar, and cultural rhythm.

**Novaturient Story Engine** solves these as a **systems-engineering problem**: composing deterministic workflows, bounded autonomous agents, a **SQLite Blackboard**, **SHA-256 content-addressed checkpoints**, **speculative parallel prefetching**, and **human-in-the-loop (HITL) control** into a single local-first studio that runs reliably on **Windows / Python 3.13 / 8 GB RAM / Intel i3 CPU (no NVIDIA GPU)**.

---

## System Architecture

```mermaid
flowchart TB
    subgraph Ingest["1. Deterministic Ingestion & Provenance"]
        Src["Raw Text / URL / PDF (.pdf)"] --> Ext["FetchAgent / PDFAgent\n-> ExtractionAgent -> RightsAgent"]
        Ext --> Anal["SourceAnalysisAgent\n(Structured Beat Extraction)"]
        Anal --> Adapt["StoryAgent\n(Tamil Adaptation + Bounded Excerpt)"]
        Adapt --> Val1["ValidationAgent + ContentQualityAgent"]
    end

    Val1 --> BB[("SQLite Blackboard\nstories · productions · story_jobs · character_vault")]

    subgraph PlanExec["2. Multi-Agent Screenplay & Latency Hiding"]
        BB --> Plan["Beat Planner\n(SceneSkeleton: 6 or 18 beats)"]
        Plan -->|"Optional HITL Pause"| Gate{"Director Beat-Approval Gate\n(Edit Beats in /novaturient)"}
        Gate --> Chunk["Act-Chunked Workers\n(3 scenes/call + rolling tail + bisection)"]
        Chunk -->|"SSE act_chunk_expanded"| Prefetch["Speculative Parallel Prefetcher\n(ThreadPoolExecutor: Images + Piper TTS)"]
        Chunk --> Eval["Hybrid Evaluator-Optimizer\n(Deterministic Norm -> Validation -> Fidelity -> Batch Repair)"]
    end

    subgraph Media["3. Narrative-to-Visual Intelligence & Self-Healing Media"]
        Eval --> Bible["CharacterBibleAgent\n(+ Pinned Character Vault Anchors)"]
        Bible --> N2V["5-Layer ScenePromptBuilder\n(English Visuals / Tamil Spoken Script)"]
        N2V --> Img["Pluggable Image Providers\n(Pollinations · NVIDIA NIM · HF · Storybook)"]
        Prefetch --> Img
        Img --> Critic["Self-Healing Visual Critic\n(Pillow QA + Auto-Regenerate Flagged Frame)"]
        Eval --> AudioRouter["Capability Audio Router\n(Narration/Dialogue -> TTS | Music/SFX -> Safe Defer)"]
    end

    subgraph Video["4. Deterministic Assembly & Production QA"]
        Critic --> Comp["VideoAnimationProvider\n(FFmpeg Ken Burns · Static · Colab Wan Bridge)"]
        AudioRouter --> Mix["Multi-Track Audio Mixer\n(Speech + Sidechain-Ducked BGM + loudnorm)"]
        Comp --> Concat["FFmpeg xfade / acrossfade Assembly\n(SHA-256 Scene & Final Checkpoints)"]
        Mix --> Concat
        Concat --> QA["ProductionQAService\n(0-100 Cross-Stage Score + Repair List)"]
    end

    QA --> UI["Dark-Mode Live Studio (/novaturient)\nSSE Progress · Live Tamil Editor · Inline MP4"]
Multi-Agent Patterns & Working AlgorithmsRather than forcing a single monolithic ReAct loop across the whole pipeline (which burns quota and increases variance), every stage uses the exact agent pattern suited to its determinism and latency profile:1. Deterministic Prompt Chaining + Rule Gates (Ingestion & Fidelity)Pipeline: FetchAgent / PDFAgent -> ExtractionAgent -> RightsAgent -> SourceAnalysisAgent -> StoryAgent -> ValidationAgent.Bounded Source-Excerpt Algorithm: StoryAgent receives both the structured SourceStoryAnalysis JSON and a bounded 1,600-character excerpt preserving the beginning, middle conflict, and exact ending of the source text. This prevents compression loss of Tamil idioms and original endings while staying lean on prompt tokens.2. Two-Stage Planner + Act-Chunked Workers (Screenplay Generation)Stage A — Beat Planner (plan_skeleton): Generates a compact SceneSkeleton (6 scenes for short, 18 scenes for standard) with deterministic duration rebalancing into [60, 120]s or [420, 540]s before expanding prose.Stage B — Act-Chunked Workers (expand_from_skeleton): Expands DEFAULT_ACT_CHUNK_SIZE = 3 scenes per structured call, injecting:Per-scene Tamil narration word-count floor: min_words = ceil(1.5 * duration_seconds) + safety_bufferA rolling 1-scene continuity tail (previous scene's title, final narration line, emotional tone, and transition) to eliminate abrupt act jumps.Adaptive Chunk Bisection Algorithm: If any multi-scene chunk hits finish_reason == "length" (common with reasoning models emitting Tamil UTF-8 tokens), the worker automatically bisects the chunk (3 -> [2, 1] -> [1, 1]) and finishes cleanly instead of failing the job.3. Proactive 90% Sliding-Window TPM Pacer & Dual-Mode Schema GuardAlgorithm (SlidingWindowTPMLimiter): Maintains a thread-safe deque[(timestamp, tokens)] over a 60s sliding window, pre-reserving estimated tokens (chars // 3 + max_completion_tokens) and reconciling against exact API usage (prompt_tokens + completion_tokens) on completion. When rolling usage reaches 90% of GROQ_TPM_BUDGET, the engine sleeps only the exact seconds until the oldest ledger entry exits the window—eliminating reactive 429 retry storms.Schema Resilience: Automatically augments Pydantic v2 JSON schemas so every $defs object satisfies OpenAI/Groq strict: true (required includes all properties, additionalProperties: false). If a provider rejects strict JSON Schema, GroqProvider switches once to json_object mode with an auto-generated compact schema guide while keeping rate-limit retries isolated from schema retries.4. Hybrid Evaluator-Optimizer (Deterministic First, LLM Second)Zero-Cost Normalization: Before calling any LLM evaluator, ProductionPipeline._normalize_production() deterministically maps Tamil/English character names ("மீரா", "Meera") back to canonical IDs ("C1"), deduplicates character lists, and auto-fits natural Tamil narration durations within active format bounds.Layered Gates: ProductionValidationAgent (structural/duration/word-count) runs first; StoryFidelityAgent (semantic event & ending check, with split-check fallback on long scripts) runs only after structural validation passes.Grouped Batch Repair: Repairs failing scenes in batches of batch_size = 3 (falling back to batch_size = 1 per scene only on batch failure), reducing repair LLM calls by ~3x.5. Blackboard Shared State + HITL CheckpointingShared Typed State: CanonicalStory, ProductionStory, CharacterBible, JobState, and CharacterVault live in SQLite (PRAGMA journal_mode=TRUNCATE, busy_timeout=30000, thread RLock, and transient retry wrapper for Windows stability).Director Beat-Approval Gate: When pause_after_skeleton=true, execution pauses at awaiting_approval and streams awaiting_beat_approval via SSE so the creator can edit scene titles, durations, tones, and beat summaries in /novaturient before resuming via POST /api/v1/jobs/{job_id}/approve-beats.Live Single-Scene Edit & AI Rewrite: PATCH /api/v1/productions/{id}/scenes/{scene_id} validates edits live; POST .../rewrite rewrites only the selected scene with neighboring continuity context.6. Speculative Parallel Prefetching (Latency Hiding)As soon as act_chunk_expanded emits a completed chunk of scenes, SpeculativeMediaPrefetcher (ThreadPoolExecutor(max_workers=2)) begins rendering scene images and Piper Tamil narration in the background—turning LLM TPM wait windows into finished media and streaming scene_asset_ready events live to the browser.7. Narrative-to-Visual Intelligence + Self-Healing Visual Critic + Character Vault5-Layer Visual Prompting: Separates Narrative Context (with preceding-scene cue), Character Identity Lock (CharacterVisualIdentity.visual_prompt_anchor), Emotional & Action Context, Cinematic Framing, and Negative Prompt Hygiene.Bilingual Split: Spoken scripts (title, narration, dialogue) remain in natural Tamil for Piper/Edge TTS, while visual fields (visual_description, camera_direction, character_actions) are generated in vivid English so diffusion models render accurate scenes.Self-Healing Visual Critic (VisualCriticService): Inspects every generated PNG locally via Pillow (readability, exact dimensions, pixel standard-deviation variance to catch blank/solid frames, edge density, and soft character palette alignment). Any flagged frame triggers 1 automatic cache-bypassing regeneration before video assembly.Episodic Character Vault: Creators can pin characters from Episode 1 into character_vault so Episode 2+ reuses the exact CharacterVisualIdentity anchor verbatim.8. Content-Addressed SHA-256 Checkpoints & Capability Media RoutingSelective Re-Rendering: Every image, audio, scene video, and final MP4 checkpoint is fingerprinted by SHA-256(asset_spec + provider_context). Editing Scene 3 and clicking Re-Render Images -> Assemble Video reuses unchanged scenes from disk and regenerates only Scene 3.Capability Audio Router: Routes narration and dialogue to TTS providers (piper / edge_tts) and safely defers music / sound_effect specs so non-speech metadata never crashes TTS.Motion & Audio Mixing: VideoAnimationProvider abstracts static, offline CPU ffmpeg_motion (camera-direction-driven Ken Burns zoompan), and colab_wan (Drive queue / HTTP hero-scene offloading with automatic local fallback). FFmpegService chains xfade/acrossfade transitions and mixes speech + sidechain-ducked background music (sidechaincompress + amix + loudnorm).Core Data ContractsAll schemas inherit StrictSchemaModel (ConfigDict(extra="forbid")), enforcing strict structural validation across every agent boundary:CanonicalStory: metadata, source, rights, characters: list[Character], scenes: list[Scene], learning, content_warnings.SceneSkeleton: Lightweight beat plan (scenes: list[SceneBeatOutline]) bridging CanonicalStory and Act Workers.ProductionStory: Full scene-by-scene screenplay (ProductionScene with narration, dialogue, characters, location, camera_direction, visual_description, transition, duration_seconds).CharacterVisualIdentity: Structured visual bible (species, age_description, hair_description, clothing_description, primary_colors, accessories, visual_prompt_anchor).ProductionQualityReport: Cross-stage QA output (quality_score: 0..100, status: PASS|WARN|FAIL, story_metrics, screenplay_metrics, visual_metrics, audio_metrics, video_metrics, issues, recommended_repairs).Repository StructurePlaintext├── app/
│   ├── main.py                              # FastAPI app, /health, /novaturient & /studio mounts
│   ├── settings.py                          # Pydantic BaseSettings & story format presets
│   ├── agents/                              # SourceAnalysis, Story, Screenplay, Fidelity, Validation, CharacterBible, VisualConsistency, PDF, Fetch, Rights
│   ├── api/                                 # /api/v1/jobs (+ /pdf, /stream, /approve-beats), /productions (+ /render, /quality-report, /assets), /characters/vault, /stories
│   ├── llm/                                 # LLMProvider ABC, GroqProvider (90% TPM pacer + strict/fallback schema)
│   ├── orchestrator/                        # Source, Production, MediaProduction, MediaAsset, AudioAsset, VideoAssembly, StoryVideo, StoryToVideo
│   ├── schemas/                             # Strict Pydantic v2 contracts (CanonicalStory, SceneSkeleton, ProductionStory, CharacterBible, QualityReport)
│   ├── services/                            # SQLite Blackboard repos, StoryJobManager, SpeculativePrefetch, VisualCritic, ProductionQA, Image/Audio/Animation providers, FFmpeg, SHA-256 checkpoints
│   └── static/studio/                       # Zero-build dark-mode Live Studio UI (index.html, styles.css, app.js, novaturient-logo.png)
├── data/                                    # SQLite DB, SHA-256 checkpoints, sample Tamil stories, optional music/
├── models/piper/                            # Local Tamil Piper ONNX voice model (ta_IN-rasa_male-medium.onnx)
├── scripts/                                 # CLI batch runner (produce_story_video.py)
├── tests/                                   # 273+ unit, integration, and FastAPI TestClient tests
└── tools/ffmpeg/                            # Optional bundled Windows ffmpeg/ffprobe binaries
Quickstart1. Install DependenciesPowerShellpython -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Confirm ffmpeg/ffprobe are available on PATH (or in tools/ffmpeg/) and the Tamil Piper ONNX model is placed under models/piper/.2. Configure .envCode snippet# LLM + Proactive 90% Sliding-Window TPM Pacer
GROQ_API_KEY=your_groq_api_key
GROQ_MODEL=openai/gpt-oss-20b
GROQ_TPM_BUDGET=8000
GROQ_TPM_SOFT_LIMIT_RATIO=0.90

# Format & Visual Direction
STORY_FORMAT=short                      # short (60-120s, 6 scenes) | standard (7-9m, 18 scenes)
SHORT_ASPECT_RATIO=9:16                 # 9:16 (1080x1920) | 16:9 (1920x1080)
CARTOON_STYLE_PRESET=ghibli_2d          # ghibli_2d | pixar_3d | indian_storybook

# Pluggable Image Provider: pollinations | nvidia_nim | huggingface | storybook (offline)
IMAGE_PROVIDER=pollinations
POLLINATIONS_API_KEY=sk_your_key_here
# NVIDIA_API_KEY=nvapi_your_key_here
# HF_TOKEN=hf_your_token_here

# Tamil TTS: piper (offline ONNX) | edge_tts | mock
AUDIO_PROVIDER=piper

# Video Motion & Transitions
ANIMATION_PROVIDER=ffmpeg_motion        # ffmpeg_motion | static | colab_wan
VIDEO_TRANSITION_STYLE=xfade            # xfade | cut
VIDEO_TRANSITION_DURATION=0.5

# Optional Mood-Matched Local Background Music
BACKGROUND_MUSIC_DIR=data/music
BACKGROUND_MUSIC_VOLUME=0.14
3. Launch the Live StudioPowerShell.\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000
Open http://127.0.0.1:8000/novaturient (or /studio) to:
1.Paste Tamil/English text, enter a URL, or upload a .pdf storybook.
2.Optionally enable Director Beat-Approval Gate or pin recurring heroes from the Character Vault.
3.Watch live SSE progress (skeleton_planned -> act_chunk_expanded -> scene_asset_ready -> visual_critic_completed -> job_completed).
4.Edit any scene live, run single-scene AI rewrites, inspect the Production QA Report, and selectively re-render only modified scenes into a final MP4.



Endpoint,Method,Description
"/novaturient, /studio",GET,Live 3-column dark-mode Storyboard & Tamil Script Workbench
/health,GET,"Service status + active image_provider, cartoon_style_preset, animation_provider"
/api/v1/jobs,POST,"Submit async text/URL job (202 Accepted; supports story_format, pause_after_skeleton, pinned_character_ids)"
/api/v1/jobs/pdf,POST,Upload .pdf storybook (up to 20 MB) into the async SSE pipeline
/api/v1/jobs/{job_id},GET,"Poll job status, progress percentage, and event log"
/api/v1/jobs/{job_id}/stream,GET,Native Server-Sent Events (text/event-stream) with persisted event replay
/api/v1/jobs/{job_id}/approve-beats,POST,Submit edited beats and resume a paused Director Gate job
/api/v1/productions,GET,List persisted Blackboard productions
/api/v1/productions/{id},GET,"Fetch full ProductionStory, CharacterBible, and media/video manifests"
/api/v1/productions/{id}/scenes/{scene_id},PATCH,Live HITL scene edit + deterministic validation feedback
/api/v1/productions/{id}/scenes/{scene_id}/rewrite,POST,Single-scene AI rewrite with surrounding continuity context
/api/v1/productions/{id}/render,POST,Selective SHA-256 re-render (media or video) with active-job deduplication
/api/v1/productions/{id}/quality-report,GET,Cross-stage ProductionQualityReport (0–100)
/api/v1/productions/{id}/assets/image/{scene_id},GET,Manifest-verified scene PNG asset endpoint
/api/v1/productions/{id}/assets/video,GET,Manifest-verified assembled MP4 video stream
/api/v1/characters/vault,GET / POST,List or save recurring CharacterVisualIdentity profiles
/api/v1/characters/vault/{vault_id},DELETE,Remove a saved vault character




# 1. Static bytecode check

.\.venv\Scripts\python.exe -m compileall -q app

# 2. Full unit, agent, checkpoint, & FastAPI TestClient suite (273+ tests)

.\.venv\Scripts\python.exe -m pytest -q

Design Principles & Hardware PhilosophyStory 
First & Narrative Fidelity: Visuals serve the narrative; deterministic validation and fidelity gates protect original events, character relationships, and endings.

Local-First & Cost-Aware: Engineered to run smoothly on an 8 GB RAM / Intel i3 CPU laptop without a dedicated GPU—with full offline fallbacks (StorybookImageProvider, local Piper ONNX TTS, FFmpegMotionAnimationProvider) and pluggable cloud providers.

Zero-Lock-In Abstraction: Every external dependency (LLM, Image, TTS, Video Animation) sits behind a clean Python interface so models can be swapped via .env without touching orchestration logic.