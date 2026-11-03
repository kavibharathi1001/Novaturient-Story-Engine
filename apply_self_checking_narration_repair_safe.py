from __future__ import annotations

import ast
import os
import shutil
import tempfile
from datetime import datetime
from pathlib import Path

target = Path("app/agents/screenplay_agent.py")
if not target.is_file():
    raise SystemExit(f"Target file not found: {target.resolve()}")

src = target.read_text(encoding="utf-8-sig")
if not src.strip():
    raise SystemExit("Target file is empty. No changes made.")

start_marker = "    def regenerate_with_validation_errors(\n"
end_marker = "    def _regenerate_full_with_validation_errors(\n"
if src.count(start_marker) != 1 or src.count(end_marker) != 1:
    raise SystemExit("Expected method markers were not found exactly once. No changes made.")

start = src.index(start_marker)
end = src.index(end_marker, start)
if end <= start:
    raise SystemExit("Method boundaries are invalid. No changes made.")

replacement = """    def regenerate_with_validation_errors(
        self,
        story: CanonicalStory,
        previous: ProductionStory,
        errors: list[str],
    ) -> ProductionStory:
        \"\"\"Repair short narration with up to three verified attempts.\"\"\"
        if errors and all(\"NARRATION_TOO_SHORT\" in error for error in errors):
            target_ids = set()
            for error in errors:
                match = re.search(
                    r\"Scene\\s+([A-Za-z0-9_-]+)\\s+declares\",
                    error,
                    re.IGNORECASE,
                )
                if match:
                    target_ids.add(match.group(1))

            existing_ids = {scene.scene_id for scene in previous.scenes}
            if not target_ids or not target_ids.issubset(existing_ids):
                raise ValueError(
                    \"Could not safely identify all scenes requiring narration \"
                    \"repair; screenplay was not changed.\"
                )

            candidate_scenes = {
                scene.scene_id: scene.model_copy(deep=True)
                for scene in previous.scenes
            }
            feedback = \"\"
            max_repair_attempts = 3

            for attempt in range(1, max_repair_attempts + 1):
                pending = []
                for scene_id in target_ids:
                    scene = candidate_scenes[scene_id]
                    minimum_words = (scene.duration_seconds * 3 + 1) // 2
                    word_count = len((scene.narration or \"\").split())
                    if word_count < minimum_words:
                        pending.append((scene, minimum_words, word_count))

                if not pending:
                    repaired_scenes = [
                        candidate_scenes[scene.scene_id]
                        for scene in previous.scenes
                    ]
                    candidate = previous.model_copy(
                        update={\"scenes\": repaired_scenes},
                        deep=True,
                    )
                    return ProductionStory.model_validate(candidate.model_dump())

                scene_context = []
                pending_ids = {scene.scene_id for scene, _, _ in pending}
                for scene, minimum_words, word_count in pending:
                    scene_context.append(
                        f\"SCENE_ID: {scene.scene_id}\\n\"
                        f\"ORDER: {scene.order}\\n\"
                        f\"DURATION_SECONDS: {scene.duration_seconds}\\n\"
                        f\"TITLE: {scene.title}\\n\"
                        f\"PURPOSE: {scene.purpose}\\n\"
                        f\"CURRENT_NARRATION: {scene.narration}\\n\"
                        f\"CURRENT_WORD_COUNT: {word_count}\\n\"
                        f\"MINIMUM_NARRATION_WORDS: {minimum_words}\\n\"
                        f\"DIALOGUE: {scene.dialogue}\\n\"
                        f\"LOCATION: {scene.location}\\n\"
                        f\"CHARACTERS: {scene.characters}\\n\"
                        f\"ACTIONS: {scene.character_actions}\\n\"
                        f\"EXPRESSIONS: {scene.character_expressions}\\n\"
                        f\"VISUAL_DESCRIPTION: {scene.visual_description}\\n\"
                    )

                brief = self._build_production_brief(story)
                prompt = \"\\n\".join([
                    \"You are repairing narration for a Tamil children's cartoon.\",
                    f\"This is repair attempt {attempt} of {max_repair_attempts}.\",
                    \"Return narration repairs ONLY. Return exactly one repair for every supplied scene_id, with no duplicate or extra IDs. Only scene_id and narration are allowed.\",
                    \"For EACH scene, narration must contain at least MINIMUM_NARRATION_WORDS whitespace-separated words. Count words before returning. Do not return narration below the minimum.\",
                    \"Write natural, expressive, child-friendly Tamil suitable for Tamil TTS, with complete sentences and natural punctuation.\",
                    \"Expand only details supported by the canonical story and scene: atmosphere, visible reactions, emotions, pacing, and meaning of the existing action.\",
                    \"Do not invent events, objects, motives, dialogue, relationships, or outcomes. Do not pad with repetition, generic morals, or unrelated descriptions.\",
                    \"Do not change scene duration, plot, characters, actions, dialogue, location, visuals, scene order, or ending. Preserve existing scene meaning.\",
                    feedback,
                    \"CANONICAL STORY:\",
                    brief,
                    \"SCENES TO REPAIR:\",
                    chr(10).join(scene_context),
                    \"Return only structured JSON matching the required schema.\",
                ])

                result = self.llm.generate_structured(
                    prompt=prompt,
                    response_model=_NarrationRepairResponse,
                    max_completion_tokens=self.MAX_COMPLETION_TOKENS,
                )

                returned_ids = [item.scene_id for item in result.repairs]
                if len(returned_ids) != len(set(returned_ids)) or set(returned_ids) != pending_ids:
                    raise ValueError(
                        \"Narration repair returned missing, duplicate, or unexpected scene IDs; screenplay was not changed.\"
                    )

                for item in result.repairs:
                    narration = (item.narration or \"\").strip()
                    if not narration:
                        raise ValueError(
                            f\"Narration repair returned empty narration for {item.scene_id}; screenplay was not changed.\"
                        )
                    candidate_scenes[item.scene_id] = candidate_scenes[item.scene_id].model_copy(
                        update={\"narration\": narration}
                    )

                still_short = []
                for scene_id in pending_ids:
                    scene = candidate_scenes[scene_id]
                    minimum_words = (scene.duration_seconds * 3 + 1) // 2
                    actual_words = len((scene.narration or \"\").split())
                    if actual_words < minimum_words:
                        still_short.append(f\"{scene_id}: {actual_words}/{minimum_words} words\")

                if still_short:
                    feedback = (
                        \"IMPORTANT: Your previous repair was too short. Rewrite these scenes with substantially more supported detail. Remaining short scenes: \"
                        + \"; \".join(still_short)
                    )

            final_short = []
            for scene_id in target_ids:
                scene = candidate_scenes[scene_id]
                minimum_words = (scene.duration_seconds * 3 + 1) // 2
                actual_words = len((scene.narration or \"\").split())
                if actual_words < minimum_words:
                    final_short.append(f\"{scene_id}: {actual_words}/{minimum_words} words\")

            if final_short:
                raise ValueError(
                    f\"Narration repair did not meet minimum word counts after {max_repair_attempts} attempts: \"
                    + \"; \".join(final_short)
                )

            repaired_scenes = [
                candidate_scenes[scene.scene_id]
                for scene in previous.scenes
            ]
            candidate = previous.model_copy(
                update={\"scenes\": repaired_scenes},
                deep=True,
            )
            return ProductionStory.model_validate(candidate.model_dump())

        # Keep existing full-screenplay regeneration for every other failure.
        return self._regenerate_full_with_validation_errors(
            story=story,
            previous=previous,
            errors=errors,
        )

"""

new_src = src[:start] + replacement + src[end:]
compile(new_src, str(target), "exec")
ast.parse(new_src)

stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
backup = target.with_name(f"{target.name}.before_self_checking_repair_{stamp}")
shutil.copy2(target, backup)

fd, temp_name = tempfile.mkstemp(prefix=target.name + ".", suffix=".tmp", dir=str(target.parent))
try:
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(new_src)
        handle.flush()
        os.fsync(handle.fileno())
    temp_path = Path(temp_name)
    temp_text = temp_path.read_text(encoding="utf-8")
    if not temp_text.strip():
        raise SystemExit("Temporary patched file is empty. Original preserved.")
    compile(temp_text, str(target), "exec")
    os.replace(temp_path, target)
except Exception:
    try:
        os.unlink(temp_name)
    except OSError:
        pass
    raise

print(f"Patch applied successfully: {target}")
print(f"Backup created: {backup}")
print(f"Updated file size: {target.stat().st_size} bytes")
