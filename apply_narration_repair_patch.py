from pathlib import Path
from datetime import datetime
import re
import shutil
import sys

target = Path.cwd() / "app" / "agents" / "screenplay_agent.py"
if not target.is_file():
    sys.exit("Run this script from C:\\kavibharathi\\kadhai-koodu-story-factory")

src = target.read_text(encoding="utf-8")
if "_NarrationRepairResponse" in src:
    sys.exit("Narration-repair patch appears to be already applied.")

anchor = "from app.schemas.story import CanonicalStory\n"
if anchor not in src:
    sys.exit("Expected imports not found; no changes made.")
src = src.replace(anchor, anchor + "\nimport re\nfrom pydantic import BaseModel, ConfigDict\n", 1)

models = '''\n\nclass _NarrationRepairItem(BaseModel):\n    model_config = ConfigDict(extra="forbid")\n    scene_id: str\n    narration: str\n\n\nclass _NarrationRepairResponse(BaseModel):\n    model_config = ConfigDict(extra="forbid")\n    repairs: list[_NarrationRepairItem]\n\n\n'''
class_anchor = "\n\nclass ScreenplayAgent:"
if class_anchor not in src:
    sys.exit("ScreenplayAgent class not found; no changes made.")
src = src.replace(class_anchor, models + "class ScreenplayAgent:", 1)

old_name = "    def regenerate_with_validation_errors("
if src.count(old_name) != 1:
    sys.exit("Could not uniquely locate regeneration method; no changes made.")
src = src.replace(old_name, "    def _regenerate_full_with_validation_errors(", 1)

wrapper = '''    def regenerate_with_validation_errors(
        self,
        story: CanonicalStory,
        previous: ProductionStory,
        errors: list[str],
    ) -> ProductionStory:
        """Repair only narration when narration length is the sole failure."""
        if errors and all("NARRATION_TOO_SHORT" in error for error in errors):
            target_ids = set()
            for error in errors:
                match = re.search(
                    r"Scene\\s+([A-Za-z0-9_-]+)\\s+declares",
                    error,
                    re.IGNORECASE,
                )
                if match:
                    target_ids.add(match.group(1))

            existing_ids = {scene.scene_id for scene in previous.scenes}
            if target_ids and target_ids.issubset(existing_ids):
                scenes_to_repair = [
                    scene for scene in previous.scenes
                    if scene.scene_id in target_ids
                ]
                brief = self._build_production_brief(story)
                scene_context = []

                for scene in scenes_to_repair:
                    minimum_words = (scene.duration_seconds * 3 + 1) // 2
                    scene_context.append(
                        f"SCENE_ID: {scene.scene_id}\\n"
                        f"ORDER: {scene.order}\\n"
                        f"DURATION_SECONDS: {scene.duration_seconds}\\n"
                        f"TITLE: {scene.title}\\n"
                        f"PURPOSE: {scene.purpose}\\n"
                        f"CURRENT_NARRATION: {scene.narration}\\n"
                        f"DIALOGUE: {scene.dialogue}\\n"
                        f"LOCATION: {scene.location}\\n"
                        f"CHARACTERS: {scene.characters}\\n"
                        f"ACTIONS: {scene.character_actions}\\n"
                        f"EXPRESSIONS: {scene.character_expressions}\\n"
                        f"VISUAL_DESCRIPTION: {scene.visual_description}\\n"
                        f"MINIMUM_NARRATION_WORDS: {minimum_words}\\n"
                    )

                prompt = f\"\"\"
You are repairing narration for a Tamil children's cartoon.

Return narration repairs ONLY. Return exactly one repair for every supplied
scene_id, with no duplicate or extra IDs. Do not regenerate the screenplay.
Only scene_id and narration are allowed in the response.

Write natural, expressive, child-friendly Tamil suitable for Tamil TTS.
For each scene, meet or exceed MINIMUM_NARRATION_WORDS and aim for about
1.7 whitespace-separated Tamil words per second to leave timing margin.
Use complete sentences and natural punctuation. Expand only details supported
by the canonical story and the scene: atmosphere, visible reactions, emotions,
pacing, and meaning of the existing action.

Do not invent events, objects, motives, dialogue, relationships, or outcomes.
Do not pad with repetition, generic morals, or unrelated descriptions.
Do not change scene duration, plot, characters, actions, dialogue, location,
visuals, scene order, or ending. Preserve the existing scene meaning.

CANONICAL STORY:
{brief}

SCENES TO REPAIR:
{chr(10).join(scene_context)}

Return only structured JSON matching the required schema.
\"\"\"
                result = self.llm.generate_structured(
                    prompt=prompt,
                    response_model=_NarrationRepairResponse,
                    max_completion_tokens=self.MAX_COMPLETION_TOKENS,
                )

                returned_ids = [item.scene_id for item in result.repairs]
                if (
                    len(returned_ids) != len(set(returned_ids))
                    or set(returned_ids) != target_ids
                ):
                    raise ValueError(
                        "Narration repair returned missing, duplicate, or "
                        "unexpected scene IDs; screenplay was not changed."
                    )

                repaired_text = {
                    item.scene_id: item.narration.strip()
                    for item in result.repairs
                }
                if any(not value for value in repaired_text.values()):
                    raise ValueError(
                        "Narration repair returned empty narration; "
                        "screenplay was not changed."
                    )

                repaired_scenes = [
                    scene.model_copy(
                        update={"narration": repaired_text[scene.scene_id]}
                    )
                    if scene.scene_id in repaired_text
                    else scene.model_copy(deep=True)
                    for scene in previous.scenes
                ]
                candidate = previous.model_copy(
                    update={"scenes": repaired_scenes},
                    deep=True,
                )
                return ProductionStory.model_validate(candidate.model_dump())

        # Keep existing full-screenplay regeneration for every other failure.
        return self._regenerate_full_with_validation_errors(
            story=story,
            previous=previous,
            errors=errors,
        )

'''
renamed = "    def _regenerate_full_with_validation_errors("
if src.count(renamed) != 1:
    sys.exit("Could not locate original regeneration method; no changes made.")
src = src.replace(renamed, wrapper + renamed, 1)

backup = target.with_name(
    f"screenplay_agent.py.before_narration_repair_{datetime.now():%Y%m%d_%H%M%S}"
)
shutil.copy2(target, backup)
target.write_text(src, encoding="utf-8", newline="\n")
print("PATCH APPLIED")
print(f"Backup: {backup}")
print(f"Updated: {target}")
print("Run: python -m py_compile app\\agents\\screenplay_agent.py")
print("Then: pytest -q")
