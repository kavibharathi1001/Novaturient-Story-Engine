import pytest

from app.llm.groq_client import GroqProvider
from app.llm.prompts import STORY_ANALYSIS_PROMPT
from app.schemas.story import CanonicalStory


@pytest.mark.integration
def test_groq_story_generation():

    provider = GroqProvider()

    prompt = STORY_ANALYSIS_PROMPT.format(
        story_text="""
        ஒரு சிறிய முயல் காட்டில் வாழ்ந்து வந்தது.
        அது மிகவும் புத்திசாலியாக இருந்தது.
        ஒரு நாள் காட்டில் இருந்த விலங்குகளுக்கு
        ஒரு பிரச்சனை ஏற்பட்டது.
        முயல் தனது அறிவைப் பயன்படுத்தி
        அந்த பிரச்சனையை தீர்த்தது.
        """
    )

    story = provider.generate_structured(
        prompt=prompt,
        response_model=CanonicalStory,
    )

    assert isinstance(story, CanonicalStory)

    assert story.metadata.title
    assert story.metadata.language == "ta"
    assert len(story.characters) > 0
    assert len(story.scenes) > 0
    assert story.learning.moral

    print("\n" + "=" * 60)
    print("GENERATED STORY")
    print("=" * 60)
    print(story.model_dump_json(indent=2, ensure_ascii=False))
