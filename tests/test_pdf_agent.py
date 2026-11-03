from pathlib import Path

import pytest

from app.agents.pdf_agent import PDFAgent


def test_pdf_agent_rejects_missing_file():
    agent = PDFAgent()

    with pytest.raises(FileNotFoundError):
        agent.extract(
            Path("data/temp/does-not-exist.pdf")
        )


def test_pdf_agent_rejects_non_pdf(tmp_path):
    text_file = tmp_path / "story.txt"
    text_file.write_text(
        "ஒரு சிறிய முயல் காட்டில் வாழ்ந்தது.",
        encoding="utf-8",
    )

    agent = PDFAgent()

    with pytest.raises(ValueError, match="Only PDF"):
        agent.extract(text_file)
