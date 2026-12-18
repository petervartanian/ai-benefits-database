"""Bring case profiles back into line with revised records.

A record revision changes its fingerprint, and the build then rejects the old
profile. This script updates only what the revision touched: the fingerprint,
source identifiers, the content version, the displayed confidence, and the
answers mapped from record fields. Answers that a source review settles are
passed in explicitly with their provenance. Reviews of earlier values are not
carried over to changed values.

    uv run python scripts/refresh_profiles.py            # report stale profiles
    uv run python scripts/refresh_profiles.py --write    # refresh and save
"""

from __future__ import annotations

import argparse
import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from aibd.models import Record  # noqa: E402
from aibd.requirements import (  # noqa: E402
    IMPORT_MAPPINGS,
    CaseProfile,
    canonical_fingerprint,
)
from aibd import profile_store  # noqa: E402

RECORDS = ROOT / "data" / "records.json"
PROFILES = ROOT / "data" / "profiles.json"

def mapped_values(raw: dict, key: str) -> dict:
    """The record fields that a mapped answer carries, by the migration's rules."""
    values = {
        name: raw[name]
        for name in IMPORT_MAPPINGS[key]
        if name in raw and raw[name] not in (None, "", [], {})
    }
    if key == "outcomes[].unexpected" and raw.get("unexpected") is None:
        return {}
    if key == "replication.attempts[]" and not raw.get("replication", {}).get("echoes"):
        return {}
    if key == "ai_contribution" and raw.get("ai_role", {}).get("status") != "assessed":
        return {}
    if key == "assessments[].depth" and not any(
        r.get("depth") is not None for r in raw.get("ratings", [])
    ):
        return {}
    if key == "economics[].recipient_payer" and not (raw.get("value") or {}).get("who"):
        return {}
    return values


def _mapped_resolution(values: dict) -> dict:
    return {
        "state": "value_present",
        "value": {"kind": "record_fields", "fields": values},
        "provenance": {
            "kind": "legacy_record",
            "basis": "Mapped from the revised AIBD record; see its revision history for the sources of the revision.",
            "record_fields": list(values),
            "source_refs": [],
        },
        "review_state": "record_mapped",
        "coverage": "partial",
    }


def _drop_unknown_refs(resolution: dict | None, valid: set[str]) -> None:
    if not resolution or not resolution.get("provenance"):
        return
    refs = resolution["provenance"].get("source_refs") or []
    kept = [r for r in refs if r in valid or r.startswith(("http://", "https://"))]
    if kept != refs:
        resolution["provenance"]["source_refs"] = kept


def refresh_profile(profile: dict, raw: dict, reviewed: dict | None = None) -> dict:
    """Return a refreshed copy of one profile for its revised record."""
    record = Record.model_validate(raw)
    profile = copy.deepcopy(profile)
    fingerprint = canonical_fingerprint(record)
    source_ids = [
        f"{record.id}-source-{i:04d}" for i in range(1, len(record.evidence) + 1)
    ]
    profile["source_fingerprint"] = fingerprint
    profile["source_ids"] = source_ids
    fields = profile["fields"]

    for key in IMPORT_MAPPINGS:
        resolution = fields[key]
        if resolution.get("family") or resolution.get("state") == "withheld":
            continue
        values = mapped_values(raw, key)
        value = resolution.get("value") or {}
        if (
            resolution.get("state") == "value_present"
            and value.get("kind") == "record_fields"
        ):
            stored = value.get("fields") or {}
            if (
                resolution.get("review_state") == "reviewed"
                and stored
                and all(values.get(name) == stored[name] for name in stored)
            ):
                # The reviewed subset is unchanged; other record fields do not affect it.
                continue
            if values and stored != values:
                value["fields"] = values
                prov = resolution.setdefault("provenance", {})
                prov["record_fields"] = list(values)
                if resolution.get("review_state") == "reviewed":
                    # A review of earlier values does not cover the revised ones.
                    resolution["review_state"] = "record_mapped"
                    prov["kind"] = "legacy_record"
                    prov["basis"] = (
                        "Mapped from the revised AIBD record; see its revision history for the sources of the revision."
                    )
                    prov.pop("reviewed_on", None)
                resolution.pop("display", None)
            elif not values:
                fields[key] = {
                    "state": "unresolved",
                    "reason": "The revised record no longer states this information.",
                    "provenance": {
                        "kind": "curatorial",
                        "basis": "The record revision removed the mapped value.",
                        "record_fields": list(IMPORT_MAPPINGS[key]),
                        "source_refs": [],
                    },
                    "review_state": "not_assessed",
                    "coverage": "partial",
                }
        elif values and resolution.get("state") != "value_present":
            fields[key] = _mapped_resolution(values)

    fields["sources[].id"] = {
        **fields["sources[].id"],
        "state": "value_present",
        "value": {
            "kind": "identifiers",
            "identifiers": source_ids,
            "role": "Existing evidence items, in their original order",
        },
    }
    version = fields["version"]
    if (
        version.get("state") == "value_present"
        and (version.get("value") or {}).get("kind") == "identifiers"
    ):
        version["value"]["identifiers"] = [fingerprint]
    confidence = fields["assessments[].display_confidence"]
    data = (
        ((confidence.get("value") or {}).get("data"))
        if confidence.get("state") == "value_present"
        else None
    )
    if isinstance(data, dict):
        data.update(
            {
                "confidence": record.confidence,
                "evidence_word": record.evidence_word,
                "claim_status": record.claim_status,
                "basis": record.claim_basis,
            }
        )

    for key, resolution in (reviewed or {}).items():
        if key == "__families__":
            continue
        fields[key] = resolution
    for name, family in ((reviewed or {}).get("__families__") or {}).items():
        profile["families"][name] = family

    valid = set(source_ids)
    for resolution in list(fields.values()) + list(profile["families"].values()):
        _drop_unknown_refs(resolution, valid)
    # Sources added after the review follow the reviewed ones, so the reviewed
    # order still covers every source and the notes on the record page remain.
    order = (
        ((fields.get("sources[].upstream_sources") or {}).get("value") or {}).get(
            "data"
        )
        or {}
    ).get("retained_source_order")
    if isinstance(order, list) and order and source_ids[: len(order)] == order:
        order.extend(source_ids[len(order) :])
    if profile.get("curation_complete"):
        profile["curation_complete"] = False
    CaseProfile.model_validate_json(json.dumps(profile, ensure_ascii=False))
    return profile


OPEN_REASON = "This is an explicit unresolved assignment: the sources on record do not settle this question."
OPEN_BASIS = "This is an explicit unresolved assignment from the current structured data inventory."


def open_question() -> dict:
    """An explicit disposition for a public question that the sources do not settle."""
    return {
        "state": "unresolved",
        "reason": OPEN_REASON,
        "provenance": {
            "kind": "curatorial",
            "basis": OPEN_BASIS,
            "record_fields": [],
            "source_refs": [],
        },
        "review_state": "not_assessed",
        "coverage": "partial",
    }


def assign_open_questions(profile: dict) -> dict:
    """Give every unassessed public question and family an explicit unresolved disposition."""
    from aibd.requirements import INTERNAL_KEYS, family_for_key

    for name, family in profile["families"].items():
        if family.get("state") == "not_assessed":
            profile["families"][name] = {
                "state": "unresolved",
                "reason": f"The structured profile does not identify an established {name} record for this case.",
                "provenance": {
                    "kind": "curatorial",
                    "basis": OPEN_BASIS,
                    "record_fields": [],
                    "source_refs": [],
                },
                "review_state": "not_assessed",
                "coverage": "partial",
                "record_ids": [],
            }
    for key, resolution in list(profile["fields"].items()):
        if key in INTERNAL_KEYS:
            continue
        family = family_for_key(key)
        parent = profile["families"].get(family) if family else None
        if resolution.get("family"):
            if parent and parent["state"] == "value_present":
                # A documented family needs its own answer for each child question.
                profile["fields"][key] = open_question()
            elif parent and parent["state"] != resolution.get("state"):
                profile["fields"][key] = {
                    "state": parent["state"],
                    "family": family,
                    "review_state": parent.get("review_state", "not_assessed"),
                    "coverage": "partial",
                }
            continue
        if resolution.get("state") != "not_assessed":
            continue
        if parent and parent["state"] != "value_present":
            profile["fields"][key] = {
                "state": parent["state"],
                "family": family,
                "review_state": parent.get("review_state", "not_assessed"),
                "coverage": "partial",
            }
        else:
            profile["fields"][key] = open_question()
    CaseProfile.model_validate_json(json.dumps(profile, ensure_ascii=False))
    return profile


def dump(path: Path, data) -> None:
    if Path(path).name == "profiles.json":
        profile_store.write_bundle(path, data)
        return
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--assign-open", action="store_true")
    parser.add_argument(
        "--all", action="store_true", help="Refresh every profile, not only stale ones."
    )
    args = parser.parse_args()
    records = json.loads(RECORDS.read_text())
    bundle = profile_store.read_bundle(PROFILES)
    by_id = {r["id"]: r for r in records}
    stale = 0
    for i, profile in enumerate(bundle["profiles"]):
        raw = by_id[profile["case_id"]]
        if args.all or profile["source_fingerprint"] != canonical_fingerprint(
            Record.model_validate(raw)
        ):
            bundle["profiles"][i] = refresh_profile(profile, raw)
            stale += 1
    if args.assign_open:
        bundle["profiles"] = [assign_open_questions(p) for p in bundle["profiles"]]
    print(f"refreshed {stale} profiles")
    if args.write:
        dump(RECORDS, records)
        dump(PROFILES, bundle)
        print("written")


if __name__ == "__main__":
    main()
