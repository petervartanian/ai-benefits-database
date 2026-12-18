import csv
import json

from aibd.research import _csv, crosswalk_rows, measurement_rows, task_candidates


def test_task_inference_retains_basis_and_never_promotes_risk_classification():
    candidates = task_candidates(
        {
            "system": "An object detection model",
            "purpose": "To forecast floods.",
            "ai_role": {},
        }
    )
    assert {r["category"] for r in candidates} == {"Recognition", "Forecasting"}
    assert all(r["inferred"] and r["basis_excerpt"] for r in candidates)
    assert not task_candidates(
        {"system": "Model unknown", "purpose": "Improve health", "ai_role": {}}
    )


def test_personalisation_requires_supported_adaptation_to_an_individual():
    for system in (
        "AI-Enhanced Organoid Platform for Personalized Medicine",
        "Protein prediction used to select targets for a personalized mRNA vaccine",
        "Personalized voice synthesis",
        "Personalized tutoring system",
    ):
        assert not task_candidates({"system": system})
    assert not task_candidates(
        {"purpose": "The system does not adapt to user profiles."}
    )
    for purpose in (
        "The tutor provided adaptive exercises and feedback.",
        "Recommendations adapt to learner profiles.",
        "The model learns and adapts to the individual over time.",
    ):
        candidates = task_candidates({"purpose": purpose})
        assert [c["category"] for c in candidates] == ["Personalisation"]
        assert candidates[0]["basis_excerpt"] == purpose
        assert candidates[0]["inferred"] is True


def test_a_knowledge_graph_alone_does_not_establish_reasoning():
    assert not task_candidates(
        {"purpose": "Search a biomedical knowledge graph for existing drugs."}
    )
    candidates = task_candidates(
        {"purpose": "Use causal reasoning to infer outcomes from a knowledge graph."}
    )
    assert [c["category"] for c in candidates] == [
        "Reasoning with knowledge structures"
    ]


def test_measurement_export_preserves_unknown_values_and_review_state():
    row = measurement_rows(
        {
            "id": "AIBD-0001",
            "metric": "Accuracy improved",
            "comparator": None,
            "evidence": [],
        },
        {"fields": {}},
    )[0]
    assert row["result_value"] is None
    assert row["baseline_value"] is None
    assert row["review_state"] == "not_assessed"
    assert row["reported_result"] == "Accuracy improved"


def test_normalized_observations_keep_their_scope():
    field = {
        "state": "value_present",
        "review_state": "reviewed",
        "value": {
            "data": {
                "observations": [
                    {
                        "observation_id": "version-comparison",
                        "baseline": "2018 version",
                        "result": "2020 version",
                        "baseline_value": 40,
                        "result_value": 65,
                        "unit": "percent",
                    }
                ]
            }
        },
    }
    row = measurement_rows(
        {"id": "AIBD-0191", "evidence": []}, {"fields": {"evaluations[].metric": field}}
    )[0]
    assert row["baseline"] == "2018 version"
    assert row["result_value"] == 65
    assert row["review_state"] == "reviewed"


def test_csv_guards_spreadsheet_formula_text(tmp_path):
    path = tmp_path / "data.csv"
    _csv(path, [{"case_id": "AIBD-0001", "measure": "=1+1", "result_value": -1}])
    row = next(csv.DictReader(path.open()))
    assert row["measure"] == "'=1+1"
    assert row["result_value"] == "-1"


def test_forecasts_of_benefits_are_not_a_forecasting_system_task():
    record = {
        "system": "A document classifier",
        "purpose": "Speed up the processing of court appeals.",
        "ai_role": {
            "status": "assessed",
            "statement": "The time savings were forecasts made by chief justices at launch.",
        },
    }
    assert not task_candidates(record)
    record["ai_role"][
        "statement"
    ] = "The algorithm forecasts glucose within 20 minutes."
    assert [r["category"] for r in task_candidates(record)] == ["Forecasting"]


def test_research_exports_honor_field_and_family_withholding():
    record = {
        "id": "AIBD-0001",
        "system": "An object detection model",
        "metric": "A public headline measure",
        "evidence": [],
    }
    assert not measurement_rows(
        record, {"families": {"evaluations": {"state": "withheld"}}}
    )
    assert not measurement_rows(
        record, {"fields": {"evaluations[].metric": {"state": "withheld"}}}
    )


def test_measurement_export_strips_internal_values_and_retains_uncertainty():
    record = {"id": "AIBD-0001", "evidence": []}
    profile = {
        "fields": {
            "evaluations[].metric": {
                "state": "value_present",
                "value": {
                    "data": {
                        "observations": [
                            {"visibility": "internal", "measure": "Secret finding"},
                            {
                                "measure": "Public finding",
                                "editorial.review_state": "Secret note",
                            },
                        ]
                    }
                },
            },
            "evaluations[].design": {
                "state": "unresolved",
                "review_state": "reviewed",
                "display": {
                    "answer": "The comparison most likely used historical records.",
                    "inferred": True,
                },
            },
        }
    }
    rows = measurement_rows(record, profile)
    assert len(rows) == 1
    assert rows[0]["measure"] == "Public finding"
    assert "Secret" not in json.dumps(rows)
    assert rows[0]["design"] is None
    design = rows[0]["field_qualifications"]["evaluations[].design"]
    assert design["state"] == "unresolved"
    assert design["display"]["inferred"] is True
