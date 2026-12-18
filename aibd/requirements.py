"""Mandatory information coverage, separate from the original case evidence.

A resolution records what is known and what remains open. Migration is a local
mapping of existing records, never a claim that outside sources were rechecked.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
from collections.abc import Iterable
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    create_model,
    model_serializer,
    model_validator,
)

from .models import Record
from .benefits import benefits_from_profile
from .monetary_fields import enrich_legacy_monetary_field, monetary_field_answers
from aibd import profile_store  # noqa: E402

Availability = Literal[
    "value_present",
    "not_reported",
    "unresolved",
    "not_assessed",
    "not_applicable",
    "withheld",
    "source_unavailable",
]
ReviewState = Literal["not_assessed", "record_mapped", "reviewed"]
FAMILY_NAMES = (
    "strategic assessments",
    "evaluations",
    "monetary observations",
    "institutional decisions",
)
INTERNAL_KEYS = frozenset(
    {
        "version",
        "publication_terms",
        "editorial.review_state",
        "editorial.information_gaps",
        "editorial.inclusion_decision",
        "editorial.capture_quality",
        "revision_history[]",
        # The mappings to the other schemes stay in the source data; only SCSP and APL's categories are published.
        "taxonomy_crosswalks[]",
        "outcomes[].benefit_type",
    }
)
COLLECTION_KEYS = frozenset(
    {
        "collections[].scope",
        "collections[].ascertainment",
        "collections[].counting_rules",
        "collections[].coverage_limits",
        "collections[].capture_cadence",
        "collections[].comparison_denominators",
    }
)
# The fixed vocabulary is intentionally independent of the editable catalog.
CASE_KEYS: frozenset[str] = frozenset(
    (
        "id",
        "case_kind",
        "case_links[]",
        "title",
        "summary",
        "sector",
        "purpose",
        "record_dates",
        "deployment_stage",
        "version",
        "systems[].product_name",
        "systems[].model_name",
        "systems[].model_version",
        "systems[].provider",
        "systems[].component_role",
        "systems[].deployment_configuration",
        "systems[].inputs_outputs",
        "systems[].autonomy_permissions",
        "workflow",
        "human_oversight",
        "ai_relationship",
        "ai_contribution",
        "actors[]",
        "places[]",
        "actors[].ownership_control",
        "infrastructure_dependencies[]",
        "cross_border_flows[]",
        "strategic_assessments[]",
        "outcomes[].id",
        "outcomes[].claim",
        "outcomes[].benefit_type",
        "outcomes[].status",
        "outcomes[].stakeholder_group",
        "outcomes[].beneficiaries",
        "outcomes[].beneficiary_count",
        "outcomes[].distribution",
        "outcomes[].duration",
        "outcomes[].unexpected",
        "outcomes[].tradeoffs",
        "evaluations[].id",
        "evaluations[].design",
        "evaluations[].measurement_method",
        "evaluations[].setting_sample",
        "evaluations[].metric",
        "evaluations[].comparator",
        "evaluations[].effect",
        "evaluations[].ai_uplift",
        "evaluations[].uncertainty_limitations",
        "evaluations[].exposure",
        "evaluations[].reproduction_materials",
        "economics[].measure_type",
        "economics[].amount",
        "economics[].currency_price_basis",
        "economics[].period_unit",
        "economics[].realization",
        "economics[].recipient_payer",
        "economics[].gross_net",
        "economics[].costs[]",
        "economics[].counterfactual",
        "economics[].valuation_method",
        "economics[].return_payback",
        "sources[].id",
        "sources[].citation_locator",
        "sources[].language",
        "sources[].relationship",
        "sources[].upstream_sources",
        "sources[].access_version",
        "claims[].proposition",
        "claims[].evidence_links",
        "claims[].evidence_strength",
        "claims[].missingness",
        "assessments[].target",
        "assessments[].depth",
        "assessments[].rationale",
        "assessments[].status_basis",
        "assessments[].rubric_version",
        "assessments[].assessor_date",
        "assessments[].alternatives",
        "assessments[].display_confidence",
        "replication.conditions",
        "replication.attempts[]",
        "follow_up[]",
        "availability",
        "decisions[].institution_task",
        "decisions[].grounds",
        "decisions[].action_outcome",
        "decisions[].success_criterion",
        "external_references[]",
        "taxonomy_crosswalks[]",
        "brief",
        "revision_history[]",
        "publication_terms",
        "editorial.review_state",
        "editorial.information_gaps",
        "editorial.inclusion_decision",
        "editorial.capture_quality",
    )
)


class CoverageError(ValueError):
    """A catalog, profile, or collection fails the coverage contract."""


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)


class Definition(Strict):
    key: str
    label: str = Field(min_length=1)
    group: str = Field(min_length=1)
    definition: str = Field(min_length=1)
    previous_scope: str
    current_mapping: str
    level: Literal["case-associated", "collection"]
    visibility: Literal["public", "internal"]
    requirement: Literal["mandatory_to_address"]
    conditional_family: str | None
    resolution_rule: str


class RequirementCatalog(Strict):
    schema_version: Literal["1.0"]
    version: str = Field(min_length=1)
    title: str
    availability_states: dict[str, str]
    conditional_families: dict[str, int]
    fields: list[Definition]

    @model_validator(mode="after")
    def check_vocabulary(self) -> RequirementCatalog:
        keys = [d.key for d in self.fields]
        if len(keys) != len(set(keys)) or set(keys) != CASE_KEYS | COLLECTION_KEYS:
            raise ValueError("Catalog must contain exactly the 102 audited definitions")
        expected_states = set(Availability.__args__)
        if set(self.availability_states) != expected_states:
            raise ValueError("Catalog availability states do not match the contract")
        expected_families = dict(zip(FAMILY_NAMES, (1, 11, 11, 4)))
        if self.conditional_families != expected_families:
            raise ValueError(
                "Catalog must declare the four audited conditional families"
            )
        for d in self.fields:
            if (d.visibility == "internal") != (d.key in INTERNAL_KEYS):
                raise ValueError(f"Wrong visibility for {d.key}")
            if (d.level == "collection") != (d.key in COLLECTION_KEYS):
                raise ValueError(f"Wrong level for {d.key}")
            expected = family_for_key(d.key)
            if d.conditional_family != expected:
                raise ValueError(f"Wrong conditional family for {d.key}")
        return self

    @property
    def case_fields(self) -> list[Definition]:
        return [f for f in self.fields if f.level == "case-associated"]


# Typed original fields preserve nested evidence, ratings, and monetary objects.
# This model permits a subset, not arbitrary dictionary keys or untyped payloads.
class OriginalFieldSubset(Strict):
    @model_serializer(mode="wrap")
    def serialize_original_fields(self, handler) -> dict:
        """Round trips must not turn every omitted original field into null."""
        data = handler(self)
        return {
            key: value for key, value in data.items() if key in self.model_fields_set
        }


ExistingFields = create_model(
    "ExistingFields",
    __base__=OriginalFieldSubset,
    **{
        name: (info.rebuild_annotation() | None, None)
        for name, info in Record.model_fields.items()
    },
)


class RecordFieldsValue(Strict):
    kind: Literal["record_fields"]
    fields: ExistingFields

    @model_validator(mode="after")
    def nonempty(self) -> RecordFieldsValue:
        if not self.fields.model_fields_set or all(
            getattr(self.fields, key) is None for key in self.fields.model_fields_set
        ):
            raise ValueError("A record-fields payload must name original fields")
        return self


class TextValue(Strict):
    kind: Literal["text"]
    text: str = Field(min_length=1)


class IdentifiersValue(Strict):
    kind: Literal["identifiers"]
    identifiers: list[str] = Field(min_length=1)
    role: str = Field(min_length=1)


class StructuredValue(Strict):
    kind: Literal["structured"]
    data: dict[str, JsonValue]

    @model_validator(mode="after")
    def nonempty(self) -> StructuredValue:
        if not self.data:
            raise ValueError("A structured payload cannot be empty")
        return self


Payload = Annotated[
    RecordFieldsValue | TextValue | IdentifiersValue | StructuredValue,
    Field(discriminator="kind"),
]


class Provenance(Strict):
    kind: Literal["legacy_record", "curatorial", "source_review", "derivation"]
    basis: str = Field(min_length=1)
    record_fields: list[str] = Field(default_factory=list)
    source_refs: list[str] = Field(default_factory=list)
    reviewed_on: dt.date | None = None
    attempted_on: dt.date | None = None
    follow_up: str | None = None


class FieldDisplay(Strict):
    """A concise answer and any qualification that readers need beside it."""

    answer: str = Field(min_length=1)
    editor_note: str | None = None
    inferred: bool = False


class Resolution(Strict):
    state: Availability
    value: Payload | None = None
    provenance: Provenance | None = None
    reason: str | None = None
    review_state: ReviewState = "not_assessed"
    coverage: Literal["partial", "complete"] = "partial"
    family: str | None = None
    display: FieldDisplay | None = None

    @model_validator(mode="after")
    def honest_state(self) -> Resolution:
        if self.family is not None:
            if self.family not in FAMILY_NAMES or self.value is not None:
                raise ValueError(
                    "A family reference must be valid and cannot carry a value"
                )
            if self.state == "value_present":
                raise ValueError(
                    "A family disposition cannot substitute for a known child value"
                )
            return self
        if self.state == "not_assessed":
            if self.value is not None or self.review_state != "not_assessed":
                raise ValueError(
                    "An unassessed requirement cannot claim a value or review"
                )
            if self.coverage == "complete":
                raise ValueError("An unassessed requirement is not complete")
            return self
        if self.state == "value_present":
            if self.value is None or self.provenance is None:
                raise ValueError("Known values require a typed value and provenance")
        elif self.state != "withheld" and self.value is not None:
            raise ValueError("Only present or withheld states can carry a value")
        if self.state != "value_present":
            if not self.reason or self.provenance is None:
                raise ValueError("Assessed absence requires a reason and provenance")
        if self.state == "not_reported":
            p = self.provenance
            if (
                not p
                or p.kind != "source_review"
                or not p.reviewed_on
                or not p.source_refs
            ):
                raise ValueError(
                    "Not reported requires identified sources and actual review date"
                )
        if self.state == "source_unavailable":
            p = self.provenance
            if not p or not p.source_refs or not p.attempted_on or not p.follow_up:
                raise ValueError(
                    "Unavailable sources require an access attempt and follow-up"
                )
        if self.review_state == "reviewed" and self.provenance is None:
            raise ValueError("Review needs provenance")
        return self


class FamilyAssessment(Resolution):
    record_ids: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def actual_records(self) -> FamilyAssessment:
        if self.family is not None:
            raise ValueError("Family assessments cannot reference another family")
        if self.state == "value_present" and not self.record_ids:
            raise ValueError(
                "Present families require genuine related record identifiers"
            )
        if self.state != "value_present" and self.record_ids:
            raise ValueError(
                "Absent or unassessed families cannot invent child records"
            )
        if len(self.record_ids) != len(set(self.record_ids)):
            raise ValueError("Duplicate family record identifiers")
        return self


class CollectionRef(Strict):
    collection_id: str = Field(min_length=1)
    version: str = Field(min_length=1)


class CaseProfile(Strict):
    case_id: str = Field(pattern=r"^AIBD-\d{4}$")
    catalog_version: str
    source_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    collection_refs: list[CollectionRef] = Field(min_length=1)
    source_ids: list[str]
    families: dict[str, FamilyAssessment]
    fields: dict[str, Resolution]
    curation_complete: bool = False

    @model_validator(mode="after")
    def coverage_contract(self) -> CaseProfile:
        if set(self.fields) != CASE_KEYS:
            missing = sorted(CASE_KEYS - set(self.fields))
            extra = sorted(set(self.fields) - CASE_KEYS)
            raise ValueError(
                f"Every case needs exactly 96 definitions; missing={missing}, extra={extra}"
            )
        if set(self.families) != set(FAMILY_NAMES):
            raise ValueError("Every case needs all four family assessments")
        if len(self.source_ids) != len(set(self.source_ids)):
            raise ValueError("Duplicate source identifiers")
        refs = [(r.collection_id, r.version) for r in self.collection_refs]
        if len(refs) != len(set(refs)):
            raise ValueError("Duplicate collection references")
        for key, resolution in self.fields.items():
            family_name = family_for_key(key)
            if resolution.family is not None:
                if resolution.family != family_name:
                    raise ValueError(f"Invalid family reference for {key}")
                parent = self.families[family_name]
                if resolution.state != parent.state or parent.state == "value_present":
                    raise ValueError(f"Child and family disposition disagree for {key}")
                if resolution.review_state != parent.review_state:
                    raise ValueError(
                        f"Child and family review state disagree for {key}"
                    )
            elif family_name and resolution.state == "value_present":
                if self.families[family_name].state != "value_present":
                    raise ValueError(f"Known {key} requires an actual family record")
            elif family_name and self.families[family_name].state != "value_present":
                raise ValueError(f"Unpopulated family must explicitly cover {key}")
            for provenance in [resolution.provenance]:
                self._check_source_refs(provenance)
            if isinstance(resolution.value, RecordFieldsValue):
                allowed = IMPORT_MAPPINGS.get(key, ())
                if not set(resolution.value.fields.model_fields_set) <= set(allowed):
                    raise ValueError(
                        f"Original-field payload is not a valid mapping for {key}"
                    )
        for family in self.families.values():
            self._check_source_refs(family.provenance)
        benefits_from_profile(self)
        if self.curation_complete and not profile_summary(self)["complete"]:
            raise ValueError(
                "Cannot claim completion with unassessed or unreviewed requirements"
            )
        return self

    def _check_source_refs(self, provenance: Provenance | None) -> None:
        if provenance:
            for ref in provenance.source_refs:
                if ref not in self.source_ids and not ref.startswith(
                    ("https://", "http://")
                ):
                    raise ValueError(f"Unknown source reference {ref}")


class ProfileFile(Strict):
    schema_version: Literal["1.0"]
    catalog_version: str
    profiles: list[CaseProfile]


class CollectionProfile(Strict):
    collection_id: str = Field(min_length=1)
    version: str = Field(min_length=1)
    catalog_version: str
    fields: dict[str, Resolution]
    curation_complete: bool = False

    @model_validator(mode="after")
    def exact_fields(self) -> CollectionProfile:
        if set(self.fields) != COLLECTION_KEYS:
            raise ValueError("Each collection needs all six collection definitions")
        if any(r.family is not None for r in self.fields.values()):
            raise ValueError("Collection definitions cannot use case families")
        if self.curation_complete and any(
            r.state == "not_assessed"
            or r.review_state != "reviewed"
            or r.coverage != "complete"
            for r in self.fields.values()
        ):
            raise ValueError(
                "Collection cannot claim completion with open requirements"
            )
        return self


class CollectionsFile(Strict):
    schema_version: Literal["1.0"]
    catalog_version: str
    collections: list[CollectionProfile]


def family_for_key(key: str) -> str | None:
    for prefix, family in (
        ("strategic_assessments[]", "strategic assessments"),
        ("evaluations[]", "evaluations"),
        ("economics[]", "monetary observations"),
        ("decisions[]", "institutional decisions"),
    ):
        if key.startswith(prefix):
            return family
    return None


def canonical_fingerprint(record: Record | dict) -> str:
    if not isinstance(record, Record):
        record = Record.model_validate(record)
    raw = json.dumps(
        record.model_dump(mode="json"),
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return hashlib.sha256(raw.encode()).hexdigest()


def load_requirement_catalog(path: Path | str) -> RequirementCatalog:
    try:
        return RequirementCatalog.model_validate_json(Path(path).read_text())
    except (OSError, ValueError) as exc:
        raise CoverageError(f"Invalid requirement catalog {path}: {exc}") from exc


def load_profiles(
    path: Path | str,
    records,
    catalog: RequirementCatalog,
    collections_path: Path | str | None = None,
) -> dict[str, CaseProfile]:
    path = Path(path)
    try:
        bundle = ProfileFile.model_validate_json(profile_store.read_text(path))
        collection_file = (
            Path(collections_path)
            if collections_path
            else path.with_name("collections.json")
        )
        collections = CollectionsFile.model_validate_json(collection_file.read_text())
        if (
            bundle.catalog_version != catalog.version
            or collections.catalog_version != catalog.version
        ):
            raise ValueError("Profile or collection catalog version is stale")
        collection_map = {
            (c.collection_id, c.version): c for c in collections.collections
        }
        if len(collection_map) != len(collections.collections):
            raise ValueError("Duplicate versioned collection profiles")
        if any(c.catalog_version != catalog.version for c in collections.collections):
            raise ValueError("Collection profile catalog version is stale")
        record_values = records.values() if isinstance(records, dict) else records
        record_map = {}
        for r in record_values:
            r = r if isinstance(r, Record) else Record.model_validate(r)
            if r.id in record_map:
                raise ValueError(f"Duplicate input record {r.id}")
            record_map[r.id] = r
        profiles = {p.case_id: p for p in bundle.profiles}
        if len(profiles) != len(bundle.profiles) or set(profiles) != set(record_map):
            raise ValueError(
                "Profiles must match every case ID exactly, without duplicates"
            )
        for case_id, profile in profiles.items():
            if profile.catalog_version != catalog.version:
                raise ValueError(f"Stale catalog version for {case_id}")
            if profile.source_fingerprint != canonical_fingerprint(record_map[case_id]):
                raise ValueError(
                    f"Stale case profile {case_id}; migrate or review its changed evidence"
                )
            expected_sources = [
                f"{case_id}-source-{i:04d}"
                for i in range(1, len(record_map[case_id].evidence) + 1)
            ]
            if profile.source_ids != expected_sources:
                raise ValueError(f"Source identifiers no longer match {case_id}")
            for ref in profile.collection_refs:
                if (ref.collection_id, ref.version) not in collection_map:
                    raise ValueError(
                        f"Missing collection profile {ref.collection_id}@{ref.version}"
                    )
        return profiles
    except (OSError, ValueError) as exc:
        raise CoverageError(f"Invalid mandatory coverage {path}: {exc}") from exc


def load_collections(path: Path | str, catalog: RequirementCatalog) -> CollectionsFile:
    """Load versioned collection statements without treating them as case evidence."""
    try:
        collections = CollectionsFile.model_validate_json(Path(path).read_text())
        if collections.catalog_version != catalog.version:
            raise ValueError("Collection catalog version is stale")
        seen = set()
        for collection in collections.collections:
            key = (collection.collection_id, collection.version)
            if key in seen or collection.catalog_version != catalog.version:
                raise ValueError("Duplicate or stale collection profile")
            seen.add(key)
        return collections
    except (OSError, ValueError) as exc:
        raise CoverageError(f"Invalid collection coverage {path}: {exc}") from exc


def _effective(profile: CaseProfile, resolution: Resolution) -> Resolution:
    return profile.families[resolution.family] if resolution.family else resolution


def profile_summary(profile: CaseProfile, public_only: bool = False) -> dict:
    """Summarize effective field dispositions without upgrading their review.

    ``addressed`` counts schema coverage: every required question has a slot,
    including questions that remain unassessed. ``reviewed`` includes both
    complete and partial reviews. Availability and review are separate, so a
    recorded value can still have ``review_state="not_assessed"``.
    """
    selected = [
        r
        for k, r in profile.fields.items()
        if not public_only or k not in INTERNAL_KEYS
    ]
    effective = [_effective(profile, r) for r in selected]
    states = {
        state: sum(r.state == state for r in effective)
        for state in Availability.__args__
    }
    complete = all(
        r.state != "not_assessed"
        and r.review_state == "reviewed"
        and r.coverage == "complete"
        for r in effective
    ) and all(
        r.state != "not_assessed"
        and r.review_state == "reviewed"
        and r.coverage == "complete"
        for r in profile.families.values()
    )
    return {
        "total": len(selected),
        "addressed": len(selected),
        "known": states["value_present"],
        "reviewed": sum(r.review_state == "reviewed" for r in effective),
        "reviewed_complete": sum(
            r.review_state == "reviewed" and r.coverage == "complete" for r in effective
        ),
        "reviewed_partial": sum(
            r.review_state == "reviewed" and r.coverage == "partial" for r in effective
        ),
        "record_mapped": sum(r.review_state == "record_mapped" for r in effective),
        "review_not_assessed": sum(r.review_state == "not_assessed" for r in effective),
        "not_assessed": states["not_assessed"],
        "complete": complete,
        "by_state": states,
    }


def public_review_coverage(profiles: Iterable[CaseProfile]) -> dict:
    """Aggregate documented review across the 91 public questions per case.

    Pass the profiles that the build uses after its derived-field, monetary,
    and classification bindings, before public redaction. For example:
    ``public_review_coverage(profiles.values())``.

    The four field categories partition review status, not truth or evidence
    strength. Reasoned absences can be reviewed, and family dispositions apply
    to their child questions without becoming independent review actions.
    ``cases_complete`` requires all public questions and family dispositions
    to have complete reviews. Pending internal questions do not affect it.
    ``reviewed_cases_fields`` uses only cases with at least one reviewed public
    question, retaining every public question in those cases as its denominator.
    """
    summaries = []
    case_ids = set()
    for profile in profiles:
        if profile.case_id in case_ids:
            raise CoverageError(f"Duplicate case in review coverage: {profile.case_id}")
        case_ids.add(profile.case_id)
        summaries.append(profile_summary(profile, public_only=True))

    def field_totals(selected: list[dict]) -> dict:
        return {
            "total": sum(summary["total"] for summary in selected),
            "reviewed_complete": sum(
                summary["reviewed_complete"] for summary in selected
            ),
            "reviewed_partial": sum(
                summary["reviewed_partial"] for summary in selected
            ),
            "record_mapped": sum(summary["record_mapped"] for summary in selected),
            "not_assessed": sum(summary["review_not_assessed"] for summary in selected),
        }

    reviewed_cases = [summary for summary in summaries if summary["reviewed"] > 0]
    return {
        "case_count": len(summaries),
        "cases_with_review": len(reviewed_cases),
        "cases_complete": sum(summary["complete"] for summary in summaries),
        "fields_per_case": len(CASE_KEYS - INTERNAL_KEYS),
        "fields": field_totals(summaries),
        "reviewed_cases_fields": field_totals(reviewed_cases),
    }


def public_assignment_coverage(profiles: Iterable[CaseProfile]) -> dict:
    """Count explicit answers or dispositions without crediting them as reviews."""
    states = {state: 0 for state in Availability.__args__}
    field_states = {
        key: {state: 0 for state in Availability.__args__}
        for key in sorted(CASE_KEYS - INTERNAL_KEYS)
    }
    seen = set()
    assigned_cases = 0
    for profile in profiles:
        if profile.case_id in seen:
            raise CoverageError(
                f"Duplicate case in assignment coverage: {profile.case_id}"
            )
        seen.add(profile.case_id)
        unassigned = 0
        for key, counts in field_states.items():
            state = _effective(profile, profile.fields[key]).state
            counts[state] += 1
            states[state] += 1
            unassigned += state == "not_assessed"
        assigned_cases += unassigned == 0
    total = sum(states.values())
    return {
        "case_count": len(seen),
        "cases_fully_assigned": assigned_cases,
        "total": total,
        "assigned": total - states["not_assessed"],
        "unassigned": states["not_assessed"],
        "by_state": states,
        "by_field": field_states,
    }


def _public_clean(value: Any) -> Any:
    if isinstance(value, dict):
        if value.get("state") == "withheld":
            return {"state": "withheld"}
        if value.get("visibility") == "internal":
            return None
        result = {}
        for key, child in value.items():
            # The editor's bookkeeping keys are field keys, which dots and brackets mark;
            # a plain name such as "version" is also the edition in a collection reference.
            if key in INTERNAL_KEYS and ("." in key or "[" in key):
                continue
            cleaned = _public_clean(child)
            if cleaned is not None:
                result[key] = cleaned
        return result
    if isinstance(value, list):
        return [
            cleaned for item in value if (cleaned := _public_clean(item)) is not None
        ]
    return value


def _public_bookkeeping(resolution: dict) -> None:
    """Shorten generated bookkeeping text; case-specific notes stay as written."""
    from .field_views import (
        GENERIC_FOLLOW_UPS,
        PUBLIC_ASSIGNMENT_TEXT,
        _administrative_text,
        strip_process_text,
    )

    display = resolution.get("display")
    if isinstance(display, dict):
        for name in ("answer", "editor_note"):
            if isinstance(display.get(name), str) and display[name]:
                display[name] = strip_process_text(display[name]) or display[name]
    value = resolution.get("value")
    if isinstance(value, dict) and isinstance(value.get("text"), str):
        value["text"] = strip_process_text(value["text"]) or value["text"]

    if isinstance(resolution.get("reason"), str) and _administrative_text(
        resolution["reason"]
    ):
        resolution["reason"] = PUBLIC_ASSIGNMENT_TEXT
    provenance = resolution.get("provenance")
    if isinstance(provenance, dict):
        basis = provenance.get("basis")
        if isinstance(basis, str):
            kept = strip_process_text(basis)
            provenance["basis"] = (
                PUBLIC_ASSIGNMENT_TEXT
                if not kept or _administrative_text(kept)
                else kept
            )
        follow_up = provenance.get("follow_up")
        if isinstance(follow_up, str):
            kept = strip_process_text(follow_up)
            if follow_up.strip() in GENERIC_FOLLOW_UPS:
                kept = ""
            if kept and not _administrative_text(kept):
                provenance["follow_up"] = kept
            elif resolution.get("state") == "source_unavailable":
                provenance["follow_up"] = follow_up
            else:
                provenance.pop("follow_up")


def public_profile(profile: CaseProfile) -> dict:
    data = profile.model_dump(mode="json", exclude_none=True)
    data["fields"] = {k: v for k, v in data["fields"].items() if k not in INTERNAL_KEYS}
    data.pop("curation_complete", None)
    data = _public_clean(data)
    # The history of edits is the editor's bookkeeping, not part of the published benefit.
    dates = data["fields"].get("record_dates", {}).get("value", {})
    if isinstance(dates, dict) and isinstance(dates.get("fields"), dict):
        dates["fields"].pop("revisions", None)
    for resolution in [
        *data.get("fields", {}).values(),
        *data.get("families", {}).values(),
    ]:
        if isinstance(resolution, dict):
            _public_bookkeeping(resolution)
    data["summary"] = profile_summary(profile, public_only=True)
    return data


# The other schemes stay in the source data but are not published: only SCSP and APL's categories are.
SCHEMES_WITHHELD = ("benefit_type", "taxonomy_note", "benefit_dimensions", "work_activities")


def withhold_schemes(value):
    """Remove the fields of the other schemes wherever they sit in a published value."""
    if isinstance(value, dict):
        for name in SCHEMES_WITHHELD:
            value.pop(name, None)
        for item in value.values():
            withhold_schemes(item)
    elif isinstance(value, list):
        for item in value:
            withhold_schemes(item)
    return value


def withhold_schemes_in_schema(schema):
    """Drop the withheld fields from every object that a JSON Schema defines."""
    if isinstance(schema, dict):
        properties = schema.get("properties")
        if isinstance(properties, dict):
            for name in SCHEMES_WITHHELD:
                properties.pop(name, None)
        if isinstance(schema.get("required"), list):
            schema["required"] = [n for n in schema["required"] if n not in SCHEMES_WITHHELD]
        for item in schema.values():
            withhold_schemes_in_schema(item)
    elif isinstance(schema, list):
        for item in schema:
            withhold_schemes_in_schema(item)
    return schema


# The downloads keep each answer and the sources behind it, not the editor's bookkeeping.
EXPORT_DROPPED = ("review_state", "coverage", "provenance")


def public_export_profile(profile: CaseProfile) -> dict:
    """The downloadable profile: answers and their sources, without review bookkeeping."""
    from .field_views import PUBLIC_ASSIGNMENT_TEXT

    data = withhold_schemes(public_profile(profile))
    for name in ("summary", "catalog_version", "source_fingerprint", "collection_refs"):
        data.pop(name, None)
    for group in ("fields", "families"):
        for resolution in data.get(group, {}).values():
            if (
                not isinstance(resolution, dict)
                or resolution.get("state") == "withheld"
            ):
                continue
            provenance = resolution.get("provenance") or {}
            refs = provenance.get("source_refs") or []
            note = provenance.get("basis")
            for name in EXPORT_DROPPED:
                resolution.pop(name, None)
            if refs:
                resolution["source_refs"] = refs
            # A note written for this benefit stays; generated assignment text goes.
            if isinstance(note, str) and note and note != PUBLIC_ASSIGNMENT_TEXT:
                resolution["evidence_note"] = note
            if resolution.get("reason") == PUBLIC_ASSIGNMENT_TEXT:
                resolution.pop("reason")
    return data


def public_catalog(catalog: RequirementCatalog) -> dict:
    """Publish 91 case definitions and six collection definitions."""
    data = catalog.model_dump(mode="json")
    data["fields"] = [f for f in data["fields"] if f["visibility"] == "public"]
    return _public_clean(data)


def public_collections(collections: CollectionsFile) -> dict:
    """Publish collection coverage with the same recursive withholding rule."""
    data = collections.model_dump(mode="json", exclude_none=True)
    for collection in data["collections"]:
        collection.pop("curation_complete", None)
    return _public_clean(data)


def public_profile_schema() -> dict:
    """Schema for the public representation, including its redacted states."""
    schema = CaseProfile.model_json_schema()
    schema["title"] = "Public AIBD requirement profile"
    schema["properties"].pop("curation_complete", None)
    schema["properties"]["fields"] = {
        "type": "object",
        "properties": {
            key: {"$ref": "#/$defs/Resolution"}
            for key in sorted(CASE_KEYS - INTERNAL_KEYS)
        },
        "required": sorted(CASE_KEYS - INTERNAL_KEYS),
        "additionalProperties": False,
    }
    schema["properties"]["families"] = {
        "type": "object",
        "properties": {
            key: {"$ref": "#/$defs/FamilyAssessment"} for key in FAMILY_NAMES
        },
        "required": list(FAMILY_NAMES),
        "additionalProperties": False,
    }
    schema["properties"]["summary"] = {
        "type": "object",
        "properties": {
            **{
                key: {"type": "integer", "minimum": 0}
                for key in (
                    "total",
                    "addressed",
                    "known",
                    "reviewed",
                    "reviewed_complete",
                    "reviewed_partial",
                    "record_mapped",
                    "review_not_assessed",
                    "not_assessed",
                )
            },
            "complete": {"type": "boolean"},
            "by_state": {
                "type": "object",
                "properties": {
                    key: {"type": "integer", "minimum": 0}
                    for key in Availability.__args__
                },
                "required": list(Availability.__args__),
                "additionalProperties": False,
            },
        },
        "required": [
            "total",
            "addressed",
            "known",
            "reviewed",
            "reviewed_complete",
            "reviewed_partial",
            "record_mapped",
            "review_not_assessed",
            "not_assessed",
            "complete",
            "by_state",
        ],
        "additionalProperties": False,
    }
    schema["required"].append("summary")
    # A withheld resolution exposes exactly its state, never its payload or notes.
    for name in ("Resolution", "FamilyAssessment"):
        full = schema["$defs"][name]
        full["properties"]["state"]["enum"].remove("withheld")
        schema["$defs"][name] = {
            "oneOf": [
                full,
                {
                    "type": "object",
                    "properties": {"state": {"const": "withheld"}},
                    "required": ["state"],
                    "additionalProperties": False,
                },
            ]
        }
    return schema


# Only semantically defensible existing mappings are populated automatically.
# Narrative implications, provider/model parsing, evaluations, and decision
# objects require review instead of being inferred from a convenient old field.
IMPORT_MAPPINGS: dict[str, tuple[str, ...]] = {
    "id": ("id",),
    "title": ("title", "headline"),
    "summary": ("summary", "account"),
    "sector": ("domain", "segment"),
    "purpose": ("purpose",),
    "record_dates": ("date_observed", "date_basis", "date_precision", "revisions"),
    "systems[].product_name": ("system",),
    "systems[].model_version": ("model_version",),
    "workflow": ("account", "replication"),
    "ai_relationship": ("ai_role", "category"),
    "ai_contribution": ("ai_role",),
    "actors[]": ("developer", "deployer"),
    "places[]": ("location", "developer_country", "deployer_country"),
    "outcomes[].claim": ("account", "benefit_type"),
    "outcomes[].benefit_type": ("benefit_type", "taxonomy_note"),
    "outcomes[].status": ("benefit_status",),
    "outcomes[].stakeholder_group": ("ratings",),
    "outcomes[].unexpected": ("unexpected", "purpose"),
    "economics[].measure_type": ("value",),
    "economics[].amount": ("value",),
    "economics[].recipient_payer": ("value",),
    "sources[].citation_locator": ("evidence",),
    "sources[].relationship": ("evidence",),
    "assessments[].target": ("ratings",),
    "assessments[].depth": ("ratings",),
    "assessments[].rationale": ("ratings",),
    "replication.conditions": ("replication",),
    "replication.attempts[]": ("replication",),
    "follow_up[]": ("later",),
    "external_references[]": (
        "registry_ids",
        "source_collection",
        "source_entry",
        "paired_incident",
    ),
    "revision_history[]": ("revisions",),
}

# These fields are also exposed by the unchanged case export or its computed
# properties. Withholding a corresponding profile answer cannot silently leave
# that same underlying data in the original case publication.
PUBLICATION_MAPPINGS: dict[str, tuple[str, ...]] = {
    **IMPORT_MAPPINGS,
    "version": ("id", "revisions"),
    "sources[].id": ("evidence",),
    "sources[].language": ("evidence",),
    "sources[].upstream_sources": ("evidence",),
    "sources[].access_version": ("evidence",),
    "claims[].proposition": ("account", "ai_role", "evidence"),
    "claims[].evidence_links": ("evidence",),
    "claims[].evidence_strength": ("evidence",),
    "claims[].missingness": ("unrated_because",),
    "assessments[].display_confidence": ("evidence",),
    "assessments[].status_basis": ("benefit_status",),
    "case_links[]": ("paired_incident",),
    "brief": ("brief", "brief_notes"),
    "evaluations[].metric": ("metric",),
    "evaluations[].comparator": ("comparator",),
    "evaluations[].effect": ("metric", "comparator"),
    **{key: ("value",) for key in CASE_KEYS if key.startswith("economics[]")},
}


def public_export_profile_schema() -> dict:
    """Schema for the downloadable profile that public_export_profile writes."""
    import copy

    schema = public_profile_schema()
    schema["title"] = "Downloadable AIBD benefit profile"
    defs = schema["$defs"]
    for name in ("Resolution", "FamilyAssessment"):
        variant = copy.deepcopy(defs[name])
        main = variant["oneOf"][0]
        for prop in EXPORT_DROPPED:
            main["properties"].pop(prop, None)
            if prop in main.get("required", []):
                main["required"].remove(prop)
        main["properties"]["source_refs"] = {
            "type": "array",
            "items": {"type": "string"},
        }
        main["properties"]["evidence_note"] = {"type": "string"}
        defs[f"Export{name}"] = variant
    for group, name in (("fields", "Resolution"), ("families", "FamilyAssessment")):
        for prop in schema["properties"][group]["properties"].values():
            if prop.get("$ref") == f"#/$defs/{name}":
                prop["$ref"] = f"#/$defs/Export{name}"
    dropped = ("summary", "catalog_version", "source_fingerprint", "collection_refs")
    for name in dropped:
        schema["properties"].pop(name, None)
    schema["required"] = [key for key in schema["required"] if key not in dropped]
    withhold_schemes_in_schema(schema)
    return schema


def _has_original_value(value: Any) -> bool:
    """False and zero are values, while null and empty collections are absent."""
    return value is not None and (
        not isinstance(value, (str, list, dict, tuple)) or len(value) > 0
    )


def assert_publication_safe(records, profiles: dict[str, CaseProfile]) -> None:
    """Stop publication when profile withholding would leave original data public.

    This is a field-level guard, not string matching or automatic redaction.
    The error names only the affected case and fields, never their values.
    """
    values = records.values() if isinstance(records, dict) else records
    conflicts = []
    for raw in values:
        record = raw if isinstance(raw, Record) else Record.model_validate(raw)
        if record.id not in profiles:
            raise CoverageError(f"Missing publication profile for {record.id}")
        profile = profiles[record.id]
        if (
            profile.families["monetary observations"].state == "withheld"
            and record.value is not None
        ):
            conflicts.append(f"{record.id}: monetary observations -> value")
        for key, resolution in profile.fields.items():
            if (
                key in INTERNAL_KEYS
                or _effective(profile, resolution).state != "withheld"
            ):
                continue
            exposed = [
                name
                for name in PUBLICATION_MAPPINGS.get(key, ())
                if _has_original_value(getattr(record, name))
            ]
            if exposed:
                conflicts.append(f"{record.id}: {key} -> {', '.join(exposed)}")
    if conflicts:
        raise CoverageError(
            "Publication blocked: withheld profile information also appears in original case fields. "
            "Resolve the original publication boundary before building: "
            + "; ".join(conflicts)
        )


def _mapped(fields: dict, *, reason: str | None = None) -> Resolution:
    return Resolution.model_validate_json(
        json.dumps(
            {
                "state": "value_present",
                "value": {"kind": "record_fields", "fields": fields},
                "provenance": {
                    "kind": "legacy_record",
                    "record_fields": list(fields),
                    "basis": "Preserved from the existing AIBD record; external sources were not rechecked.",
                },
                "reason": reason,
                "review_state": "record_mapped",
                "coverage": "partial",
            }
        )
    )


def _assigned(value: dict, basis: str) -> Resolution:
    return Resolution.model_validate_json(
        json.dumps(
            {
                "state": "value_present",
                "value": value,
                "provenance": {"kind": "curatorial", "basis": basis},
                "review_state": "record_mapped",
                "coverage": "complete",
            }
        )
    )


def migrate_snapshot(
    raw_records: list[dict], catalog: RequirementCatalog
) -> tuple[ProfileFile, CollectionsFile]:
    """Deterministic, conservative initial mapping. Does not mutate cases."""
    records = [Record.model_validate(raw) for raw in raw_records]
    if len({record.id for record in records}) != len(records):
        raise CoverageError("Cannot migrate duplicate case identifiers")
    fingerprints = [(r.id, canonical_fingerprint(r)) for r in records]
    snapshot = hashlib.sha256(
        json.dumps(sorted(fingerprints), separators=(",", ":")).encode()
    ).hexdigest()
    ref = CollectionRef(collection_id="aibd", version=f"snapshot-{snapshot[:16]}")
    collection_fields = {
        key: Resolution(state="not_assessed") for key in sorted(COLLECTION_KEYS)
    }
    collection_fields["collections[].counting_rules"] = _assigned(
        {
            "kind": "text",
            "text": "One case per existing AIBD ID. Multiple supporting sources do not create additional cases. These counts do not establish a population success rate.",
        },
        "Counting convention assigned for this preserved AIBD snapshot; search coverage and exposure denominators remain unassessed.",
    )
    collection = CollectionProfile(
        collection_id=ref.collection_id,
        version=ref.version,
        catalog_version=catalog.version,
        fields=collection_fields,
    )
    profiles = []
    for raw, record in sorted(zip(raw_records, records), key=lambda pair: pair[1].id):
        resolutions = {
            key: Resolution(state="not_assessed") for key in sorted(CASE_KEYS)
        }
        families = {
            name: FamilyAssessment(state="not_assessed") for name in FAMILY_NAMES
        }
        if raw.get("value"):
            families["monetary observations"] = FamilyAssessment(
                state="value_present",
                value=TextValue(
                    kind="text",
                    text="An existing source-stated monetary observation is present in the original value object.",
                ),
                provenance=Provenance(
                    kind="legacy_record",
                    basis="Existing value object only; its financial interpretation has not been reverified.",
                    record_fields=["value"],
                ),
                review_state="record_mapped",
                record_ids=[f"{record.id}-legacy-value"],
            )
        for key, original_fields in IMPORT_MAPPINGS.items():
            values = {
                name: raw[name]
                for name in original_fields
                if name in raw and raw[name] not in (None, "", [], {})
            }
            if key == "outcomes[].unexpected" and raw.get("unexpected") is None:
                values = {}
            if key == "replication.attempts[]" and not raw.get("replication", {}).get(
                "echoes"
            ):
                values = {}
            if (
                key == "ai_contribution"
                and raw.get("ai_role", {}).get("status") != "assessed"
            ):
                values = {}
            if key == "assessments[].depth" and not any(
                r.get("depth") is not None for r in raw.get("ratings", [])
            ):
                values = {}
            if key == "economics[].recipient_payer" and not (
                raw.get("value") or {}
            ).get("who"):
                values = {}
            if values:
                resolutions[key] = _mapped(values)
        # Product strings cannot establish separate model identity or provider.
        # Generic case-brief authorship is not substituted for Peter's brief.
        if raw.get("brief"):
            resolutions["brief"] = Resolution(
                state="not_assessed",
                reason="The original Peter-authored brief is preserved on the case. A separately authored generic case brief has not been assessed.",
            )
        for key in CASE_KEYS:
            family = family_for_key(key)
            if family and families[family].state != "value_present":
                resolutions[key] = Resolution(
                    state=families[family].state, family=family
                )
        source_ids = [
            f"{record.id}-source-{i:04d}" for i in range(1, len(record.evidence) + 1)
        ]
        resolutions["sources[].id"] = _assigned(
            {
                "kind": "identifiers",
                "identifiers": source_ids,
                "role": "Existing evidence items, in their original order",
            },
            "Stable within the fingerprinted record version; no source content or source review has been added.",
        )
        resolutions["version"] = _assigned(
            {
                "kind": "identifiers",
                "identifiers": [canonical_fingerprint(record)],
                "role": "SHA-256 of normalized original case data",
            },
            "Deterministic content version assigned by the local migration.",
        )
        resolutions["assessments[].display_confidence"] = _assigned(
            {
                "kind": "structured",
                "data": {
                    "confidence": record.confidence,
                    "evidence_word": record.evidence_word,
                    "claim_status": record.claim_status,
                    "basis": record.claim_basis,
                    "interpretation": "Existing display rule preserved; the richer outcome-specific confidence question still needs review.",
                },
            },
            "Derived from the existing case display properties; not a new evidentiary judgment.",
        )
        resolutions["assessments[].display_confidence"].coverage = "partial"
        profiles.append(
            CaseProfile(
                case_id=record.id,
                catalog_version=catalog.version,
                source_fingerprint=canonical_fingerprint(record),
                collection_refs=[ref],
                source_ids=source_ids,
                families=families,
                fields=resolutions,
            )
        )
    return (
        ProfileFile(
            schema_version="1.0", catalog_version=catalog.version, profiles=profiles
        ),
        CollectionsFile(
            schema_version="1.0",
            catalog_version=catalog.version,
            collections=[collection],
        ),
    )


def migrate_records(records, catalog: RequirementCatalog) -> dict[str, CaseProfile]:
    """Explicit fixture helper; production builds must load stored coverage files.

    Pass raw dictionaries when possible. A validated Record can retain which
    top-level inputs were supplied through its model_fields_set.
    """
    values = records.values() if isinstance(records, dict) else records
    raw = [
        r.model_dump(mode="json", exclude_unset=True) if isinstance(r, Record) else r
        for r in values
    ]
    profiles, _ = migrate_snapshot(raw, catalog)
    return {profile.case_id: profile for profile in profiles.profiles}


def bind_monetary_profiles(
    profiles: dict[str, CaseProfile], claims
) -> dict[str, CaseProfile]:
    """Link Fructus statements and retain their known monetary details.

    Only eligible, matched statements supply new field answers. Existing field
    answers and reviewed or withheld family dispositions remain untouched. The
    mapping does not reassess sources or infer an amount, cost, or net benefit.
    """
    grouped = {}
    for claim in claims:
        if claim.case_id not in profiles:
            raise CoverageError(f"Unknown case for monetary claim {claim.id}")
        if claim.case_link_status == "matched":
            grouped.setdefault(claim.case_id, []).append(claim)
    result = dict(profiles)
    for case_id, linked in grouped.items():
        profile = profiles[case_id]
        family = profile.families["monetary observations"]
        if family.review_state == "reviewed" or family.state not in (
            "not_assessed",
            "value_present",
        ):
            continue
        if any(
            key.startswith("economics[]") and resolution.state == "withheld"
            for key, resolution in profile.fields.items()
        ):
            # Generated answers retain monetary source metadata. A withheld
            # child must not reappear inside another child's public payload.
            continue
        data = profile.model_dump(mode="json", exclude_none=True)
        identifiers = sorted(set(family.record_ids) | {claim.id for claim in linked})
        data["families"]["monetary observations"] = {
            "state": "value_present",
            "value": {
                "kind": "identifiers",
                "identifiers": identifiers,
                "role": "Existing monetary observations and Fructus statements with matched AIBD case links; each statement retains its own review and eligibility status",
            },
            "provenance": {
                "kind": "curatorial",
                "basis": "Linked to the current Fructus dataset by its validated case identifier. Eligible statements can supply unanswered monetary questions without a new source review or a finding of net benefit.",
            },
            "review_state": "record_mapped",
            "coverage": "partial",
            "record_ids": identifiers,
        }
        for key, resolution in data["fields"].items():
            if resolution.get("family") == "monetary observations":
                # A partial child answer can predate the family link. Retain
                # its display and provenance when it becomes an individual field.
                resolution.pop("family")
        for key, answer in monetary_field_answers(linked).items():
            resolution = data["fields"][key]
            if (
                resolution["state"] == "not_assessed"
                and not resolution.get("display")
                and not resolution.get("value")
            ):
                data["fields"][key] = answer
            elif enriched := enrich_legacy_monetary_field(key, resolution, linked):
                data["fields"][key] = enriched
        result[case_id] = CaseProfile.model_validate_json(json.dumps(data))
    return result
