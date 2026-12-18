"""Merge a plain-prose rewrite of record text and profile answers, with guards.

A rewrite restates what a record already says. In every field it rewrites, no
number may be lost or added, every quotation must survive word for word, and
no new abbreviation may appear. Headlines and summaries may drop a number when
they shorten, and they keep their length limits. Profile answers keep their
review and provenance, because the facts and sources behind them are
unchanged.

    uv run python scripts/merge_rewrite.py --patches DIR [--write]
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from aibd.models import Record  # noqa: E402
from aibd.requirements import load_profiles, load_requirement_catalog  # noqa: E402
from merge_prose import new_abbreviations, quotes, tokens  # noqa: E402
from punctuation_pass import convert as punctuate  # noqa: E402
from refresh_profiles import dump, refresh_profile  # noqa: E402
from aibd import profile_store  # noqa: E402

log = logging.getLogger("aibd.rewrite")
RECORDS = ROOT / "data" / "records.json"
PROFILES = ROOT / "data" / "profiles.json"
TODAY = dt.date.today().isoformat()
LIMITS = {"headline": 90, "summary": 300, "metric": 100}
SHORTENING = {"headline", "summary", "metric"}
RECORD_TEXT = ("headline", "summary", "metric", "purpose", "account")
PROFILE_KEYS = {
    "claims[].missingness",
    "outcomes[].tradeoffs",
    "outcomes[].status",
    "evaluations[].design",
    "evaluations[].setting_sample",
    "evaluations[].measurement_method",
    "evaluations[].effect",
    "evaluations[].uncertainty_limitations",
    "evaluations[].metric",
    "evaluations[].ai_uplift",
    "outcomes[].duration",
    "outcomes[].beneficiary_count",
    "outcomes[].beneficiaries",
    "outcomes[].distribution",
    "human_oversight",
    "workflow",
    "ai_contribution",
    "systems[].inputs_outputs",
    "systems[].autonomy_permissions",
    "systems[].component_role",
    "systems[].deployment_configuration",
    "sources[].upstream_sources",
    "infrastructure_dependencies[]",
    "availability",
    "replication.conditions",
}


def guard(old: str, new: str, field: str) -> str:
    """Return "ok" or the reason that a rewrite is held back."""
    if not isinstance(new, str) or not new.strip():
        return "empty"
    if field in LIMITS and len(new) > LIMITS[field]:
        return f"longer than {LIMITS[field]} characters"
    if field not in SHORTENING and len(new) > len(old) * 1.15 + 40:
        return "longer"
    kind = "reason" if field.startswith("ratings.") else field
    before, after = tokens(old, kind), tokens(new, kind)
    if set(after) - set(before):
        return f"new numbers {sorted(set(after) - set(before))[:4]}"
    if field not in SHORTENING and before - after:
        return f"lost numbers {sorted(before - after)[:4]}"
    if field not in SHORTENING and quotes(old) != quotes(new):
        return "quotations changed"
    if new_abbreviations(old, new):
        return f"new abbreviations {sorted(new_abbreviations(old, new))}"
    return "ok"


def _answer_holder(profile: dict, key: str) -> dict | None:
    field = profile["fields"].get(key)
    if not field:
        return None
    resolution = profile["families"][field["family"]] if field.get("family") else field
    if resolution.get("state") != "value_present":
        return None
    return field


def apply(raw: dict, profile: dict, patch: dict) -> tuple[list[str], list[str]]:
    """Apply one record's patch in place; return what changed and what was held back."""
    done, held = [], []
    for field in RECORD_TEXT:
        new = patch.get(field)
        if not new or new == raw.get(field):
            continue
        verdict = guard(raw.get(field) or "", new, field)
        if verdict != "ok":
            held.append(f"{field}: {verdict}")
            continue
        raw[field] = punctuate(new.strip())
        done.append(field)
    if raw.get("metric"):
        hay = f"{raw.get('summary')} {raw.get('account')}"
        if raw["metric"] not in hay:
            held.append("metric: no longer verbatim in the summary or account")
    for rating in patch.get("ratings") or []:
        for current in raw["ratings"]:
            if current["group"] != rating.get("group") or not rating.get("reason"):
                continue
            if rating["reason"] == current["reason"]:
                continue
            verdict = guard(
                current["reason"], rating["reason"], f"ratings.{current['group']}"
            )
            if verdict != "ok":
                held.append(f"ratings.{current['group']}: {verdict}")
                continue
            current["reason"] = punctuate(rating["reason"].strip())
            done.append("rating reasons")
    statement = patch.get("ai_role")
    if statement and statement != raw["ai_role"]["statement"]:
        verdict = guard(raw["ai_role"]["statement"], statement, "ai_role")
        if verdict == "ok":
            raw["ai_role"]["statement"] = punctuate(statement.strip())
            done.append("the system's part")
        else:
            held.append(f"ai_role: {verdict}")
    note = patch.get("later")
    if note and raw.get("later") and note != raw["later"]["note"]:
        verdict = guard(raw["later"]["note"], note, "later")
        if verdict == "ok":
            raw["later"]["note"] = punctuate(note.strip())
            done.append("the later outcome")
        else:
            held.append(f"later: {verdict}")
    against = patch.get("comparator")
    if against and raw.get("comparator") and against != raw["comparator"]["against"]:
        verdict = guard(raw["comparator"]["against"], against, "comparator")
        if verdict == "ok":
            raw["comparator"]["against"] = punctuate(against.strip())
            done.append("the comparison")
        else:
            held.append(f"comparator: {verdict}")
    # Source notes, addressed by their position in the record, edited under the same guard.
    for key, text in (patch.get("sources") or {}).items():
        position = int(key) - 1
        if not 0 <= position < len(raw["evidence"]):
            held.append(f"source {key}: no such source")
            continue
        current = raw["evidence"][position].get("citation") or ""
        if not text or text == current:
            continue
        verdict = guard(current, text, "citation")
        if verdict == "ok":
            raw["evidence"][position]["citation"] = punctuate(text.strip())
            done.append(f"source note {key}")
        else:
            held.append(f"source {key}: {verdict}")
    # The figures without and with the AI, edited under the same guard.
    for part in ("before", "after"):
        text = patch.get(f"comparator_{part}")
        current = (raw.get("comparator") or {}).get(part)
        if not text or not current or text == current:
            continue
        verdict = guard(current, text, f"comparator.{part}")
        if verdict == "ok":
            raw["comparator"][part] = punctuate(text.strip())
            done.append(f"the comparison's {part}")
        else:
            held.append(f"comparator.{part}: {verdict}")
    for key, text in (patch.get("profile_answers") or {}).items():
        if key not in PROFILE_KEYS:
            held.append(f"{key}: not a rewritable answer")
            continue
        holder = _answer_holder(profile, key)
        display = (holder or {}).get("display") or {}
        if holder is None or not display.get("answer"):
            held.append(f"{key}: no displayed answer to rewrite")
            continue
        if display.get("inferred"):
            held.append(f"{key}: an inference stays as it is")
            continue
        verdict = guard(display["answer"], text, key)
        if verdict != "ok":
            held.append(f"{key}: {verdict}")
            continue
        text = punctuate(text.strip())
        holder["display"] = {**display, "answer": text}
        value = holder.get("value") or {}
        if value.get("kind") == "text":
            value["text"] = text
        done.append("profile answers")
    return list(dict.fromkeys(done)), held


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--patches", type=Path, required=True)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    records = json.loads(RECORDS.read_text())
    bundle = profile_store.read_bundle(PROFILES)
    by_id = {r["id"]: r for r in records}
    prof_at = {p["case_id"]: i for i, p in enumerate(bundle["profiles"])}
    changed = 0
    held_total = 0
    for path in sorted(args.patches.glob("AIBD-*.json")):
        patch = json.loads(path.read_text())
        rid = path.stem
        raw = by_id[rid]
        profile = bundle["profiles"][prof_at[rid]]
        done, held = apply(raw, profile, patch)
        for item in held:
            held_total += 1
            print(f"HELD {rid} {item}")
        if not done:
            continue
        changed += 1
        if not any(
            r["date"] == TODAY and r["change"].startswith("Rewrote")
            for r in raw["revisions"]
        ):
            raw["revisions"].append(
                {
                    "date": TODAY,
                    "change": "Rewrote the prose in plain sentences, with its facts, figures and quotations unchanged.",
                    "source": None,
                    "editor": "AIBD",
                }
            )
        Record.model_validate(raw)
        bundle["profiles"][prof_at[rid]] = refresh_profile(profile, raw)
    catalog = load_requirement_catalog(ROOT / "data" / "requirements.json")
    check = ROOT / "data" / ".profiles.check.json"
    dump(check, bundle)
    try:
        load_profiles(check, records, catalog, ROOT / "data" / "collections.json")
    finally:
        check.unlink(missing_ok=True)
    print(f"records changed: {changed}, held items: {held_total}, profiles valid")
    if args.write:
        dump(RECORDS, records)
        dump(PROFILES, bundle)
        print("written")


if __name__ == "__main__":
    main()
