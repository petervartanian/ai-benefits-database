"""Machine-readable releases: JSON, flat CSV tables, and the schema."""

from __future__ import annotations

import csv
import json
import logging
from pathlib import Path

from .certainty import DESIGNS, certainty_of, load_designs
from .models import Record
from .benefits import benefits_from_profile
from .releases import SCHEMES_WITHHELD, published_case_payload, withhold_schemes
from .requirements import withhold_schemes_in_schema
from .geography import countries_of
from .compilations import selected_by
from .policy import policy_of
from .modes import GOAL_NAMES, GOALS, INCOME_ORDER, KIND_LABELS, KINDS, PEOPLE, PEOPLE_LABELS, income_of
from .requirements import (
    public_profile,
    public_catalog,
    public_collections,
    public_export_profile,
    public_export_profile_schema,
    public_profile_schema,
)

log = logging.getLogger("aibd.export")


def compact_generated_json(out: Path) -> None:
    """Remove formatting whitespace from current exports before sealing releases.

    Immutable history is intentionally outside this directory.
    """
    for path in (out / "data").glob("*.json"):
        content = path.read_bytes()
        if content.count(b"\n") <= 1:
            continue
        payload = json.loads(content)
        path.write_text(
            json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n",
            encoding="utf-8",
        )


def write_curated_collection_exports(
    collections: list[dict], out: Path, profiles: dict
) -> None:
    """Publish each collection with its inclusion basis and the public case fields."""
    data = out / "data"
    with (data / "records.csv").open(newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        fieldnames = list(reader.fieldnames or [])
        flat_records = {row["id"]: row for row in reader}
    for collection in collections:
        slug = collection["slug"]
        cases = []
        for record in collection["records"]:
            entry = collection["entries"][record.id]
            cases.append(
                {
                    "case_id": record.id,
                    "case_url": f"benefit/{record.id}.html",
                    "reason": entry["reason"],
                    "details": entry["details"],
                    "filters": entry.get("filters", {}),
                    "record": _dump(record, profiles[record.id]),
                }
            )
        payload = {
            "schema_version": "1.0",
            "slug": slug,
            "name": collection["name"],
            "subtitle": collection["subtitle"],
            "description": collection["description"],
            "note": collection.get("note", ""),
            "filters": collection.get("filters", []),
            "count": len(cases),
            "cases": cases,
        }
        (data / f"{slug}.json").write_text(
            json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n",
            encoding="utf-8",
        )
        with (data / f"{slug}.csv").open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(
                fh,
                fieldnames=fieldnames
                + [
                    "collection",
                    "collection_reason",
                    "collection_details",
                    "collection_filters",
                ],
            )
            writer.writeheader()
            for case in cases:
                writer.writerow(
                    {
                        **flat_records[case["case_id"]],
                        "collection": collection["name"],
                        "collection_reason": case["reason"],
                        "collection_details": json.dumps(
                            case["details"], ensure_ascii=False
                        ),
                        "collection_filters": json.dumps(
                            case["filters"], ensure_ascii=False
                        ),
                    }
                )


def _dump(record: Record, profile=None) -> dict:
    return published_case_payload(record, profile)


def exported_record_schema() -> dict:
    schema = Record.model_json_schema()
    for name in ("revisions", "source_collection", "source_entry", *SCHEMES_WITHHELD):
        schema["properties"].pop(name, None)
        if name in schema.get("required", []):
            schema["required"].remove(name)
    if "revisions" in schema.get("required", []):
        schema["required"].remove("revisions")
    schema["required"] = [name for name in schema.get("required", []) if name not in SCHEMES_WITHHELD]
    profile_schema = public_export_profile_schema()
    schema.setdefault("$defs", {}).update(profile_schema.pop("$defs", {}))
    schema["properties"].update(
        {
            "confidence": {
                "type": "string",
                "enum": ["found", "studied", "reported", "claimed"],
            },
            "shade": {
                "type": "string",
                "enum": ["high", "medium", "low"],
                "description": "The level of the evidence. Found is high. Claimed is low. The two grades between them are medium.",
            },
            "claim_status": {"type": "string"},
            "claim_basis": {"type": "string"},
            "design": {
                "type": ["string", "null"],
                "enum": [*DESIGNS, None],
                "description": "How the measurement behind the benefit's figures was made. Null while the editor has not settled it, and for a benefit not shown to have happened.",
            },
            "certainty": {
                "type": ["string", "null"],
                "enum": ["high", "moderate", "low", "very low", "not rated", None],
                "description": "How far the reported gain can be relied on, from the way that it was measured. Null while the editor has not settled the design.",
            },
            "certainty_reasons": {"type": "array", "items": {"type": "string"}},
            "profile": profile_schema,
            "case_jurisdictions": {"type": "array", "items": {"type": "string"}},
        }
    )
    schema["required"] += [
        "confidence",
        "shade",
        "claim_status",
        "claim_basis",
        "design",
        "certainty",
        "certainty_reasons",
        "profile",
        "case_jurisdictions",
    ]
    schema["title"] = "Published AIBD record with public field profile"
    return withhold_schemes_in_schema(schema)


def lens_columns(record: Record, countries: list[str]) -> list[str]:
    """The four readings that the Modes after X show: kind of AI, people, goals, income groups."""
    kinds = [
        KIND_LABELS[value]
        for value in (KINDS.get(record.id) or {}).get("values") or []
        if value in KIND_LABELS
    ]
    people = [
        PEOPLE_LABELS[value]
        for value in (PEOPLE.get(record.id) or {}).get("values") or []
        if value in PEOPLE_LABELS
    ]
    goals = [
        str(int(value))
        for value in (GOALS.get(record.id) or {}).get("values") or []
        if int(value) in GOAL_NAMES
    ]
    groups = {income_of(country) for country in countries} - {None}
    return [
        "; ".join(kinds),
        "; ".join(people),
        "; ".join(goals),
        "; ".join(group for group in INCOME_ORDER if group in groups),
    ]


def write_exports(
    records: list[Record],
    out: Path,
    profiles,
    catalog,
    collections,
    activity_names: dict[str, str] | None = None,
) -> None:
    from .build import sector_of

    names = activity_names or {}
    designs = load_designs()
    data = out / "data"
    data.mkdir(parents=True, exist_ok=True)
    (out / "benefit").mkdir(parents=True, exist_ok=True)

    (data / "records.json").write_text(
        json.dumps(
            [_dump(r, profiles[r.id]) for r in records],
            separators=(",", ":"),
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    (data / "schema.json").write_text(
        json.dumps(exported_record_schema(), indent=2) + "\n", encoding="utf-8"
    )
    for record in records:
        (out / "benefit" / f"{record.id}.json").write_text(
            json.dumps(
                _dump(record, profiles[record.id]),
                separators=(",", ":"),
                ensure_ascii=False,
            )
            + "\n",
            encoding="utf-8",
        )

    with (data / "records.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(
            [
                "id",
                "date_observed",
                "date_basis",
                "date_precision",
                "benefit_status",
                "title",
                "summary",
                "headline",
                "metric",
                "brief",
                "confidence",
                "claim_status",
                "design",
                "certainty",
                "category",
                "unexpected",
                "system",
                "model_version",
                "developer",
                "developer_country",
                "deployer",
                "deployer_country",
                "location",
                "case_jurisdictions",
                "domain",
                "segment",
                "sector",
                "policy_area",
                "policy_subtopic",
                "kind_of_ai",
                "people_helped",
                "global_goals",
                "income_groups",
                "broad_benefits",
                "scsp_example",
                "deepest",
                "reach",
                "duration",
                "distribution",
                "probability",
                "frequency",
                "magnitude",
                "groups",
                "sources",
                "selected_by",
                "echoes",
                "comparator_against",
                "comparator_before",
                "comparator_after",
                "comparator_basis",
                "later_status",
                "later_date",
                "learns_from_data",
                "learns_from_data_source",
                "value_amount",
                "value_what",
                "value_estimate",
                "benefits",
            ]
        )
        for r in records:
            writer.writerow(
                [
                    r.id,
                    r.date_observed.isoformat(),
                    r.date_basis,
                    r.date_precision,
                    r.benefit_status or "",
                    r.title,
                    r.summary,
                    r.headline or "",
                    r.metric or "",
                    r.brief or "",
                    r.evidence_word,
                    r.claim_status,
                    *(lambda c: [c["design"] or "", c["level"] or ""])(
                        certainty_of(r, designs)
                    ),
                    r.category,
                    "" if r.unexpected is None else str(r.unexpected).lower(),
                    r.system,
                    r.model_version or "",
                    r.developer or "",
                    r.developer_country or "",
                    r.deployer or "",
                    r.deployer_country or "",
                    r.location or "",
                    " | ".join(countries_of(r, profiles[r.id])),
                    r.domain,
                    r.segment or "",
                    sector_of(r),
                    *(lambda area: [area["area"], area["subtopic"]] if area else ["", ""])(policy_of(r.id)),
                    *lens_columns(r, countries_of(r, profiles[r.id])),
                    "; ".join(r.benefit_categories),
                    r.scsp_example or "",
                    "" if r.deepest is None else r.deepest,
                    *(
                        "" if r.size_bands[key] is None else r.size_bands[key]
                        for key in (
                            "reach",
                            "duration",
                            "distribution",
                            "probability",
                            "frequency",
                        )
                    ),
                    "" if r.magnitude is None else f"{r.magnitude:.3f}",
                    "; ".join(rating.group.value for rating in r.ratings),
                    r.source_count,
                    "; ".join(selected_by(r)),
                    len(r.replication.echoes),
                    r.comparator.against if r.comparator else "",
                    (r.comparator.before or "") if r.comparator else "",
                    (r.comparator.after or "") if r.comparator else "",
                    r.comparator.basis if r.comparator else "",
                    r.later.status if r.later else "",
                    r.later.date.isoformat() if r.later and r.later.date else "",
                    r.learns_from_data.value if r.learns_from_data else "",
                    (r.learns_from_data.url or "") if r.learns_from_data else "",
                    r.value.amount if r.value else "",
                    r.value.what if r.value else "",
                    "" if r.value is None else r.value.estimate,
                    json.dumps(
                        withhold_schemes(
                            [
                                benefit.model_dump(mode="json")
                                for benefit in benefits_from_profile(
                                    public_profile(profiles[r.id])
                                )
                            ]
                        ),
                        ensure_ascii=False,
                    ),
                ]
            )

    with (data / "ratings.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["id", "group", "depth", "reason"])
        for r in records:
            for rating in r.ratings:
                writer.writerow(
                    [
                        r.id,
                        rating.group.value,
                        "" if rating.depth is None else rating.depth,
                        rating.reason,
                    ]
                )

    with (data / "echoes.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["id", "date", "setting", "model_version", "outcome", "source"])
        for r in records:
            for echo in r.replication.echoes:
                writer.writerow(
                    [
                        r.id,
                        echo.date.isoformat() if echo.date else "",
                        echo.setting,
                        echo.model_version or "",
                        echo.outcome,
                        echo.source or "",
                    ]
                )

    releases = {
        "profiles.json": {
            "catalog_version": catalog.version,
            "profiles": [public_export_profile(profiles[r.id]) for r in records],
        },
        "requirements.json": public_catalog(catalog),
        "collections.json": public_collections(collections),
        "profile-schema.json": public_export_profile_schema(),
    }
    for filename, payload in releases.items():
        (data / filename).write_text(
            json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n",
            encoding="utf-8",
        )
    with (data / "coverage.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(
            [
                "case_id",
                "field",
                "state",
                "review_state",
                "coverage",
                "family",
                "assigned",
                "reason",
                "evidence_needed",
            ]
        )
        for record in records:
            profile = public_profile(profiles[record.id])
            for key, resolution in profile["fields"].items():
                effective = (
                    profile["families"][resolution["family"]]
                    if resolution.get("family")
                    else resolution
                )
                writer.writerow(
                    [
                        record.id,
                        key,
                        effective["state"],
                        effective.get("review_state", ""),
                        effective.get("coverage", ""),
                        resolution.get("family", ""),
                        effective["state"] != "not_assessed",
                        resolution.get("reason") or effective.get("reason", ""),
                        (resolution.get("provenance") or {}).get("follow_up")
                        or (effective.get("provenance") or {}).get("follow_up", ""),
                    ]
                )
    log.info("exports written out=%s records=%d", data, len(records))
