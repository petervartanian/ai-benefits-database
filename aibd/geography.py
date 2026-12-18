"""Case jurisdictions shared by exports, filters, and map layers."""

from __future__ import annotations

from .curated_collections import case_jurisdictions


def countries_of(record, profile=None) -> list[str]:
    """Use reviewed case jurisdictions, never the developer's headquarters."""
    if profile is not None:
        if hasattr(profile, "fields"):
            resolution = profile.fields.get("places[]")
            field = (
                resolution.model_dump(mode="json", exclude_none=True)
                if resolution
                else {}
            )
        else:
            field = profile.get("fields", {}).get("places[]", {})
        if field.get("review_state") == "reviewed":
            value = field.get("value", {})
            data = value.get("data", {})
            if "case_jurisdictions" in data:
                # An explicitly reviewed empty list means that the location is
                # unknown; do not restore an older inference from the record.
                names = data["case_jurisdictions"]
                if isinstance(names, list):
                    return list(
                        dict.fromkeys(
                            country
                            for name in names
                            if isinstance(name, str)
                            for country in case_jurisdictions(name)
                        )
                    )
            if isinstance(data.get("location"), str):
                return case_jurisdictions(data["location"])
    return case_jurisdictions(record.location)


def country_values(record, profile=None) -> list[str]:
    """The facet includes an explicit unknown value for unmatched locations."""
    return countries_of(record, profile) or ["Unstated"]
