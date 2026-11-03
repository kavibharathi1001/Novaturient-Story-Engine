import pytest

from app.agents.extraction_agent import (
    ExtractionAgent,
)


def test_extracts_clean_text():

    agent = ExtractionAgent()

    result = agent.extract(
        text="""
            ஒரு சிறிய முயல்.

            

            அது காட்டில் வாழ்ந்தது.

            

            அது புத்திசாலியாக இருந்தது.
        """,
        source_url="https://example.com/story",
        source_title="சிறிய முயல்",
    )

    assert result.text == (
        "ஒரு சிறிய முயல்.\n\n"
        "அது காட்டில் வாழ்ந்தது.\n\n"
        "அது புத்திசாலியாக இருந்தது."
    )

    assert result.source_url == (
        "https://example.com/story"
    )

    assert result.source_title == "சிறிய முயல்"

    assert result.word_count > 0


def test_empty_text_is_rejected():

    agent = ExtractionAgent()

    with pytest.raises(ValueError):

        agent.extract(
            text="",
            source_url="https://example.com/story",
        )


def test_missing_url_is_allowed_for_original_content():

    agent = ExtractionAgent()

    result = agent.extract(
        text="ஒரு கதை",
        source_url=None,
    )

    assert result.text == "ஒரு கதை"
    assert result.source_url is None


def test_zero_width_characters_are_removed():

    agent = ExtractionAgent()

    result = agent.extract(
        text="ஒரு\u200b சிறிய முயல்.",
        source_url="https://example.com/story",
    )

    assert "\u200b" not in result.text

    assert "சிறிய முயல்" in result.text


def test_large_content_is_bounded():

    agent = ExtractionAgent(
        max_characters=100,
    )

    source = "தமிழ் கதை " * 100

    result = agent.extract(
        text=source,
        source_url="https://example.com/story",
    )

    assert len(result.text) <= 100
