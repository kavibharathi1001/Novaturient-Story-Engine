from app.llm.groq_client import GroqProvider
from app.schemas.source_analysis import SourceStoryAnalysis


class SourceAnalysisAgent:
    """
    Extracts the actual narrative structure from source material.

    This agent does not rewrite or adapt the story.
    """

    def __init__(self, llm_provider=None):
        self.llm = llm_provider or GroqProvider()

    def analyze(
        self,
        story_text: str,
    ) -> SourceStoryAnalysis:

        if not story_text or not story_text.strip():
            raise ValueError(
                "Source story text cannot be empty."
            )

        prompt = """
You are the Source Story Analysis Agent
for Kadhai Koodu.

Analyze ONLY the story supplied below.

Your output will be used by another AI agent
to create a Tamil children's adaptation.

DO NOT create a new story.

DO NOT summarize away important events.

DO NOT invent characters.

DO NOT replace characters with generic
children's-story characters.

Preserve the actual:

- characters
- relationships
- locations
- chronological events
- conflict
- climax
- resolution
- ending
- important objects

==================================================
STRICT JSON REQUIREMENTS
==================================================

Every property in the requested schema MUST
be present.

Every character object MUST contain:

"name": string
"role": string
"description": string or null

The role MUST always have a valid string value.

Example character:

{
  "name": "Princess",
  "role": "King's daughter",
  "description": "The king's daughter who loves the gardener's son."
}

Every major event object MUST contain:

"event_id": string
"order": integer
"description": string
"characters_involved": array of strings
"location": string or null

Example event:

{
  "event_id": "E1",
  "order": 1,
  "description": "The king's garden fails to grow.",
  "characters_involved": ["King"],
  "location": "King's palace garden"
}

IMPORTANT:

- Never omit a property.
- Never output an incomplete property.
- Never output Markdown.
- Never output code fences.
- Never output explanatory text.
- Return ONLY structured JSON.

For unknown nullable values use null.

For empty arrays use [].

==================================================
ANALYSIS REQUIREMENTS
==================================================

Identify:

1. title
2. source language
3. genre
4. setting
5. all important characters
6. beginning
7. ALL major events in chronological order
8. central conflict
9. climax
10. resolution
11. ending
12. important details

Do not stop after the first few events.

Capture the complete narrative arc.

The analysis should be compact but complete.

==================================================
SOURCE STORY
==================================================

""" + story_text.strip()

        return self.llm.generate_structured(
            prompt=prompt,
            response_model=SourceStoryAnalysis,
        )