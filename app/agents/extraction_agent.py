from dataclasses import dataclass
import re


@dataclass
class ExtractedStory:
    text: str
    source_title: str | None
    source_url: str | None
    word_count: int


class ExtractionAgent:
    """
    Normalizes source content before Story Intelligence processing.

    The source URL is optional because Kadhai Koodu supports:
    - URL sources
    - Original content
    - Public-domain content
    - Licensed content
    """

    def __init__(
        self,
        max_characters: int = 50_000,
    ):
        self.max_characters = max_characters

    def extract(
        self,
        *,
        text: str,
        source_url: str | None = None,
        source_title: str | None = None,
    ) -> ExtractedStory:

        if not text or not text.strip():
            raise ValueError(
                "Source text cannot be empty."
            )

        cleaned = self._clean_text(text)

        if not cleaned:
            raise ValueError(
                "No usable text remained after extraction."
            )

        if len(cleaned) > self.max_characters:
            cleaned = (
                cleaned[:self.max_characters]
                .rstrip()
            )

        word_count = len(
            re.findall(
                r"\S+",
                cleaned,
            )
        )

        return ExtractedStory(
            text=cleaned,
            source_title=source_title,
            source_url=source_url,
            word_count=word_count,
        )

    @staticmethod
    def _clean_text(
        text: str,
    ) -> str:

        # Normalize line endings.
        text = text.replace(
            "\r\n",
            "\n",
        ).replace(
            "\r",
            "\n",
        )

        # Remove zero-width / BOM characters.
        text = re.sub(
            r"[\u200b-\u200d\ufeff]",
            "",
            text,
        )

        raw_lines = text.split("\n")

        cleaned_lines = []

        for line in raw_lines:

            cleaned_line = re.sub(
                r"[ \t]+",
                " ",
                line,
            ).strip()

            cleaned_lines.append(
                cleaned_line
            )

        # Remove leading blank lines.
        while (
            cleaned_lines
            and not cleaned_lines[0]
        ):
            cleaned_lines.pop(0)

        # Remove trailing blank lines.
        while (
            cleaned_lines
            and not cleaned_lines[-1]
        ):
            cleaned_lines.pop()

        # Collapse multiple blank lines.
        result_lines = []

        previous_blank = False

        for line in cleaned_lines:

            if not line:

                if not previous_blank:
                    result_lines.append("")

                previous_blank = True

            else:

                result_lines.append(line)
                previous_blank = False

        return "\n".join(
            result_lines
        ).strip()