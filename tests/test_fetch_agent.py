import httpx
import pytest

from app.agents.fetch_agent import FetchAgent


def test_invalid_url_is_rejected():

    agent = FetchAgent()

    with pytest.raises(ValueError):
        agent.fetch(
            "ftp://example.com/story"
        )


def test_missing_scheme_is_rejected():

    agent = FetchAgent()

    with pytest.raises(ValueError):
        agent.fetch(
            "example.com/story"
        )


def test_fetch_extracts_story_content(
    monkeypatch,
):

    html = """
    <html>
        <head>
            <title>சிறிய முயல்</title>
        </head>
        <body>
            <article>
                <h1>சிறிய முயல்</h1>

                <p>
                    ஒரு சிறிய முயல் காட்டில்
                    வாழ்ந்து வந்தது.
                </p>

                <p>
                    அது மிகவும் புத்திசாலியாக இருந்தது.
                </p>
            </article>
        </body>
    </html>
    """

    def fake_get(self, url):

        return httpx.Response(
            status_code=200,
            headers={
                "content-type": "text/html; charset=utf-8"
            },
            content=html.encode("utf-8"),
            request=httpx.Request(
                "GET",
                url,
            ),
        )

    monkeypatch.setattr(
        httpx.Client,
        "get",
        fake_get,
    )

    agent = FetchAgent()

    result = agent.fetch(
        "https://example.com/story"
    )

    assert result.status_code == 200

    assert result.title == "சிறிய முயல்"

    assert "சிறிய முயல்" in result.text

    assert result.source_url == (
        "https://example.com/story"
    )


def test_non_html_content_is_rejected(
    monkeypatch,
):

    def fake_get(self, url):

        return httpx.Response(
            status_code=200,
            headers={
                "content-type": "application/pdf"
            },
            content=b"fake pdf",
            request=httpx.Request(
                "GET",
                url,
            ),
        )

    monkeypatch.setattr(
        httpx.Client,
        "get",
        fake_get,
    )

    agent = FetchAgent()

    with pytest.raises(ValueError):

        agent.fetch(
            "https://example.com/story.pdf"
        )
