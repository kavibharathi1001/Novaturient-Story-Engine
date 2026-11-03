from dataclasses import dataclass
from urllib.parse import urlparse

import httpx
import trafilatura


@dataclass
class FetchedContent:
    source_url: str
    title: str | None
    text: str
    content_type: str
    status_code: int


class FetchAgent:
    """
    Fetches textual content from an HTTP/HTTPS source.

    This agent is intentionally limited to retrieval.
    It does not decide copyright, licensing, or story quality.
    """

    def __init__(
        self,
        timeout: float = 20.0,
    ):
        self.timeout = timeout

    def fetch(self, url: str) -> FetchedContent:

        self._validate_url(url)

        headers = {
            "User-Agent": (
                "KadhaiKoodu-StoryFactory/1.0 "
                "(content-processing)"
            )
        }

        with httpx.Client(
            timeout=self.timeout,
            follow_redirects=True,
            headers=headers,
        ) as client:

            response = client.get(url)

        response.raise_for_status()

        content_type = response.headers.get(
            "content-type",
            "",
        )

        if "text/html" not in content_type.lower():
            raise ValueError(
                "Unsupported content type. "
                "Only HTML pages are currently supported."
            )

        html = response.text

        extracted_text = trafilatura.extract(
            html,
            include_links=False,
            include_images=False,
            include_tables=False,
        )

        if not extracted_text:
            raise ValueError(
                "No readable text could be extracted "
                "from the source."
            )

        title = self._extract_title(html)

        return FetchedContent(
            source_url=str(response.url),
            title=title,
            text=extracted_text.strip(),
            content_type=content_type,
            status_code=response.status_code,
        )

    @staticmethod
    def _validate_url(url: str) -> None:

        parsed = urlparse(url)

        if parsed.scheme not in {
            "http",
            "https",
        }:
            raise ValueError(
                "Only HTTP and HTTPS URLs are supported."
            )

        if not parsed.netloc:
            raise ValueError(
                "Invalid URL."
            )

    @staticmethod
    def _extract_title(
        html: str,
    ) -> str | None:

        from bs4 import BeautifulSoup

        soup = BeautifulSoup(
            html,
            "html.parser",
        )

        if soup.title and soup.title.string:
            title = soup.title.string.strip()

            if title:
                return title

        return None