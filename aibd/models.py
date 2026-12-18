"""Data model for the AI Benefits Database.

Every record is validated here before anything is rendered. There is no
admission test: every sourced benefit is a record, and confidence is computed
from the sources that support the benefit, their authors, and their kinds.
"""

from __future__ import annotations

import datetime as dt
import re
from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator


class StakeholderGroup(str, Enum):
    """The three stakeholder groups of the benefits taxonomy."""

    PERSONAL = "personal"
    ORGANIZATIONAL = "organizational"
    SOCIETAL = "societal"


Outcome = Literal["recurred", "did not recur", "unknown"]
EvidenceKind = Literal[
    "peer-reviewed study",
    "case report",
    "preprint",
    "regulatory document",
    "court document",
    "audit report",
    "inquiry report",
    "assessment report",
    "evaluation report",
    "news report",
    "registry label",
    "dataset",
    "report",
    "descriptive report",
    "press release",
    "other",
]
WrittenBy = Literal[
    "makers", "deployer", "beneficiary", "evaluator", "independent", "unknown"
]
Category = Literal[
    "benefit created",
    "harm prevented",
    "protective response",
    "aggregate result",
    "program",
]
CATEGORY_NAMES: dict[str, str] = {
    "benefit created": "Benefit created or restored",
    "harm prevented": "Specific harm prevented",
    "protective response": "Protective response, prevention unproven",
    "aggregate result": "Aggregate result",
    "program": "Program",
}


# Findings by bodies outside the makers and deployers: these give the grade found.
FOUND_KINDS = frozenset(
    {
        "court document",
        "regulatory document",
        "audit report",
        "inquiry report",
        "assessment report",
        "evaluation report",
    }
)
KIND_ORDER = [
    "court document",
    "regulatory document",
    "audit report",
    "inquiry report",
    "assessment report",
    "evaluation report",
    "peer-reviewed study",
    "case report",
    "report",
    "descriptive report",
    "news report",
    "preprint",
    "dataset",
    "press release",
    "registry label",
    "other",
]
KIND_PLURAL = {
    "peer-reviewed study": "peer-reviewed studies",
    "case report": "case reports",
    "preprint": "preprints",
    "regulatory document": "regulatory documents",
    "court document": "court documents",
    "audit report": "audit reports",
    "inquiry report": "inquiry reports",
    "assessment report": "assessment reports",
    "evaluation report": "evaluation reports",
    "news report": "news reports",
    "registry label": "registry entries",
    "dataset": "datasets",
    "report": "reports",
    "descriptive report": "descriptive reports",
    "press release": "press releases",
    "other": "other sources",
}
NUMBER_WORDS = {
    1: "one",
    2: "two",
    3: "three",
    4: "four",
    5: "five",
    6: "six",
    7: "seven",
    8: "eight",
    9: "nine",
    10: "ten",
}
AUTHOR_POSSESSIVE = {
    "makers": "the makers'",
    "deployer": "the deployer's",
    "beneficiary": "the beneficiary's",
    "evaluator": "the evaluators'",
}
AUTHOR_NOUN = {
    "makers": "the makers",
    "deployer": "the deployer",
    "beneficiary": "the beneficiary",
    "evaluator": "the evaluators",
}


def source_phrase(n: int, kind: str, author: str) -> str:
    """'two independent news reports', 'the makers' press release', 'a registry entry'."""
    num = NUMBER_WORDS.get(n, str(n))
    noun = kind if n == 1 else KIND_PLURAL[kind]
    if author == "unknown":
        return f"{num} {noun} with authorship relationship unassessed"
    if kind == "registry label":
        return "a registry entry" if n == 1 else f"{num} registry entries"
    if author == "independent":
        if kind == "other":
            return f"{num} other independent {'source' if n == 1 else 'sources'}"
        return f"{num} independent {noun}"
    if kind == "other":
        # "Other" names no kind of document, so it needs a noun of its own.
        noun = "other source" if n == 1 else "other sources"
        if n == 1:
            return f"{AUTHOR_POSSESSIVE[author]} {noun}"
        return f"{num} {noun} from {AUTHOR_NOUN[author]}"
    if n == 1:
        return f"{AUTHOR_POSSESSIVE[author]} {kind}"
    return f"{num} {noun} from {AUTHOR_NOUN[author]}"


def join_words(parts: list[str]) -> str:
    if len(parts) <= 1:
        return "".join(parts)
    return ", ".join(parts[:-1]) + " and " + parts[-1]


class Strict(BaseModel):
    """Base model: unknown fields are errors, strings are stripped."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Rating(Strict):
    """How deep the benefit runs for one stakeholder group, and why."""

    group: StakeholderGroup
    depth: int | None = Field(
        default=None, ge=1, le=5, description="1 to 5; null means unassessed."
    )
    reason: str = Field(min_length=1)

    @model_validator(mode="before")
    @classmethod
    def _legacy_sign(cls, data):
        """Older files wrote depth as -1 to -5."""
        if (
            isinstance(data, dict)
            and isinstance(data.get("depth"), int)
            and data["depth"] < 0
        ):
            data = dict(data)
            data["depth"] = -data["depth"]
        return data


class AIRole(Strict):
    """What the system contributed to the benefit, assessed on its own."""

    status: Literal["assessed", "unassessed"]
    statement: str = Field(min_length=1)


class Evidence(Strict):
    """One source, with authorship separate from its support for the benefit."""

    kind: EvidenceKind
    citation: str = Field(min_length=1)
    title: str | None = None
    url: HttpUrl | None = None
    date: dt.date | None = None
    written_by: WrittenBy
    quote: str | None = None
    quote_translation: str | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
        description="An English translation of a quotation in another language. The quotation itself stays as the source has it.",
    )
    supports_benefit: bool = Field(
        default=True,
        exclude_if=lambda value: value is True,
        description=(
            "Whether this source supports the benefit described in the entry. "
            "False retains contrary, contextual, or procedural evidence without "
            "using it to raise confidence in the benefit. Omitted means true "
            "for existing records."
        ),
    )

    @model_validator(mode="before")
    @classmethod
    def _legacy_vendor_flag(cls, data):
        """Older files carry vendor_authored: true/false instead of written_by."""
        if isinstance(data, dict) and "vendor_authored" in data:
            data = dict(data)
            flag = data.pop("vendor_authored")
            data.setdefault("written_by", "makers" if flag else "unknown")
        return data

    @property
    def independent(self) -> bool:
        return self.written_by == "independent"

    @property
    def source_identity(self) -> str:
        """Match repeated excerpts to the same document without changing their data."""
        if self.url:
            return re.sub(r"^https?://(www\.)?", "", str(self.url)).rstrip("/").lower()
        return self.citation[:80]


class Echo(Strict):
    """One attempt to make the benefit happen again."""

    date: dt.date | None = None
    setting: str = Field(min_length=1)
    model_version: str | None = None
    outcome: Outcome
    source: str | None = None


class Replication(Strict):
    """The conditions that produced the benefit and the attempts to repeat it."""

    produced_by: list[str] = Field(min_length=1)
    must_hold: list[str] = Field(min_length=1)
    echoes: list[Echo] = Field(default_factory=list)


class PairedIncident(Strict):
    """A harm to the same stakeholder group, as its own report gives it: one that the benefit's
    sources name, or a comparable harm from the same kind of system."""

    source: str = Field(min_length=1, description="The publisher of the report: a court, a regulator, a coroner, a newspaper.")
    date: str = Field(pattern=r"^\d{4}-\d{2}(-\d{2})?$", description="The report's date, YYYY-MM-DD, or YYYY-MM when the day is unknown.")
    title: str = Field(min_length=1)
    url: HttpUrl | None = None
    severity: int | None = Field(
        default=None,
        ge=1,
        le=5,
        description="1 to 5 on the harm scale; null when the source gives none.",
    )
    group: StakeholderGroup
    basis: str | None = Field(
        default=None, description="Why this harm is the one the benefit answers, resting on the report."
    )


class Comparator(Strict):
    """What the benefit is measured against, as a source states it."""

    against: str = Field(
        min_length=1,
        description="The baseline: human alone, the prior process, no tool.",
    )
    before: str | None = Field(
        default=None,
        description="The figure or state without the AI, verbatim where given.",
    )
    after: str | None = Field(
        default=None, description="The figure with the AI, verbatim where given."
    )
    basis: Literal["measured", "assumed"]
    quote: str = Field(
        min_length=1, description="The passage that states the comparison, verbatim."
    )
    url: str | None = None


class Later(Strict):
    """What happened after the first report."""

    status: Literal[
        "persisted",
        "scaled",
        "challenged",
        "reversed",
        "withdrawn",
        "litigated",
        "declined",
        "undelivered",
        "unknown",
    ]
    date: dt.date | None = None
    note: str = Field(min_length=1)
    quote: str | None = None
    url: str | None = None


class LearnsFromData(Strict):
    """Whether a source shows that the system learned from data how to produce its outputs."""

    value: Literal["shown", "not shown"]
    note: str = Field(min_length=1)
    quote: str | None = None
    url: str | None = None


BenefitDimension = Literal[
    "functional",
    "economic",
    "environmental",
    "social",
    "societal",
    "cultural",
    "intellectual",
    "personal",
]


# The broad categories: ten named in SCSP and Johns Hopkins APL's "Framework for
# Identifying Highly Consequential AI Use Cases" (2023), with the database's own
# definitions, and four that the database adds.
BroadCategory = Literal[
    "physical_health",
    "emotional_health",
    "opportunity_access",
    "economic_access",
    "liberty_protection",
    "privacy_protection",
    "environmental_impact",
    "incentivization",
    "social_improvement",
    "operational_improvement",
    "knowledge_discovery",
    "culture",
    "accessibility",
    "animal_health",
]

# The examples that SCSP lists under its ten categories, by name only.
ScspExample = Literal[
    "Hazard reduction",
    "Medical diagnosis",
    "Medical access",
    "Crime reduction or prevention",
    "Emotional analysis/intelligence",
    "Companionship",
    "Emotional liberation",
    "Character improvement",
    "Employment access",
    "Employment opportunity",
    "Housing access",
    "Insurance and benefit access",
    "Educational access",
    "Credit access",
    "Fair pricing",
    "Criminal justice",
    "Fraud detection",
    "Anonymity",
    "Sensitive data management",
    "Data tracking",
    "Environmental impacts",
    "Weather and environmental forecasting",
    "Natural disaster prediction",
    "Beneficial default actions",
    "Increased/personalized knowledge",
    "Transparency and accountability",
    "Bias detection",
    "Fact checking",
    "Enhanced productivity",
    "Customer personalization",
    "Increased revenue",
    "Constant availability",
    "Faster data management, decision-making",
    "Value above replacement",
]


class SizeFact(Strict):
    """One input to the size of a benefit: a band from 1 to 5 that rests on a quoted fact, or the reason that the sources give none."""

    band: int | None = Field(default=None, ge=1, le=5)
    fact: str | None = None
    quote: str | None = None
    url: str | None = None
    reason: str | None = None

    @model_validator(mode="after")
    def _grounded(self) -> "SizeFact":
        if self.band is None:
            if not (self.reason or "").strip():
                raise ValueError("a size input without a band needs a reason")
        elif not (self.fact and self.quote and self.url):
            raise ValueError("a banded size input needs its fact, quote and url")
        return self


class BenefitSize(Strict):
    """The four inputs to SCSP's benefit magnitude that the database records from sources; scale comes from depth and probability from the benefit's status and recurrences."""

    reach: SizeFact
    duration: SizeFact
    distribution: SizeFact
    frequency: SizeFact


class StatedValue(Strict):
    """A money figure a source states for the benefit, never an estimate of ours."""

    amount: str = Field(min_length=1, description="Verbatim, with its currency.")
    what: str = Field(
        min_length=1, description="What the amount is: saved per year, fraud blocked."
    )
    who: str | None = Field(default=None, description="Who gains or pays.")
    estimate: bool
    quote: str = Field(min_length=1)
    url: str | None = None


class Revision(Strict):
    """One change to the record, with its source and the editor responsible."""

    date: dt.date
    change: str = Field(min_length=1)
    source: str | None = None
    editor: str = Field(min_length=1)


class Record(Strict):
    """One beneficial outcome."""

    id: str = Field(pattern=r"^AIBD-\d{4}$")
    title: str = Field(min_length=1)
    summary: str = Field(
        min_length=1,
        max_length=300,
        description="One or two sentences that need no other knowledge.",
    )
    date_observed: dt.date
    date_basis: Literal[
        "event",
        "source publication",
        "source information",
        "source access",
        "unassessed",
    ] = "unassessed"
    date_precision: Literal["day", "month", "year", "unassessed"] = "unassessed"
    benefit_status: (
        Literal["reported", "tested", "intended", "mixed", "unclear"] | None
    ) = None
    source_collection: str | None = None
    source_entry: str | None = Field(
        default=None,
        description="AIBD's stable key for the entry within an imported collection, not an identifier assigned by its publisher.",
    )
    account: str = Field(min_length=1, description="What happened, in one paragraph.")
    category: Category = Field(
        description="The kind of record: a benefit created or restored, a specific harm "
        "prevented, a protective response with prevention unproven, an aggregate result "
        "measured across many people or cases, or a program described as a whole. Depth "
        "and confidence are assessed separately."
    )
    unexpected: bool | None
    purpose: str = Field(
        min_length=1,
        description="What the system was built to do, and whether this benefit was that.",
    )
    system: str = Field(min_length=1)
    model_version: str | None = Field(
        default=None,
        description="The AI model release or checkpoint used in this record. Hardware models and source-document revisions are recorded separately.",
    )
    developer: str | None = None
    deployer: str | None = None
    location: str | None = None
    domain: str = Field(min_length=1)
    segment: str | None = None
    benefit_type: str = Field(min_length=1)
    work_activities: list[str] = Field(
        default_factory=list,
        exclude_if=lambda value: not value,
        description="The broad benefits: the O*NET work activities that the AI performed, or helped people perform, toward this benefit, the main one first. Omitted when none is assigned.",
    )
    taxonomy_note: str | None = None
    registry_ids: dict[str, str] = Field(
        default_factory=dict,
        description="Ids in other registries, e.g. oecd_aim, aiid.",
    )
    ratings: list[Rating] = Field(min_length=1)
    ai_role: AIRole
    evidence: list[Evidence] = Field(min_length=1)
    replication: Replication
    paired_incident: PairedIncident | None = None
    headline: str | None = Field(
        default=None,
        max_length=90,
        description="Short title; adds no fact and no name that a reader would not know.",
    )
    metric: str | None = Field(
        default=None,
        max_length=100,
        description="The key quantified outcome, verbatim from the summary or account.",
    )
    comparator: Comparator | None = Field(
        default=None,
        description="Better than what: the baseline the benefit is measured against.",
    )
    later: Later | None = Field(
        default=None, description="What happened after the first report."
    )
    learns_from_data: LearnsFromData | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
        description="Whether a source shows that the system learned from data how to produce its outputs.",
    )
    benefit_dimensions: list[BenefitDimension] = Field(
        default_factory=list,
        exclude_if=lambda value: not value,
        description="The kinds of benefit named in ISO/IEC TR 21221:2025 that this benefit delivers, the main one first. Descriptions are the database's own.",
    )
    benefit_categories: list[BroadCategory] = Field(
        default_factory=list,
        exclude_if=lambda value: not value,
        max_length=2,
        description="The broad benefits: one or two categories, the main one first. Ten take their names from SCSP and Johns Hopkins APL's framework (2023) and four are the database's additions. Definitions are the database's own.",
    )
    scsp_example: ScspExample | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
        description="The example in SCSP's list that the benefit matches, by name.",
    )
    size: BenefitSize | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
        description="Reach, duration, distribution and frequency, each a band from 1 to 5 that rests on a quoted fact.",
    )
    value: StatedValue | None = Field(
        default=None, description="A money figure a source states for the benefit."
    )
    developer_country: str | None = Field(
        default=None,
        description="Where the developer is headquartered, from its own site or a registry.",
    )
    deployer_country: str | None = Field(
        default=None,
        description="Where the deployer is seated, from its own site or a registry.",
    )
    unrated_because: str | None = Field(
        default=None,
        description="Why an event carries no depth: the good is denied or the AI's part is undocumented.",
    )
    brief_notes: list[str] | None = Field(
        default=None,
        description="Sidenotes to the brief, numbered in order; the brief marks them as [1], [2].",
    )
    brief: str | None = Field(
        default=None,
        description="Brief from Peter: his reading of the evidence and its gaps.",
    )
    revisions: list[Revision] = Field(min_length=1)

    @property
    def evidence_word(self) -> str:
        """What stands behind the claim: found, studied, reported or claimed."""
        independent = {
            e.kind for e in self.evidence if e.independent and e.supports_benefit
        }
        if independent & FOUND_KINDS:
            return "found"
        if independent & {"peer-reviewed study", "case report", "report"}:
            return "studied"
        if independent & {"descriptive report", "news report", "preprint", "dataset"}:
            return "reported"
        return "claimed"

    @property
    def confidence(self) -> str:
        """The mark's fill: solid for found and studied, hatched for reported, outlined for claimed."""
        return {
            "found": "high",
            "studied": "medium",
            "reported": "medium",
            "claimed": "low",
        }[self.evidence_word]

    @property
    def claim_status(self) -> str:
        """Who supports the benefit, from the strongest applicable source."""
        independent = {
            e.kind for e in self.evidence if e.independent and e.supports_benefit
        }
        own = {
            e.written_by
            for e in self.evidence
            if not e.independent and e.supports_benefit
        }
        if "court document" in independent:
            return "Found by a court"
        if "regulatory document" in independent:
            return "Found by a regulator"
        if "audit report" in independent:
            return "Found by an auditor"
        if "inquiry report" in independent:
            return "Found by an inquiry"
        if "assessment report" in independent:
            return "Found by an assessment body"
        if "evaluation report" in independent:
            return "Found by an evaluation office"
        if independent & {"peer-reviewed study", "case report", "report"}:
            return "Independently studied"
        if independent & {"descriptive report", "news report", "preprint", "dataset"}:
            return "Independently reported"
        if "beneficiary" in own:
            return "The beneficiary's account"
        if "deployer" in own:
            return "The deployer's account"
        if "makers" in own:
            return "The makers' claim"
        if "evaluator" in own:
            return "The evaluator's account"
        return "Listed, not verified"

    @property
    def source_count(self) -> int:
        """Count cited documents, keeping repeated excerpts in the evidence."""
        return len({e.source_identity for e in self.evidence})

    @property
    def claim_basis(self) -> str:
        """The sources on file, counted by kind and author, and what is not on file."""
        counts: dict[tuple[str, str], int] = {}
        seen: set[str] = set()
        for e in self.evidence:
            if e.source_identity in seen:
                continue
            seen.add(e.source_identity)
            counts[(e.written_by, e.kind)] = counts.get((e.written_by, e.kind), 0) + 1
        parts = [
            source_phrase(counts[(author, kind)], kind, author)
            for author in (
                "independent",
                "makers",
                "deployer",
                "beneficiary",
                "evaluator",
                "unknown",
            )
            for kind in KIND_ORDER
            if (author, kind) in counts
        ]
        first = join_words(parts)
        first = f"Sources: {first}."
        independent = {
            e.kind for e in self.evidence if e.independent and e.supports_benefit
        }
        missing = []
        if not independent:
            missing.append("no independent source")
        elif not independent & {"peer-reviewed study", "case report", "report"}:
            missing.append(
                "no independent study of the benefit"
                if "descriptive report" in independent
                else "no independent study or research report"
            )
        if not independent & FOUND_KINDS:
            missing.append("no finding by an external body")
        if not missing:
            return first
        qualification = (
            "For the benefit itself, the cited sources include"
            if any(not e.supports_benefit for e in self.evidence)
            else "The cited evidence includes"
        )
        return f"{first} {qualification} {' and '.join(missing)}."

    @model_validator(mode="after")
    def _one_rating_per_group(self) -> Record:
        groups = [rating.group for rating in self.ratings]
        if len(groups) != len(set(groups)):
            raise ValueError(f"{self.id}: each stakeholder group may be rated once")
        return self

    @model_validator(mode="after")
    def _revisions_in_order(self) -> Record:
        dates = [revision.date for revision in self.revisions]
        if dates != sorted(dates):
            raise ValueError(f"{self.id}: revisions must be in date order")
        return self

    @property
    def deepest(self) -> int | None:
        """The deepest assessed rating, or None when no group is assessed."""
        depths = [rating.depth for rating in self.ratings if rating.depth is not None]
        return max(depths) if depths else None

    @property
    def recurrences(self) -> int:
        """Other deployments where the same benefit is reported to have recurred."""
        return sum(1 for echo in self.replication.echoes if echo.outcome == "recurred")

    @property
    def probability_band(self) -> int | None:
        """SCSP's probability, from whether the benefit happened and whether it has happened elsewhere.

        Reported: 3, partly reported: 2, one more for one recurrence and two for two or more,
        at most 5. A benefit not shown to have happened has none.
        """
        base = {"reported": 3, "mixed": 2}.get(self.benefit_status)
        if base is None:
            return None
        return min(5, base + min(2, self.recurrences))

    @property
    def size_bands(self) -> dict[str, int | None]:
        """The six inputs to SCSP's benefit magnitude, scale being the deepest rating."""
        size = self.size
        return {
            "scale": self.deepest,
            "reach": size.reach.band if size else None,
            "duration": size.duration.band if size else None,
            "distribution": size.distribution.band if size else None,
            "probability": self.probability_band,
            "frequency": size.frequency.band if size else None,
        }

    @property
    def magnitude_points(self) -> int | None:
        """The impact sum times the likelihood sum, from 8 to 200, when all six inputs are documented."""
        bands = self.size_bands
        if any(value is None for value in bands.values()):
            return None
        impact = sum(bands[k] for k in ("scale", "reach", "duration", "distribution"))
        return impact * (bands["probability"] + bands["frequency"])

    @property
    def magnitude(self) -> float | None:
        """SCSP's benefit magnitude, impact / 20 times likelihood / 10, kept exact.

        Every magnitude is a whole number of points over 200, so it never needs
        rounding before a mean is taken. Pages round it once, for display.
        """
        points = self.magnitude_points
        return None if points is None else points / 200

    @property
    def updated(self) -> dt.date:
        return self.revisions[-1].date

    @property
    def category_name(self) -> str:
        return CATEGORY_NAMES[self.category]

    @property
    def on_scale(self) -> bool:
        return self.deepest is not None

    @property
    def date_label(self) -> str:
        return {
            "event": "Observed",
            "source publication": "Source published",
            "source information": "Source information as of",
            "source access": "Source checked",
            "unassessed": "Date basis unassessed",
        }[self.date_basis]

    @property
    def date_display(self) -> str:
        if self.date_precision == "unassessed":
            return f"{self.date_observed.year} (precision unassessed)"
        if self.date_precision == "year":
            return str(self.date_observed.year)
        if self.date_precision == "month":
            return self.date_observed.strftime("%B %Y")
        return (
            f"{self.date_observed.strftime('%B')} {self.date_observed.day}, "
            f"{self.date_observed.year}"
        )

    @property
    def deepest_group(self) -> str | None:
        """The stakeholder group of the deepest rating; the first rated group when tied."""
        rated = [r for r in self.ratings if r.depth is not None]
        if not rated:
            return self.ratings[0].group.value if self.ratings else None
        return max(rated, key=lambda r: r.depth).group.value

    def depth_for(self, group: StakeholderGroup) -> int | None:
        for rating in self.ratings:
            if rating.group == group:
                return rating.depth
        return None


ReasonKind = Literal[
    "duplicate of a record",
    "no AI system",
    "nothing to write up",
    "a harm, not a benefit",
    "no identified AI contribution",
    "no beneficial result",
]


class Rejection(Strict):
    """A candidate examined and left out, with the reason."""

    theme: str = Field(min_length=1)
    candidate: str = Field(min_length=1, max_length=120)
    reason_kind: ReasonKind
    reason: str = Field(min_length=1)
    duplicate_of: str | None = None
    reviewed: dt.date
    source_url: HttpUrl | None = None


class BenefitType(Strict):
    name: str = Field(min_length=1)
    category: str = Field(min_length=1)
    description: str = Field(min_length=1)
    group: StakeholderGroup
    measurement: str | None = Field(
        default=None,
        description="Measurement guidance for the type, in the database's own words. Unused since the framework's own guidance is on its pages.",
    )
    url: str | None = None


class Taxonomy(Strict):
    source: str = Field(min_length=1)
    url: HttpUrl
    note: str | None = None
    benefits: list[BenefitType] = Field(min_length=1)

    @property
    def names(self) -> set[str]:
        return {benefit.name for benefit in self.benefits}


class Site(Strict):
    name: str = "AIBD"
    tagline: str = "Below zero."
    author: str = Field(min_length=1)
    contact: str = ""
    license: str = Field(min_length=1)
    license_url: HttpUrl | None = None
    url: str = ""
    # The day that the last search for candidates covered.
    last_searched: dt.date | None = None
    description: str = ""
    lede: str = ""
    sub: str = ""
    # Grades of evidence that the site does not show for now. The data files keep every benefit.
    hidden_grades: list[str] = []
