(() => {
  const state = {
    productionRecord: null,
    selectedSceneId: null,
    eventSource: null,
    assetCacheBust: Date.now(),
  };

  const els = {
    activePill: document.getElementById("active-production-pill"),
    healthPill: document.getElementById("health-pill"),
    createForm: document.getElementById("create-job-form"),
    storyTitle: document.getElementById("story-title"),
    sourceType: document.getElementById("source-type"),
    targetStage: document.getElementById("target-stage"),
    storyFormat: document.getElementById("story-format"),
    urlRow: document.getElementById("url-row"),
    storyUrl: document.getElementById("story-url"),
    textRow: document.getElementById("text-row"),
    storyText: document.getElementById("story-text"),
    rightsConfirmed: document.getElementById("rights-confirmed"),
    generateBtn: document.getElementById("generate-btn"),
    jobStageLabel: document.getElementById("job-stage-label"),
    jobProgressBar: document.getElementById("job-progress-bar"),
    jobIdLabel: document.getElementById("job-id-label"),
    jobPercentLabel: document.getElementById("job-percent-label"),
    sseLog: document.getElementById("sse-log"),
    refreshProductionsBtn: document.getElementById("refresh-productions-btn"),
    productionsList: document.getElementById("productions-list"),
    editorProdTitle: document.getElementById("editor-production-title"),
    editorProdMeta: document.getElementById("editor-production-meta"),
    validationSummaryPill: document.getElementById("validation-summary-pill"),
    sceneStrip: document.getElementById("scene-strip"),
    sceneEditorEmpty: document.getElementById("scene-editor-empty"),
    sceneEditorForm: document.getElementById("scene-editor-form"),
    selectedSceneIdBadge: document.getElementById("selected-scene-id-badge"),
    selectedSceneOrderLabel: document.getElementById("selected-scene-order-label"),
    narrationWordBadge: document.getElementById("narration-word-badge"),
    sceneTitle: document.getElementById("scene-title"),
    sceneDuration: document.getElementById("scene-duration"),
    sceneLocation: document.getElementById("scene-location"),
    sceneCamera: document.getElementById("scene-camera"),
    sceneNarration: document.getElementById("scene-narration"),
    liveWordHint: document.getElementById("live-word-hint"),
    sceneDialogue: document.getElementById("scene-dialogue"),
    sceneVisual: document.getElementById("scene-visual"),
    sceneActions: document.getElementById("scene-actions"),
    sceneExpressions: document.getElementById("scene-expressions"),
    saveSceneBtn: document.getElementById("save-scene-btn"),
    validationFeedback: document.getElementById("validation-feedback"),
    rewriteInstruction: document.getElementById("rewrite-instruction"),
    rewriteSceneBtn: document.getElementById("rewrite-scene-btn"),
    rerenderImagesBtn: document.getElementById("rerender-images-btn"),
    assembleVideoBtn: document.getElementById("assemble-video-btn"),
    previewSceneLabel: document.getElementById("preview-scene-label"),
    sceneImagePreview: document.getElementById("scene-image-preview"),
    sceneImagePlaceholder: document.getElementById("scene-image-placeholder"),
    videoStatusLabel: document.getElementById("video-status-label"),
    finalVideoPlayer: document.getElementById("final-video-player"),
    finalVideoPlaceholder: document.getElementById("final-video-placeholder"),
    bibleCountLabel: document.getElementById("bible-count-label"),
    characterBibleList: document.getElementById("character-bible-list"),
    qaScoreBadge: document.getElementById("qa-score-badge"),
    qaMetricsBody: document.getElementById("qa-metrics-body"),
  };

  function countWords(text) {
    const trimmed = (text || "").trim();
    return trimmed ? trimmed.split(/\s+/).length : 0;
  }

  function minWordsForDuration(durationSeconds) {
    const dur = Number(durationSeconds) || 0;
    if (dur < 15) return 0;
    return Math.floor((dur * 3 + 1) / 2);
  }

  function linesToArray(value) {
    return (value || "")
      .split("\n")
      .map((line) => line.trim())
      .filter((line) => line.length > 0);
  }

  function appendLog(eventName, payload) {
    const li = document.createElement("li");
    const nameSpan = document.createElement("span");
    nameSpan.className = "sse-event-name";
    nameSpan.textContent = eventName;

    const textSpan = document.createElement("span");
    textSpan.textContent = JSON.stringify(payload);

    li.appendChild(nameSpan);
    li.appendChild(textSpan);
    els.sseLog.prepend(li);
  }

  function setProgress(percent, stageText, pillClass = "pill-accent") {
    const pct = Math.max(0, Math.min(100, Number(percent) || 0));
    els.jobProgressBar.style.width = `${pct}%`;
    els.jobPercentLabel.textContent = `${pct}%`;
    els.jobStageLabel.textContent = stageText;
    els.jobStageLabel.className = `pill ${pillClass}`;
  }

  async function refreshHealth() {
    try {
      const res = await fetch("/health");
      if (res.ok) {
        els.healthPill.textContent = "API Online";
        els.healthPill.className = "pill pill-ok";
      } else {
        els.healthPill.textContent = "API Error";
        els.healthPill.className = "pill pill-err";
      }
    } catch {
      els.healthPill.textContent = "Offline";
      els.healthPill.className = "pill pill-err";
    }
  }

  async function loadProductionsList() {
    try {
      const res = await fetch("/api/v1/productions");
      if (!res.ok) return;
      const data = await res.json();
      const items = data.productions || [];
      els.productionsList.innerHTML = "";

      if (items.length === 0) {
        const li = document.createElement("li");
        li.className = "empty-hint";
        li.textContent = "No productions saved yet.";
        els.productionsList.appendChild(li);
        return;
      }

      const activeId = state.productionRecord
        ? state.productionRecord.production_id
        : null;

      for (const item of items) {
        const li = document.createElement("li");
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className =
          "production-item" +
          (item.production_id === activeId ? " active" : "");

        const titleDiv = document.createElement("div");
        titleDiv.className = "production-item-title";
        titleDiv.textContent = item.tamil_title || item.title || item.production_id;

        const metaDiv = document.createElement("div");
        metaDiv.className = "production-item-meta";
        metaDiv.textContent = `${item.production_id} · ${item.status}`;

        btn.appendChild(titleDiv);
        btn.appendChild(metaDiv);
        btn.addEventListener("click", () => loadProduction(item.production_id));
        li.appendChild(btn);
        els.productionsList.appendChild(li);
      }
    } catch (err) {
      appendLog("ui_error", { message: String(err) });
    }
  }

  async function loadProduction(productionId) {
    const res = await fetch(`/api/v1/productions/${encodeURIComponent(productionId)}`);
    if (!res.ok) {
      appendLog("load_error", { production_id: productionId, status: res.status });
      return;
    }
    state.productionRecord = await res.json();
    state.assetCacheBust = Date.now();
    const scenes = state.productionRecord.production.scenes || [];
    if (
      !state.selectedSceneId ||
      !scenes.some((s) => s.scene_id === state.selectedSceneId)
    ) {
      state.selectedSceneId = scenes.length > 0 ? scenes[0].scene_id : null;
    }
    renderProduction();
    await loadQualityReport(productionId);
    await loadProductionsList();
  }

  async function loadQualityReport(productionId) {
    if (!productionId) return;
    try {
      const res = await fetch(
        `/api/v1/productions/${encodeURIComponent(productionId)}/quality-report`
      );
      if (!res.ok) return;
      const report = await res.json();
      renderQualityReport(report);
    } catch {
      // Non-fatal UI refresh failure.
    }
  }

  function renderQualityReport(report) {
    const cls =
      report.status === "PASS"
        ? "pill-ok"
        : report.status === "WARN"
          ? "pill-warn"
          : "pill-err";
    els.qaScoreBadge.textContent = `${report.status} · ${report.quality_score}/100`;
    els.qaScoreBadge.className = `pill ${cls}`;

    const sections = [
      ["Screenplay", report.screenplay_metrics],
      ["Visual", report.visual_metrics],
      ["Audio", report.audio_metrics],
      ["Video", report.video_metrics],
    ];

    els.qaMetricsBody.innerHTML = "";
    for (const [label, metrics] of sections) {
      const box = document.createElement("div");
      box.className = "qa-metric-group";
      const title = document.createElement("div");
      title.className = "qa-metric-title";
      title.textContent = label;
      const body = document.createElement("div");
      body.className = "muted-text";
      body.textContent = Object.entries(metrics || {})
        .map(([k, v]) => `${k}: ${Array.isArray(v) ? v.join(",") || "none" : v}`)
        .join(" · ");
      box.appendChild(title);
      box.appendChild(body);
      els.qaMetricsBody.appendChild(box);
    }

    if (report.issues && report.issues.length > 0) {
      const ul = document.createElement("ul");
      ul.className = "qa-issues-list";
      for (const issue of report.issues) {
        const li = document.createElement("li");
        li.textContent = issue;
        ul.appendChild(li);
      }
      els.qaMetricsBody.appendChild(ul);
    }
  }

  function renderProduction() {
    const rec = state.productionRecord;
    if (!rec) return;
    const prod = rec.production;

    els.activePill.textContent = `${rec.production_id} (${rec.status})`;
    els.activePill.className = "pill pill-accent";

    els.editorProdTitle.textContent = prod.tamil_title || prod.title;
    const totalSeconds = (prod.scenes || []).reduce(
      (acc, s) => acc + (Number(s.duration_seconds) || 0),
      0
    );
    els.editorProdMeta.textContent = `${prod.scenes.length} scenes · ${totalSeconds}s total · ${rec.status}`;

    els.rerenderImagesBtn.disabled = false;
    els.assembleVideoBtn.disabled = false;

    renderSceneStrip();
    renderSelectedScene();
    renderCharacterBible();
    renderVideoPreview();
  }

  function renderSceneStrip() {
    const rec = state.productionRecord;
    if (!rec) return;
    const scenes = [...(rec.production.scenes || [])].sort(
      (a, b) => a.order - b.order
    );
    els.sceneStrip.innerHTML = "";

    for (const scene of scenes) {
      const words = countWords(scene.narration);
      const minWords = minWordsForDuration(scene.duration_seconds);
      const ok = words >= minWords;

      const btn = document.createElement("button");
      btn.type = "button";
      btn.className =
        "scene-tile" +
        (scene.scene_id === state.selectedSceneId ? " active" : "");

      const top = document.createElement("div");
      top.className = "scene-tile-top";
      top.innerHTML = `<span>#${scene.order} · ${scene.duration_seconds}s</span>`;

      const badge = document.createElement("span");
      badge.className = `pill ${ok ? "pill-ok" : "pill-warn"}`;
      badge.textContent = minWords > 0 ? `${words}/${minWords}w` : `${words}w`;
      top.appendChild(badge);

      const title = document.createElement("div");
      title.className = "scene-tile-title";
      title.textContent = scene.title;

      btn.appendChild(top);
      btn.appendChild(title);
      btn.addEventListener("click", () => {
        state.selectedSceneId = scene.scene_id;
        renderSceneStrip();
        renderSelectedScene();
      });
      els.sceneStrip.appendChild(btn);
    }
  }

  function updateLiveWordCountBadge() {
    const words = countWords(els.sceneNarration.value);
    const minWords = minWordsForDuration(els.sceneDuration.value);
    const ok = words >= minWords;
    els.narrationWordBadge.textContent =
      minWords > 0 ? `${words} / ${minWords} min words` : `${words} words`;
    els.narrationWordBadge.className = `pill ${ok ? "pill-ok" : "pill-warn"}`;
    els.liveWordHint.textContent = ok
      ? "Meets duration word target"
      : `Add ${minWords - words} more word(s)`;
  }

  function renderSelectedScene() {
    const rec = state.productionRecord;
    if (!rec || !state.selectedSceneId) {
      els.sceneEditorForm.hidden = true;
      els.sceneEditorEmpty.hidden = false;
      return;
    }

    const scene = (rec.production.scenes || []).find(
      (s) => s.scene_id === state.selectedSceneId
    );
    if (!scene) {
      els.sceneEditorForm.hidden = true;
      els.sceneEditorEmpty.hidden = false;
      return;
    }

    els.sceneEditorEmpty.hidden = true;
    els.sceneEditorForm.hidden = false;
    els.validationFeedback.hidden = true;

    els.selectedSceneIdBadge.textContent = scene.scene_id;
    els.selectedSceneOrderLabel.textContent = `Scene ${scene.order}`;
    els.sceneTitle.value = scene.title || "";
    els.sceneDuration.value = scene.duration_seconds || 28;
    els.sceneLocation.value = scene.location || "";
    els.sceneCamera.value = scene.camera_direction || "";
    els.sceneNarration.value = scene.narration || "";
    els.sceneDialogue.value = (scene.dialogue || []).join("\n");
    els.sceneVisual.value = scene.visual_description || "";
    els.sceneActions.value = (scene.character_actions || []).join("\n");
    els.sceneExpressions.value = (scene.character_expressions || []).join("\n");

    updateLiveWordCountBadge();
    renderSceneImagePreview(scene.scene_id);
  }

  function renderSceneImagePreview(sceneId) {
    const rec = state.productionRecord;
    els.previewSceneLabel.textContent = sceneId || "No scene selected";

    const assets = rec && rec.image_manifest ? rec.image_manifest.assets || [] : [];
    const entry = assets.find((a) => a.scene_id === sceneId);
    const isImageFile =
      entry &&
      entry.file_path &&
      /\.(png|jpg|jpeg|webp)$/i.test(entry.file_path);

    if (!isImageFile) {
      els.sceneImagePreview.hidden = true;
      els.sceneImagePreview.removeAttribute("src");
      els.sceneImagePlaceholder.hidden = false;
      els.sceneImagePlaceholder.textContent = entry && entry.file_path
        ? `Asset rendered by ${entry.provider}: ${entry.file_path}`
        : "No rendered PNG available for this scene yet.";
      return;
    }

    els.sceneImagePlaceholder.hidden = true;
    els.sceneImagePreview.hidden = false;
    els.sceneImagePreview.src =
      `/api/v1/productions/${encodeURIComponent(rec.production_id)}` +
      `/assets/image/${encodeURIComponent(sceneId)}?t=${state.assetCacheBust}`;
  }

  function renderVideoPreview() {
    const rec = state.productionRecord;
    const finalPath =
      rec && rec.video_manifest ? rec.video_manifest.final_video_path : null;

    if (!finalPath) {
      els.videoStatusLabel.textContent = "Not assembled";
      els.finalVideoPlayer.hidden = true;
      els.finalVideoPlayer.removeAttribute("src");
      els.finalVideoPlaceholder.hidden = false;
      return;
    }

    const duration = rec.video_manifest.total_duration_seconds || 0;
    els.videoStatusLabel.textContent = `${duration.toFixed(1)}s MP4 Ready`;
    els.finalVideoPlaceholder.hidden = true;
    els.finalVideoPlayer.hidden = false;
    els.finalVideoPlayer.src =
      `/api/v1/productions/${encodeURIComponent(rec.production_id)}` +
      `/assets/video?t=${state.assetCacheBust}`;
  }

  function renderCharacterBible() {
    const rec = state.productionRecord;
    const chars =
      rec && rec.character_bible ? rec.character_bible.characters || [] : [];
    els.bibleCountLabel.textContent = `${chars.length} character(s)`;
    els.characterBibleList.innerHTML = "";

    if (chars.length === 0) {
      const div = document.createElement("div");
      div.className = "empty-hint";
      div.textContent = "Character visual anchors appear after media preparation.";
      els.characterBibleList.appendChild(div);
      return;
    }

    for (const ch of chars) {
      const card = document.createElement("div");
      card.className = "bible-item";

      const head = document.createElement("div");
      head.className = "bible-item-header";
      head.textContent = `${ch.canonical_name}${ch.tamil_name ? " (" + ch.tamil_name + ")" : ""}`;

      const sub = document.createElement("div");
      sub.className = "muted-text";
      sub.textContent = `${ch.character_id} · ${ch.species} · ${ch.clothing_description}`;

      const anchor = document.createElement("div");
      anchor.className = "bible-anchor";
      anchor.textContent = ch.visual_prompt_anchor;

      card.appendChild(head);
      card.appendChild(sub);
      card.appendChild(anchor);
      els.characterBibleList.appendChild(card);
    }
  }

  function showValidationResult(validationPassed, errors) {
    els.validationFeedback.hidden = false;
    if (validationPassed) {
      els.validationFeedback.className = "validation-box ok";
      els.validationFeedback.textContent = "Saved. ProductionValidationAgent passed with 0 errors.";
      els.validationSummaryPill.textContent = "Validation Passed";
      els.validationSummaryPill.className = "pill pill-ok";
    } else {
      els.validationFeedback.className = "validation-box err";
      els.validationFeedback.textContent = (errors || []).join(" | ");
      els.validationSummaryPill.textContent = `${(errors || []).length} Issue(s)`;
      els.validationSummaryPill.className = "pill pill-err";
    }
  }

  function subscribeToJob(jobId) {
    if (state.eventSource) {
      state.eventSource.close();
      state.eventSource = null;
    }

    els.sseLog.innerHTML = "";
    els.jobIdLabel.textContent = jobId;
    setProgress(5, "queued", "pill-accent");

    const source = new EventSource(`/api/v1/jobs/${encodeURIComponent(jobId)}/stream`);
    state.eventSource = source;

    const handledEvents = [
      "stage_changed",
      "source_completed",
      "skeleton_planned",
      "act_chunk_expanded",
      "validation_completed",
      "fidelity_completed",
      "character_bible_built",
      "images_completed",
      "audio_completed",
      "video_completed",
      "job_completed",
      "job_failed",
    ];

    for (const evtName of handledEvents) {
      source.addEventListener(evtName, async (ev) => {
        let payload = {};
        try {
          payload = JSON.parse(ev.data || "{}");
        } catch {
          payload = { raw: ev.data };
        }
        appendLog(evtName, payload);

        if (evtName === "stage_changed" && payload.stage) {
          const map = {
            source: 10,
            story_quality: 28,
            screenplay: 32,
            validation: 58,
            story_fidelity: 62,
            media: 70,
            audio: 88,
            video: 94,
            completed: 100,
          };
          setProgress(map[payload.stage] || 40, payload.stage);
        } else if (evtName === "skeleton_planned") {
          setProgress(38, `planned (${payload.scene_count || 18} scenes)`);
        } else if (evtName === "act_chunk_expanded") {
          const idx = Number(payload.chunk_index) || 1;
          const total = Math.max(1, Number(payload.total_chunks) || 1);
          setProgress(38 + Math.round((idx / total) * 18), `chunk ${idx}/${total}`);
        } else if (evtName === "character_bible_built") {
          setProgress(72, "character bible");
        } else if (evtName === "images_completed") {
          setProgress(90, "images ready");
        } else if (evtName === "audio_completed") {
          setProgress(92, "audio ready");
        } else if (evtName === "video_completed") {
          setProgress(98, "video ready");
        } else if (evtName === "job_completed") {
          setProgress(100, "completed", "pill-ok");
          source.close();
          state.eventSource = null;
          if (payload.production_id) {
            await loadProduction(payload.production_id);
          }
        } else if (evtName === "job_failed") {
          setProgress(100, `failed (${payload.stage || "error"})`, "pill-err");
          source.close();
          state.eventSource = null;
        }
      });
    }

    source.onerror = () => {
      if (state.eventSource) {
        state.eventSource.close();
        state.eventSource = null;
      }
    };
  }

  els.sourceType.addEventListener("change", () => {
    const isUrl = els.sourceType.value === "url";
    els.urlRow.hidden = !isUrl;
    els.textRow.hidden = isUrl;
  });

  els.createForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const isUrl = els.sourceType.value === "url";
    const body = {
      source_type: els.sourceType.value,
      title: els.storyTitle.value.trim() || null,
      url: isUrl ? els.storyUrl.value.trim() || null : null,
      text: isUrl ? null : els.storyText.value.trim() || null,
      rights_confirmed: els.rightsConfirmed.checked,
      target_stage: els.targetStage.value,
      story_format: els.storyFormat ? els.storyFormat.value : "short",
    };

    els.generateBtn.disabled = true;
    try {
      const res = await fetch("/api/v1/jobs", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      const data = await res.json();
      if (!res.ok) {
        appendLog("submit_error", data);
        return;
      }
      subscribeToJob(data.job_id);
    } finally {
      els.generateBtn.disabled = false;
    }
  });

  els.sceneNarration.addEventListener("input", updateLiveWordCountBadge);
  els.sceneDuration.addEventListener("input", updateLiveWordCountBadge);

  els.sceneEditorForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const rec = state.productionRecord;
    if (!rec || !state.selectedSceneId) return;

    const payload = {
      title: els.sceneTitle.value.trim(),
      duration_seconds: Number(els.sceneDuration.value),
      location: els.sceneLocation.value.trim(),
      camera_direction: els.sceneCamera.value.trim(),
      narration: els.sceneNarration.value.trim(),
      dialogue: linesToArray(els.sceneDialogue.value),
      visual_description: els.sceneVisual.value.trim(),
      character_actions: linesToArray(els.sceneActions.value),
      character_expressions: linesToArray(els.sceneExpressions.value),
    };

    els.saveSceneBtn.disabled = true;
    try {
      const res = await fetch(
        `/api/v1/productions/${encodeURIComponent(rec.production_id)}` +
          `/scenes/${encodeURIComponent(state.selectedSceneId)}`,
        {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        }
      );
      const data = await res.json();
      if (!res.ok) {
        showValidationResult(false, [JSON.stringify(data)]);
        return;
      }
      const idx = rec.production.scenes.findIndex(
        (s) => s.scene_id === data.scene.scene_id
      );
      if (idx !== -1) rec.production.scenes[idx] = data.scene;
      renderSceneStrip();
      showValidationResult(data.validation_passed, data.validation_errors);
      await loadQualityReport(rec.production_id);
    } finally {
      els.saveSceneBtn.disabled = false;
    }
  });

  els.rewriteSceneBtn.addEventListener("click", async () => {
    const rec = state.productionRecord;
    const instruction = els.rewriteInstruction.value.trim();
    if (!rec || !state.selectedSceneId || !instruction) return;

    els.rewriteSceneBtn.disabled = true;
    try {
      const res = await fetch(
        `/api/v1/productions/${encodeURIComponent(rec.production_id)}` +
          `/scenes/${encodeURIComponent(state.selectedSceneId)}/rewrite`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ instruction }),
        }
      );
      const data = await res.json();
      if (!res.ok) {
        showValidationResult(false, [JSON.stringify(data)]);
        return;
      }
      const idx = rec.production.scenes.findIndex(
        (s) => s.scene_id === data.scene.scene_id
      );
      if (idx !== -1) rec.production.scenes[idx] = data.scene;
      renderSceneStrip();
      renderSelectedScene();
      showValidationResult(data.validation_passed, data.validation_errors);
      await loadQualityReport(rec.production_id);
    } finally {
      els.rewriteSceneBtn.disabled = false;
    }
  });

  async function triggerRender(targetStage) {
    const rec = state.productionRecord;
    if (!rec) return;
    const res = await fetch(
      `/api/v1/productions/${encodeURIComponent(rec.production_id)}/render`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ target_stage: targetStage }),
      }
    );
    const data = await res.json();
    if (!res.ok) {
      appendLog("render_error", data);
      return;
    }
    subscribeToJob(data.job_id);
  }

  els.rerenderImagesBtn.addEventListener("click", () => triggerRender("media"));
  els.assembleVideoBtn.addEventListener("click", () => triggerRender("video"));
  els.refreshProductionsBtn.addEventListener("click", loadProductionsList);

  refreshHealth();
  loadProductionsList();
})();
