from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader


@dataclass
class ExtractedPDF:
    text: str
    page_count: int
    title: str | None
    author: str | None


class PDFAgent:
    """
    Extracts readable text and basic metadata from PDF documents.

    This agent only performs document extraction.
    It does not interpret, rewrite, translate, or generate stories.
    """

    def extract(self, file_path: str | Path) -> ExtractedPDF:
        path = Path(file_path)

        if not path.exists():
            raise FileNotFoundError(
                f"PDF file not found: {path}"
            )

        if not path.is_file():
            raise ValueError(
                f"PDF path is not a file: {path}"
            )

        if path.suffix.lower() != ".pdf":
            raise ValueError(
                "Only PDF files are supported."
            )

        reader = PdfReader(str(path))

        if not reader.pages:
            raise ValueError(
                "The PDF contains no pages."
            )

        text_parts: list[str] = []

        for page_number, page in enumerate(reader.pages, start=1):
            try:
                page_text = page.extract_text() or ""
            except Exception as exc:
                raise ValueError(
                    f"Failed to extract text from PDF page "
                    f"{page_number}: {exc}"
                ) from exc

            page_text = page_text.strip()

            if page_text:
                text_parts.append(page_text)

        text = "\n\n".join(text_parts).strip()

        if not text:
            raise ValueError(
                "No readable text was extracted from the PDF. "
                "This may be a scanned/image-only PDF."
            )

        metadata = reader.metadata

        title = None
        author = None

        if metadata:
            title = self._clean_metadata_value(
                getattr(metadata, "title", None)
            )

            author = self._clean_metadata_value(
                getattr(metadata, "author", None)
            )

        return ExtractedPDF(
            text=text,
            page_count=len(reader.pages),
            title=title,
            author=author,
        )

    @staticmethod
    def _clean_metadata_value(
        value: object | None,
    ) -> str | None:

        if value is None:
            return None

        value = str(value).strip()

        return value or None