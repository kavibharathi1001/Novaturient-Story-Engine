import pytest

from app.agents.source_analysis_agent import SourceAnalysisAgent
from app.schemas.source_analysis import SourceStoryAnalysis


@pytest.mark.integration
def test_source_analysis():
    agent = SourceAnalysisAgent()

    story = agent.analyze(
        """
        ஒரு சிறுவன் தனது பாட்டியிடம் ஒரு பழைய
        வெண்கல மோதிரத்தைப் பற்றிய கதையை கேட்கிறான்.
        பாட்டி அந்த மோதிரத்தின் பின்னால் இருந்த
        மர்மமான சம்பவத்தை விளக்குகிறார்.
        """
    )

    assert isinstance(
        story,
        SourceStoryAnalysis,
    )

    assert story.beginning
    assert story.central_conflict
    assert story.ending
    assert len(story.major_events) > 0

    print(
        story.model_dump_json(
            indent=2,
            ensure_ascii=False,
        )
    )
