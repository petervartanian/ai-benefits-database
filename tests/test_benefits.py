from copy import deepcopy
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from aibd.benefits import BENEFIT_FIELD, Benefit, benefits_from_profile
from aibd.requirements import (
    CaseProfile,
    load_requirement_catalog,
    migrate_snapshot,
    public_profile,
)
from tests.test_models import base


def benefit(**overrides):
    return {
        "id": "AIBD-0001-benefit-recovery",
        "title": "Faster recovery",
        "statement": "Patients recovered in seven days rather than eight.",
        "benefit_type": "Improved Physical Health",
        "status": "reported",
        "beneficiaries": "Patients in the trial.",
        "source_refs": ["AIBD-0001-source-0001"],
        "ratings": [{"group": "personal", "depth": 2, "reason": "Faster recovery."}],
        "evidence_word": "studied",
        **overrides,
    }


@pytest.fixture
def profile():
    catalog = load_requirement_catalog(
        Path(__file__).resolve().parents[1] / "data/requirements.json"
    )
    bundle, _ = migrate_snapshot([base()], catalog)
    data = bundle.profiles[0].model_dump(mode="json")
    data["fields"][BENEFIT_FIELD] = {
        "state": "value_present",
        "value": {"kind": "structured", "data": {"benefits": [benefit()]}},
        "provenance": {
            "kind": "source_review",
            "basis": "The original study reports the recovery comparison.",
            "source_refs": ["AIBD-0001-source-0001"],
            "reviewed_on": "2026-10-25",
        },
        "review_state": "reviewed",
        "coverage": "complete",
    }
    return data


def validate(profile):
    return CaseProfile.model_validate_json(json.dumps(profile))


def items(profile):
    return profile["fields"][BENEFIT_FIELD]["value"]["data"]["benefits"]


def test_bundle_preserves_separate_results_and_assessments(profile):
    items(profile).append(
        benefit(
            id="AIBD-0001-benefit-capacity",
            title="More hospital capacity",
            statement="The hospital expects that shorter stays will free beds.",
            status="intended",
            beneficiaries="The hospital.",
            ratings=[
                {
                    "group": "organizational",
                    "depth": None,
                    "reason": "The amount of additional capacity is unassessed.",
                }
            ],
            evidence_word="claimed",
        )
    )
    before = deepcopy(profile)
    extracted = benefits_from_profile(validate(profile))
    assert len(extracted) == 2
    # Studied is an independent grade, so the shade is medium.
    assert extracted[0].confidence == "medium"
    assert extracted[0].ratings[0].depth == 2
    assert extracted[1].confidence == "low"
    assert extracted[1].ratings[0].depth is None
    assert profile == before
    exported = public_profile(validate(profile))
    assert items(exported)[0] == items(profile)[0]
    # The existing public cleaner omits nulls; an unassessed depth stays None
    # when the public bundle is read, rather than inheriting a record grade.
    assert benefits_from_profile(exported) == extracted


@pytest.mark.parametrize(
    "field,value,message",
    [
        ("id", "AIBD-0002-benefit-recovery", "another record"),
        ("id", "recovery", "String should match pattern"),
        ("source_refs", ["AIBD-0001-source-9999"], "unknown source reference"),
        ("source_refs", ["https://example.org/study"], "String should match pattern"),
        ("source_refs", [], "at least 1 item"),
        ("ratings", [], "at least 1 item"),
    ],
)
def test_profile_rejects_invalid_benefit_identity_or_evidence(
    profile, field, value, message
):
    items(profile)[0][field] = value
    with pytest.raises(ValidationError, match=message):
        validate(profile)


def test_profile_rejects_a_foreign_source_even_if_listed(profile):
    profile["source_ids"].append("AIBD-0002-source-0001")
    items(profile)[0]["source_refs"] = ["AIBD-0002-source-0001"]
    with pytest.raises(ValidationError, match="unknown source reference"):
        validate(profile)


def test_profile_rejects_duplicate_benefit_identifiers(profile):
    items(profile).append(deepcopy(items(profile)[0]))
    with pytest.raises(ValidationError, match="Duplicate benefit identifier"):
        validate(profile)


@pytest.mark.parametrize("field", ["ratings", "evidence_word"])
def test_assessment_must_be_explicit_even_when_record_assessment_exists(profile, field):
    items(profile)[0].pop(field)
    with pytest.raises(ValidationError, match="Field required"):
        validate(profile)


def test_duplicate_beneficiary_groups_are_not_separate_benefits():
    repeated = benefit()
    repeated["ratings"].append(deepcopy(repeated["ratings"][0]))
    with pytest.raises(
        ValidationError, match="each stakeholder group may be rated once"
    ):
        Benefit.model_validate(repeated)


def test_withheld_bundle_never_exposes_retained_private_items(profile):
    resolution = profile["fields"][BENEFIT_FIELD]
    resolution.update(state="withheld", reason="Consent to publication was withdrawn.")
    assert benefits_from_profile(profile) == []
    validated = validate(profile)
    assert benefits_from_profile(validated) == []
    exported = public_profile(validated)
    assert exported["fields"][BENEFIT_FIELD] == {"state": "withheld"}
    assert benefits_from_profile(exported) == []


@pytest.mark.parametrize("state", ["not_reported", "not_assessed", "unresolved"])
def test_absent_states_never_expose_retained_items(profile, state):
    profile["fields"][BENEFIT_FIELD]["state"] = state
    assert benefits_from_profile(profile) == []


def test_legacy_mappings_do_not_create_a_benefit_per_stakeholder(profile):
    profile["fields"][BENEFIT_FIELD]["value"] = {
        "kind": "record_fields",
        "fields": {
            "account": "People recovered sooner, and hospitals may have more capacity.",
            "benefit_type": "Improved Physical Health",
        },
    }
    assert benefits_from_profile(validate(profile)) == []


def test_old_structured_answers_and_missing_profiles_remain_compatible(profile):
    profile["fields"][BENEFIT_FIELD]["value"]["data"] = {
        "personal": "People recovered sooner.",
        "organizational": "The hospital may have more capacity.",
    }
    assert benefits_from_profile(validate(profile)) == []
    assert benefits_from_profile(None) == []
    assert benefits_from_profile({}) == []
