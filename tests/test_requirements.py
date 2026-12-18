from __future__ import annotations

from copy import deepcopy
import datetime as dt
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from aibd.models import Record
from aibd.monetary import MonetaryClaim
from aibd.field_views import profile_groups
from aibd.requirements import (
    CASE_KEYS,
    COLLECTION_KEYS,
    FAMILY_NAMES,
    INTERNAL_KEYS,
    CaseProfile,
    CoverageError,
    FamilyAssessment,
    Provenance,
    RequirementCatalog,
    Resolution,
    TextValue,
    assert_publication_safe,
    bind_monetary_profiles,
    canonical_fingerprint,
    load_collections,
    load_profiles,
    load_requirement_catalog,
    migrate_records,
    migrate_snapshot,
    profile_summary,
    public_catalog,
    public_collections,
    public_profile,
    public_profile_schema,
)
from scripts.migrate_requirements import migrate_files
from tests.test_models import base

DATA = Path(__file__).resolve().parents[1] / "data"


@pytest.fixture
def catalog():
    return load_requirement_catalog(DATA / "requirements.json")


@pytest.fixture
def migrated(catalog):
    return migrate_snapshot([base(unexpected=False)], catalog)


def validate_profile(data: dict) -> CaseProfile:
    return CaseProfile.model_validate_json(json.dumps(data))


def save_bundle(tmp_path, bundle, collections):
    path = tmp_path / "profiles.json"
    path.write_text(bundle.model_dump_json(), encoding="utf-8")
    (tmp_path / "collections.json").write_text(
        collections.model_dump_json(), encoding="utf-8"
    )
    return path


def test_catalog_is_exact_and_visibility_is_fixed(catalog):
    assert len(CASE_KEYS) == 96
    assert len(COLLECTION_KEYS) == 6
    assert len(INTERNAL_KEYS) == 9
    assert len(catalog.case_fields) == 96
    assert sum(catalog.conditional_families.values()) == 27
    data = catalog.model_dump(mode="json")
    for mutation in ("missing", "unknown", "visibility", "family", "availability"):
        broken = deepcopy(data)
        if mutation == "missing":
            broken["fields"].pop()
        elif mutation == "unknown":
            broken["fields"][0]["key"] = "not_a_field"
        elif mutation == "visibility":
            broken["fields"][0]["visibility"] = "internal"
        elif mutation == "family":
            broken["conditional_families"]["evaluations"] = 12
        else:
            broken["availability_states"]["unknown"] = "Unknown"
        with pytest.raises(ValidationError):
            RequirementCatalog.model_validate_json(json.dumps(broken))


def test_migration_addresses_every_definition_without_claiming_review(migrated):
    bundle, collections = migrated
    profile = bundle.profiles[0]
    summary = profile_summary(profile)
    assert summary["total"] == summary["addressed"] == 96
    assert summary["known"] > 0
    assert summary["not_assessed"] > 0
    assert summary["reviewed"] == 0
    assert not summary["complete"]
    assert summary["by_state"]["not_reported"] == 0
    assert profile.fields["systems[].model_name"].state == "not_assessed"
    assert profile.fields["systems[].provider"].state == "not_assessed"
    assert profile.fields["systems[].model_version"].state == "not_assessed"
    assert set(profile.families) == set(FAMILY_NAMES)
    assert all(not family.record_ids for family in profile.families.values())
    assert set(collections.collections[0].fields) == COLLECTION_KEYS
    assert profile.fields["evaluations[].metric"].family == "evaluations"


def test_original_false_authorship_ratings_and_brief_are_preserved(catalog):
    raw = base(unexpected=False, brief="Peter's original reading.")
    before = deepcopy(raw)
    bundle, _ = migrate_snapshot([raw], catalog)
    profile = bundle.profiles[0]
    assert raw == before
    mapped = profile.fields["outcomes[].unexpected"].value.fields
    assert mapped.unexpected is False
    assert (
        profile.fields["assessments[].depth"].value.fields.ratings
        == Record.model_validate(raw).ratings
    )
    assert (
        profile.fields["sources[].relationship"].value.fields.evidence[0].written_by
        == "independent"
    )
    assert profile.fields["brief"].state == "not_assessed"
    assert "Peter-authored" in profile.fields["brief"].reason


def test_original_unknowns_are_not_filled_and_money_is_not_invented(catalog):
    raw = base(
        unexpected=None,
        ratings=[{"group": "personal", "depth": None, "reason": "Unassessed."}],
    )
    raw["metric"] = "20 percent"
    bundle, _ = migrate_snapshot([raw], catalog)
    profile = bundle.profiles[0]
    assert profile.fields["outcomes[].unexpected"].state == "not_assessed"
    assert profile.fields["assessments[].depth"].state == "not_assessed"
    assert profile.families["evaluations"].state == "not_assessed"
    assert profile.families["monetary observations"].state == "not_assessed"
    raw["value"] = {
        "amount": "$10 million",
        "what": "Prize pool",
        "estimate": False,
        "quote": "The prize pool totals $10 million.",
    }
    bundle, _ = migrate_snapshot([raw], catalog)
    profile = bundle.profiles[0]
    assert profile.families["monetary observations"].record_ids == [
        "AIBD-0001-legacy-value"
    ]
    assert (
        profile.fields["economics[].amount"].value.fields.value.amount == "$10 million"
    )
    assert profile.fields["economics[].gross_net"].state == "not_assessed"
    assert profile.fields["economics[].recipient_payer"].state == "not_assessed"
    assert not profile_summary(profile)["complete"]


@pytest.mark.parametrize(
    "mutation",
    [
        "omit",
        "extra",
        "bad_state",
        "bad_family",
        "known_family_reference",
        "false_complete",
        "wrong_type",
        "wrong_mapping",
    ],
)
def test_bad_profile_contracts_are_rejected(migrated, mutation):
    bundle, _ = migrated
    data = bundle.profiles[0].model_dump(mode="json")
    if mutation == "omit":
        data["fields"].pop("title")
    elif mutation == "extra":
        data["fields"]["another_field"] = {"state": "not_assessed"}
    elif mutation == "bad_state":
        data["fields"]["title"]["state"] = "probably"
    elif mutation == "bad_family":
        data["fields"]["title"] = {"state": "not_assessed", "family": "evaluations"}
    elif mutation == "known_family_reference":
        data["fields"]["evaluations[].metric"] = {
            "state": "value_present",
            "family": "evaluations",
        }
    elif mutation == "false_complete":
        data["curation_complete"] = True
    elif mutation == "wrong_type":
        data["fields"]["title"]["value"]["fields"]["title"] = 123
    else:
        data["fields"]["title"]["value"]["fields"] = {"developer": "Someone"}
    with pytest.raises(ValidationError):
        validate_profile(data)


def test_reasoned_family_absence_covers_children_without_dummy_objects(migrated):
    bundle, _ = migrated
    data = bundle.profiles[0].model_dump(mode="json")
    data["families"]["evaluations"] = {
        "state": "not_applicable",
        "reason": "This case describes participation in an AI event.",
        "provenance": {
            "kind": "curatorial",
            "basis": "Reviewed the case type for evaluation applicability.",
        },
        "review_state": "reviewed",
        "coverage": "complete",
    }
    for key in CASE_KEYS:
        if key.startswith("evaluations[]"):
            data["fields"][key] = {
                "state": "not_applicable",
                "family": "evaluations",
                "review_state": "reviewed",
                "coverage": "complete",
            }
    profile = validate_profile(data)
    assert profile_summary(profile)["reviewed"] == 11
    assert not profile.families["evaluations"].record_ids
    assert (
        profile_summary(profile)["not_assessed"]
        < profile_summary(bundle.profiles[0])["not_assessed"]
    )


def test_not_reported_requires_actual_source_review_and_unavailable_requires_attempt():
    base_resolution = {
        "state": "not_reported",
        "reason": "The reviewed source does not name the model.",
        "provenance": {
            "kind": "legacy_record",
            "basis": "Not present in the old field.",
        },
        "review_state": "reviewed",
        "coverage": "complete",
    }
    with pytest.raises(ValidationError, match="actual review date"):
        Resolution.model_validate(base_resolution)
    base_resolution["provenance"] = {
        "kind": "source_review",
        "basis": "Read the linked report.",
        "source_refs": ["https://example.org/report"],
        "reviewed_on": "2026-10-23",
    }
    assert (
        Resolution.model_validate_json(json.dumps(base_resolution)).state
        == "not_reported"
    )
    base_resolution["state"] = "source_unavailable"
    with pytest.raises(ValidationError, match="access attempt"):
        Resolution.model_validate_json(json.dumps(base_resolution))
    base_resolution["provenance"].update(
        attempted_on="2026-10-23", follow_up="Check the archived report."
    )
    assert (
        Resolution.model_validate_json(json.dumps(base_resolution)).state
        == "source_unavailable"
    )


def test_loader_detects_stale_case_missing_collection_and_missing_case(
    tmp_path, catalog, migrated
):
    bundle, collections = migrated
    path = save_bundle(tmp_path, bundle, collections)
    assert set(load_profiles(path, [base(unexpected=False)], catalog)) == {"AIBD-0001"}
    with pytest.raises(CoverageError, match="Stale case profile"):
        load_profiles(path, [base(unexpected=False, title="Changed")], catalog)
    with pytest.raises(CoverageError, match="every case ID"):
        load_profiles(path, [], catalog)
    collections.collections.clear()
    (tmp_path / "collections.json").write_text(collections.model_dump_json())
    with pytest.raises(CoverageError, match="Missing collection profile"):
        load_profiles(path, [base(unexpected=False)], catalog)


def test_public_output_has_91_definitions_and_no_withheld_nested_content(migrated):
    bundle, collections = migrated
    data = bundle.profiles[0].model_dump(mode="json")
    withheld = {
        "state": "withheld",
        "value": {"kind": "text", "text": "SECRET_PAYLOAD"},
        "provenance": {"kind": "curatorial", "basis": "SECRET_PROVENANCE"},
        "reason": "SECRET_REASON",
        "review_state": "reviewed",
        "coverage": "complete",
    }
    data["fields"]["systems[].model_name"] = deepcopy(withheld)
    for key in INTERNAL_KEYS:
        data["fields"][key] = deepcopy(withheld)
    data["fields"]["assessments[].display_confidence"]["value"] = {
        "kind": "structured",
        "data": {
            "nested": [
                deepcopy(withheld),
                {"visibility": "internal", "text": "SECRET_NESTED"},
            ],
            "visible": "Allowed",
        },
    }
    profile = validate_profile(data)
    public = public_profile(profile)
    text = json.dumps(public)
    assert len(public["fields"]) == public["summary"]["total"] == 87
    assert profile_summary(profile)["total"] == 96
    assert public["fields"]["systems[].model_name"] == {"state": "withheld"}
    assert "SECRET" not in text
    assert "Allowed" in text
    assert not set(public["fields"]) & INTERNAL_KEYS
    assert "curation_complete" not in public
    collection_data = collections.model_dump(mode="json")
    collection_data["collections"][0]["fields"]["collections[].scope"] = withheld
    from aibd.requirements import CollectionsFile

    public_collection = public_collections(
        CollectionsFile.model_validate_json(json.dumps(collection_data))
    )
    assert "SECRET" not in json.dumps(public_collection)


def test_public_catalog_schema_and_collection_exports_match_public_shapes(
    catalog, migrated
):
    public = public_catalog(catalog)
    assert len(public["fields"]) == 93
    assert all(f["visibility"] == "public" for f in public["fields"])
    schema = public_profile_schema()
    assert len(schema["properties"]["fields"]["required"]) == 87
    assert set(schema["properties"]["fields"]["required"]) == CASE_KEYS - INTERNAL_KEYS
    assert not INTERNAL_KEYS & set(schema["properties"]["fields"]["properties"])
    assert "curation_complete" not in schema["properties"]
    assert len(public_collections(migrated[1])["collections"][0]["fields"]) == 6


def test_migration_is_deterministic_and_fixture_helper_is_explicit(catalog):
    one = base()
    two = base(id="AIBD-0002")
    first = migrate_snapshot([two, one], catalog)
    second = migrate_snapshot([one, two], catalog)
    assert first[0].model_dump_json() == second[0].model_dump_json()
    assert first[1].model_dump_json() == second[1].model_dump_json()
    assert set(migrate_records([Record.model_validate(one)], catalog)) == {"AIBD-0001"}
    with pytest.raises(CoverageError, match="duplicate"):
        migrate_snapshot([one, one], catalog)


def test_file_migration_preserves_inputs_and_future_review(tmp_path, catalog):
    raw_path = tmp_path / "records.json"
    raw_path.write_text(json.dumps([base()]), encoding="utf-8")
    original = raw_path.read_bytes()
    profiles_path = tmp_path / "profiles.json"
    collections_path = tmp_path / "collections.json"
    args = (raw_path, DATA / "requirements.json", profiles_path, collections_path)
    assert migrate_files(*args)["created"] is True
    first_bytes = profiles_path.read_bytes(), collections_path.read_bytes()
    assert migrate_files(*args)["created"] is False
    assert first_bytes == (profiles_path.read_bytes(), collections_path.read_bytes())
    data = json.loads(profiles_path.read_text())
    data["profiles"][0]["fields"]["systems[].provider"] = {
        "state": "unresolved",
        "reason": "Two sources disagree.",
        "provenance": {
            "kind": "curatorial",
            "basis": "An editor recorded this open issue.",
        },
    }
    profiles_path.write_text(json.dumps(data), encoding="utf-8")
    reviewed_bytes = profiles_path.read_bytes()
    migrate_files(*args)
    assert profiles_path.read_bytes() == reviewed_bytes
    assert raw_path.read_bytes() == original
    raw_path.write_text(json.dumps([base(title="Changed")]))
    with pytest.raises(CoverageError, match="Stale case profile"):
        migrate_files(*args)
    assert profiles_path.read_bytes() == reviewed_bytes


def test_saved_production_profiles_cover_all_cases_and_collections():
    catalog = load_requirement_catalog(DATA / "requirements.json")
    raw = json.loads((DATA / "records.json").read_text())
    profiles = load_profiles(DATA / "profiles.json", raw, catalog)
    assert set(profiles) == {r["id"] for r in raw}
    assert len(profiles) == len(raw)
    for case in raw:
        profile = profiles[case["id"]]
        assert profile.source_fingerprint == canonical_fingerprint(case)
        assert len(profile.fields) == 96
        assert len(public_profile(profile)["fields"]) == 87
    collections = load_collections(DATA / "collections.json", catalog)
    assert collections.collections


def test_children_cannot_bypass_unassessed_family(migrated):
    data = migrated[0].profiles[0].model_dump(mode="json")
    data["fields"]["evaluations[].design"] = {
        "state": "not_applicable",
        "reason": "No design applies.",
        "review_state": "reviewed",
        "coverage": "complete",
        "provenance": {"kind": "curatorial", "basis": "Editorial assessment."},
    }
    with pytest.raises(ValidationError, match="Unpopulated family"):
        validate_profile(data)


def test_monetary_bindings_are_deterministic_links_not_fresh_assessments(migrated):
    original = migrated[0].profiles[0]
    profiles = {original.case_id: original}
    claims = [
        SimpleNamespace(
            id="DIV-0001", case_id=original.case_id, case_link_status="matched"
        ),
        SimpleNamespace(
            id="DIV-0002", case_id=original.case_id, case_link_status="unresolved"
        ),
    ]
    bound = bind_monetary_profiles(profiles, claims)
    family = bound[original.case_id].families["monetary observations"]
    assert family.record_ids == ["DIV-0001"]
    assert family.review_state == "record_mapped"
    assert profile_summary(bound[original.case_id])["reviewed"] == 0
    assert bound[original.case_id].fields["economics[].amount"].state == "not_assessed"
    assert original.families["monetary observations"].state == "not_assessed"
    again = bind_monetary_profiles(bound, claims)
    assert (
        again[original.case_id].model_dump_json()
        == bound[original.case_id].model_dump_json()
    )
    claims[0].case_id = "AIBD-9999"
    with pytest.raises(CoverageError, match="Unknown case"):
        bind_monetary_profiles(profiles, claims)


@pytest.fixture
def monetary_claim(migrated):
    return MonetaryClaim.model_validate(
        {
            "id": "DIV-0001",
            "case_id": migrated[0].profiles[0].case_id,
            "title": "Recovered funds",
            "summary": "The agency reported that it recovered the funds.",
            "monetary_role": "outcome_amount_claim",
            "amount": {
                "source_text": "US$100",
                "value": "100",
                "qualifier": "at_least",
                "currency": "USD",
                "currency_basis": "explicit",
                "price_basis": "2024 prices.",
            },
            "financial_type": "recovered_funds",
            "amount_basis": "incremental_change",
            "period": "2024",
            "unit": "The agency's recoveries for the year.",
            "beneficiary": "The agency",
            "payer": "The original recipient",
            "realization": "reported_recovery",
            "accounting_boundary": "Gross recoveries. Operating costs are not deducted.",
            "comparator": "Recoveries without the tool were not measured.",
            "ai_attribution": "The tool identified payments for investigation.",
            "ai_attribution_status": "ai_component_supported",
            "net_benefit_established": False,
            "sources": [
                {
                    "url": "https://example.org/original-report",
                    "title": "The agency's report",
                    "quote": "The agency recovered at least US$100.",
                    "date": "2025-01-01",
                    "primary": True,
                    "written_by": "deployer",
                    "reviewed_at": "2026-10-25",
                    "review_method": "full_text",
                    "locator": "Table 2",
                }
            ],
            "limitations": ["Operating costs were not reported."],
            "overlap_flags": [],
            "curation_status": "curated",
            "source_review_status": "primary_source_checked",
            "case_link_status": "matched",
            "review_note": "The original report supplies the recovery amount.",
            "reviewed_on": "2026-10-25",
        }
    )


def test_monetary_binding_answers_known_questions_without_inventing_costs(
    catalog, migrated, monetary_claim
):
    original = migrated[0].profiles[0]
    bound = bind_monetary_profiles({original.case_id: original}, [monetary_claim])[
        original.case_id
    ]
    rendered = {
        field["key"]: field
        for group in profile_groups(catalog, bound.model_dump(mode="json"))
        for field in group["fields"]
    }
    assert rendered["economics[].amount"]["answer"] == "≥ US$100."
    assert rendered["economics[].currency_price_basis"]["answer"] == (
        "USD, stated in the source. 2024 prices."
    )
    assert rendered["economics[].period_unit"]["answer"] == (
        "2024. The agency's recoveries for the year."
    )
    assert rendered["economics[].realization"]["answer"] == "Reported recovery."
    assert rendered["economics[].recipient_payer"]["answer"] == (
        "Recipient: The agency. Payer: The original recipient."
    )
    assert rendered["economics[].gross_net"]["answer"] == (
        "Gross recoveries. Operating costs are not deducted."
    )
    for key in ("economics[].amount", "economics[].counterfactual"):
        resolution = bound.fields[key]
        assert resolution.review_state == "record_mapped"
        assert resolution.coverage == "partial"
        assert resolution.provenance.source_refs == [
            "https://example.org/original-report"
        ]
        statement = resolution.value.data["monetary_statements"][0]
        assert statement["source_review_status"] == "primary_source_checked"
        assert statement["net_benefit_established"] is False
        assert statement["observations"][0]["sources"][0]["locator"] == "Table 2"
        assert rendered[key]["editor_note"] == ""
    for key in (
        "economics[].costs[]",
        "economics[].return_payback",
        "economics[].valuation_method",
    ):
        assert bound.fields[key].state == "not_assessed"
    assert original.families["monetary observations"].state == "not_assessed"
    assert profile_summary(bound)["reviewed"] == 0


def test_monetary_binding_preserves_partial_child_and_existing_answers(
    migrated, monetary_claim
):
    original = migrated[0].profiles[0]
    data = original.model_dump(mode="json")
    data["fields"]["economics[].period_unit"]["display"] = {
        "answer": "The period remains under investigation."
    }
    partial = validate_profile(data)
    bound = bind_monetary_profiles({partial.case_id: partial}, [monetary_claim])[
        partial.case_id
    ]
    period = bound.fields["economics[].period_unit"]
    assert period.display.answer == "The period remains under investigation."
    assert period.state == "not_assessed"
    assert period.family is None
    data = bound.model_dump(mode="json")
    data["fields"]["economics[].amount"]["review_state"] = "reviewed"
    data["fields"]["economics[].amount"]["display"] = {
        "answer": "A separately reviewed amount."
    }
    data["fields"]["economics[].currency_price_basis"] = {
        "state": "withheld",
        "reason": "Private information.",
        "provenance": {"kind": "curatorial", "basis": "Privacy decision."},
    }
    preserved = validate_profile(data)
    again = bind_monetary_profiles({preserved.case_id: preserved}, [monetary_claim])[
        preserved.case_id
    ]
    for key in (
        "economics[].amount",
        "economics[].currency_price_basis",
        "economics[].period_unit",
        "economics[].recipient_payer",
    ):
        assert again.fields[key] == preserved.fields[key]
    data = preserved.model_dump(mode="json")
    data["families"]["monetary observations"]["review_state"] = "reviewed"
    reviewed = validate_profile(data)
    assert (
        bind_monetary_profiles({reviewed.case_id: reviewed}, [monetary_claim])[
            reviewed.case_id
        ]
        == reviewed
    )


def test_monetary_binding_preserves_withheld_families(migrated, monetary_claim):
    data = migrated[0].profiles[0].model_dump(mode="json")
    data["families"]["monetary observations"] = {
        "state": "withheld",
        "reason": "Private information.",
        "provenance": {"kind": "curatorial", "basis": "Privacy decision."},
    }
    for key in data["fields"]:
        if key.startswith("economics[]"):
            data["fields"][key] = {
                "state": "withheld",
                "family": "monetary observations",
            }
    original = validate_profile(data)
    assert (
        bind_monetary_profiles({original.case_id: original}, [monetary_claim])[
            original.case_id
        ]
        == original
    )


def test_withheld_monetary_child_cannot_leak_through_other_mapped_fields(
    migrated, monetary_claim
):
    data = migrated[0].profiles[0].model_dump(mode="json")
    data["families"]["monetary observations"] = {
        "state": "value_present",
        "value": {
            "kind": "identifiers",
            "identifiers": ["private-observation"],
            "role": "A monetary observation with a withheld amount.",
        },
        "record_ids": ["private-observation"],
        "provenance": {"kind": "curatorial", "basis": "Existing observation."},
        "review_state": "record_mapped",
    }
    for key, resolution in data["fields"].items():
        if key.startswith("economics[]"):
            resolution.pop("family", None)
    data["fields"]["economics[].amount"] = {
        "state": "withheld",
        "reason": "The amount is private.",
        "provenance": {"kind": "curatorial", "basis": "Privacy decision."},
    }
    data["fields"]["economics[].recipient_payer"]["display"] = {
        "answer": "The recipient has not been publicly identified."
    }
    original = validate_profile(data)
    bound = bind_monetary_profiles({original.case_id: original}, [monetary_claim])[
        original.case_id
    ]
    assert bound == original
    serialized = json.dumps(public_profile(bound))
    assert "US$100" not in serialized
    assert "monetary_statements" not in serialized


def test_monetary_binding_retains_legacy_observation_identity(catalog, monetary_claim):
    raw = base(
        value={
            "amount": "$10 million",
            "what": "A separate award",
            "estimate": False,
            "quote": "The award totals $10 million.",
        }
    )
    original = migrate_snapshot([raw], catalog)[0].profiles[0]
    bound = bind_monetary_profiles({original.case_id: original}, [monetary_claim])[
        original.case_id
    ]
    assert bound.families["monetary observations"].record_ids == [
        "AIBD-0001-legacy-value",
        "DIV-0001",
    ]
    assert bound.fields["economics[].amount"] == original.fields["economics[].amount"]


def test_monetary_binding_enriches_only_the_legacy_observation_that_was_audited(
    catalog, monetary_claim
):
    legacy_value = {
        "amount": "$100",
        "what": "Funds recovered by the agency",
        "who": "The agency",
        "estimate": False,
        "quote": "The agency recovered $100.",
        "url": "https://example.org/original-report",
    }
    original = migrate_snapshot([base(value=legacy_value)], catalog)[0].profiles[0]
    data = monetary_claim.model_dump(mode="json")
    data["amount"]["qualifier"] = "exact"
    data["legacy_audit"] = {"value": legacy_value}
    data["additional_amounts"] = [
        {
            "id": "eur-equivalent",
            "amount": {
                **data["amount"],
                "source_text": "EUR90",
                "value": "90",
                "currency": "EUR",
            },
            "relationship": "source_equivalent",
            "equivalent_to": "primary",
            "equivalence_note": "Both denominations describe the same recovery.",
            "period": data["period"],
            "unit": data["unit"],
            "realization": data["realization"],
            "accounting_boundary": data["accounting_boundary"],
            "sources": data["sources"],
            "source_review_status": "primary_source_checked",
            "review_note": "The report provides its own currency equivalent.",
        }
    ]
    claim = MonetaryClaim.model_validate(data)
    bound = bind_monetary_profiles({original.case_id: original}, [claim])[
        original.case_id
    ]
    amount = bound.fields["economics[].amount"].value.data
    assert amount["answer"] == (
        "$100 (source equivalent: EUR90). "
        "Both denominations describe the same recovery."
    )
    recipient = bound.fields["economics[].recipient_payer"].value.data
    assert (
        recipient["answer"] == "Recipient: The agency. Payer: The original recipient."
    )
    for key in ("economics[].amount", "economics[].recipient_payer"):
        assert bound.fields[key].value.data["original_resolution"] == (
            original.fields[key].model_dump(mode="json", exclude_none=True)
        )
        assert bound.fields[key].review_state == "record_mapped"
    assert (
        bind_monetary_profiles({bound.case_id: bound}, [claim])[bound.case_id] == bound
    )
    for modification in ("different observation", "reviewed", "explicit display"):
        changed = original.model_dump(mode="json")
        field = changed["fields"]["economics[].recipient_payer"]
        if modification == "different observation":
            field["value"]["fields"]["value"]["quote"] = "Another year's recoveries."
        elif modification == "reviewed":
            field["review_state"] = "reviewed"
        else:
            field["display"] = {"answer": "A curated description of the recipients."}
        preserved = validate_profile(changed)
        result = bind_monetary_profiles({preserved.case_id: preserved}, [claim])[
            preserved.case_id
        ]
        assert (
            result.fields["economics[].recipient_payer"]
            == preserved.fields["economics[].recipient_payer"]
        )

    for primary_change in (
        {"value": "200", "source_text": "US$200"},
        {"qualifier": "at_least"},
    ):
        corrected = claim.model_dump(mode="json")
        corrected["amount"].update(primary_change)
        changed_claim = MonetaryClaim.model_validate(corrected)
        result = bind_monetary_profiles({original.case_id: original}, [changed_claim])[
            original.case_id
        ]
        assert (
            result.fields["economics[].amount"] == original.fields["economics[].amount"]
        )


@pytest.mark.parametrize("kind", ["context", "unreviewed", "unmatched"])
def test_monetary_binding_does_not_promote_ineligible_statements(
    migrated, monetary_claim, kind
):
    original = migrated[0].profiles[0]
    data = monetary_claim.model_dump(mode="json")
    if kind == "context":
        data.update(
            monetary_role="reference_or_input_amount",
            financial_type="reference_amount",
            amount_basis="reference",
            curation_status="context_only",
            source_review_status="context_only",
            realization="context",
        )
    else:
        data.update(curation_status="awaiting_review")
        if kind == "unreviewed":
            data["source_review_status"] = "awaiting_review"
        else:
            data["case_link_status"] = "unresolved"
    candidate = MonetaryClaim.model_validate(data)
    bound = bind_monetary_profiles({original.case_id: original}, [candidate])[
        original.case_id
    ]
    assert all(
        resolution.state == "not_assessed"
        for key, resolution in bound.fields.items()
        if key.startswith("economics[]")
    )


def test_monetary_binding_keeps_claims_and_currency_equivalents_separate(
    migrated, monetary_claim
):
    original = migrated[0].profiles[0]
    data = monetary_claim.model_dump(mode="json")
    additional = {
        "id": "later-period",
        "amount": {
            "source_text": "EUR50",
            "value": "50",
            "qualifier": "approximately",
            "currency": "EUR",
            "currency_basis": "explicit",
            "price_basis": "2025 prices.",
        },
        "relationship": "separate",
        "period": "2025",
        "unit": "The agency's recoveries for the year.",
        "realization": "reported_recovery",
        "accounting_boundary": "Gross recoveries for the later year.",
        "sources": data["sources"],
        "source_review_status": "primary_source_checked",
        "review_note": "The later amount has its own source review.",
    }
    equivalent = deepcopy(additional)
    equivalent.update(
        id="pound-equivalent",
        relationship="source_equivalent",
        equivalent_to="later-period",
        equivalence_note="The source gives both denominations for the same recovery.",
    )
    equivalent["amount"].update(source_text="GBP40", value="40", currency="GBP")
    data["additional_amounts"] = [additional, equivalent]
    first = MonetaryClaim.model_validate(data)
    data = monetary_claim.model_dump(mode="json")
    data.update(
        id="DIV-0002",
        title="Prize awarded",
        monetary_role="recipient_transfer",
        financial_type="recipient_transfer",
        amount_basis="transfer",
        realization="awarded",
        accounting_boundary="The award is a transfer, not an additional social gain.",
    )
    data["amount"].update(source_text="US$200", value="200", qualifier="exact")
    second = MonetaryClaim.model_validate(data)
    bound = bind_monetary_profiles({original.case_id: original}, [second, first])[
        original.case_id
    ]
    amounts = bound.fields["economics[].amount"].value.data
    assert "Recovered funds: ≥ US$100." in amounts["answer"]
    assert "~EUR50 (source equivalent: ~GBP40)" in amounts["answer"]
    assert "Prize awarded: US$200." in amounts["answer"]
    assert "350" not in amounts["answer"]
    observations = amounts["monetary_statements"][0]["observations"]
    assert observations[2]["equivalent_to"] == "later-period"
    assert observations[2]["relationship"] == "source_equivalent"
    periods = bound.fields["economics[].period_unit"].value.data["answer"]
    assert "≥ US$100: 2024." in periods
    assert "~EUR50: 2025." in periods
    assert "~GBP40: 2025." not in periods
    assert (
        "Transfers and awards"
        in bound.fields["economics[].measure_type"].value.data["answer"]
    )
    assert (
        "not an additional social gain"
        in bound.fields["economics[].gross_net"].value.data["answer"]
    )
    again = bind_monetary_profiles({bound.case_id: bound}, [first, second])[
        bound.case_id
    ]
    assert again.model_dump_json() == bound.model_dump_json()


@pytest.mark.parametrize(
    "field",
    [
        "title",
        "id",
        "sources[].id",
        "assessments[].display_confidence",
        "brief",
        "outcomes[].unexpected",
    ],
)
def test_publication_cannot_bypass_withholding_through_original_fields(catalog, field):
    raw = base(unexpected=False, brief="PRIVATE_ORIGINAL_BRIEF")
    profile = migrate_records([raw], catalog)[raw["id"]]
    data = profile.model_dump(mode="json")
    data["fields"][field] = {
        "state": "withheld",
        "value": {"kind": "text", "text": "PRIVATE_VALUE"},
        "reason": "PRIVATE_REASON",
        "provenance": {"kind": "curatorial", "basis": "PRIVATE_BASIS"},
    }
    profile = validate_profile(data)
    with pytest.raises(CoverageError, match="Publication blocked") as exc:
        assert_publication_safe([raw], {raw["id"]: profile})
    assert raw["id"] in str(exc.value)
    assert field in str(exc.value)
    assert "PRIVATE" not in str(exc.value)


def test_publication_guard_handles_monetary_family_and_absent_original_values(catalog):
    raw = base(
        value={
            "amount": "$50",
            "what": "An award",
            "estimate": False,
            "quote": "The award was $50.",
        }
    )
    profile = migrate_records([raw], catalog)[raw["id"]]
    data = profile.model_dump(mode="json")
    data["families"]["monetary observations"] = {
        "state": "withheld",
        "reason": "Private monetary details.",
        "provenance": {"kind": "curatorial", "basis": "Editorial restriction."},
    }
    for key in CASE_KEYS:
        if key.startswith("economics[]"):
            data["fields"][key] = {
                "state": "withheld",
                "family": "monetary observations",
            }
    with pytest.raises(CoverageError, match="monetary observations -> value"):
        assert_publication_safe([raw], {raw["id"]: validate_profile(data)})
    raw = base()
    data = migrate_records([raw], catalog)[raw["id"]].model_dump(mode="json")
    hidden = {
        "state": "withheld",
        "reason": "Private.",
        "provenance": {"kind": "curatorial", "basis": "Editorial restriction."},
    }
    data["fields"]["systems[].model_version"] = hidden
    data["fields"]["publication_terms"] = hidden
    assert_publication_safe([raw], {raw["id"]: validate_profile(data)})
