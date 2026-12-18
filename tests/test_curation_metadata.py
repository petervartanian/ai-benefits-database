import json
from copy import deepcopy
from pathlib import Path

import pytest

from aibd.curation_metadata import (
    bind_collection_membership,
    bind_record_classifications,
    bind_record_derived_fields,
    collection_documentation,
)
from aibd.models import Record
from aibd.requirements import (
    CollectionRef,
    CollectionsFile,
    CoverageError,
    Resolution,
    assert_publication_safe,
    canonical_fingerprint,
    load_requirement_catalog,
    migrate_snapshot,
    profile_summary,
)
from tests.test_models import base

DATA = Path(__file__).resolve().parents[1] / "data"


def fixture(**changes):
    catalog = load_requirement_catalog(DATA / "requirements.json")
    record = Record.model_validate(base(**changes))
    bundle, collections = migrate_snapshot([record.model_dump(mode="json")], catalog)
    return record, {p.case_id: p for p in bundle.profiles}, collections, catalog


def test_derived_fields_follow_revised_evidence_without_rewriting_reviews():
    original, profiles, _, _ = fixture(
        evidence=[{"kind": "report", "citation": "Original", "written_by": "makers"}]
    )
    raw = original.model_dump(mode="json")
    raw["evidence"] = [
        {"kind": "report", "citation": "Original", "written_by": "deployer"},
        {"kind": "news report", "citation": "Independent", "written_by": "independent"},
    ]
    record = Record.model_validate(raw)
    profile = profiles[record.id]
    profile.source_ids.append(f"{record.id}-source-0002")
    profile.source_fingerprint = canonical_fingerprint(record)
    before = deepcopy(profiles)

    updated = bind_record_derived_fields(profiles, [record])[record.id]

    assert profiles == before
    assert updated.fields["version"].value.identifiers == [profile.source_fingerprint]
    assert updated.fields["sources[].id"].value.identifiers == profile.source_ids
    confidence = updated.fields["assessments[].display_confidence"]
    assert confidence.value.data["confidence"] == "medium"
    assert confidence.value.data["claim_status"] == "Independently reported"
    assert confidence.value.data["basis"] == record.claim_basis
    assert confidence.review_state == "record_mapped"
    assert confidence.coverage == "partial"
    assert profile_summary(updated)["reviewed"] == 0
    assert (
        updated.fields["systems[].model_version"]
        == profile.fields["systems[].model_version"]
    )
    assert (
        bind_record_derived_fields({record.id: updated}, [record])[record.id] == updated
    )


@pytest.mark.parametrize(
    "key", ["version", "sources[].id", "assessments[].display_confidence"]
)
@pytest.mark.parametrize(
    "protection", ["reviewed", "display", "withheld", "source_provenance"]
)
def test_derived_fields_preserve_explicit_editorial_decisions(key, protection):
    record, profiles, _, _ = fixture()
    profile = profiles[record.id]
    raw = profile.fields[key].model_dump(mode="json")
    if key == "assessments[].display_confidence":
        raw["value"]["data"]["confidence"] = "low"
    else:
        raw["value"]["identifiers"] = ["preserved editorial value"]
    if protection == "reviewed":
        raw["review_state"] = "reviewed"
    elif protection == "display":
        raw["display"] = {"answer": "A reviewed qualification remains here."}
    elif protection == "withheld":
        raw["state"] = "withheld"
        raw["reason"] = "Restricted by the editor."
    else:
        raw["provenance"]["source_refs"] = [profile.source_ids[0]]
    protected = Resolution.model_validate(raw)
    profile.fields[key] = protected

    assert (
        bind_record_derived_fields(profiles, [record])[record.id].fields[key]
        == protected
    )


def test_classification_mapping_retains_meaning_without_claiming_source_review():
    record, profiles, _, _ = fixture(
        benefit_status="intended",
        paired_incident={
            "source": "A newspaper",
            "date": "2024-05-12",
            "title": "A related failure",
            "url": "https://incidentdatabase.ai/cite/99/",
            "group": "personal",
        },
    )
    before = deepcopy(profiles)
    updated = bind_record_classifications(profiles, [record])[record.id]
    assert profiles == before
    status = updated.fields["assessments[].status_basis"]
    assert status.value.data["status"] == "intended"
    assert status.review_state == "record_mapped"
    assert status.coverage == "partial"
    link = updated.fields["case_links[]"].value.data["links"][0]
    assert link["relation"] == "comparable_harm"
    assert link["date"] == "2024-05-12"
    assert "None" not in updated.fields["case_links[]"].value.data["answer"]
    assert profile_summary(updated)["reviewed"] == 0
    assert (
        updated.fields["systems[].model_version"]
        == before[record.id].fields["systems[].model_version"]
    )


def test_missing_classifications_are_not_invented_and_answers_are_preserved():
    record, profiles, _, _ = fixture()
    assert bind_record_classifications(profiles, [record]) == profiles
    record.benefit_status = "reported"
    protected = Resolution.model_validate(
        {
            "state": "withheld",
            "reason": "Not for publication.",
            "provenance": {"kind": "curatorial", "basis": "Editorial restriction."},
            "review_state": "reviewed",
            "coverage": "complete",
        }
    )
    profiles[record.id].fields["assessments[].status_basis"] = protected
    assert (
        bind_record_classifications(profiles, [record])[record.id].fields[
            "assessments[].status_basis"
        ]
        == protected
    )
    partial = Resolution.model_validate(
        {
            "state": "not_assessed",
            "display": {
                "answer": "The clinical result is reported; follow-up is still being assessed."
            },
        }
    )
    profiles[record.id].fields["assessments[].status_basis"] = partial
    assert (
        bind_record_classifications(profiles, [record])[record.id].fields[
            "assessments[].status_basis"
        ]
        == partial
    )


def test_collection_membership_follows_selection_and_preserves_history():
    record, profiles, _, _ = fixture()
    collections = CollectionsFile.model_validate_json(
        (DATA / "collections.json").read_text()
    )
    before = deepcopy(profiles)
    updated = bind_collection_membership(
        profiles, collections, {record.id: ["viator", "viator"]}
    )
    refs = updated[record.id].collection_refs
    assert profiles == before
    assert refs[0] == before[record.id].collection_refs[0]
    assert len([r for r in refs if r.collection_id == "viator"]) == 1
    assert not any(r.collection_id == "fructus" for r in refs)
    assert (
        bind_collection_membership(updated, collections, {record.id: ["viator"]})
        == updated
    )


def test_removed_collection_membership_keeps_only_historical_references():
    record, profiles, _, _ = fixture()
    collections = CollectionsFile.model_validate_json(
        (DATA / "collections.json").read_text()
    )
    previous = next(
        c for c in collections.collections if c.collection_id == "fructus"
    ).model_copy(update={"version": "2026-10-24"})
    collections.collections.insert(0, previous)
    historical = CollectionRef(collection_id="fructus", version=previous.version)
    profiles[record.id].collection_refs.append(historical)
    selected = bind_collection_membership(
        profiles, collections, {record.id: ["fructus"]}
    )
    before = deepcopy(selected)

    removed = bind_collection_membership(selected, collections, {})

    assert selected == before
    assert historical in removed[record.id].collection_refs
    assert not any(
        ref.collection_id == "fructus" and ref.version == "2026-10-25"
        for ref in removed[record.id].collection_refs
    )
    assert any(
        ref.collection_id == "aibd" for ref in removed[record.id].collection_refs
    )


@pytest.mark.parametrize(
    "key, original_field",
    [
        ("assessments[].status_basis", "benefit_status"),
        ("case_links[]", "paired_incident"),
    ],
)
def test_withheld_classifications_cannot_leave_original_values_public(
    key, original_field
):
    record, profiles, _, _ = fixture(
        benefit_status="reported",
        paired_incident={
            "source": "A newspaper",
            "date": "2024-05-12",
            "title": "A restricted comparison",
            "url": "https://incidentdatabase.ai/cite/99/",
            "group": "personal",
        },
    )
    profiles = bind_record_classifications(profiles, [record])
    profiles[record.id].fields[key] = Resolution.model_validate(
        {
            "state": "withheld",
            "reason": "Restricted by the editor.",
            "provenance": {"kind": "curatorial", "basis": "Publication restriction."},
            "review_state": "reviewed",
            "coverage": "complete",
        }
    )
    with pytest.raises(CoverageError) as error:
        assert_publication_safe([record], profiles)
    assert f"{key} -> {original_field}" in str(error.value)
    assert "A restricted comparison" not in str(error.value)
    assert "https://incidentdatabase.ai/cite/99/" not in str(error.value)
    setattr(record, original_field, None)
    assert_publication_safe([record], profiles)


def test_collection_documentation_uses_latest_version_and_respects_withholding():
    _, _, _, catalog = fixture()
    raw = json.loads((DATA / "collections.json").read_text())
    # The last listed version of a collection is its current statement.
    current = [c for c in raw["collections"] if c["collection_id"] == "aibd"][-1]
    current["fields"]["collections[].scope"] = {
        "state": "withheld",
        "reason": "Not public.",
        "value": {"kind": "text", "text": "SECRET"},
        "provenance": {"kind": "curatorial", "basis": "Restricted."},
        "review_state": "reviewed",
        "coverage": "complete",
    }
    docs = collection_documentation(
        CollectionsFile.model_validate_json(json.dumps(raw)),
        catalog,
        {"aibd": "AI Benefits Database"},
    )
    assert len(docs) == 1
    assert len(docs[0]["rows"]) == 6
    assert "SECRET" not in str(docs)
    assert "Withheld." in str(docs)
    assert "Local Government Association" in str(docs)
