"""Portable measurements and explicitly qualified taxonomy correspondences."""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path

from .requirements import _public_clean

OECD_URL = "https://doi.org/10.1787/cb6d9eca-en"
TRUSTIBLE_URL = (
    "https://trustible.ai/post/a-framework-for-measuring-the-benefits-of-ai/"
)
TASK_RULES = (
    (
        "Recognition",
        r"\b(?:object detection|image classification|image recognition|facial recognition|speech recognition|image segmentation|classif(?:y|ies|ying|ication)\s+(?:images|scans|lesions|photographs))\b",
    ),
    (
        "Event detection",
        r"\b(?:anomaly detection|detect(?:s|ing)?\s+(?:anomalies|fraud|intrusions)|fraud detection|outlier detection)\b",
    ),
    (
        "Forecasting",
        r"\b(?:forecast(?:s|ing)?|predict(?:s|ing)?\s+(?:future|floods|earthquakes|demand|weather|risk))\b",
    ),
    ("Personalisation", r"\badapt(?:s|ed|ing|ive)?\b"),
    (
        "Interaction support",
        r"\b(?:chatbots?|conversational (?:AI|agent|assistant)|virtual assistant|voice assistant)\b",
    ),
    (
        "Goal-driven optimisation",
        r"\b(?:optimi[sz](?:es|ed|ation|ing)|route planning|resource allocation|scheduling algorithm)\b",
    ),
    (
        "Reasoning with knowledge structures",
        r"\b(?:expert system|symbolic reasoning|causal reasoning)\b",
    ),
)


def _dict(value):
    data = value.model_dump(mode="json") if hasattr(value, "model_dump") else value
    # Research files are public exports, just like the full profile files.
    return _public_clean(data) or {}


def _personalisation_match(text):
    """Require adaptation to a person, not merely a personalized product."""
    for sentence in re.split(r"(?<=[.!?;])\s+", text):
        match = re.search(r"\badapt(?:s|ed|ing|ive)?\b", sentence, re.I)
        if not match:
            continue
        if re.search(
            r"\b(?:not|never|without)\b[^.!?;]{0,35}$",
            sentence[: match.start()],
            re.I,
        ):
            continue
        if re.search(
            r"\badaptive\s+(?:learning|tutoring|exercises|feedback)\b"
            r"|\b(?:user|learner|student|individual|patient|customer|person)"
            r"(?:s|['’]s)?\s+(?:profiles?|preferences?|histor(?:y|ies)|progress|needs)\b",
            sentence,
            re.I,
        ):
            return match
        if re.search(r"\bover time\b", sentence, re.I) and re.search(
            r"\b(?:individual|user|learner|student|patient|customer|person)s?\b",
            sentence,
            re.I,
        ):
            return match
    return None


def task_candidates(record) -> list[dict]:
    """Narrow textual correspondences, never a claim of OECD endorsement."""
    record = _dict(record)
    fields = {key: record.get(key) or "" for key in ("system", "purpose")}
    role = record.get("ai_role") or {}
    if isinstance(role, dict):
        fields["ai_role"] = role.get("statement") or ""
    result = []
    for label, pattern in TASK_RULES:
        for name, text in fields.items():
            candidate_pattern = pattern
            if name == "ai_role" and label == "Forecasting":
                # An assessment can mention a human forecast of time savings.
                # Require a stated task or a system producing the forecast.
                candidate_pattern = (
                    r"\bforecasting\b|\b(?:algorithm|model|system|AI)\s+forecasts?\b"
                    r"|\bforecasts?\s+(?:glucose|floods|earthquakes|demand|weather|risk)\b"
                )
            match = (
                _personalisation_match(text)
                if label == "Personalisation"
                else re.search(candidate_pattern, text, re.I)
            )
            if match:
                result.append(
                    {
                        "taxonomy": "OECD Framework for the Classification of AI Systems",
                        "version": "2022",
                        "dimension": "Task & Output: system task",
                        "category": label,
                        "relationship": "inferred classification",
                        "inferred": True,
                        "source_url": OECD_URL,
                        "locator": "Table 5, pp. 50–51",
                        "basis_field": name,
                        "basis_excerpt": text,
                        "matched_phrase": match.group(),
                    }
                )
                break
    return result


def crosswalk_rows(record, profile) -> list[dict]:
    record, profile = _dict(record), _dict(profile)
    resolution = profile.get("fields", {}).get("taxonomy_crosswalks[]", {})
    if resolution.get("state") == "withheld":
        return []
    data = (resolution.get("value") or {}).get("data", {})
    mappings = data.get("mapping", [])
    result = []
    for mapping in mappings:
        result.append(
            {
                **mapping,
                "case_id": record["id"],
                "review_state": resolution.get("review_state", "not_assessed"),
            }
        )
    known = {(r.get("taxonomy"), r.get("category")) for r in result}
    for candidate in task_candidates(record):
        if (candidate["taxonomy"], candidate["category"]) not in known:
            result.append(
                {"case_id": record["id"], **candidate, "review_state": "record_mapped"}
            )
    return result


def _answer(fields, key):
    field = fields.get(key, {})
    if field.get("state") != "value_present":
        return None
    answer = (field.get("display") or {}).get("answer")
    if answer and not re.search(
        r"structured (?:profile|data)|applicability|retained record|not been assigned",
        answer,
        re.I,
    ):
        return answer
    value = field.get("value") or {}
    return value.get("text")


def measurement_rows(record, profile) -> list[dict]:
    record, profile = _dict(record), _dict(profile)
    if profile.get("families", {}).get("evaluations", {}).get("state") == "withheld":
        return []
    fields = profile.get("fields", {})
    metric_field = fields.get("evaluations[].metric", {})
    if metric_field.get("state") == "withheld":
        return []
    metric_data = (
        (metric_field.get("value") or {}).get("data", {})
        if metric_field.get("state") == "value_present"
        else {}
    )
    observations = metric_data.get("observations", [])
    comparator = record.get("comparator") or {}
    metric = _answer(fields, "evaluations[].metric") or record.get("metric")
    if not metric and not comparator and not observations:
        return []
    common = {
        "case_id": record["id"],
        "case_url": f"benefit/{record['id']}.html",
        "measure": metric,
        "reported_result": record.get("metric")
        or _answer(fields, "evaluations[].effect"),
        "baseline": comparator.get("before"),
        "result": comparator.get("after"),
        "baseline_value": None,
        "result_value": None,
        "unit": None,
        "effect": _answer(fields, "evaluations[].effect"),
        "design": _answer(fields, "evaluations[].design"),
        "sample": _answer(fields, "evaluations[].setting_sample"),
        "uncertainty": _answer(fields, "evaluations[].uncertainty_limitations"),
        "comparison_basis": comparator.get("basis"),
        "source_urls": list(
            dict.fromkeys(
                ([comparator["url"]] if comparator.get("url") else [])
                + [s["url"] for s in record.get("evidence", []) if s.get("url")]
            )
        ),
        "source_refs": (metric_field.get("provenance") or {}).get("source_refs", []),
        "review_state": metric_field.get("review_state", "not_assessed"),
        "field_qualifications": {
            key: {
                "state": field.get("state", "not_assessed"),
                "review_state": field.get("review_state", "not_assessed"),
                **({"display": field["display"]} if field.get("display") else {}),
            }
            for key, field in fields.items()
            if key.startswith("evaluations[].")
        },
        "extraction_basis": "Existing case information; no new source review implied.",
    }
    if observations:
        return [
            {**common, **observation, "case_id": record["id"]}
            for observation in observations
        ]
    return [
        {
            **common,
            "observation_id": record["id"] + "-reported-measure",
            "evaluation_data": metric_data or None,
        }
    ]


def _csv(path: Path, rows: list[dict]):
    keys = list(dict.fromkeys(key for row in rows for key in row)) or ["case_id"]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=keys)
        writer.writeheader()
        for row in rows:
            values = {}
            for key, value in row.items():
                if isinstance(value, (list, dict)):
                    value = json.dumps(value, ensure_ascii=False, sort_keys=True)
                if isinstance(value, str) and value.lstrip().startswith(
                    ("=", "+", "-", "@")
                ):
                    value = "'" + value
                values[key] = value
            writer.writerow(values)


def write_research_exports(records, profiles, out: Path) -> None:
    destination = out / "data"
    destination.mkdir(exist_ok=True, parents=True)
    measurements = []
    for record in records:
        measurements.extend(measurement_rows(record, profiles[record.id]))
    (destination / "measurements.json").write_text(
        json.dumps(measurements, ensure_ascii=False, indent=2) + "\n"
    )
    _csv(destination / "measurements.csv", measurements)
    # Mappings to the other schemes are not published: only SCSP and APL's categories are.
    for retired in ("crosswalks.json", "crosswalks.csv"):
        (destination / retired).unlink(missing_ok=True)
    (destination / "research-schema.json").write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "measurements": {
                    "unit_of_analysis": "A reported measurement or a separately identified evaluation observation.",
                    "numeric_values": "Only explicitly normalized observations have result_value, baseline_value, and unit. Null does not mean zero.",
                    "missing_information": "Unknown design, sample, and uncertainty remain null. A record-level reported measure is not a new evaluation.",
                    "review": "review_state is inherited from the underlying measure. extraction_basis identifies a new source review when one occurred.",
                    "qualifications": "field_qualifications retains each evaluation field's availability, review state, and public qualified answer. An unresolved answer is not promoted to a confirmed value.",
                },
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n"
    )
