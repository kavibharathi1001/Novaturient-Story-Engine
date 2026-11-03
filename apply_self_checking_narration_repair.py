from pathlib import Path
from datetime import datetime
import shutil
import sys

target = Path.cwd() / "app" / "agents" / "screenplay_agent.py"
if not target.is_file():
    sys.exit("Run this script from C:\\kavibharathi\\kadhai-koodu-story-factory")

src = target.read_text(encoding="utf-8")
start_marker = "    def regenerate_with_validation_errors(\n"
end_marker = "    def _regenerate_full_with_validation_errors(\n"
if start_marker not in src or end_marker not in src:
    sys.exit("Expected narration repair methods not found; no changes made.")

start = src.index(start_marker)
end = src.index(end_marker, start)
if "MAX_NARRATION_REPAIR_ATTEMPTS" in src[start:end]:
    sys.exit("Self-checking narration-repair patch already applied.")

replacement = '''    MAX_NARRATION_REPAIR_ATTEMPTS = 3

    @staticmethod
    def _narration_word_count(text: str) -> int:
        # Conservative whitespace-token pre-check; WAV duration remains final.
        return len((text or "").split())

    def regenerate_with_validation_errors(
        self,
        story: CanonicalStory,
        previous: ProductionStory,
        errors: list[str],
    ) -> ProductionStory:
        # Repair narration with bounded retries and verify each returned repair.
        if not story:
            raise ValueError("CanonicalStory is required.")

        if not errors or not all("NARRATION_TOO_SHORT" in error for error in errors):
            return self._regenerate_full_with_validation_errors(
                story=story, previous=previous, errors=errors
            )

        target_ids: set[str] = set()
        for error in errors:
            match = re.search(
                r"Scene\\s+([A-Za-z0-9_-]+)\\s+declares",
                error,
                re.IGNORECASE,
            )
            if match:
                target_ids.add(match.group(1))

        scenes_by_id = {scene.scene_id: scene for scene in previous.scenes}
        if not target_ids or not target_ids.issubset(scenes_by_id):
            return self._regenerate_full_with_validation_errors(
                story=story, previous=previous, errors=errors
            )

        brief = self._build_production_brief(story)
        narration_by_id = {
            scene.scene_id: scene.narration
            for scene in previous.scenes if scene.scene_id in target_ids
        }

        for repair_attempt in range(1, self.MAX_NARRATION_REPAIR_ATTEMPTS + 1):
            failing = []
            for scene_id in sorted(target_ids, key=lambda value: scenes_by_id[value].order):
                scene = scenes_by_id[scene_id]
                text = narration_by_id.get(scene_id, scene.narration)
                minimum = (scene.duration_seconds * 3 + 1) // 2
                count = self._narration_word_count(text)
                if count < minimum:
                    failing.append((scene, text, minimum, count))

            if not failing:
                repaired_scenes = [
                    scene.model_copy(update={"narration": narration_by_id[scene.scene_id]})
                    if scene.scene_id in narration_by_id else scene.model_copy(deep=True)
                    for scene in previous.scenes
                ]
                candidate = previous.model_copy(update={"scenes": repaired_scenes}, deep=True)
                return ProductionStory.model_validate(candidate.model_dump())

            context = []
            for scene, text, minimum, count in failing:
                context.append(
                    f"SCENE_ID: {scene.scene_id}\\n"
                    f"ORDER: {scene.order}\\n"
                    f"DURATION_SECONDS: {scene.duration_seconds}\\n"
                    f"TITLE: {scene.title}\\n"
                    f"PURPOSE: {scene.purpose}\\n"
                    f"CURRENT_NARRATION ({count} words): {text}\\n"
                    f"DIALOGUE: {scene.dialogue}\\n"
                    f"LOCATION: {scene.location}\\n"
                    f"CHARACTERS: {scene.characters}\\n"
                    f"ACTIONS: {scene.character_actions}\\n"
                    f"EXPRESSIONS: {scene.character_expressions}\\n"
                    f"VISUAL_DESCRIPTION: {scene.visual_description}\\n"
                    f"REQUIRED_MINIMUM_WORDS: {minimum}\\n"
                )

            retry_feedback = ""
            if repair_attempt > 1:
                retry_feedback = (
                    "\\nYour previous repair was still too short. This is attempt "
                    f"{repair_attempt} of {self.MAX_NARRATION_REPAIR_ATTEMPTS}. "
                    "Write substantially longer narration and meet the required "
                    "minimum for every listed scene.\\n"
                )

            prompt = f"""
You repair narration for a Tamil children's cartoon. Return narration repairs
ONLY, with exactly one repair per supplied scene_id. The response may contain
only scene_id and narration. Do not regenerate the screenplay.

Write natural, expressive, child-friendly Tamil suitable for Tamil TTS. Meet or
exceed REQUIRED_MINIMUM_WORDS for every scene. Use complete sentences and
natural punctuation. Expand only details supported by the canonical story and
scene: atmosphere, visible reactions, emotions, pacing, and existing actions.
Do not invent events, objects, motives, relationships, dialogue, or outcomes.
Do not pad with repeated ideas or generic morals. Do not change scene duration,
plot, characters, actions, dialogue, location, visuals, scene order, or ending.
Preserve the original scene meaning.
{retry_feedback}
CANONICAL STORY:
{brief}

SCENES TO REPAIR:
{chr(10).join(context)}

Return only structured JSON matching the required schema.
"""
            response = self.llm.generate_structured(
                prompt=prompt,
                response_model=_NarrationRepairResponse,
                max_completion_tokens=self.MAX_COMPLETION_TOKENS,
            )

            returned_ids = [item.scene_id for item in response.repairs]
            expected_ids = {scene.scene_id for scene, _, _, _ in failing}
            if len(returned_ids) != len(set(returned_ids)) or set(returned_ids) != expected_ids:
                raise ValueError(
                    "Narration repair returned missing, duplicate, or unexpected "
                    "scene IDs. Refusing to modify the screenplay."
                )

            for item in response.repairs:
                text = item.narration.strip()
                if not text:
                    raise ValueError(f"Narration repair returned empty text for {item.scene_id}.")
                narration_by_id[item.scene_id] = text

        remaining = []
        for scene_id in target_ids:
            scene = scenes_by_id[scene_id]
            count = self._narration_word_count(narration_by_id.get(scene_id, ""))
            minimum = (scene.duration_seconds * 3 + 1) // 2
            if count < minimum:
                remaining.append(f"{scene_id}: {count} words; requires at least {minimum}")

        if remaining:
            raise ValueError(
                "Narration repair did not meet the minimum after "
                f"{self.MAX_NARRATION_REPAIR_ATTEMPTS} attempts: " + "; ".join(remaining)
            )

        repaired_scenes = [
            scene.model_copy(update={"narration": narration_by_id[scene.scene_id]})
            if scene.scene_id in narration_by_id else scene.model_copy(deep=True)
            for scene in previous.scenes
        ]
        candidate = previous.model_copy(update={"scenes": repaired_scenes}, deep=True)
        return ProductionStory.model_validate(candidate.model_dump())

'''
backup = target.with_name(
    f"screenplay_agent.py.before_self_check_repair_{datetime.now():%Y%m%d_%H%M%S}"
)
shutil.copy2(target, backup)
target.write_text(src[:start] + replacement + src[end:], encoding="utf-8", newline=None)
print("PATCH APPLIED")
print(f"Backup: {backup}")
print(f"Updated: {target}")
print("Run: python -m py_compile app\\agents\\screenplay_agent.py")
print("Then: pytest -q")
