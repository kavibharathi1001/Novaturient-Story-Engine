from app.llm.groq_client import GroqProvider
from app.schemas.source_analysis import SourceStoryAnalysis
from app.schemas.story import CanonicalStory


class StoryAgent:
    """
    Converts SourceStoryAnalysis into a child-friendly
    Tamil CanonicalStory.

    The source analysis is the authoritative narrative
    representation for this stage.
    """

    def __init__(self, llm_provider=None):
        self.llm = llm_provider or GroqProvider()

    def generate(
        self,
        story_text: str,
        source_analysis: SourceStoryAnalysis,
    ) -> CanonicalStory:

        if not source_analysis:
            raise ValueError(
                "Source story analysis is required."
            )

        source_analysis_json = source_analysis.model_dump_json(
            ensure_ascii=False
        )

        prompt = f"""
You are the Story Adaptation Agent for Kadhai Koodu Story Factory.

Convert the supplied SOURCE STORY ANALYSIS into a faithful,
child-friendly Tamil CanonicalStory.

SOURCE STORY ANALYSIS IS AUTHORITATIVE.

CORE FIDELITY
- Preserve all important characters and relationships.
- Preserve important objects.
- Preserve locations.
- Preserve chronological events.
- Preserve conflict, climax, resolution, and ending.
- Do not invent a protagonist, antagonist, major event, subplot,
  relationship, object, location, or alternative ending.
- Do not replace source characters with generic characters.
- If the source does not provide information, do not invent it.

TAMIL
- Write natural, child-friendly Tamil.
- Preserve the meaning of the original story.
- Preserve proper names when there is no natural Tamil equivalent.
- Preserve important object meanings.

LINEAR STORY
This Basic Edition is strictly linear.
- scene_type must never be "choice".
- choices must always be [].
- Do not create branching or alternative endings.

SCENES
Create chronological scenes representing actual source events.

Every scene must contain:
- scene_id
- order
- scene_type
- title
- summary
- narration
- dialogue
- visual_description
- background_description
- music_mood
- sound_effects
- choices
- estimated_duration_seconds

Scene rules:
- choices must always be [].
- The final scene must represent the actual source ending.
- Dialogue may be naturally expanded only when supported by the source.
- Visual descriptions may expand how an existing event is shown,
  but must not create new plot events.

DURATION
Estimate a reasonable duration for each scene.
Do not force a final metadata duration.
The deterministic validation layer calculates total duration.

BASIC EDITION
Do NOT generate:
- quizzes
- comprehension questions
- learning activities
- educational tasks
- interactive choices
- branching paths

OUTPUT
Return ONLY structured JSON matching CanonicalStory.
Do not return Markdown, code fences, explanations, or comments.

Required constants:
language = "ta"
created_by = "Kadhai Koodu Story Factory"
schema_version = "1.0.0"

Before returning, verify:
1. Source fidelity is preserved.
2. Important characters and objects are preserved.
3. Chronological order is preserved.
4. Ending is preserved.
5. No major plot events were invented.
6. choices = [] for every scene.
7. No scene_type is "choice".
8. language = "ta".
9. created_by is correct.
10. schema_version is "1.0.0".

SOURCE STORY ANALYSIS:
{source_analysis_json}
"""

        return self.llm.generate_structured(
            prompt=prompt,
            response_model=CanonicalStory,
            max_completion_tokens=3200,
        )