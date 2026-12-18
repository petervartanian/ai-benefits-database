from aibd import profile_store
from copy import deepcopy
import json
from pathlib import Path

import pytest

from aibd.field_views import profile_groups
from aibd.requirements import CASE_KEYS, INTERNAL_KEYS, load_requirement_catalog

DATA = Path(__file__).resolve().parents[1] / "data"


@pytest.fixture
def catalog():
    return load_requirement_catalog(DATA / "requirements.json")


@pytest.fixture
def profile():
    profiles = profile_store.read_bundle(DATA / "profiles.json")["profiles"]
    result = deepcopy(next(p for p in profiles if p["case_id"] == "AIBD-0001"))
    # Keep fallback tests independent of continuing curation of the sample case.
    result["families"]["evaluations"] = {
        "state": "not_assessed",
        "review_state": "not_assessed",
        "coverage": "partial",
    }
    for key in result["fields"]:
        if key.startswith("evaluations[]"):
            result["fields"][key] = {
                "family": "evaluations",
                "state": "not_assessed",
                "review_state": "not_assessed",
                "coverage": "partial",
            }
    for key in (
        "systems[].provider",
        "systems[].model_name",
        "systems[].component_role",
        "systems[].inputs_outputs",
        "systems[].deployment_configuration",
        "human_oversight",
        "evaluations[].metric",
        "evaluations[].comparator",
        "evaluations[].effect",
        "assessments[].status_basis",
        "claims[].proposition",
        "brief",
    ):
        result["fields"][key] = {
            "state": "not_assessed",
            "review_state": "not_assessed",
            "coverage": "partial",
        }
    result["fields"]["systems[].model_version"] = mapped(
        {"model_version": "A legacy description of the installed system."}
    )
    return result


def fields(catalog, profile, record=None):
    return {
        field["key"]: field
        for group in profile_groups(catalog, profile, record)
        for field in group["fields"]
    }


def mapped(value):
    return {
        "state": "value_present",
        "value": {"kind": "record_fields", "fields": value},
        "review_state": "record_mapped",
        "coverage": "partial",
    }


def test_public_fields_remain_complete_and_unmodified(catalog, profile):
    original = deepcopy(profile)
    groups = profile_groups(catalog, profile)
    rendered = {field["key"]: field for group in groups for field in group["fields"]}
    assert set(rendered) == CASE_KEYS - INTERNAL_KEYS
    assert len(rendered) == 87
    assert all(isinstance(field["answer"], str) for field in rendered.values())
    assert all(isinstance(field["editor_note"], str) for field in rendered.values())
    assert [group["display_name"] for group in groups] == [
        "AI system",
        "Benefits",
        "Measurement",
        "Money",
        "Setting",
        "Follow-up",
        "Evidence",
        "Grades",
        "The entry",
        "References",
    ]
    assert rendered["systems[].model_name"]["display_label"] == "Model"
    assert (
        rendered["systems[].model_version"]["display_label"] == "Reported configuration"
    )
    assert profile == original


def test_bookkeeping_does_not_hide_existing_measurements_or_promote_review(
    catalog, profile
):
    reason = (
        "The structured profile does not identify an established evaluations record "
        "for this case. Applicability of measured outcome remains unresolved."
    )
    profile["families"]["evaluations"] = {
        "state": "unresolved",
        "review_state": "not_assessed",
        "coverage": "partial",
        "reason": reason,
    }
    for key in ("evaluations[].metric", "evaluations[].effect", "evaluations[].design"):
        profile["fields"][key] = {
            "state": "unresolved",
            "family": "evaluations",
            "review_state": "not_assessed",
            "reason": reason,
            "display": {"answer": reason},
        }
    original = deepcopy(profile)
    rendered = fields(catalog, profile, {"metric": "65% accuracy versus 40–58%."})
    assert rendered["evaluations[].metric"]["answer"] == "65% accuracy versus 40–58%."
    assert rendered["evaluations[].effect"]["reading"]
    assert (
        rendered["evaluations[].design"]["answer"]
        == "The design of the study is unclear."
    )
    assert not rendered["evaluations[].design"]["reading"]
    assert rendered["evaluations[].metric"]["review_status"]["label"] == "Not reviewed"
    assert rendered["evaluations[].metric"]["qualifications"] == [
        {"kind": "unresolved", "label": "Unresolved"}
    ]
    assert profile == original


def test_generated_assignments_become_specific_uncertainty_without_losing_a_caveat(
    catalog, profile
):
    profile["fields"]["outcomes[].beneficiaries"] = {
        "state": "unresolved",
        "review_state": "not_assessed",
        "display": {
            "answer": "The record has personal assessments, but the actual beneficiaries have not been separately extracted into this field. Their identities need confirmation."
        },
    }
    profile["fields"]["claims[].missingness"] = {
        "state": "unresolved",
        "review_state": "reviewed",
        "display": {
            "answer": "The retained material lacks the original comparison table."
        },
    }
    rendered = fields(catalog, profile)
    assert (
        rendered["outcomes[].beneficiaries"]["answer"]
        == "The beneficiaries are not established."
    )
    assert not rendered["outcomes[].beneficiaries"]["reading"]
    assert (
        rendered["claims[].missingness"]["answer"]
        == "The material on record lacks the original comparison table."
    )
    assert rendered["claims[].missingness"]["reading"]


def test_reviewed_display_keeps_note_and_original_state(catalog, profile):
    resolution = profile["fields"]["systems[].model_version"]
    resolution.update(
        state="not_reported",
        review_state="reviewed",
        reason="No source identifies the release.",
        display={
            "answer": "January 2020 configuration",
            "editor_note": "The exact proprietary release was not disclosed.",
        },
    )
    rendered = fields(catalog, profile)["systems[].model_version"]
    assert rendered["answer"] == "January 2020 configuration"
    assert rendered["editor_note"] == "The exact proprietary release was not disclosed."
    assert rendered["status_label"] == "Not reported"
    assert rendered["resolution"] == resolution


def test_withheld_never_uses_display_or_reason(catalog, profile):
    profile["fields"]["systems[].model_name"] = {
        "state": "withheld",
        "reason": "SECRET reason",
        "display": {"answer": "SECRET display", "editor_note": "SECRET note"},
    }
    rendered = fields(catalog, profile)["systems[].model_name"]
    assert rendered["answer"] == "Withheld"
    assert not rendered["editor_note"]
    assert "SECRET" not in rendered["explanation"]
    assert rendered["review"] is None


def test_displayed_answer_does_not_upgrade_unassessed_review(catalog, profile):
    key = "systems[].provider"
    original = deepcopy(profile["fields"][key])
    rendered = fields(catalog, profile, {"developer": "Example developer"})[key]
    assert rendered["answer"] == "Example developer"
    assert rendered["review"]["label"] == "Not reviewed"
    assert "remains marked as not assessed" in rendered["review"]["explanation"]
    assert not rendered["review"]["reviewed_on"]
    assert profile["fields"][key] == original


def test_review_method_and_coverage_are_separate_from_a_recorded_value(
    catalog, profile
):
    key = "systems[].product_name"
    profile["fields"][key] = {
        "state": "value_present",
        "review_state": "reviewed",
        "coverage": "partial",
        "value": {"kind": "text", "text": "Health"},
        "provenance": {
            "kind": "curatorial",
            "basis": "The category follows the stated beneficiary outcome.",
            "reviewed_on": "2026-10-27",
        },
    }
    rendered = fields(catalog, profile)[key]
    assert rendered["answer"] == "Health"
    assert rendered["review"]["label"] == "Partly reviewed"
    assert rendered["review"]["method"] == "Editorial judgment"
    assert rendered["review"]["reviewed_on"] == "October 27, 2026"
    profile["fields"][key]["coverage"] = "complete"
    assert fields(catalog, profile)[key]["review"]["label"] == "Fully reviewed"


def test_reviewed_absence_remains_distinct_from_a_known_answer(catalog, profile):
    key = "systems[].model_version"
    profile["source_ids"] = ["S1"]
    profile["fields"][key] = {
        "state": "not_reported",
        "review_state": "reviewed",
        "coverage": "complete",
        "reason": "The report does not identify a release.",
        "provenance": {
            "kind": "source_review",
            "basis": "The methods section identifies the application only.",
            "reviewed_on": "2026-10-27",
            "source_refs": ["S1"],
        },
    }
    rendered = fields(catalog, profile)[key]
    assert rendered["answer"] == "The report does not identify a release."
    assert rendered["review"]["label"] == "Fully reviewed"
    assert rendered["qualifications"] == [
        {"kind": "not_reported", "label": "Not reported"}
    ]
    assert rendered["review"]["method"] == "Source review"
    assert rendered["review"]["source_refs"] == ["S1"]


def test_family_review_explains_its_scope_without_using_child_provenance(
    catalog, profile
):
    key = "evaluations[].design"
    profile["families"]["evaluations"] = {
        "state": "not_applicable",
        "review_state": "reviewed",
        "coverage": "complete",
        "reason": "This submission describes a proposed application without a study.",
        "provenance": {
            "kind": "source_review",
            "basis": "The submission proposes an application and reports no evaluation.",
        },
    }
    rendered = fields(catalog, profile)[key]
    assert rendered["review"]["label"] == "Fully reviewed"
    assert rendered["review"]["scope"] == (
        "This status follows the disposition of related evaluations."
    )
    assert rendered["review"]["basis"] == (
        "The submission proposes an application and reports no evaluation."
    )
    profile["families"]["evaluations"]["state"] = "withheld"
    assert fields(catalog, profile)[key]["review"] is None


def test_unavailable_source_details_describe_attempts_not_verification(
    catalog, profile
):
    key = "sources[].access_version"
    profile["source_ids"] = ["S1"]
    profile["fields"][key] = {
        "state": "source_unavailable",
        "review_state": "reviewed",
        "coverage": "partial",
        "reason": "The original report could not be opened.",
        "provenance": {
            "kind": "source_review",
            "basis": "The report requires an institutional subscription.",
            "attempted_on": "2026-10-27",
            "follow_up": "Check the author's repository for an accessible version.",
            "source_refs": [
                "S1",
                "S1",
                "https://example.org/report",
                "javascript:alert(1)",
                "unknown-source",
            ],
        },
    }
    review = fields(catalog, profile)[key]["review"]
    assert review["label"] == "Partly reviewed"
    assert fields(catalog, profile)[key]["qualifications"] == [
        {"kind": "source_unavailable", "label": "Source unavailable"}
    ]
    assert review["attempted_on"] == "October 27, 2026"
    assert not review["reviewed_on"]
    assert review["source_refs"] == ["S1"]
    assert review["external_sources"] == [
        {"url": "https://example.org/report", "title": "example.org"}
    ]
    assert "author's repository" in review["follow_up"]


def test_url_only_review_and_ai_assistance_remain_visible(catalog, profile):
    key = "assessments[].assessor_date"
    profile["fields"][key] = {
        "state": "value_present",
        "review_state": "reviewed",
        "coverage": "complete",
        "value": {
            "kind": "structured",
            "data": {"assessor": "AIBD, source review"},
        },
        "display": {"answer": "AIBD, October 25, 2026."},
        "provenance": {
            "kind": "curatorial",
            "basis": "The review used the original report.",
            "source_refs": ["https://example.org/report"],
        },
    }
    rendered = fields(catalog, profile)[key]
    assert rendered["answer"] == "AIBD, October 25, 2026."
    assert rendered["review"]["assessor"] == "AIBD, source review"
    assert rendered["review"]["external_sources"] == [
        {"url": "https://example.org/report", "title": "example.org"}
    ]
    profile["fields"][key]["state"] = "withheld"
    assert fields(catalog, profile)[key]["review"] is None


def test_source_review_notes_do_not_promote_a_pending_field(catalog, profile):
    key = "outcomes[].claim"
    profile["fields"][key] = {
        **mapped({"account": "The source describes a reported improvement."}),
        "provenance": {
            "kind": "source_review",
            "basis": "The summary was corrected while the broader review remains open.",
            "reviewed_on": "2026-10-27",
            "source_refs": ["https://example.org/original-report"],
        },
    }
    review = fields(catalog, profile)[key]["review"]
    assert review["label"] == "Awaiting review"
    assert review["method"] == "Source review"
    assert review["reviewed_on"] == "October 27, 2026"
    assert review["external_sources"] == [
        {"url": "https://example.org/original-report", "title": "example.org"}
    ]


def test_details_show_retained_answers_and_name_withheld_fields_only(catalog, profile):
    from jinja2 import Environment, FileSystemLoader

    from aibd.record_view import details

    profile["fields"]["systems[].model_name"] = {
        "state": "withheld",
        "provenance": {"kind": "source_review", "basis": "SECRET review"},
        "display": {"answer": "SECRET answer"},
    }
    groups = profile_groups(catalog, profile, {"developer": "Example developer"})
    env = Environment(
        loader=FileSystemLoader(DATA.parent / "aibd/templates"), autoescape=True
    )
    env.filters["field_answer_html"] = lambda text, key: text
    env.filters["home_text_html"] = lambda text: text
    html = env.get_template("_record_details.html").render(
        record_view={"details": details(groups, set())}, record_sources=[]
    )
    assert "Withheld from the published benefit" not in html
    assert "SECRET" not in html


def test_legacy_fallback_uses_short_values_without_claiming_review(catalog, profile):
    profile["fields"]["summary"] = mapped(
        {"summary": "The short account.", "account": "LONG ACCOUNT"}
    )
    profile["fields"]["outcomes[].claim"] = mapped(
        {"account": "LONG ACCOUNT", "benefit_type": "Health"}
    )
    profile["fields"]["workflow"] = mapped(
        {
            "account": "LONG ACCOUNT",
            "replication": {"produced_by": ["A clinician reviewed the result."]},
        }
    )
    rendered = fields(catalog, profile)
    assert rendered["summary"]["answer"] == "The short account."
    assert rendered["outcomes[].claim"]["answer"] == "The short account."
    assert rendered["workflow"]["answer"] == "A clinician reviewed the result."
    assert rendered["summary"]["status_label"] == "Awaiting review"
    assert all("LONG ACCOUNT" not in field["answer"] for field in rendered.values())
    rendered = fields(catalog, profile, {"metric": "Recovery in seven days."})
    assert rendered["outcomes[].claim"]["answer"] == "Recovery in seven days."


def test_ai_relationship_describes_the_route_not_the_event_category(catalog, profile):
    statement = (
        "The software detected an obstruction. Staff reviewed the alert before "
        "closing the road; the report does not isolate the effect of the alert."
    )
    resolution = mapped(
        {
            "category": "harm prevented",
            "ai_role": {"status": "unassessed", "statement": statement},
        }
    )
    profile["fields"]["ai_relationship"] = resolution
    original = deepcopy(resolution)
    rendered = fields(catalog, profile)["ai_relationship"]
    assert rendered["display_label"] == "Relation to AI"
    assert rendered["answer"] == statement
    assert rendered["resolution"] == original
    assert rendered["status_label"] == "Awaiting review"
    assert profile["fields"]["ai_relationship"] == original

    resolution["value"]["fields"].pop("ai_role")
    assert fields(catalog, profile)["ai_relationship"]["answer"] == "Not assessed"


@pytest.mark.parametrize("state", ["value_present", "unresolved", "withheld"])
def test_ai_relationship_preserves_curated_and_withheld_answers(
    catalog, profile, state
):
    profile["fields"]["ai_relationship"] = {
        **mapped({"category": "program"}),
        "state": state,
        "review_state": "reviewed",
        "display": {
            "answer": "Residents learned about AI through a public panel.",
            "editor_note": "No use of an AI system is described.",
        },
    }
    rendered = fields(catalog, profile)["ai_relationship"]
    assert rendered["answer"] == (
        "Withheld"
        if state == "withheld"
        else "Residents learned about AI through a public panel."
    )
    assert rendered["editor_note"] == (
        "" if state == "withheld" else "No use of an AI system is described."
    )


@pytest.mark.parametrize(
    "value,expected", [(True, "No"), (False, "Yes"), (None, "Not assessed")]
)
def test_expected_benefit_requires_an_explicit_boolean(
    catalog, profile, value, expected
):
    profile["fields"]["outcomes[].unexpected"] = mapped(
        {"unexpected": value, "purpose": "Detect obstacles."}
    )
    rendered = fields(catalog, profile)["outcomes[].unexpected"]
    assert rendered["answer"] == expected


def test_a_purpose_alone_does_not_establish_that_a_benefit_was_expected(
    catalog, profile
):
    profile["fields"]["outcomes[].unexpected"] = mapped(
        {"purpose": "Detect obstacles."}
    )
    assert fields(catalog, profile)["outcomes[].unexpected"]["answer"] == "Not assessed"


def test_citation_and_relationship_fields_do_not_repeat_source_text(catalog, profile):
    evidence = [
        {"written_by": "makers", "title": "LONG TITLE", "quote": "LONG QUOTE"},
        {"written_by": "independent", "title": "OTHER LONG TITLE"},
        {"written_by": "makers", "citation": "LONG CITATION"},
    ]
    profile["source_ids"] = ["S1", "S2", "S3"]
    profile["fields"]["sources[].citation_locator"] = mapped({"evidence": evidence})
    profile["fields"]["sources[].relationship"] = mapped({"evidence": evidence})
    rendered = fields(catalog, profile)
    assert (
        rendered["sources[].citation_locator"]["answer"] == "Numbered references below."
    )
    assert rendered["sources[].relationship"]["answer"] == "Developer, Independent"


def test_evaluator_role_does_not_establish_a_declared_interest(catalog, profile):
    profile["fields"]["sources[].relationship"] = mapped(
        {"evidence": [{"written_by": "evaluator"}]}
    )
    assert fields(catalog, profile)["sources[].relationship"]["answer"] == "Evaluator"


def test_rating_fields_select_depth_group_and_reason_separately(catalog, profile):
    ratings = [
        {"group": "personal", "depth": 5, "reason": "Fewer people died."},
        {"group": "organizational", "depth": 2, "reason": "Care improved."},
    ]
    for key in (
        "assessments[].depth",
        "assessments[].rationale",
        "outcomes[].stakeholder_group",
    ):
        profile["fields"][key] = mapped({"ratings": ratings})
    rendered = fields(catalog, profile)
    assert rendered["assessments[].depth"]["answer"] == "People: 5. Organizations: 2."
    assert (
        rendered["outcomes[].stakeholder_group"]["answer"] == "People. Organizations."
    )
    assert (
        rendered["assessments[].rationale"]["answer"]
        == "People: Fewer people died. Organizations: Care improved."
    )


def test_mixed_depths_keep_each_unassessed_grade_explicit(catalog, profile):
    profile["fields"]["assessments[].depth"] = mapped(
        {
            "ratings": [
                {"group": "personal", "depth": 3},
                {"group": "organizational", "depth": None},
                {"group": "societal"},
            ]
        }
    )
    assert fields(catalog, profile)["assessments[].depth"]["answer"] == (
        "People: 3. Organizations: Not assessed. Society: Not assessed."
    )


def test_dates_respect_precision_and_do_not_print_revision_history(catalog, profile):
    profile["fields"]["record_dates"] = mapped(
        {
            "date_observed": "2021-01-01",
            "date_precision": "year",
            "revisions": [{"date": "2026-10-25", "change": "LONG EDIT HISTORY"}],
        }
    )
    rendered = fields(catalog, profile)["record_dates"]["answer"]
    assert rendered == "Basis of the date not assessed: 2021. Updated: October 25, 2026."
    assert "LONG EDIT HISTORY" not in rendered


def test_dates_do_not_infer_an_observed_event_or_day_precision(catalog, profile):
    profile["fields"]["record_dates"] = mapped({"date_observed": "2021-01-01"})
    assert fields(catalog, profile)["record_dates"]["answer"] == (
        "Basis of the date not assessed: 2021 (precision unassessed)."
    )
    rendered = fields(
        catalog,
        profile,
        {"date_basis": "source publication", "date_precision": "month"},
    )
    assert rendered["record_dates"]["answer"] == "Source published: January 2021."


@pytest.mark.parametrize(
    "basis,precision,expected",
    [
        ("source information", "month", "Source information as of: January 2021."),
        ("source publication", "year", "Source published: 2021."),
        ("source access", "day", "Source checked: January 1, 2021."),
        (
            "unassessed",
            "unassessed",
            "Basis of the date not assessed: 2021 (precision unassessed).",
        ),
    ],
)
def test_date_basis_and_unknown_precision_remain_explicit(
    catalog, profile, basis, precision, expected
):
    profile["fields"]["record_dates"] = mapped(
        {
            "date_observed": "2021-01-01",
            "date_basis": basis,
            "date_precision": precision,
        }
    )
    assert fields(catalog, profile)["record_dates"]["answer"] == expected


def test_family_absence_and_unhandled_structure_do_not_invent_answers(catalog, profile):
    profile["fields"]["evaluations[].effect"] = {"family": "evaluations"}
    profile["families"]["evaluations"] = {
        "state": "not_reported",
        "reason": "The report supplies no comparison.",
        "review_state": "reviewed",
        "coverage": "complete",
    }
    profile["fields"]["systems[].inputs_outputs"] = {
        "state": "value_present",
        "value": {
            "kind": "structured",
            "data": {"unknown_structure": {"secretly_ambiguous": [42, 57]}},
        },
        "review_state": "record_mapped",
        "coverage": "partial",
    }
    rendered = fields(catalog, profile)
    assert rendered["evaluations[].effect"]["answer"] == "Not reported"
    assert (
        sum(
            field["answer"] == "The report supplies no comparison."
            for field in rendered.values()
        )
        == 1
    )
    assert rendered["evaluations[].effect"]["resolution"]["reason"] == (
        "The report supplies no comparison."
    )
    assert rendered["systems[].inputs_outputs"]["answer"] == "Awaiting review"
    assert "secretly_ambiguous" not in rendered["systems[].inputs_outputs"]["answer"]


def test_inferred_provider_carries_its_existing_qualification(catalog, profile):
    profile["fields"]["systems[].provider"] = {
        "state": "value_present",
        "review_state": "reviewed",
        "coverage": "complete",
        "value": {
            "kind": "structured",
            "data": {
                "provider": "Viz.ai",
                "attribution": "inferred",
                "basis": "The interview does not explicitly link this patient to the product.",
            },
        },
    }
    rendered = fields(catalog, profile)["systems[].provider"]
    assert rendered["answer"] == "Viz.ai"
    assert (
        rendered["editor_note"]
        == "The interview does not explicitly link this patient to the product."
    )


def test_release_wording_keeps_its_qualification_without_a_workflow_note(
    catalog, profile
):
    profile["fields"]["systems[].model_version"] = mapped(
        {"model_version": "A watch model, rather than a documented classifier release"}
    )
    profile["fields"]["replication.attempts[]"] = mapped(
        {
            "replication": {
                "echoes": [
                    {
                        "setting": "A long account of a later deployment",
                        "outcome": "recurred",
                    },
                    {
                        "setting": "A long account with no confirmed result",
                        "outcome": "unknown",
                    },
                ]
            }
        }
    )
    rendered = fields(catalog, profile)
    assert rendered["systems[].model_version"]["answer"] == (
        "A watch model, rather than a documented classifier release"
    )
    assert rendered["systems[].model_version"]["editor_note"] == ""
    assert (
        rendered["systems[].model_version"]["display_label"] == "Reported configuration"
    )
    assert (
        rendered["systems[].model_version"]["resolution"]["review_state"]
        == "record_mapped"
    )
    assert (
        rendered["replication.attempts[]"]["answer"]
        == "Tried again in 2 places. It recurred in 1. In 1 the outcome is unknown."
    )


def test_source_identifier_range_does_not_claim_visible_citation_count(
    catalog, profile
):
    profile["fields"]["sources[].id"] = {
        "state": "value_present",
        "review_state": "record_mapped",
        "value": {
            "kind": "identifiers",
            "identifiers": [
                "AIBD-0001-source-0001",
                "AIBD-0001-source-0002",
                "AIBD-0001-source-0003",
            ],
        },
    }
    assert (
        fields(catalog, profile)["sources[].id"]["answer"]
        == "AIBD-0001-source-0001–0003"
    )
    profile["fields"]["sources[].id"]["value"]["identifiers"].pop(1)
    assert (
        fields(catalog, profile)["sources[].id"]["answer"]
        == "AIBD-0001-source-0001, AIBD-0001-source-0003"
    )


def test_existing_comparison_survives_unassessed_evaluation_fields(catalog, profile):
    original = deepcopy(profile)
    record = {
        "comparator": {
            "against": "Schools using the existing algebra curriculum",
            "before": "50th percentile",
            "after": "58th percentile",
            "basis": "measured",
            "quote": "A long quotation that should not be repeated.",
        },
        "metric": "0.20 standard deviations",
    }
    rendered = fields(catalog, profile, record)
    assert (
        rendered["evaluations[].comparator"]["answer"]
        == "Schools using the existing algebra curriculum"
    )
    assert (
        rendered["evaluations[].effect"]["answer"]
        == "Reference: 50th percentile. Result: 58th percentile."
    )
    for key in ("evaluations[].comparator", "evaluations[].effect"):
        assert rendered[key]["editor_note"] == ""
        assert rendered[key]["resolution"]["state"] == "not_assessed"
    assert profile == original


def test_existing_measurement_preserves_assumptions_and_explicit_absence(
    catalog, profile
):
    record = {
        "metric": "Recovery in seven days",
        "comparator": {"against": "No automatic alert", "basis": "assumed"},
    }
    rendered = fields(catalog, profile, record)
    assert rendered["evaluations[].effect"]["answer"] == "Recovery in seven days"
    assert rendered["evaluations[].comparator"]["answer"] == (
        "Assumed alternative: No automatic alert"
    )
    assert rendered["evaluations[].comparator"]["editor_note"] == ""
    assert rendered["evaluations[].effect"]["editor_note"] == ""
    for state in ("not_reported", "unresolved", "withheld", "not_applicable"):
        profile["fields"]["evaluations[].effect"] = {
            "state": state,
            "reason": "The reviewed evidence does not establish this result.",
        }
        rendered = fields(catalog, profile, record)
        assert (
            "Recovery in seven days" not in rendered["evaluations[].effect"]["answer"]
        )


def test_reviewed_measurement_display_precedes_original_record(catalog, profile):
    profile["fields"]["evaluations[].effect"] = {
        "state": "value_present",
        "review_state": "reviewed",
        "value": {"kind": "text", "text": "Full reviewed result"},
        "display": {
            "answer": "Reviewed result",
            "editor_note": "Reviewed limitation.",
        },
    }
    rendered = fields(catalog, profile, {"metric": "Earlier result"})
    assert rendered["evaluations[].effect"]["answer"] == "Reviewed result"
    assert rendered["evaluations[].effect"]["editor_note"] == "Reviewed limitation."


def test_source_limitations_stay_visible_without_duplicate_notes(catalog, profile):
    shared = "The patient’s identity is inferred."
    for key, data in (
        (
            "sources[].upstream_sources",
            {"limitations": [shared, "The treatment chronology is disputed."]},
        ),
        (
            "sources[].access_version",
            {
                "reviewed_on": "2026-10-25",
                "limitations": [shared, "The original logs were unavailable."],
            },
        ),
    ):
        profile["fields"][key] = {
            "state": "value_present",
            "review_state": "reviewed",
            "value": {"kind": "structured", "data": data},
        }
    rendered = fields(catalog, profile)
    assert (
        rendered["sources[].upstream_sources"]["answer"]
        == "The sources are listed below. The treatment chronology is disputed."
    )
    assert rendered["sources[].access_version"]["answer"] == (
        "The sources were checked on October 25, 2026. "
        "The patient’s identity is inferred. The original logs were unavailable."
    )
    assert rendered["sources[].upstream_sources"]["editor_note"] == ""
    assert rendered["sources[].access_version"]["editor_note"] == ""
    profile["fields"]["sources[].access_version"]["display"] = {
        "answer": (
            "The patient may be the person described in the interview. "
            "The original logs were unavailable."
        ),
        "editor_note": "A separate qualification.",
    }
    rendered = fields(catalog, profile)
    assert shared not in rendered["sources[].upstream_sources"]["answer"]
    assert (
        "The treatment chronology is disputed."
        in rendered["sources[].upstream_sources"]["answer"]
    )
    assert (
        rendered["sources[].access_version"]["editor_note"]
        == "A separate qualification."
    )
    # An inaccessible public answer cannot absorb another field's limitation.
    profile["fields"]["sources[].access_version"]["state"] = "withheld"
    rendered = fields(catalog, profile)
    assert shared in rendered["sources[].upstream_sources"]["answer"]
    assert rendered["sources[].access_version"]["answer"] == "Withheld"


def test_shared_uncertainty_is_stated_once_without_changing_field_resolutions(
    catalog, profile
):
    reason = "The operator named the product but did not identify its model or release."
    for key in ("systems[].model_name", "systems[].model_version"):
        profile["fields"][key] = {
            "state": "not_reported",
            "review_state": "reviewed",
            "reason": reason,
        }
    original = deepcopy(profile)
    rendered = fields(catalog, profile)
    assert rendered["systems[].model_name"]["answer"] == reason
    assert rendered["systems[].model_version"]["answer"] == "Not reported"
    for key in ("systems[].model_name", "systems[].model_version"):
        assert rendered[key]["editor_note"] == ""
        assert rendered[key]["resolution"]["reason"] == reason
    assert profile == original


def test_estimate_is_part_of_the_amount_not_an_editorial_note(catalog, profile):
    profile["fields"]["economics[].amount"] = mapped(
        {"value": {"amount": "US$49 million", "estimate": True}}
    )
    rendered = fields(catalog, profile)["economics[].amount"]
    assert rendered["answer"] == "Estimate: US$49 million"
    assert rendered["editor_note"] == ""


def test_not_applicable_explanation_is_an_answer_not_a_note(catalog, profile):
    profile["fields"]["economics[].return_payback"] = {
        "state": "not_applicable",
        "reason": "The study values a health benefit without calculating a financial return.",
    }
    rendered = fields(catalog, profile)["economics[].return_payback"]
    assert rendered["answer"] == (
        "The study values a health benefit without calculating a financial return."
    )
    assert rendered["editor_note"] == ""
    assert rendered["resolution"]["state"] == "not_applicable"


def test_assumed_comparison_keeps_one_visible_qualification(catalog, profile):
    record = {
        "comparator": {
            "against": "Treatment without automated screening",
            "before": "Ten hours",
            "after": "Four hours",
            "basis": "assumed",
        },
    }
    rendered = fields(catalog, profile, record)
    assert rendered["evaluations[].comparator"]["answer"] == (
        "Assumed alternative: Treatment without automated screening"
    )
    assert rendered["evaluations[].comparator"]["editor_note"] == ""
    assert rendered["evaluations[].effect"]["answer"] == (
        "Assumed comparison. Reference: Ten hours. Result: Four hours."
    )
    assert rendered["evaluations[].effect"]["editor_note"] == ""
    assert rendered["evaluations[].effect"]["resolution"]["state"] == "not_assessed"


def test_existing_developer_does_not_imply_a_model_provider(catalog, profile):
    original = deepcopy(profile)
    rendered = fields(catalog, profile, {"developer": "Application Company"})
    provider = rendered["systems[].provider"]
    assert provider["answer"] == "Application Company"
    assert provider["display_label"] == "Developer of the application"
    assert provider["editor_note"] == ""
    assert provider["resolution"]["state"] == "not_assessed"
    assert rendered["systems[].model_name"]["answer"] == "Not assessed"
    assert profile == original


def test_persisted_developer_is_distinguished_from_the_model_provider(catalog, profile):
    profile["fields"]["systems[].provider"] = {
        "state": "value_present",
        "review_state": "record_mapped",
        "coverage": "partial",
        "value": {
            "kind": "structured",
            "data": {"application_developer": "Application Company"},
        },
    }
    original = deepcopy(profile)
    provider = fields(catalog, profile)["systems[].provider"]
    assert provider["answer"] == "Application Company"
    assert provider["display_label"] == "Developer of the application"
    assert provider["status_label"] == "Awaiting review"
    profile["fields"]["systems[].provider"]["value"]["data"][
        "provider"
    ] = "Model Company"
    provider = fields(catalog, profile)["systems[].provider"]
    assert provider["answer"] == "Model Company"
    assert provider["display_label"] == "Provider"
    del profile["fields"]["systems[].provider"]["value"]["data"]["provider"]
    assert profile == original


def test_persisted_metrics_and_status_have_the_same_public_answers(catalog, profile):
    profile["fields"]["evaluations[].metric"] = mapped({"metric": "12 alerts"})
    profile["fields"]["assessments[].status_basis"] = mapped(
        {"benefit_status": "intended"}
    )
    profile["fields"]["brief"] = mapped({"brief": "A published brief.[1]"})
    original = deepcopy(profile)
    rendered = fields(catalog, profile)
    assert rendered["evaluations[].metric"]["answer"] == "12 alerts"
    assert rendered["assessments[].status_basis"]["answer"] == "Intended benefit"
    assert rendered["brief"]["answer"] == "A published brief.[1]"
    assert profile == original


@pytest.mark.parametrize(
    "state", ["withheld", "not_reported", "unresolved", "not_applicable"]
)
def test_existing_developer_never_overrides_a_reviewed_absence(catalog, profile, state):
    profile["fields"]["systems[].provider"] = {
        "state": state,
        "reason": "The underlying provider is not disclosed.",
    }
    provider = fields(catalog, profile, {"developer": "Application Company"})[
        "systems[].provider"
    ]
    assert "Application Company" not in provider["answer"]
    assert provider["display_label"] == "Provider"
    assert provider["editor_note"] == ""


def test_withheld_participants_are_not_copied_to_provider(catalog, profile):
    profile["fields"]["actors[]"] = {"state": "withheld"}
    provider = fields(catalog, profile, {"developer": "SECRET Company"})[
        "systems[].provider"
    ]
    assert provider["answer"] == "Not assessed"
    assert provider["display_label"] == "Provider"


def test_known_system_details_answer_only_their_corresponding_questions(
    catalog, profile
):
    profile["fields"]["systems[].model_name"] = {
        "state": "value_present",
        "review_state": "reviewed",
        "value": {
            "kind": "structured",
            "data": {
                "named_component": "ExampleClassifier",
                "component_role": "The classifier detects objects in images.",
                "scope": "This is a component of the application, not a release name.",
            },
        },
    }
    profile["fields"]["systems[].deployment_configuration"] = {
        "state": "value_present",
        "review_state": "reviewed",
        "value": {
            "kind": "structured",
            "data": {
                "hardware": {"model": "Device 3"},
                "software": {"product": "Example app"},
                "inputs": "Camera images",
                "outputs": "Alerts",
                "human_action": "The operator reviewed the alerts.",
                "qualification": "The source does not identify the installed release.",
            },
        },
    }
    original = deepcopy(profile)
    rendered = fields(catalog, profile)
    assert rendered["systems[].model_name"]["answer"] == (
        "ExampleClassifier. This is a component of the application, not a release name."
    )
    assert rendered["systems[].model_name"]["editor_note"] == ""
    assert rendered["systems[].component_role"]["answer"] == (
        "The classifier detects objects in images."
    )
    assert rendered["systems[].inputs_outputs"]["answer"] == (
        "Inputs: Camera images. Outputs: Alerts."
    )
    assert rendered["human_oversight"]["answer"] == "The operator reviewed the alerts."
    configuration = rendered["systems[].deployment_configuration"]
    assert "Example app." in configuration["answer"]
    assert (
        "The source does not identify the installed release." in configuration["answer"]
    )
    assert configuration["editor_note"] == ""
    for key in (
        "systems[].component_role",
        "systems[].inputs_outputs",
        "human_oversight",
    ):
        assert rendered[key]["resolution"]["state"] == "not_assessed"
    assert profile == original


def test_withheld_configuration_never_supplies_fallback_answers(catalog, profile):
    profile["fields"]["systems[].deployment_configuration"] = {
        "state": "withheld",
        "value": {
            "kind": "structured",
            "data": {"inputs": "SECRET input", "human_action": "SECRET operator"},
        },
    }
    rendered = fields(catalog, profile)
    for key in ("systems[].inputs_outputs", "human_oversight"):
        assert rendered[key]["answer"] == "Not assessed"


def test_published_measure_status_and_brief_survive_without_new_assessment(
    catalog, profile
):
    record = {
        "metric": "12 people received alerts.",
        "benefit_status": "intended",
        "brief": "The published brief retains its qualifications.[1]",
        "brief_notes": "INTERNAL drafting notes",
        "summary": "A summary does not establish a separate claim-to-source mapping.",
    }
    original = deepcopy(profile)
    rendered = fields(catalog, profile, record)
    assert rendered["evaluations[].metric"]["answer"] == record["metric"]
    assert rendered["assessments[].status_basis"]["answer"] == "Intended benefit"
    assert rendered["brief"]["answer"] == record["brief"]
    assert rendered["claims[].proposition"]["answer"] == "Not assessed"
    assert all("INTERNAL" not in field["answer"] for field in rendered.values())
    assert profile == original


def test_location_scope_is_an_answer_and_explicit_inference_keeps_its_note(
    catalog, profile
):
    profile["fields"]["places[]"] = {
        "state": "value_present",
        "value": {
            "kind": "structured",
            "data": {
                "location": "Austria",
                "location_label": "Research location",
                "location_note": "The instruments supplied data from the United States.",
                "developer_country": "Italy",
                "developer_jurisdiction_inferred": True,
                "developer_note": "Italy is inferred from the authors’ affiliations.",
            },
        },
    }
    rendered = fields(catalog, profile)["places[]"]
    assert rendered["answer"] == (
        "Research location: Austria. Developer: Italy. "
        "The instruments supplied data from the United States."
    )
    assert (
        rendered["editor_note"] == "Italy is inferred from the authors’ affiliations."
    )


def test_partial_family_child_display_survives_without_upgrading_the_family(
    catalog, profile
):
    profile["fields"]["evaluations[].metric"] = {
        "family": "evaluations",
        "display": {
            "answer": "The source reports 12 alerts.",
            "editor_note": "The total includes three alerts inferred from the log.",
        },
        "provenance": {
            "kind": "legacy_mapping",
            "basis": "The existing metric supplies this partial answer.",
        },
    }
    profile["families"]["evaluations"] = {
        "state": "not_assessed",
        "review_state": "not_assessed",
        "coverage": "partial",
    }
    original = deepcopy(profile)
    rendered = fields(catalog, profile)["evaluations[].metric"]
    assert rendered["answer"] == "The source reports 12 alerts."
    assert rendered["editor_note"] == (
        "The total includes three alerts inferred from the log."
    )
    assert rendered["status_label"] == "Not assessed"
    assert rendered["resolution"] == profile["families"]["evaluations"]
    assert profile == original


def test_withheld_family_does_not_expose_a_child_display(catalog, profile):
    profile["fields"]["evaluations[].metric"] = {
        "family": "evaluations",
        "display": {"answer": "SECRET count", "editor_note": "SECRET method"},
    }
    profile["families"]["evaluations"] = {
        "state": "withheld",
        "reason": "SECRET reason",
    }
    original = deepcopy(profile)
    rendered = fields(catalog, profile)["evaluations[].metric"]
    assert rendered["answer"] == "Withheld"
    assert rendered["editor_note"] == ""
    assert "SECRET" not in rendered["explanation"]
    assert profile == original


def test_field_source_links_require_a_review_and_ignore_invalid_refs(catalog, profile):
    key = "systems[].model_name"
    resolution = {
        "state": "value_present",
        "review_state": "reviewed",
        "coverage": "partial",
        "value": {"kind": "text", "text": "Named model"},
        "provenance": {
            "kind": "source_review",
            "reviewed_on": "2026-10-25",
            "source_refs": ["S2", "S2", "missing", "S1"],
        },
    }
    profile["source_ids"] = ["S1", "S2"]
    profile["fields"][key] = resolution
    assert fields(catalog, profile)[key]["source_refs"] == ["S2", "S1"]
    resolution["review_state"] = "record_mapped"
    assert fields(catalog, profile)[key]["source_refs"] == []
    resolution["review_state"] = "reviewed"
    resolution["state"] = "withheld"
    assert fields(catalog, profile)[key]["source_refs"] == []


def test_partial_child_display_does_not_borrow_a_familys_source_review(
    catalog, profile
):
    key = "evaluations[].design"
    profile["source_ids"] = ["S1", "S2"]
    profile["families"]["evaluations"] = {
        "state": "unresolved",
        "review_state": "reviewed",
        "coverage": "partial",
        "reason": "The wider evaluation remains unresolved.",
        "provenance": {
            "kind": "source_review",
            "reviewed_on": "2026-10-25",
            "source_refs": ["S1"],
        },
    }
    child = profile["fields"][key]
    child["display"] = {"answer": "The developer describes a pilot."}
    assert fields(catalog, profile)[key]["source_refs"] == []
    child.update(
        review_state="reviewed",
        provenance={
            "kind": "source_review",
            "reviewed_on": "2026-10-25",
            "source_refs": ["S2"],
        },
    )
    assert fields(catalog, profile)[key]["source_refs"] == ["S2"]
    profile["families"]["evaluations"]["state"] = "withheld"
    assert fields(catalog, profile)[key]["source_refs"] == []


def test_related_harm_links_are_explicit_safe_and_withheld_when_needed(
    catalog, profile
):
    key = "case_links[]"
    good = {
        "relation": "comparable_harm",
        "url": "https://example.org/incident/1",
        "title": "A comparable incident",
    }
    profile["fields"][key] = {
        "state": "value_present",
        "review_state": "record_mapped",
        "coverage": "partial",
        "value": {
            "kind": "structured",
            "data": {
                "answer": "A comparable harm is documented.",
                "links": [
                    good,
                    {**good, "url": "javascript:alert(1)"},
                    {**good, "url": "//example.org/incident/2"},
                    {**good, "relation": "unrecognized"},
                ],
            },
        },
    }
    assert fields(catalog, profile)[key]["links"] == [
        {"url": good["url"], "title": good["title"]}
    ]
    profile["fields"][key]["state"] = "withheld"
    assert fields(catalog, profile)[key]["links"] == []
