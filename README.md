<div align="center">

<img src="app/static/studio/novaturient-logo.png" alt="Novaturient Story Engine Logo" width="96" />

# Novaturient Story Engine

**Tamil-First Multi-Agent AI Story & Cartoon Production Studio**

<p>
  <a href="#quick-start"><img src="https://img.shields.io/badge/Python-3.13-3776AB?style=flat&logo=python&logoColor=white" alt="Python 3.13" /></a>
  <a href="#api--real-time-sse-reference"><img src="https://img.shields.io/badge/FastAPI-Async%20SSE-009688?style=flat&logo=fastapi&logoColor=white" alt="FastAPI Async SSE" /></a>
  <a href="#verification--testing"><img src="https://img.shields.io/badge/Pytest-273%20Passed-2EA44F?style=flat" alt="Pytest 273 Passed" /></a>
  <a href="#hardware-efficiency--graceful-degradation"><img src="https://img.shields.io/badge/Runtime-CPU%20First%208GB%20RAM-F59E0B?style=flat" alt="CPU First 8GB RAM" /></a>
  <a href="#author"><img src="https://img.shields.io/badge/Copyright-%C2%A9%202026%20Kavibharathi-111827?style=flat" alt="Copyright 2026 Kavibharathi" /></a>
</p>

*Deterministic multi-agent orchestration that transforms raw text, web URLs, or `.pdf` storybooks into narrated, animated Tamil YouTube Shorts (`60–120s`) and episodic cartoon stories (`7–9 min`)—engineered to run reliably on consumer CPU hardware.*

<br />

<img src="[readmeassets/studio-ui.jpg](https://github.com/kavibharathi1001/kadhai-koodu-story-factory/tree/48a502235a858b2c4dccf70d792c4347695b17da/readmeassets)" alt="Novaturient Story Engine Live Studio UI" width="100%" />

</div>

---

## Sample Generated Output

- **Tamil Cartoon Short (End-to-End Pipeline Output)**: [Watch Sample MP4 (`readmeassets/demo-short.mp4`)](readmeassets/demo-short.mp4)
  <!-- Optional: Drag & drop your .mp4 in the GitHub web editor below this line to render an inline playable video player -->

---

## Executive Overview

Most AI storytelling demos wrap a single LLM prompt around an image API and fail in production due to context truncation, character drift, rate-limit crashes, or full-pipeline re-runs after a single line edit.

**Novaturient Story Engine** solves these failure modes as a **stateful, contract-driven multi-agent production system**. It separates narrative planning, cinematic screenplay synthesis, visual direction, episodic character memory, audio routing, quality inspection, and FFmpeg video assembly into specialized agents coordinated over a persistent SQLite **Blackboard** with real-time **Server-Sent Events (SSE)** streaming and **Human-in-the-Loop (HITL)** editorial control.

### Key Capabilities
- **Multi-Source Ingestion**: Accepts original Tamil/English prompts, web URLs, or uploaded `.pdf` storybooks (up to 20 MB) via live SSE jobs.
- **Dual Production Formats**:
  - **`short`**: 5–8 scenes, `60–120s` runtime (target 6 scenes / 90s), `9:16` (`1080×1920`) vertical Shorts or `16:9` widescreen.
  - **`standard`**: Multi-act episodic cartoon format (`7–9 min`).
- **Live Zero-Build Studio UI (`/novaturient` & `/studio`)**: Dark-mode 3-column workspace with live SSE progress, scene-level Tamil script & visual editor, AI scene rewrite, Director Beat-Approval Gate, Character Vault, QA drawer, and selective re-render controls.
- **CPU-First, Offline-Resilient**: Built and verified on Windows, Python 3.13, Intel i3 CPU, 8 GB RAM, and **no discrete GPU**, with pluggable cloud providers (`Pollinations FLUX`, `NVIDIA NIM`, optional `Colab Wan` hero-scene bridge) and full offline fallbacks (`StorybookImageProvider`, local `Piper` Tamil ONNX TTS, `FFmpeg` Ken Burns motion).
  
---

## System Architecture

```mermaid
flowchart TB
    subgraph Client["Studio UI (/novaturient | /studio)"]
        UI["3-Column Live Editor + SSE Stream + QA Drawer"]
    end

    subgraph API["FastAPI Control Plane"]
        JOBS["Job & PDF Endpoints (/api/v1/jobs)"]
        PROD["Production & Selective Render API (/api/v1/productions)"]
        VAULT_API["Character Vault API (/api/v1/characters/vault)"]
        SSE["Real-Time SSE Event Stream (/jobs/{id}/stream)"]
    end

    subgraph State["Blackboard & Episodic Memory (SQLite)"]
        DB_PROD[("productions")]
        DB_JOBS[("story_jobs")]
        DB_VAULT[("character_vault")]
        CKPT[("SHA-256 Asset Checkpoints")]
    end

    subgraph Agents["Multi-Agent Orchestration Layer"]
        TPM["90% Sliding-Window TPM Pacer"]
        STORY["1. StoryAgent (CanonicalStory)"]
        FIDELITY["2. StoryFidelityAgent (Source Verification)"]
        CHAR["3. CharacterBibleAgent + Vault Lookup"]
        PLANNER["4. Beat Planner (SceneSkeleton)"]
        GATE{"Director Beat-Approval Gate (Optional HITL)"}
        WORKERS["5. Act-Chunked Screenplay Workers (Adaptive Bisection)"]
        VISUAL["6. VisualConsistencyAgent + 5-Layer ScenePromptBuilder"]
        PREFETCH["7. SpeculativeMediaPrefetcher (2-Worker ThreadPool)"]
        CRITIC["8. VisualCriticService (Local Pillow Self-Healing)"]
    end

    subgraph Media["Pluggable Media & Assembly Layer"]
        IMG["Image Providers: Pollinations FLUX | NVIDIA NIM | Storybook Fallback"]
        AUDIO["Capability Audio Router: Piper Tamil ONNX TTS + BGM Ducking + loudnorm"]
        MOTION["Animation Providers: FFmpeg Ken Burns | Static | Colab Wan Bridge"]
        FFMPEG["VideoAssemblyPipeline (xfade / acrossfade -> Final MP4)"]
        QA["ProductionQAService (Continuity & Contract Audit)"]
    end

    UI <--> JOBS & PROD & VAULT_API
    SSE --> UI
    JOBS --> DB_JOBS
    PROD --> DB_PROD
    VAULT_API --> DB_VAULT

    JOBS --> STORY
    STORY --> FIDELITY --> CHAR
    DB_VAULT -. "Pinned visual_prompt_anchor" .-> CHAR
    CHAR --> PLANNER --> GATE
    GATE -- "Approved / Auto" --> WORKERS
    GATE -. "Paused: awaiting_beat_approval" .-> SSE
    WORKERS --> VISUAL --> PREFETCH

    TPM -. "Proactive Token Budget Control" .-> STORY & FIDELITY & PLANNER & WORKERS
    PREFETCH --> IMG --> CRITIC
    CRITIC -- "Flagged / Blank (Max 1 Regen)" --> IMG
    CRITIC --> CKPT
    CKPT --> MOTION
    WORKERS --> AUDIO
    MOTION & AUDIO --> FFMPEG --> QA --> DB_PROD
    QA --> SSE
```

---

## Agent Working Flow & Execution Algorithm

The pipeline executes asynchronously inside a thread-backed `StoryJobManager`, publishing typed lifecycle events to `story_jobs` so the UI updates in real time without blocking HTTP workers.

```mermaid
sequenceDiagram
    autonumber
    actor Director as User / Director UI
    participant API as FastAPI + StoryJobManager
    participant BB as SQLite Blackboard
    participant LLM as Story / Fidelity / Screenplay Agents
    participant Prefetch as SpeculativeMediaPrefetcher
    participant Critic as VisualCriticService
    participant FFmpeg as Audio + VideoAssemblyPipeline

    Director->>API: POST /api/v1/jobs (or /jobs/pdf)
    API->>BB: Create job_record (queued) + deduplicate active renders
    API-->>Director: 202 Accepted (job_id)
    Director->>API: GET /api/v1/jobs/{id}/stream (SSE)

    API->>LLM: Stage 1-2: Extract CanonicalStory + StoryFidelityAgent check
    LLM->>BB: Persist CanonicalStory + bounded source excerpt
    API->>LLM: Stage 3: Build CharacterBible + hydrate pinned Character Vault anchors
    API->>LLM: Stage 4: Beat Planner -> SceneSkeleton

    opt Director Beat-Approval Gate enabled (pause_after_skeleton=true)
        API->>BB: Set status = awaiting_beat_approval
        API-->>Director: SSE event: awaiting_beat_approval
        Director->>API: POST /api/v1/jobs/{id}/approve-beats (edited beats)
    end

    loop Act-Chunked Workers (chunk_size=3, rolling 1-scene tail)
        API->>LLM: Generate ActScenesBatch (guarded by 90% TPM Pacer)
        alt finish_reason == length
            LLM->>LLM: Adaptive Chunk Bisection (split chunk & retry)
        end
        LLM->>BB: Write validated scenes + deterministic Tamil/English ID normalization
        LLM-->>Prefetch: Dispatch scene_prompt immediately (ThreadPool max_workers=2)
        Prefetch->>Critic: Inspect rendered PNG (Pillow blank/artifact check)
        alt Frame flagged
            Critic->>Prefetch: Trigger 1 automatic regeneration
        end
        Prefetch-->>Director: SSE event: scene_asset_ready
    end

    API->>FFmpeg: Capability Audio Router (TTS narration/dialogue + BGM sidechain ducking + loudnorm)
    API->>FFmpeg: Motion (FFmpeg Ken Burns / Colab Wan) + xfade/acrossfade assembly
    FFmpeg->>BB: Persist Final MP4 + ProductionQAService report
    API-->>Director: SSE event: completed
```

### Step-by-Step Pipeline Algorithm
1. **Bounded Source Ingestion & Canonicalization (`StoryAgent`)**: Extracts plot structure, characters, setting, and morals into a strict `CanonicalStory` schema while forwarding a bounded source excerpt (`MAX_SOURCE_EXCERPT_CHARS=1600`) to prevent context bloat.
2. **Fidelity Audit (`StoryFidelityAgent`)**: Verifies canonical facts against the source excerpt using compact briefs (`max_completion_tokens=1800`) and a split-check fallback if the model truncates.
3. **Character Continuity (`CharacterBibleAgent` + Character Vault)**: Resolves characters against the persistent `character_vault` SQLite table. Returning characters reuse their exact pinned `visual_prompt_anchor` verbatim across episodes; new characters are assigned canonical IDs with deterministic Tamil/English name-to-ID normalization.
4. **Two-Stage Screenplay Synthesis (`ScreenplayAgent`)**:
   - **Stage A (Orchestrator / Beat Planner)**: Produces a lightweight `SceneSkeleton` of `SceneBeatOutline` items matching the target format (`short` or `standard`).
   - **Optional HITL Pause**: If `pause_after_skeleton=true`, execution pauses cleanly at `awaiting_beat_approval` until the user edits and confirms beats via `/api/v1/jobs/{id}/approve-beats`.
   - **Stage B (Act-Chunked Workers)**: Expands beats in chunks (`DEFAULT_ACT_CHUNK_SIZE=3`, `WORKER_MAX_COMPLETION_TOKENS=2600`) passing a rolling 1-scene continuity tail. If a worker hits `finish_reason=length`, it automatically bisects the chunk and retries. Natural Tamil narration length is verified with grouped repair (`batch_size=3`) and soft duration auto-fit.
5. **Bilingual Split-Channel Visual Direction (`VisualConsistencyAgent` + `ScenePromptBuilder`)**: Keeps spoken narration and dialogue in natural **Tamil** while generating 5-layer structured **English** visual prompts (`scene + subject + action/expression + lighting/style + camera`) plus `DEFAULT_NEGATIVE_PROMPT`, sanitized and bounded (`<=480` chars) for diffusion endpoints.
6. **Speculative Parallel Prefetching & Visual Critic**: As soon as a scene's prompt is finalized, `SpeculativeMediaPrefetcher` renders its PNG on a bounded 2-worker pool and emits `scene_asset_ready` over SSE while later screenplay chunks are still writing. `VisualCriticService` runs local Pillow checks on every frame, automatically regenerating flagged/blank frames once and recording a `visual_continuity_score`.
7. **Multi-Track Audio, Motion & Assembly (`VideoAssemblyPipeline`)**:
   - **Capability Audio Router**: Routes `narration` and `dialogue` to Tamil Piper ONNX TTS while cleanly skipping non-speech `music`/`sound_effect` tags.
   - **Audio Mixing (`mix_scene_audio`)**: Layers narration, dialogue, and sidechain-ducked BGM normalized with FFmpeg `loudnorm`.
   - **Visual Motion & Transitions**: Applies `FFmpegMotionAnimationProvider` (offline Ken Burns pan/zoom), `static`, or optional `ColabWanAnimationProvider` hero-scene clips, then stitches scenes with `xfade`/`acrossfade` (`VIDEO_TRANSITION_STYLE`).
8. **QA Gate (`ProductionQAService`)**: Audits schema validity, asset presence, visual continuity score, and runtime duration ratio before marking the production `video_ready`.

---

## Advanced Agent Patterns & Engineering Efficiency

| Pattern | Implementation in Novaturient | Production Problem Solved & Efficiency Gain |
| :--- | :--- | :--- |
| **Blackboard Architecture** | SQLite `productions`, `story_jobs`, and `character_vault` tables behind repository classes | Decouples agents from HTTP lifecycle; enables live SSE inspection, mid-flight HITL edits, and crash recovery |
| **Two-Stage Orchestrator-Worker** | Beat Planner (`SceneSkeleton`) + Act-Chunked Workers (`chunk_size=3`) with rolling 1-scene tail | Eliminates long-context drift and output-token truncation on 16+ scene screenplays |
| **Adaptive Chunk Bisection** | Automatic recursive chunk split when LLM returns `finish_reason=length` | Recovers deterministically from token-limit cutoffs instead of failing the entire job |
| **Proactive 90% TPM Pacer** | Sliding-window token budget tracker (`GROQ_TPM_BUDGET`, `GROQ_TPM_SOFT_LIMIT_RATIO=0.90`) | Prevents HTTP `429` storms on free/low-tier LLM quotas (`8,000–12,000 TPM`) before requests fire |
| **Strict Schema Contracts** | `StrictSchemaModel` with recursive `required` + `additionalProperties: false` & compact schema guide fallback | Guarantees valid JSON payloads across both strict structured-output and `json_object` fallback modes |
| **Episodic Memory (Character Vault)** | Persistent `character_vault` storing verbatim `visual_prompt_anchor` strings per series | Preserves character identity across multi-episode stories without fine-tuning LoRAs |
| **Speculative Parallel Prefetching** | `SpeculativeMediaPrefetcher` (`ThreadPoolExecutor(max_workers=2)`) triggered per finalized scene | Overlaps image generation with remaining screenplay chunks, cutting end-to-end wall-clock latency |
| **HITL Director Gate** | Stateful `awaiting_beat_approval` pause + `POST /api/v1/jobs/{id}/approve-beats` resume | Lets creators steer plot structure after cheap beat planning—before paying for full scripting or rendering |
| **Self-Healing Visual Critic** | Local Pillow frame inspection (`VisualCriticService`) with bounded 1-retry regeneration | Catches blank, corrupted, or degenerate diffusion frames automatically with zero extra LLM cost |
| **Content-Addressed Selective Re-Render** | Provider-aware SHA-256 `fingerprint_context` checkpoints per scene asset | Editing 1 scene in a 16-scene production reuses **15/16 cached PNGs** and re-renders only the modified scene |
| **Windows SQLite Concurrency Hardening** | `DB_LOCK` (`RLock`), `PRAGMA journal_mode=TRUNCATE`, `busy_timeout=30000`, `run_with_db_retry`, render-job deduplication | Eliminates `sqlite3.OperationalError: disk I/O error` and duplicate render threads under rapid UI clicks |

---

## Hardware Efficiency & Graceful Degradation

Novaturient Story Engine is architected so **no single cloud vendor or local GPU is a single point of failure**:

| Subsystem | Primary / Cloud Mode | Local / Offline Fallback |
| :--- | :--- | :--- |
| **Image Generation** | `pollinations` (`gen.pollinations.ai` FLUX Schnell, `~$0.002/image`, `~$0.012` per 6-scene Short) or `nvidia_nim` (`flux-3-image-klein`) | `storybook` (zero-cost local Pillow illustrated fallback) |
| **Tamil Voice Synthesis** | Local **Piper ONNX** (`models/piper/ta_IN-rasa_male-medium.onnx`) | Runs 100% offline on CPU with deterministic latency |
| **Scene Animation** | `ffmpeg_motion` (offline CPU Ken Burns pan/zoom) or `colab_wan` (optional personal Colab Pro L4 Wan 2.2 hero-scene bridge) | `static` / `ffmpeg_motion` automatic fallback |
| **Concurrency** | Bounded 2-worker prefetch pool + single-flight render deduplication | Safe inside 8 GB RAM / Intel i3 CPU envelopes |

---

## Core Data Contracts

Every stage boundary is typed and validated through Pydantic `StrictSchemaModel`:

- **`CanonicalStory`**: Grounded narrative core (`title`, `language`, `characters`, `setting`, `plot_beats`, `moral`, bounded `source_excerpt`).
- **`SceneSkeleton` / `SceneBeatOutline`**: Lightweight structural blueprint reviewed at the Director Beat-Approval Gate.
- **`ProductionStory` / `ActScenesBatch`**: Full scene-level production script separating **Tamil spoken fields** (`narration`, `dialogue_lines`) from **English visual direction** (`visual_description`, `location`, `camera_direction`, `character_actions`, `character_expressions`, `transition_hint`, `duration_seconds`).
- **`QualityReport`**: Machine-verifiable QA payload (`schema_valid`, `missing_assets`, `visual_continuity_score`, `expected_duration_seconds`, `actual_duration_seconds`, warnings).

---

## API & Real-Time SSE Reference

| Method & Endpoint | Purpose |
| :--- | :--- |
| `GET /novaturient` · `GET /studio` | Live 3-column Novaturient Story Engine Studio UI |
| `GET /health` | Provider, FFmpeg/FFprobe, Piper model, and storage health check |
| `POST /api/v1/jobs` | Submit async text/URL story generation job (`short` or `standard`, optional `pause_after_skeleton`) |
| `POST /api/v1/jobs/pdf` | Upload a `.pdf` storybook (max 20 MB) and launch an async production job |
| `GET /api/v1/jobs/{job_id}` | Poll current job status, progress percentage, and stage metadata |
| `GET /api/v1/jobs/{job_id}/stream` | Subscribe to real-time SSE events (`stage_update`, `awaiting_beat_approval`, `scene_asset_ready`, `completed`) |
| `POST /api/v1/jobs/{job_id}/approve-beats` | Approve or modify `SceneSkeleton` beats to resume a paused Director Gate job |
| `GET /api/v1/productions` | List recent productions stored on the SQLite Blackboard |
| `GET /api/v1/productions/{id}` | Fetch full `ProductionStory` JSON and asset manifest |
| `PATCH /api/v1/productions/{id}/scenes/{scene_id}` | Edit a single scene's Tamil narration, dialogue, or English visual direction |
| `POST /api/v1/productions/{id}/scenes/{scene_id}/rewrite` | AI-assisted targeted rewrite of a single scene |
| `POST /api/v1/productions/{id}/render` | Trigger deduplicated SHA-256 selective image re-render or final MP4 video assembly |
| `GET /api/v1/productions/{id}/quality-report` | Retrieve `ProductionQAService` audit report and visual continuity score |
| `GET /api/v1/productions/{id}/assets/image/{scene_id}` | Serve manifest-verified scene PNG |
| `GET /api/v1/productions/{id}/assets/video` | Stream final assembled MP4 (HTTP `206 Partial Content` range support) |
| `GET / POST / DELETE /api/v1/characters/vault` | Manage persistent episodic Character Vault entries and pinned visual anchors |

---

## Quick Start

### 1. Prerequisites
- **Python 3.13+**
- **FFmpeg & FFprobe** installed and available on `PATH`
- **Piper Tamil ONNX model** placed at `models/piper/ta_IN-rasa_male-medium.onnx` (and matching `.json` config)

### 2. Install Dependencies
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 3. Configure Environment (`.env`)
Copy `.env.example` to `.env` and configure your active providers:

```env
# LLM Provider & Proactive 90% TPM Pacer
GROQ_API_KEY=your_groq_api_key
GROQ_MODEL=llama-3.3-70b-versatile
GROQ_TPM_BUDGET=12000
GROQ_TPM_SOFT_LIMIT_RATIO=0.90

# Image Generation Provider (pollinations | nvidia_nim | storybook)
IMAGE_PROVIDER=pollinations
POLLINATIONS_API_KEY=sk_your_pollinations_secret_key
POLLINATIONS_MODEL=black-forest-labs/flux.1-schnell
VISUAL_STYLE_PRESET=ghibli_2d

# Motion & Transitions (ffmpeg_motion | static | colab_wan)
VIDEO_ANIMATION_PROVIDER=ffmpeg_motion
VIDEO_TRANSITION_STYLE=fade

# Local Tamil TTS (Piper ONNX)
PIPER_MODEL_PATH=models/piper/ta_IN-rasa_male-medium.onnx
```

### 4. Launch the Studio
```powershell
.\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000
```
Open **`http://127.0.0.1:8000/novaturient`** in your browser.

---

## Verification & Testing

The repository includes an automated `pytest` suite covering schema enforcement, Blackboard SQLite concurrency, render-job deduplication, TPM pacing, beat-planned act chunking, selective SHA-256 re-rendering, Character Vault continuity, Visual Critic self-healing, PDF ingestion, and SSE streaming:

```powershell
# Static bytecode check
.\.venv\Scripts\python.exe -m compileall -q app

# Full unit & pipeline test suite (273 passed; live network/media tests marked separately)
.\.venv\Scripts\python.exe -u -m pytest -q
```

---

## Author

Built and engineered by **Kavibharathi**.  
© 2026 Kavibharathi. All rights reserved.
