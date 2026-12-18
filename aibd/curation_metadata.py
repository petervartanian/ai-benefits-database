"""Expose existing classifications and documented collection membership.

These bindings do not review evidence or infer facts about a deployment. A
curated answer, including an explicit absence or withholding, always wins.
"""

from .requirements import (
    CaseProfile,
    CollectionRef,
    Resolution,
    canonical_fingerprint,
    public_collections,
)

STATUS_ANSWERS = {
    "reported": "Reported benefits.",
    "intended": "The benefits are only intended. Each depth rates how far they are meant to go.",
    "tested": "The benefit was shown in a test. No one has received it yet.",
    "mixed": "Part of the benefit is reported: the sources report it in part, or report some benefits while others remain intended.",
    "unclear": "Whether the benefit occurred remains unclear.",
}


def bind_record_derived_fields(profiles, records):
    """Refresh inherited identifiers and display properties after source edits.

    These values are computed from the current case. Explicit review, source
    provenance, withholding, and manually supplied display text remain intact.
    """
    result = dict(profiles)
    for record in records:
        profile = profiles[record.id]
        changes = {}
        for key, kind in (
            ("version", "identifiers"),
            ("sources[].id", "identifiers"),
            ("assessments[].display_confidence", "structured"),
        ):
            field = profile.fields[key]
            provenance = field.provenance
            if (
                field.state != "value_present"
                or field.review_state != "record_mapped"
                or field.display is not None
                or field.value is None
                or field.value.kind != kind
                or provenance is None
                or provenance.kind not in {"legacy_record", "curatorial"}
                or provenance.source_refs
                or provenance.reviewed_on is not None
                or provenance.attempted_on is not None
            ):
                continue
            value = field.value.model_dump(mode="json")
            if key == "version":
                value["identifiers"] = [canonical_fingerprint(record)]
            elif key == "sources[].id":
                value["identifiers"] = list(profile.source_ids)
            else:
                value["data"].update(
                    confidence=record.confidence,
                    evidence_word=record.evidence_word,
                    claim_status=record.claim_status,
                    basis=record.claim_basis,
                )
            if value != field.value.model_dump(mode="json"):
                changes[key] = Resolution.model_validate(
                    {**field.model_dump(mode="json"), "value": value}
                )
        if changes:
            updated = profile.model_copy(deep=True)
            updated.fields.update(changes)
            result[record.id] = CaseProfile.model_validate(updated.model_dump())
    return result


def bind_record_classifications(profiles, records):
    result = dict(profiles)
    for record in records:
        profile = profiles[record.id]
        changes = {}
        if (
            profile.fields["assessments[].status_basis"].state == "not_assessed"
            and profile.fields["assessments[].status_basis"].display is None
            and record.benefit_status in STATUS_ANSWERS
        ):
            changes["assessments[].status_basis"] = {
                "answer": STATUS_ANSWERS[record.benefit_status],
                "status": record.benefit_status,
                "record_field": "benefit_status",
            }
        if (
            profile.fields["case_links[]"].state == "not_assessed"
            and profile.fields["case_links[]"].display is None
            and record.paired_incident is not None
        ):
            incident = record.paired_incident.model_dump(mode="json")
            changes["case_links[]"] = {
                "answer": incident.get("basis") or "A comparable harm.",
                "links": [{**incident, "relation": "comparable_harm"}],
                "record_field": "paired_incident",
            }
        if not changes:
            continue
        updated = profile.model_copy(deep=True)
        for key, data in changes.items():
            record_field = data.pop("record_field")
            updated.fields[key] = Resolution.model_validate(
                {
                    "state": "value_present",
                    "value": {"kind": "structured", "data": data},
                    "provenance": {
                        "kind": "legacy_record",
                        "basis": f"Existing {record_field} classification; no new source review.",
                        "record_fields": [record_field],
                    },
                    "review_state": "record_mapped",
                    "coverage": "partial",
                }
            )
        result[record.id] = CaseProfile.model_validate(updated.model_dump())
    return result


def bind_collection_membership(profiles, collections, membership):
    """Append current method versions while retaining historical references.

    Membership comes from the same selectors that produce the public pages.
    Merely being under review for Fructus does not make an entry a member.
    """
    latest = {c.collection_id: c for c in collections.collections}
    current_versions = {(c.collection_id, c.version) for c in latest.values()}
    result = dict(profiles)
    for case_id, profile in profiles.items():
        selected = ["aibd", *membership.get(case_id, [])]
        references = [
            ref
            for ref in profile.collection_refs
            if ref.collection_id in selected
            or (ref.collection_id, ref.version) not in current_versions
        ]
        for collection_id in selected:
            collection = latest.get(collection_id)
            if collection is None:
                continue
            reference = CollectionRef(
                collection_id=collection_id, version=collection.version
            )
            if reference not in references:
                references.append(reference)
        if references != profile.collection_refs:
            result[case_id] = profile.model_copy(update={"collection_refs": references})
    return result


def collection_documentation(collections, catalog, names):
    """Show the current public statements; keep older snapshots in downloads."""
    latest = {
        c["collection_id"]: c for c in public_collections(collections)["collections"]
    }
    definitions = [f for f in catalog.fields if f.level == "collection"]
    result = []
    for collection_id, name in names.items():
        profile = latest.get(collection_id)
        if profile is None:
            continue
        rows = []
        for definition in definitions:
            field = profile["fields"][definition.key]
            value = field.get("value", {})
            answer = value.get("text") if value.get("kind") == "text" else None
            rows.append(
                {
                    "label": definition.label,
                    "answer": (
                        "Withheld."
                        if field["state"] == "withheld"
                        else answer or field.get("reason") or "Not assessed."
                    ),
                }
            )
        result.append({"id": collection_id, "name": name, "rows": rows})
    return result
