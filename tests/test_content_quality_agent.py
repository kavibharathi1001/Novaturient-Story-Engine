import pytest

from app.agents.content_quality_agent import (
    ContentQualityAgent,
)
from app.schemas.quality import (
    QualityResultSchema,
)
from tests.test_validation_agent import (
    create_valid_story,
)


@pytest.mark.integration
def test_content_quality_agent():

    story = create_valid_story()

    agent = ContentQualityAgent()

    result = agent.evaluate(story)

    assert result.score >= 0
    assert result.score <= 100

    assert isinstance(
        result.approved,
        bool,
    )

    assert result.summary

    print("\n")
    print("=" * 60)
    print("CONTENT QUALITY RESULT")
    print("=" * 60)
    print("Approved:", result.approved)
    print("Score:", result.score)
    print("Summary:", result.summary)

    for issue in result.issues:
        print(
            f"[{issue.severity}] "
            f"{issue.code}: "
            f"{issue.message}"
        )
