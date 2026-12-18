from __future__ import annotations

from aibd import profile_store

from copy import deepcopy
import csv
import json
from pathlib import Path

import jsonschema
import pytest

from aibd.export import write_exports
from aibd.field_views import profile_groups, strip_process_text
from aibd.models import Record
from aibd.requirements import (
    CASE_KEYS,
    INTERNAL_KEYS,
    CaseProfile,
    ProfileFile,
    CoverageError,
    family_for_key,
    load_requirement_catalog,
    migrate_snapshot,
    profile_summary,
    public_profile,
    public_profile_schema,
    public_review_coverage,
    public_assignment_coverage,
)
from tests.test_models import base


@pytest.fixture
def make_profile():
    catalog = load_requirement_catalog(
        Path(__file__).resolve().parents[1] / "data" / "requirements.json"
    )

    def make(case_id: str = "AIBD-0001") -> CaseProfile:
        bundle, _ = migrate_snapshot([base(id=case_id)], catalog)
        return bundle.profiles[0]

    return make


def validate(data: dict) -> CaseProfile:
    return CaseProfile.model_validate_json(json.dumps(data))


def resolution(
    review_state: str = "reviewed",
    coverage: str = "complete",
    state: str = "value_present",
) -> dict:
    result = {
        "state": state,
        "review_state": review_state,
        "coverage": coverage,
        "provenance": {
            "kind": "curatorial",
            "basis": "The assessment records the stated scope and limitations.",
        },
    }
    if state == "value_present":
        result["value"] = {"kind": "text", "text": "A documented field answer."}
    else:
        result["reason"] = "The assessment records a reasoned absence."
    if state == "not_reported":
        result["provenance"].update(
            kind="source_review",
            source_refs=["https://example.org/report"],
            reviewed_on="2026-10-27",
        )
    if state == "source_unavailable":
        result["provenance"].update(
            source_refs=["https://example.org/report"],
            attempted_on="2026-10-27",
            follow_up="Check whether the source becomes available.",
        )
    return result


def fully_reviewed_public_profile(profile: CaseProfile) -> CaseProfile:
    data = profile.model_dump(mode="json")
    for name in data["families"]:
        data["families"][name] = resolution(state="not_applicable")
    for key in CASE_KEYS - INTERNAL_KEYS:
        family = family_for_key(key)
        data["fields"][key] = (
            {
                "state": "not_applicable",
                "review_state": "reviewed",
                "coverage": "complete",
                "family": family,
            }
            if family
            else resolution()
        )
    return validate(data)


def test_review_categories_partition_fields_without_upgrading_imports(make_profile):
    original = make_profile()
    before = profile_summary(original, public_only=True)
    data = original.model_dump(mode="json")
    data["fields"]["systems[].model_name"] = resolution()
    data["fields"]["systems[].model_version"] = resolution(coverage="partial")
    data["fields"]["systems[].provider"] = resolution(review_state="record_mapped")
    # A value does not establish that its review has started.
    data["fields"]["systems[].inputs_outputs"] = resolution(
        review_state="not_assessed", coverage="partial"
    )
    profile = validate(data)
    snapshot = profile.model_dump_json()
    summary = profile_summary(profile, public_only=True)
    assert summary["total"] == summary["addressed"] == 87
    assert summary["reviewed"] == 2
    assert summary["reviewed_complete"] == summary["reviewed_partial"] == 1
    assert summary["record_mapped"] == before["record_mapped"] + 1
    assert summary["review_not_assessed"] == before["review_not_assessed"] - 3
    assert summary["not_assessed"] == before["not_assessed"] - 4
    assert not summary["complete"]
    coverage = public_review_coverage([profile])
    assert coverage["cases_with_review"] == 1
    assert coverage["cases_complete"] == 0
    assert sum(v for k, v in coverage["fields"].items() if k != "total") == 87
    assert coverage["fields"]["not_assessed"] == summary["review_not_assessed"]
    assert profile.model_dump_json() == snapshot


def test_family_coverage_overrides_child_placeholder_coverage(make_profile):
    data = make_profile().model_dump(mode="json")
    data["families"]["evaluations"] = resolution(
        state="not_applicable", coverage="partial"
    )
    for key in CASE_KEYS:
        if family_for_key(key) == "evaluations":
            data["fields"][key] = {
                "state": "not_applicable",
                "review_state": "reviewed",
                "coverage": "complete",
                "family": "evaluations",
            }
    profile = validate(data)
    summary = profile_summary(profile, public_only=True)
    assert summary["reviewed"] == summary["reviewed_partial"] == 11
    assert summary["reviewed_complete"] == 0
    assert not summary["complete"]
    assert public_review_coverage([profile])["fields"]["reviewed_partial"] == 11


@pytest.mark.parametrize(
    "state",
    ["not_reported", "unresolved", "not_applicable", "withheld", "source_unavailable"],
)
def test_documented_absence_can_be_reviewed_without_becoming_a_value(
    make_profile, state
):
    data = make_profile().model_dump(mode="json")
    data["fields"]["systems[].model_name"] = resolution(state=state)
    profile = validate(data)
    summary = profile_summary(profile, public_only=True)
    assert summary["reviewed_complete"] == 1
    assert summary["by_state"][state] == 1
    assert public_review_coverage([profile])["cases_with_review"] == 1
    jsonschema.validate(public_profile(profile), public_profile_schema())


def test_internal_review_does_not_count_toward_public_coverage(make_profile):
    data = make_profile().model_dump(mode="json")
    data["fields"]["publication_terms"] = resolution()
    profile = validate(data)
    assert profile_summary(profile)["reviewed"] == 1
    assert profile_summary(profile, public_only=True)["reviewed"] == 0
    aggregate = public_review_coverage([profile])
    assert aggregate["fields_per_case"] == aggregate["fields"]["total"] == 87
    assert aggregate["cases_with_review"] == aggregate["cases_complete"] == 0


def test_complete_public_review_excludes_internal_work_but_rejects_partial_fields(
    make_profile,
):
    complete = fully_reviewed_public_profile(make_profile())
    assert profile_summary(complete, public_only=True)["complete"]
    assert not profile_summary(complete)["complete"]
    data = fully_reviewed_public_profile(make_profile("AIBD-0002")).model_dump(
        mode="json"
    )
    data["fields"]["title"]["coverage"] = "partial"
    partial = validate(data)
    aggregate = public_review_coverage(iter([complete, partial]))
    assert aggregate == {
        "case_count": 2,
        "cases_with_review": 2,
        "cases_complete": 1,
        "fields_per_case": 87,
        "fields": {
            "total": 174,
            "reviewed_complete": 173,
            "reviewed_partial": 1,
            "record_mapped": 0,
            "not_assessed": 0,
        },
        "reviewed_cases_fields": {
            "total": 174,
            "reviewed_complete": 173,
            "reviewed_partial": 1,
            "record_mapped": 0,
            "not_assessed": 0,
        },
    }


def test_reviewed_case_cohort_keeps_its_unreviewed_fields_in_the_denominator(
    make_profile,
):
    unreviewed = make_profile()
    data = make_profile("AIBD-0002").model_dump(mode="json")
    data["fields"]["systems[].model_name"] = resolution(coverage="partial")
    started = validate(data)
    aggregate = public_review_coverage([unreviewed, started])
    selected = aggregate["reviewed_cases_fields"]
    assert aggregate["case_count"] == 2
    assert aggregate["cases_with_review"] == 1
    assert aggregate["cases_complete"] == 0
    assert aggregate["fields"]["total"] == 174
    assert selected["total"] == 87
    assert selected["reviewed_complete"] == 0
    assert selected["reviewed_partial"] == 1
    assert selected["record_mapped"] > 0
    assert selected["not_assessed"] > 0
    assert sum(value for key, value in selected.items() if key != "total") == 87


def test_empty_coverage_and_duplicate_cases(make_profile):
    empty = public_review_coverage([])
    assert empty["case_count"] == empty["cases_with_review"] == 0
    assert empty["cases_complete"] == 0
    assert empty["fields_per_case"] == 87
    assert all(value == 0 for value in empty["fields"].values())
    assert all(value == 0 for value in empty["reviewed_cases_fields"].values())
    profile = make_profile()
    with pytest.raises(CoverageError, match="Duplicate case in review coverage"):
        public_review_coverage([profile, deepcopy(profile)])


def test_current_dataset_assigns_every_public_question():
    root = Path(__file__).resolve().parents[1]
    bundle = ProfileFile.model_validate_json(
        profile_store.read_text(root / "data/profiles.json")
    )
    coverage = public_assignment_coverage(bundle.profiles)
    assert coverage["case_count"] > 0
    assert coverage["assigned"] == coverage["total"]
    assert coverage["unassigned"] == 0
    assert coverage["cases_fully_assigned"] == coverage["case_count"]


def test_explicit_unknown_is_assigned_without_becoming_reviewed(make_profile):
    original = make_profile()
    before = public_assignment_coverage([original])
    original_review = public_review_coverage([original])
    data = original.model_dump(mode="json")
    data["fields"]["systems[].model_name"] = {
        "state": "unresolved",
        "reason": "The retained product name does not identify its underlying model.",
        "provenance": {
            "kind": "derivation",
            "basis": "The retained system metadata does not resolve model identity.",
            "record_fields": ["system", "model_version"],
            "follow_up": "Obtain the model identity from deployment documentation.",
        },
        "review_state": "not_assessed",
        "coverage": "partial",
    }
    assigned = validate(data)
    after = public_assignment_coverage([assigned])
    assert after["assigned"] == before["assigned"] + 1
    assert after["unassigned"] == before["unassigned"] - 1
    assert after["by_state"]["unresolved"] == 1
    assert public_review_coverage([assigned]) == original_review
    assert not profile_summary(assigned, public_only=True)["complete"]


def test_assignment_counts_effective_family_dispositions_and_excludes_internal_fields(
    make_profile,
):
    original = make_profile()
    before = public_assignment_coverage([original])
    data = original.model_dump(mode="json")
    data["families"]["evaluations"] = {
        "state": "unresolved",
        "reason": "The evaluation record and its scope remain unidentified.",
        "provenance": {
            "kind": "derivation",
            "basis": "No evaluation identifier is present in the retained data.",
        },
        "review_state": "not_assessed",
        "coverage": "partial",
        "record_ids": [],
    }
    for field in data["fields"].values():
        if field.get("family") == "evaluations":
            field["state"] = "unresolved"
    data["fields"]["editorial.review_state"] = resolution()
    assigned = validate(data)
    after = public_assignment_coverage([assigned])
    assert after["total"] == 87
    assert after["assigned"] == before["assigned"] + 11
    assert sum(after["by_state"].values()) == 87
    assert after["by_field"]["evaluations[].id"]["unresolved"] == 1
    assert "editorial.review_state" not in after["by_field"]
    assert profile_summary(assigned, public_only=True)["reviewed"] == 0
    assert public_assignment_coverage([])["total"] == 0
    with pytest.raises(CoverageError, match="Duplicate case in assignment coverage"):
        public_assignment_coverage([assigned, assigned])


def pending_evaluation(profile: CaseProfile, *, display: bool = False) -> CaseProfile:
    data = profile.model_dump(mode="json")
    data["families"]["evaluations"] = {
        "state": "unresolved",
        "reason": "An evaluation and its scope have not been established.",
        "provenance": {
            "kind": "curatorial",
            "basis": "This is a pending disposition, without new evidence review.",
            "follow_up": "Identify the evaluation and obtain its methods report.",
        },
        "review_state": "not_assessed",
        "coverage": "partial",
        "record_ids": [],
    }
    for key, field in data["fields"].items():
        if family_for_key(key) == "evaluations":
            field.update(
                state="unresolved", review_state="not_assessed", family="evaluations"
            )
    metric = data["fields"]["evaluations[].metric"]
    metric.update(
        reason="The retained account does not identify a measured endpoint.",
        provenance={
            "kind": "curatorial",
            "basis": "The endpoint remains unassigned, without a new source review.",
            "follow_up": "Obtain the endpoint definition, unit, and observation period.",
        },
    )
    if display:
        metric["display"] = {"answer": metric["reason"]}
    return validate(data)


@pytest.mark.parametrize("display", [False, True])
def test_pending_family_child_keeps_its_own_reason_and_follow_up(make_profile, display):
    profile = pending_evaluation(make_profile(), display=display)
    catalog = load_requirement_catalog(
        Path(__file__).resolve().parents[1] / "data/requirements.json"
    )
    original = profile.model_dump_json()
    child = profile.fields["evaluations[].metric"]
    rendered = {
        field["key"]: field
        for group in profile_groups(catalog, public_profile(profile))
        for field in group["fields"]
    }["evaluations[].metric"]
    assert rendered["answer"] == strip_process_text(child.reason)
    assert rendered["review"]["basis"] == child.provenance.basis
    assert rendered["review"]["follow_up"] == child.provenance.follow_up
    assert rendered["review"]["label"] == "Not reviewed"
    assert rendered["qualifications"] == [{"kind": "unresolved", "label": "Unresolved"}]
    assert not rendered["review"]["reviewed_on"]
    assert not rendered["source_refs"]
    assert public_review_coverage([profile])["cases_with_review"] == 0
    assert profile.model_dump_json() == original


@pytest.mark.parametrize("child_follow_up", [None, "Obtain the endpoint protocol."])
def test_coverage_export_keeps_pending_child_gaps_and_falls_back_to_family_follow_up(
    make_profile, tmp_path, child_follow_up
):
    catalog = load_requirement_catalog(
        Path(__file__).resolve().parents[1] / "data/requirements.json"
    )
    _, collections = migrate_snapshot([base()], catalog)
    data = pending_evaluation(make_profile()).model_dump(mode="json")
    data["fields"]["evaluations[].metric"]["provenance"]["follow_up"] = child_follow_up
    data["fields"]["systems[].model_name"] = resolution(state="withheld")
    data["fields"]["systems[].model_name"]["reason"] = "PRIVATE reason"
    data["fields"]["systems[].model_name"]["provenance"]["follow_up"] = "PRIVATE plan"
    profile = validate(data)
    write_exports(
        [Record.model_validate(base())],
        tmp_path,
        {profile.case_id: profile},
        catalog,
        collections,
    )
    path = tmp_path / "data/coverage.csv"
    with path.open(newline="") as stream:
        rows = {row["field"]: row for row in csv.DictReader(stream)}
    assert len(rows) == 87
    assert not set(rows) & INTERNAL_KEYS
    metric = rows["evaluations[].metric"]
    assert metric["assigned"] == "True"
    assert metric["state"] == "unresolved"
    assert metric["review_state"] == "not_assessed"
    assert metric["coverage"] == "partial"
    assert metric["reason"] == profile.fields["evaluations[].metric"].reason
    assert metric["evidence_needed"] == (
        child_follow_up or profile.families["evaluations"].provenance.follow_up
    )
    inherited = rows["evaluations[].design"]
    assert inherited["reason"] == profile.families["evaluations"].reason
    assert (
        inherited["evidence_needed"]
        == profile.families["evaluations"].provenance.follow_up
    )
    assert rows["systems[].model_name"]["state"] == "withheld"
    assert rows["systems[].model_name"]["reason"] == ""
    assert rows["systems[].model_name"]["evidence_needed"] == ""
    assert "PRIVATE" not in path.read_text()
