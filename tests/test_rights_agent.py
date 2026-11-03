from app.agents.rights_agent import RightsAgent


def test_original_content_is_allowed():

    agent = RightsAgent()

    result = agent.evaluate(
        source_type="original",
    )

    assert result.status == "ALLOWED"

    assert result.human_review_required is False


def test_public_domain_content_is_allowed():

    agent = RightsAgent()

    result = agent.evaluate(
        source_type="public_domain",
        license_name="Public Domain",
    )

    assert result.status == "ALLOWED"

    assert result.human_review_required is False


def test_confirmed_license_is_allowed():

    agent = RightsAgent()

    result = agent.evaluate(
        source_type="licensed",
        license_name="CC BY 4.0",
        attribution_required=True,
        attribution_text="Example attribution",
        rights_confirmed=True,
    )

    assert result.status == "ALLOWED"

    assert result.license_name == "CC BY 4.0"

    assert result.attribution_required is True

    assert result.human_review_required is False


def test_unconfirmed_license_requires_review():

    agent = RightsAgent()

    result = agent.evaluate(
        source_type="licensed",
        license_name="CC BY 4.0",
        rights_confirmed=False,
    )

    assert result.status == "REVIEW_REQUIRED"

    assert result.human_review_required is True


def test_url_without_rights_is_unknown():

    agent = RightsAgent()

    result = agent.evaluate(
        source_type="url",
    )

    assert result.status == "UNKNOWN"

    assert (
        result.reason
        == "Rights information was not provided "
        "with the source."
    )

    assert result.human_review_required is True

    assert result.license_name is None

    assert result.attribution_required is False

    assert result.attribution_text is None
