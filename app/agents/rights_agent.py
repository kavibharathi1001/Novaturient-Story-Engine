from app.schemas.rights import RightsInfo


class RightsAgent:
    """
    Determines the rights/provenance state of supplied
    source metadata.

    Important:
    This agent does not independently prove copyright status.
    It evaluates the provenance information supplied by
    the caller.
    """

    def evaluate(
        self,
        source_type: str,
        license_name: str | None = None,
        attribution_required: bool = False,
        attribution_text: str | None = None,
        rights_confirmed: bool = False,
    ) -> RightsInfo:

        # -----------------------------------------------------
        # ORIGINAL
        # -----------------------------------------------------

        if source_type == "original":

            return RightsInfo(
                status="ALLOWED",
                reason=(
                    "Content was identified as original "
                    "content supplied by the creator."
                ),
                license_name=license_name,
                attribution_required=(
                    attribution_required
                ),
                attribution_text=(
                    attribution_text
                ),
                human_review_required=False,
            )

        # -----------------------------------------------------
        # PUBLIC DOMAIN
        # -----------------------------------------------------

        if source_type == "public_domain":

            return RightsInfo(
                status="ALLOWED",
                reason=(
                    "Source was explicitly identified "
                    "as public-domain content."
                ),
                license_name=(
                    license_name
                    or "Public Domain"
                ),
                attribution_required=(
                    attribution_required
                ),
                attribution_text=(
                    attribution_text
                ),
                human_review_required=False,
            )

        # -----------------------------------------------------
        # LICENSED
        # -----------------------------------------------------

        if source_type == "licensed":

            if not rights_confirmed:

                return RightsInfo(
                    status="REVIEW_REQUIRED",
                    reason=(
                        "Licensed use was indicated, "
                        "but the licensing information "
                        "has not been sufficiently confirmed."
                    ),
                    license_name=license_name,
                    attribution_required=(
                        attribution_required
                    ),
                    attribution_text=(
                        attribution_text
                    ),
                    human_review_required=True,
                )

            return RightsInfo(
                status="ALLOWED",
                reason=(
                    "The source was identified as licensed "
                    "content and the licensing information "
                    "was explicitly confirmed."
                ),
                license_name=license_name,
                attribution_required=(
                    attribution_required
                ),
                attribution_text=(
                    attribution_text
                ),
                human_review_required=False,
            )

        # -----------------------------------------------------
        # URL
        # -----------------------------------------------------

        if source_type == "url":

            return RightsInfo(
                status="UNKNOWN",
                reason=(
                    "Rights information was not provided "
                    "with the source."
                ),
                license_name=None,
                attribution_required=False,
                attribution_text=None,
                human_review_required=True,
            )

        # -----------------------------------------------------
        # UNKNOWN
        # -----------------------------------------------------

        return RightsInfo(
            status="UNKNOWN",
            reason=(
                "Rights information could not be "
                "established from the supplied source."
            ),
            license_name=None,
            attribution_required=False,
            attribution_text=None,
            human_review_required=True,
        )