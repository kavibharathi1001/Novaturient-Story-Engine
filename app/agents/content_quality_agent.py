from dataclasses import dataclass, field

from app.llm.groq_client import GroqProvider
from app.schemas.story import CanonicalStory
from app.schemas.quality import QualityResultSchema

@dataclass
class QualityIssue:
    code: str
    message: str
    severity: str = "WARNING"
    path: str | None = None


@dataclass
class QualityResult:
    approved: bool
    score: int
    summary: str
    issues: list[QualityIssue] = field(
        default_factory=list
    )


class ContentQualityAgent:
    """
    Performs semantic quality review of a CanonicalStory.

    This agent evaluates:
    - narrative coherence
    - Tamil language quality
    - age suitability
    - character consistency
    - scene quality
    - learning value
    - title quality
    - content completeness

    It does NOT replace deterministic validation.
    """

    def __init__(self, llm_provider=None):
        self.llm = llm_provider or GroqProvider()

    def evaluate(
        self,
        story: CanonicalStory,
    ) -> QualityResult:

        prompt = self._build_prompt(story)

        result = self.llm.generate_structured(
            prompt=prompt,
            response_model=QualityResultSchema,
        )

        issues = [
            QualityIssue(
                code=issue.code,
                message=issue.message,
                severity=issue.severity,
                path=issue.path,
            )
            for issue in result.issues
        ]

        return QualityResult(
            approved=result.approved,
            score=result.score,
            summary=result.summary,
            issues=issues,
        )

    @staticmethod
    def _build_prompt(
        story: CanonicalStory,
    ) -> str:

        story_json = story.model_dump_json(
            ensure_ascii=False,
            indent=2,
        )

        return f"""
You are the Content Quality Agent for Kadhai Koodu,
a Tamil-first children's interactive storytelling platform.

Review the supplied CanonicalStory.

Your task is semantic quality assurance.

Evaluate:

1. Narrative coherence
2. Tamil language quality
3. Age suitability
4. Character consistency
5. Scene progression
6. Learning value
7. Title quality
8. Content completeness
9. Repetition
10. Whether the story feels like a complete children's story

Important:

- Do not rewrite the story.
- Do not invent missing information.
- Do not evaluate copyright or licensing.
- Do not replace deterministic schema validation.
- Be especially strict about placeholder content such as:
  "Unknown Story", "N/A", "None", or meaningless generic text.
- Consider the declared age group.
- Prefer natural, child-friendly Tamil.
- A structurally valid story can still fail semantic quality review.

Scoring:

90-100:
Excellent production-ready quality.

75-89:
Good quality with minor improvements needed.

60-74:
Needs revision.

0-59:
Poor quality and should not proceed.

Approval rules:

approved = true only when the story is sufficiently
good for a children's content pipeline.

Return ONLY the requested structured JSON.

STORY:

{story_json}
"""