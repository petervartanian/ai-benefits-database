"""Review progress and answer qualifications must not imply one another."""

import pytest

from aibd.field_views import _field_qualifications, _review_status
from aibd.requirements import FieldDisplay


@pytest.mark.parametrize(
    "state,review,coverage,expected",
    [
        ("unresolved", "reviewed", "complete", "reviewed_complete"),
        ("not_reported", "reviewed", "complete", "reviewed_complete"),
        ("source_unavailable", "reviewed", "partial", "reviewed_partial"),
        ("value_present", "record_mapped", "partial", "record_mapped"),
        ("value_present", "not_assessed", "partial", "not_assessed"),
        ("unresolved", "not_assessed", "partial", "not_assessed"),
        ("withheld", "reviewed", "complete", None),
    ],
)
def test_review_status_follows_review_metadata(state, review, coverage, expected):
    assert (
        _review_status({"state": state, "review_state": review, "coverage": coverage})
        == expected
    )


def test_inference_is_explicit_and_can_coexist_with_unresolved():
    resolution = {"state": "unresolved", "review_state": "not_assessed"}
    child = {"display": {"answer": "The most likely model is X.", "inferred": True}}
    assert _field_qualifications(resolution, child) == [
        {"kind": "inferred", "label": "Inferred"},
        {"kind": "unresolved", "label": "Unresolved"},
    ]
    assert _review_status(resolution) == "not_assessed"


def test_editor_note_or_curatorial_basis_does_not_establish_inference():
    resolution = {
        "state": "value_present",
        "display": {"answer": "23 participants.", "editor_note": "Two totals differ."},
        "provenance": {"kind": "curatorial"},
    }
    assert _field_qualifications(resolution, resolution) == []
    assert not FieldDisplay.model_validate(resolution["display"]).inferred


def test_withheld_suppresses_child_inference_and_review():
    parent = {"state": "withheld"}
    child = {"display": {"answer": "SECRET", "inferred": True}}
    assert _review_status(parent) is None
    assert _field_qualifications(parent, child) == [
        {"kind": "withheld", "label": "Withheld"}
    ]


def test_existing_explicit_geography_inference_remains_identifiable():
    resolution = {
        "state": "value_present",
        "value": {"kind": "structured", "data": {"location_inferred": True}},
    }
    assert _field_qualifications(resolution, resolution) == [
        {"kind": "inferred", "label": "Inferred"}
    ]
