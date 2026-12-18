"""Merge new headlines and descriptions into the records, under the wording guards.

A patch that the guards fault is held back and printed. A benefit whose key figure
(`metric`) would no longer appear word for word in its description or account is held
back too, unless the patch brings a new `metric` that does.

    uv run python scripts/merge_wording.py --patches FILE.json [FILE.json ...] [--write]

Each file is a list of objects with `id`, `headline`, `summary`, an optional `metric`
and an optional `note`.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import logging
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from aibd import profile_store  # noqa: E402
from aibd.models import Record  # noqa: E402
from aibd.requirements import load_profiles, load_requirement_catalog  # noqa: E402
from punctuation_pass import convert as punctuate  # noqa: E402
from refresh_profiles import dump, refresh_profile  # noqa: E402
from wording_guards import load_known, numbers_in, verdict_for  # noqa: E402

log = logging.getLogger("aibd.wording.merge")
RECORDS = ROOT / "data" / "records.json"
PROFILES = ROOT / "data" / "profiles.json"
TODAY = dt.date.today().isoformat()
CHANGE = (
    "Rewrote the headline and the description for a reader who knows none of the names "
    "in them. The facts and figures are unchanged."
)


def tidy(text: str) -> str:
    """The data's own typography: the punctuation pass, then straight apostrophes."""
    # The data writes apostrophes straight, and the site curls them when it sets the text.
    return punctuate(text.strip()).replace("’", "'")


def settle_metric(
    raw: dict[str, Any], patch: dict[str, Any], summary: str
) -> tuple[str | None, str | None]:
    """The key figure to store and the reason that it would break, if any.

    The key figure gets the same typography as the description, so that a range or an
    apostrophe cannot part the two. A numeral counts as supported when the entry
    writes the same number as a word.
    """
    given = patch.get("metric") or raw.get("metric")
    if not given:
        return None, None
    account = raw.get("account") or ""
    tidied = tidy(given)
    if tidied in summary or tidied in account:
        metric = tidied
    elif given in account:
        metric = given
    else:
        return None, (
            f"the key figure “{given}” is no longer word for word in the description "
            "or the account"
        )
    if patch.get("metric") and raw.get("metric"):
        if (
            numbers_in(metric)
            - numbers_in(raw["metric"], with_words=True)
            - numbers_in(account, with_words=True)
        ):
            return None, "the new key figure has a number that the entry lacks"
    if len(metric) > 100:
        return None, "the key figure is longer than 100 characters"
    return metric, None


def apply(raw: dict[str, Any], patch: dict[str, Any], known: set[str]) -> list[str]:
    """Apply one patch in place and return the reasons that hold it back, if any."""
    verdict = verdict_for(patch, raw, known)
    if verdict.held:
        return verdict.faults
    headline = tidy(patch["headline"])
    summary = tidy(patch["summary"])
    metric, fault = settle_metric(raw, patch, summary)
    if fault:
        return [fault]
    if headline == raw.get("headline") and summary == raw.get("summary"):
        return []
    raw["headline"] = headline
    raw["summary"] = summary
    if metric and metric != raw.get("metric"):
        raw["metric"] = metric
    if not any(r["date"] == TODAY and r["change"] == CHANGE for r in raw["revisions"]):
        raw["revisions"].append(
            {"date": TODAY, "change": CHANGE, "source": None, "editor": "AIBD"}
        )
    Record.model_validate(raw)
    return []


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--patches", type=Path, nargs="+", required=True)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    records = json.loads(RECORDS.read_text(encoding="utf-8"))
    bundle = profile_store.read_bundle(PROFILES)
    by_id = {r["id"]: r for r in records}
    profile_at = {p["case_id"]: i for i, p in enumerate(bundle["profiles"])}
    known = load_known()
    changed = held = 0
    for path in args.patches:
        for patch in json.loads(path.read_text(encoding="utf-8")):
            raw = by_id.get(patch.get("id"))
            if raw is None:
                log.error("no benefit with the number %s", patch.get("id"))
                continue
            before = (raw.get("headline"), raw.get("summary"))
            reasons = apply(raw, patch, known)
            if reasons:
                held += 1
                for reason in reasons:
                    print(f"HELD {patch['id']} {reason}")
                continue
            if before != (raw.get("headline"), raw.get("summary")):
                changed += 1
                at = profile_at[patch["id"]]
                bundle["profiles"][at] = refresh_profile(bundle["profiles"][at], raw)
    catalog = load_requirement_catalog(ROOT / "data" / "requirements.json")
    check = ROOT / "data" / ".profiles.check.json"
    dump(check, bundle)
    try:
        load_profiles(check, records, catalog, ROOT / "data" / "collections.json")
    finally:
        check.unlink(missing_ok=True)
    log.info("benefits changed: %d, held back: %d, profiles valid", changed, held)
    if args.write:
        dump(RECORDS, records)
        dump(PROFILES, bundle)
        log.info("written")


if __name__ == "__main__":
    main()
