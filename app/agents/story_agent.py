from app.llm.groq_client import GroqProvider
from app.schemas.source_analysis import SourceStoryAnalysis
from app.schemas.story import CanonicalStory


class StoryAgent:
    """
    Converts SourceStoryAnalysis into a child-friendly
    Tamil CanonicalStory.

    The source analysis and a bounded excerpt of the source
    story text together form the authoritative narrative
    reference for this stage.
    """

    MAX_SOURCE_EXCERPT_CHARS = 1600

    def __init__(self, llm_provider=None):
        self.llm = llm_provider or GroqProvider()

    @staticmethod
    def _build_bounded_story_excerpt(
        story_text: str | None,
        max_chars: int = MAX_SOURCE_EXCERPT_CHARS,
    ) -> str:
        """
        Return a clean, token-safe excerpt of story_text.

        When the source exceeds max_chars, preserve the beginning,
        central conflict/middle, and ending so Groq token limits
        are protected without losing narrative boundaries.
        """
        if not story_text:
            return ""

        cleaned = story_text.strip()
        if not cleaned or max_chars <= 0:
            return ""

        if len(cleaned) <= max_chars:
            return cleaned

        marker = "\n\n[... excerpt omitted for length ...]\n\n"
        budget = max_chars - (len(marker) * 2)
        if budget < 300:
            return cleaned[:max_chars].rstrip()

        head_len = int(budget * 0.45)
        mid_len = int(budget * 0.25)
        tail_len = budget - head_len - mid_len

        head = cleaned[:head_len].rstrip()
        mid_start = max(
            head_len,
            (len(cleaned) - mid_len) // 2,
        )
        middle = cleaned[mid_start:mid_start + mid_len].strip()
        tail = cleaned[-tail_len:].lstrip()

        return f"{head}{marker}{middle}{marker}{tail}"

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
        source_excerpt = self._build_bounded_story_excerpt(
            story_text
        )

        excerpt_block = (
            f"\nSOURCE STORY EXCERPT (AUTHORITATIVE REFERENCE):\n{source_excerpt}\n"
            if source_excerpt
            else ""
        )

        prompt = f"""
You are the Story Adaptation Agent for Kadhai Koodu Story Factory.

Convert the supplied SOURCE STORY ANALYSIS and SOURCE STORY EXCERPT into a
faithful, child-friendly Tamil CanonicalStory.

SOURCE STORY ANALYSIS AND EXCERPT ARE AUTHORITATIVE.

CORE FIDELITY
- Preserve all original events, character relationships, and motivations.
- Preserve important objects and locations.
- Preserve chronological events, conflict, climax, resolution, and the exact ending.
- Preserve the original Tamil cultural tone and idioms where present.
- Do not invent a protagonist, antagonist, major event, subplot,
  relationship, object, location, or alternative ending.
- Do not replace source characters with generic characters.
- If the source does not provide information, do not invent it.

TAMIL
- Write natural, child-friendly Tamil with warm cultural tone.
- Preserve the meaning and exact ending of the original story.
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
Return ONLY a single JSON object matching CanonicalStory.
Do not return Markdown, code fences, explanations, or comments.
Do NOT put `title`, `language`, or scene fields at the top level—ONLY the exact 9 top-level keys below are permitted (no extra keys anywhere):

TOP-LEVEL JSON SKELETON:
{{
  "metadata": {{"story_id": "...", "title": "...", "tamil_title": "...", "language": "ta", "age_group": "6-8", "category": "...", "tags": ["..."], "estimated_duration_minutes": 5}},
  "source": {{"source_id": "src_001", "source_type": "original", "url": null, "title": null, "author": null, "publisher": null, "language": "ta", "fetched_at": null, "content_hash": null}},
  "rights": {{"status": "UNKNOWN", "reason": "...", "license_name": null, "attribution_required": false, "attribution_text": null, "human_review_required": true}},
  "characters": [{{"character_id": "...", "name": "...", "tamil_name": "...", "role": "protagonist", "species": "human", "age_description": "...", "personality": ["..."], "appearance": "...", "abilities": [], "relationships": [], "voice_notes": null}}],
  "scenes": [{{"scene_id": "S1", "order": 1, "scene_type": "narration", "title": "...", "summary": "...", "narration": "...", "dialogue": [], "visual_description": "...", "background_description": "...", "music_mood": null, "sound_effects": [], "choices": [], "estimated_duration_seconds": 30}}],
  "learning": {{"moral": "...", "values": ["..."], "vocabulary": [], "quiz": []}},
  "content_warnings": [],
  "created_by": "Kadhai Koodu Story Factory",
  "schema_version": "1.0.0"
}}

Before returning, verify:
1. Source fidelity is preserved.
2. Important characters, relationships, and objects are preserved.
3. Chronological order and Tamil cultural tone are preserved.
4. Exact ending is preserved.
5. No major plot events or subplots were invented.
6. choices = [] for every scene.
7. No scene_type is "choice".
8. language = "ta".
9. created_by is correct.
10. schema_version is "1.0.0".

SOURCE STORY ANALYSIS:
{source_analysis_json}
{excerpt_block}"""

        return self.llm.generate_structured(
            prompt=prompt,
            response_model=CanonicalStory,
            max_completion_tokens=3200,
        )