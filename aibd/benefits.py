"""Separately assessed benefits that belong to one database record."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Annotated, Literal

from pydantic import BaseModel, Field, TypeAdapter, model_validator

from .models import Rating, Strict

BENEFIT_FIELD = "outcomes[].claim"
SourceRef = Annotated[str, Field(pattern=r"^AIBD-\d{4}-source-\d{4}$")]


class Benefit(Strict):
    """One benefit, with its own evidence and beneficiary assessments."""

    id: str = Field(pattern=r"^AIBD-\d{4}-benefit-[a-z0-9]+(?:-[a-z0-9]+)*$")
    title: str = Field(min_length=1)
    statement: str = Field(min_length=1)
    # Kept in the source data; the published profile carries only SCSP and APL's categories.
    benefit_type: str | None = Field(default=None, min_length=1)
    status: Literal["reported", "tested", "intended", "mixed", "unclear"]
    beneficiaries: str = Field(min_length=1)
    source_refs: list[SourceRef] = Field(min_length=1)
    ratings: list[Rating] = Field(min_length=1)
    evidence_word: Literal["found", "studied", "reported", "claimed"]

    @model_validator(mode="after")
    def distinct_sources_and_groups(self) -> Benefit:
        if len(self.source_refs) != len(set(self.source_refs)):
            raise ValueError(f"{self.id}: duplicate source reference")
        groups = [rating.group for rating in self.ratings]
        if len(groups) != len(set(groups)):
            raise ValueError(f"{self.id}: each stakeholder group may be rated once")
        return self

    @property
    def confidence(self) -> str:
        """Use only this benefit's explicit evidence assessment for its fill."""
        return {
            "found": "high",
            "studied": "medium",
            "reported": "medium",
            "claimed": "low",
        }[self.evidence_word]


_benefits = TypeAdapter(Annotated[list[Benefit], Field(min_length=1)])


def _get(value, key, default=None):
    if isinstance(value, BaseModel):
        return getattr(value, key, default)
    return value.get(key, default) if isinstance(value, Mapping) else default


def benefits_from_profile(profile) -> list[Benefit]:
    """Read explicit public benefits without inferring them from record grades.

    Invalid bundles fail validation rather than disappearing from the page. A
    withheld or absent field exposes no items, even if it retains private data.
    """
    resolution = _get(_get(profile, "fields"), BENEFIT_FIELD)
    if _get(resolution, "state") != "value_present":
        return []
    value = _get(resolution, "value")
    if _get(value, "kind") != "structured":
        return []
    data = _get(value, "data")
    if not isinstance(data, Mapping) or "benefits" not in data:
        return []

    benefits = _benefits.validate_python(data["benefits"])
    identifiers = [benefit.id for benefit in benefits]
    if len(identifiers) != len(set(identifiers)):
        raise ValueError("Duplicate benefit identifier")
    parent_id = _get(profile, "case_id")
    known_sources = set(_get(profile, "source_ids", []))
    for benefit in benefits:
        if not benefit.id.startswith(f"{parent_id}-benefit-"):
            raise ValueError(f"{benefit.id}: benefit belongs to another record")
        for ref in benefit.source_refs:
            if ref not in known_sources or not ref.startswith(f"{parent_id}-source-"):
                raise ValueError(f"{benefit.id}: unknown source reference {ref}")
    return benefits
