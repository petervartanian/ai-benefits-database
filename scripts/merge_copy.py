"""Merge checked copy and correction patches into records and their profiles.

A copy patch rewrites a record's prose for accuracy and house style, and
corrects coded fields that an audit found inconsistent. It may not introduce a
fact: every number in rewritten text must already appear in the record, and a
new party or place must come with a quotation from a cited source.

    AIBD_PAGE_CACHE=/tmp/aibdsess/cache uv run python scripts/merge_copy.py --patches DIR
    ... --write --report report.json
"""

from __future__ import annotations

import argparse
import json
import logging
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from aibd.models import Evidence, Rating, Record  # noqa: E402
from aibd.requirements import load_profiles, load_requirement_catalog  # noqa: E402
from load_candidates import readable_url  # noqa: E402
from merge_research import STATUS_WORD, reviewed, sentence, source_refs  # noqa: E402
from refresh_profiles import dump, open_question, refresh_profile  # noqa: E402
from source_text import page_text, quote_found  # noqa: E402
from aibd import profile_store  # noqa: E402

log = logging.getLogger("aibd.copy")
RECORDS = ROOT / "data" / "records.json"
PROFILES = ROOT / "data" / "profiles.json"
TODAY = "2026-10-29"
TEXT_FIELDS = ("title", "headline", "summary", "metric", "account", "purpose")
PARTY_FIELDS = (
    "developer",
    "deployer",
    "location",
    "developer_country",
    "deployer_country",
)
LIMITS = {"headline": 90, "summary": 300, "metric": 100}
PROFILE_ANSWER_KEYS = {
    "ai_contribution",
    "human_oversight",
    "sources[].upstream_sources",
    "sources[].access_version",
    "claims[].missingness",
    "outcomes[].duration",
    "outcomes[].beneficiary_count",
    "outcomes[].tradeoffs",
}
NUMBER = re.compile(r"\d[\d,.]*\d|\d")
PROCESS_WORDS = re.compile(
    r"\b(sweep|verifier|automated pass|this pass|fetched|could not be read)\b",
    re.I,
)


def keep_structure(existing: dict, answer: dict) -> dict:
    """A restated answer replaces the displayed text and keeps structured data.

    Source lineage and access answers carry structured origins, inspections and
    limitations that the build links to each source; a prose answer must not
    discard them.
    """
    value = existing.get("value") or {}
    if (
        existing.get("state") == "value_present"
        and value.get("kind") == "structured"
        and answer.get("state") == "value_present"
        and (answer.get("value") or {}).get("kind") == "text"
    ):
        merged = dict(answer)
        merged["value"] = value
        merged["display"] = {"answer": answer["value"]["text"]}
        return merged
    return answer


def numbers(text: str) -> set[str]:
    return {n.replace(",", "").rstrip(".") for n in NUMBER.findall(text or "")}


def apply_patch(raw: dict, patch: dict) -> tuple[dict, list[str], list[str], dict]:
    raw = json.loads(json.dumps(raw))
    done: list[str] = []
    dropped: list[str] = []
    answers: dict = {}
    corpus = json.dumps(raw, ensure_ascii=False)
    known = numbers(corpus)

    for field in TEXT_FIELDS:
        value = patch.get(field)
        if not value or value == raw.get(field):
            continue
        value = value.strip()
        if field in LIMITS and len(value) > LIMITS[field]:
            dropped.append(f"{field}: longer than {LIMITS[field]} characters")
            continue
        new_numbers = numbers(value) - known
        if new_numbers:
            dropped.append(
                f"{field}: numbers not in the record {sorted(new_numbers)[:5]}"
            )
            continue
        if PROCESS_WORDS.search(value) and not PROCESS_WORDS.search(
            raw.get(field) or ""
        ):
            dropped.append(f"{field}: process wording")
            continue
        if field == "account" and len(value) < 0.6 * len(raw.get("account") or ""):
            dropped.append("account: rewrite drops too much of the account")
            continue
        raw[field] = value
        done.append(field)
    if raw.get("metric"):
        hay = f"{raw.get('summary')} {raw.get('account')}".lower()
        if raw["metric"].lower() not in hay:
            # The schema requires the metric to be verbatim from the summary or account.
            if "metric" in done:
                dropped.append("metric: not verbatim from the summary or account")
                raw["metric"] = patch.get("_old_metric") or raw["metric"]

    sources = patch.get("field_sources") or {}
    for field in PARTY_FIELDS:
        value = patch.get(field)
        if not value or value == raw.get(field):
            continue
        src = sources.get(field) or {}
        text = page_text(src.get("url") or "") if src.get("url") else None
        if not (src.get("quote") and text and quote_found(src["quote"], text)):
            dropped.append(f"{field}: no verified quotation")
            continue
        raw[field] = value.strip()
        done.append(field)

    fixed = 0
    for i, fix in enumerate(patch.get("evidence_corrections") or []):
        idx, field, value = fix.get("index"), fix.get("field"), fix.get("value")
        if not isinstance(idx, int) or not 0 <= idx < len(raw["evidence"]):
            dropped.append(f"evidence_corrections[{i}]: no source {idx}")
            continue
        if field not in {
            "written_by",
            "kind",
            "supports_benefit",
            "url",
            "citation",
            "title",
            "date",
        }:
            dropped.append(f"evidence_corrections[{i}]: field {field}")
            continue
        candidate = dict(raw["evidence"][idx])
        if field == "supports_benefit":
            value = bool(value)
        if field == "url":
            value = readable_url(value)
        if field == "citation" and (numbers(value) - known):
            dropped.append(f"evidence_corrections[{i}]: citation adds numbers")
            continue
        candidate[field] = value
        if field == "supports_benefit" and value is True:
            candidate.pop("supports_benefit", None)
        try:
            Evidence.model_validate(candidate)
        except Exception as exc:  # noqa: BLE001
            dropped.append(
                f"evidence_corrections[{i}]: invalid ({str(exc).splitlines()[0]})"
            )
            continue
        raw["evidence"][idx] = candidate
        fixed += 1
    if fixed:
        done.append(f"source details ({fixed})")

    status = patch.get("benefit_status")
    if (
        status
        and status.get("value") in STATUS_WORD
        and status["value"] != raw.get("benefit_status")
    ):
        old = raw.get("benefit_status")
        raw["benefit_status"] = status["value"]
        done.append(f"status {old}→{status['value']}")
        text = f"{STATUS_WORD[status['value']]}. {sentence(status.get('reason'))}"
        record = Record.model_validate(raw)
        refs = source_refs(record, [])
        answers["outcomes[].status"] = reviewed(
            {"kind": "text", "text": text},
            text,
            refs or [f"{raw['id']}-source-0001"],
            ["benefit_status"],
        )
        answers["assessments[].status_basis"] = reviewed(
            {"kind": "text", "text": text},
            text,
            refs or [f"{raw['id']}-source-0001"],
            ["benefit_status"],
        )
    category = patch.get("category")
    if category and category.get("value") and category["value"] != raw.get("category"):
        raw["category"] = category["value"]
        done.append(f"kind {category['value']}")
    ratings = patch.get("ratings")
    if ratings is not None:
        try:
            parsed = [Rating.model_validate(r).model_dump(mode="json") for r in ratings]
            if parsed and len({r["group"] for r in parsed}) == len(parsed):
                if raw.get("benefit_status") == "intended" and any(
                    r["depth"] is not None for r in parsed
                ):
                    dropped.append("ratings: depth on an intended benefit")
                elif parsed != raw["ratings"]:
                    for r in parsed:
                        new_numbers = numbers(r["reason"]) - known
                        if new_numbers:
                            raise ValueError(
                                f"reason adds numbers {sorted(new_numbers)[:3]}"
                            )
                    raw["ratings"] = parsed
                    done.append("ratings")
        except Exception as exc:  # noqa: BLE001
            dropped.append(f"ratings: {str(exc).splitlines()[0]}")
    record = Record.model_validate(raw)
    if record.deepest is not None:
        raw["unrated_because"] = None
    elif patch.get("unrated_because"):
        raw["unrated_because"] = sentence(patch["unrated_because"])

    for i, rw in enumerate(patch.get("revision_rewrites") or []):
        idx, change = rw.get("index"), (rw.get("change") or "").strip()
        if (
            not isinstance(idx, int)
            or not 0 <= idx < len(raw["revisions"])
            or not change
        ):
            dropped.append(f"revision_rewrites[{i}]: invalid")
            continue
        if numbers(change) - known:
            dropped.append(f"revision_rewrites[{i}]: adds numbers")
            continue
        raw["revisions"][idx]["change"] = change
        done.append("revision wording")

    if done:
        raw["revisions"].append(
            {
                "date": TODAY,
                "change": revision_text(done),
                "source": None,
                "editor": "AIBD",
            }
        )
    record = Record.model_validate(raw)

    # Short profile answers written before today's sources, restated or reset.
    all_refs = [
        f"{record.id}-source-{i:04d}" for i in range(1, len(record.evidence) + 1)
    ]
    for key, text in (patch.get("profile_answers") or {}).items():
        if (
            key not in PROFILE_ANSWER_KEYS
            or not isinstance(text, str)
            or not text.strip()
        ):
            dropped.append(f"profile_answers[{key}]: not allowed")
            continue
        if text.strip().lower() == "reset":
            answers[key] = open_question()
            continue
        if numbers(text) - known or PROCESS_WORDS.search(text):
            # The earlier answer predates the new sources, so it is not kept either.
            dropped.append(
                f"profile_answers[{key}]: rejected; the question is left open"
            )
            answers[key] = open_question()
            continue
        answer = sentence(text.strip())
        answers[key] = reviewed(
            {"kind": "text", "text": answer},
            answer,
            all_refs,
            ["account", "evidence"],
            coverage="partial",
        )
    return raw, done, dropped, answers


def revision_text(done: list[str]) -> str:
    parts = []
    prose = [d for d in done if d in TEXT_FIELDS]
    if prose:
        parts.append(
            "Edited the "
            + ", ".join(dict.fromkeys(prose)).replace("account", "account of events")
            + " for accuracy and clarity"
        )
    if any(d in PARTY_FIELDS for d in done):
        parts.append("named the parties and places that the sources state")
    if any(d.startswith("source details") for d in done):
        parts.append("corrected how the cited sources are classified")
    if any(d.startswith("status") for d in done):
        parts.append("corrected the benefit status")
    if any(d.startswith("kind") for d in done):
        parts.append("corrected the kind of event")
    if "ratings" in done:
        parts.append("revised the depth ratings")
    if "revision wording" in done:
        parts.append("restated earlier revision notes")
    text = "; ".join(parts)
    return text[0].upper() + text[1:] + "."


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--patches", type=Path, required=True)
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    records = json.loads(RECORDS.read_text())
    bundle = profile_store.read_bundle(PROFILES)
    at = {r["id"]: i for i, r in enumerate(records)}
    prof_at = {p["case_id"]: i for i, p in enumerate(bundle["profiles"])}
    report = {}
    for path in sorted(args.patches.glob("AIBD-*.json")):
        patch = json.loads(path.read_text())
        rid = patch.get("id") or path.stem
        if rid not in at:
            continue
        patch["_old_metric"] = records[at[rid]].get("metric")
        revised, done, dropped, answers = apply_patch(records[at[rid]], patch)
        current = bundle["profiles"][prof_at[rid]]["fields"]
        answers = {
            key: (
                keep_structure(current[key], answer)
                if key in PROFILE_ANSWER_KEYS and key in current
                else answer
            )
            for key, answer in answers.items()
        }
        records[at[rid]] = revised
        bundle["profiles"][prof_at[rid]] = refresh_profile(
            bundle["profiles"][prof_at[rid]], revised, answers
        )
        report[rid] = {"changes": done, "dropped": dropped}
        log.info(
            "%s: %s%s",
            rid,
            ", ".join(done) or "no change",
            f" (dropped {len(dropped)})" if dropped else "",
        )
    catalog = load_requirement_catalog(ROOT / "data" / "requirements.json")
    tmp = ROOT / "data" / ".profiles.check.json"
    dump(tmp, bundle)
    try:
        load_profiles(tmp, records, catalog, ROOT / "data" / "collections.json")
    finally:
        tmp.unlink(missing_ok=True)
    log.info("merged %d copy patches; profiles valid", len(report))
    if args.report:
        args.report.write_text(json.dumps(report, ensure_ascii=False, indent=1))
    if args.write:
        dump(RECORDS, records)
        dump(PROFILES, bundle)
        log.info("written")


if __name__ == "__main__":
    main()
