"""Apply the October 28, 2026 research usability review without resetting reviews."""

import copy
import json
from pathlib import Path

from aibd.field_views import _administrative_text, profile_groups
from aibd.models import Record
from aibd.requirements import CaseProfile, load_requirement_catalog, public_profile
from aibd import profile_store
from aibd.research import task_candidates

ROOT = Path(__file__).resolve().parents[1]
DATE = "2026-10-28"


def main():
    path = ROOT / "data/profiles.json"
    bundle = profile_store.read_bundle(path)
    records = {r["id"]: r for r in json.loads((ROOT / "data/records.json").read_text())}
    taxonomy = json.loads((ROOT / "data/taxonomy.json").read_text())
    categories = {row["name"]: row for row in taxonomy["benefits"]}
    catalog = load_requirement_catalog(ROOT / "data/requirements.json")
    crosswalk_count = 0
    for profile in bundle["profiles"]:
        record = records[profile["case_id"]]
        field = profile["fields"]["taxonomy_crosswalks[]"]
        if field.get("review_state") == "reviewed" or field.get("state") == "withheld":
            continue
        category = categories.get(record["benefit_type"])
        if not category:
            continue
        mappings = [
            {
                "taxonomy": "Trustible AI Benefits Framework",
                "version": "2024-05-01",
                "dimension": "Benefit type",
                "category": category["name"],
                "relationship": "exact retained category",
                "inferred": False,
                "source_url": category["url"],
                "basis_field": "benefit_type",
            }
        ]
        candidates = task_candidates(record)
        mappings.extend(candidates)
        answer = f'The benefit falls under Trustible’s “{category["name"]}” category.'
        if candidates:
            answer += (
                " The likely OECD task"
                + ("s are " if len(candidates) > 1 else " is ")
                + ", ".join(c["category"] for c in candidates)
                + "."
            )
        profile["fields"]["taxonomy_crosswalks[]"] = {
            "state": "value_present",
            "value": {"kind": "structured", "data": {"mapping": mappings}},
            "provenance": {
                "kind": "derivation",
                "basis": "The retained benefit category is linked to its published definition. OECD task correspondences are qualified inferences from the stated system and purpose, with their textual basis retained.",
                "record_fields": ["benefit_type", "system", "purpose", "ai_role"],
                "source_refs": [],
            },
            "review_state": "record_mapped",
            "coverage": "partial",
            "display": {"answer": answer, "inferred": bool(candidates)},
        }
        crosswalk_count += 1

    nuru = next(p for p in bundle["profiles"] if p["case_id"] == "AIBD-0191")
    source = "AIBD-0191-source-0001"
    doi = "https://doi.org/10.3389/fpls.2020.590889"
    provenance = {
        "kind": "source_review",
        "basis": "Original article: Methods, CaSRAT comparison; Results, Figure 3, Table 4, and symptom-severity analysis.",
        "record_fields": [],
        "source_refs": [source],
        "reviewed_on": DATE,
    }

    def present(key, answer, data=None):
        nuru["fields"][key] = {
            "state": "value_present",
            "value": (
                {"kind": "structured", "data": data}
                if data
                else {"kind": "text", "text": answer}
            ),
            "provenance": copy.deepcopy(provenance),
            "review_state": "reviewed",
            "coverage": "partial",
            "display": {"answer": answer},
        }

    evaluation = "AIBD-0191-CaSRAT-2020"
    present(
        "evaluations[].id",
        "The CaSRAT comparison reported by Mrisho and colleagues in 2020.",
        {
            "evaluations": [
                {"id": evaluation, "id_authority": "AIBD", "source_url": doi}
            ]
        },
    )
    present("evaluations[].design", "Comparative diagnostic accuracy study.")
    present(
        "evaluations[].measurement_method",
        "The percentage of leaf images that matched expert diagnoses.",
    )
    present(
        "evaluations[].setting_sample",
        "The CaSRAT comparison used 170 images from Tanzania.",
    )
    present(
        "evaluations[].metric",
        "Diagnostic accuracy on the CaSRAT image set.",
        {
            "observations": [
                {
                    "observation_id": evaluation + "-trained-extension-officers",
                    "measure": "Diagnostic accuracy",
                    "unit": "percent",
                    "baseline_value": 49,
                    "result_value": 65,
                    "baseline": "Trained agricultural extension officers",
                    "result": "Nuru, June 2020",
                    "baseline_sample_size": 10,
                    "baseline_sample_unit": "people",
                    "effect_value": 16,
                    "effect_unit": "percentage points",
                    "effect_calculation": "65 - 49",
                    "sample_size": 170,
                    "sample_unit": "images",
                    "comparison_basis": "measured",
                    "source_urls": [doi],
                    "source_refs": [source],
                    "source_locator": "Methods, CaSRAT comparison; Results, Figure 3 and paragraph before Table 4",
                    "extraction_basis": "Original methods and results inspected on October 28, 2026.",
                    "reported_result": "Mean accuracy was 65% for Nuru in 2020 and 49% for trained extension officers; the authors report Tukey HSD p < 0.05.",
                    "uncertainty": "This compares diagnostic accuracy on displayed images, not management decisions or crop yields. Human and device observations have different units of replication.",
                },
                {
                    "observation_id": evaluation + "-app-versions",
                    "measure": "Diagnostic accuracy",
                    "unit": "percent",
                    "baseline_value": 40,
                    "result_value": 65,
                    "baseline_reported_spread": 10,
                    "result_reported_spread": 3,
                    "spread_unit": "percentage points",
                    "spread_type": "Unspecified in Table 4",
                    "baseline": "Nuru, March 2018",
                    "result": "Nuru, June 2020",
                    "effect_value": 25,
                    "effect_unit": "percentage points",
                    "effect_calculation": "65 - 40",
                    "sample_size": 170,
                    "sample_unit": "images",
                    "comparison_basis": "measured",
                    "source_urls": [doi],
                    "source_refs": [source],
                    "source_locator": "Table 4",
                    "extraction_basis": "Original Table 4 inspected on October 28, 2026.",
                    "reported_result": "2020 mean: 65% ± 3%; 2018 mean: 40% ± 10%. The versions were tested on different phone sets.",
                },
            ]
        },
    )
    present("evaluations[].comparator", "The 2018 app and human assessors.")
    present(
        "evaluations[].effect",
        "The 2020 app averaged 65% correct diagnoses, compared with 49% for trained extension officers.",
    )
    present(
        "evaluations[].ai_uplift",
        "Nuru exceeded the trained extension officers by 16 percentage points on the image benchmark. This does not establish better field decisions or higher crop yields.",
    )
    present(
        "evaluations[].uncertainty_limitations",
        "Performance varied by symptom severity. The 25-point increase between app versions used different phone sets, so it does not isolate a software improvement. Table 4 reports spreads of ±10% and ±3% without identifying their type.",
    )
    present("evaluations[].exposure", "170 images in the CaSRAT comparison.")
    nuru["fields"]["evaluations[].reproduction_materials"] = {
        "state": "unresolved",
        "reason": "The linked supplementary files have not been checked for a complete reproducible package.",
        "provenance": {
            **provenance,
            "follow_up": "Inspect the linked data and analysis files.",
        },
        "review_state": "reviewed",
        "coverage": "partial",
        "display": {
            "answer": "The article links supplementary material; its completeness for replication is unconfirmed."
        },
    }
    nuru["families"]["evaluations"] = {
        "state": "value_present",
        "value": {
            "kind": "identifiers",
            "identifiers": [evaluation],
            "role": "AIBD identifier for the published CaSRAT evaluation",
        },
        "provenance": copy.deepcopy(provenance),
        "review_state": "reviewed",
        "coverage": "partial",
        "record_ids": [evaluation],
    }
    lineage = nuru["fields"]["sources[].upstream_sources"]
    origin = {
        "url": doi,
        "source_refs": [source],
        "title": "Nuru diagnostic evaluation",
        "relationship": "original evaluation by the developers",
        "contribution": "Establishes the comparison and its measurement limits.",
        "locator": "Methods; Results, Figure 3, Table 4, and symptom-severity analysis",
        "access_status": "content inspected",
    }
    lineage["value"]["data"]["latest_review"] = {
        "reviewed_on": DATE,
        "status": "partial_original",
        "source_inspections": [origin],
        "limitations": "Supplementary files and the separate 2024 adoption study were not reassessed in this pass.",
    }
    lineage["value"]["data"]["origins"] = [origin] + [
        o for o in lineage["value"]["data"].get("origins", []) if o.get("url") != doi
    ]
    lineage["provenance"]["reviewed_on"] = DATE

    cleaned = 0
    for profile in bundle["profiles"]:
        typed = CaseProfile.model_validate_json(json.dumps(profile))
        record = Record.model_validate(records[profile["case_id"]])
        rendered = {
            f["key"]: f
            for g in profile_groups(catalog, public_profile(typed), record)
            for f in g["fields"]
        }
        for key, field in profile["fields"].items():
            display = field.get("display")
            if (
                display
                and key in rendered
                and _administrative_text(display.get("answer", ""))
            ):
                display["answer"] = rendered[key]["answer"]
                cleaned += 1
    profile_store.write_bundle(path, bundle)
    print(
        f"Updated {crosswalk_count} retained crosswalks; cleaned {cleaned} field displays; normalized the Nuru evaluation."
    )


if __name__ == "__main__":
    main()
