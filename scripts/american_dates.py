"""Write the dates of record prose in the American order.

    uv run python scripts/american_dates.py [--write] [--show N]

"5 November 2026" becomes "November 5, 2026", with a comma after the year when the
sentence goes on. A range of days ("7-10 May 2025") and a day without a year
("21 October") follow the same order. Quotations, citations, source titles, notes of
the brief, and the revision history stay verbatim. A benefit whose key figure would
no longer be word for word in its description or account is left as it was.

A date in another order is the same value. The profile of each changed benefit
therefore takes the new text into the answers that copy record fields before the
refresh, so that a review of the old text still covers the answer.
"""

from __future__ import annotations

import argparse
import copy
import json
import logging
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

log = logging.getLogger("aibd.dates")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from aibd import profile_store  # noqa: E402
from refresh_profiles import dump, refresh_profile  # noqa: E402

RECORDS = ROOT / "data" / "records.json"
PROFILES = ROOT / "data" / "profiles.json"
MONTH = "January|February|March|April|May|June|July|August|September|October|November|December"
DAY = r"(\d{1,2})(?:st|nd|rd|th)?"
QUOTED = re.compile(
    r"“[^”]*”|\"[^\"]*\"|‘[^’]*’|(?<![A-Za-z0-9])'(?:[^']|'(?=[a-z]))*?'(?![A-Za-z0-9])"
)
WEEKDAY = re.compile(
    r"\b(Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday),? "
    rf"{DAY} ({MONTH})(?:,? (\d{{4}}))?\b"
)
LIST = re.compile(rf"\b{DAY}, {DAY},? and {DAY} ({MONTH})(?:,? (\d{{4}}))?\b")
RANGE = re.compile(rf"\b{DAY}(\s?[–-]\s?| to | and ){DAY} ({MONTH})(?:,? (\d{{4}}))?\b")
FULL = re.compile(rf"\b{DAY} ({MONTH}),? (\d{{4}})\b")
SHORT = re.compile(rf"\b{DAY} ({MONTH})\b(?!,? \d{{4}})")
# After a year the sentence goes on without a comma only before these.
NO_COMMA = re.compile(r"\s*(?:$|[.,;:!?)\]”’\"]|[–—(]|['’]s\b)")
TOP_FIELDS = (
    "title",
    "headline",
    "summary",
    "metric",
    "account",
    "purpose",
    "brief",
    "taxonomy_note",
    "unrated_because",
    "location",
    "system",
    "deployer",
    "developer",
    "model_version",
)
LIMITS = {"summary": 300, "headline": 90, "metric": 100}
counts: Counter[str] = Counter()


def _year(match: re.Match[str], year: str) -> str:
    """The year, with a comma when the sentence goes on behind it."""
    tail = match.string[match.end() :]
    return f", {year}" if NO_COMMA.match(tail) else f", {year},"


def _weekday(match: re.Match[str]) -> str:
    weekday, day, month, year = match.groups()
    counts["a weekday with its date"] += 1
    if year:
        return f"{weekday}, {month} {day}" + _year(match, year)
    tail = match.string[match.end() :]
    return f"{weekday}, {month} {day}" + ("" if NO_COMMA.match(tail) else ",")


def _list(match: re.Match[str]) -> str:
    first, second, third, month, year = match.groups()
    counts["a list of days"] += 1
    return f"{month} {first}, {second}, and {third}" + (
        _year(match, year) if year else ""
    )


def _range(match: re.Match[str]) -> str:
    first, joint, last, month, year = match.groups()
    joint = "–" if joint.strip() in ("-", "–") else joint
    counts["a range of days"] += 1
    return f"{month} {first}{joint}{last}" + (_year(match, year) if year else "")


def _full(match: re.Match[str]) -> str:
    day, month, year = match.groups()
    counts["day, month, and year"] += 1
    return f"{month} {day}" + _year(match, year)


def _short(match: re.Match[str]) -> str:
    counts["day and month"] += 1
    return f"{match.group(2)} {match.group(1)}"


def convert(text: Any) -> Any:
    """The text with its dates in the American order; quotations stay verbatim."""
    if not isinstance(text, str) or not text:
        return text
    keep: dict[str, str] = {}

    def shield(match: re.Match[str]) -> str:
        key = f"\x00{len(keep)}\x00"
        keep[key] = match.group(0)
        return key

    out = QUOTED.sub(shield, text)
    for pattern, replace in (
        (WEEKDAY, _weekday),
        (LIST, _list),
        (RANGE, _range),
        (FULL, _full),
        (SHORT, _short),
    ):
        out = pattern.sub(replace, out)
    for key, value in keep.items():
        out = out.replace(key, value)
    return out


def convert_record(record: dict[str, Any]) -> None:
    """Convert the fields that hold the Database's own prose, in place."""
    for field in TOP_FIELDS:
        if record.get(field):
            record[field] = convert(record[field])
    role = record.get("ai_role") or {}
    if role.get("statement"):
        role["statement"] = convert(role["statement"])
    for rating in record.get("ratings") or []:
        if rating.get("reason"):
            rating["reason"] = convert(rating["reason"])
    replication = record.get("replication") or {}
    for field in ("produced_by", "must_hold"):
        if replication.get(field):
            replication[field] = [convert(item) for item in replication[field]]
    for echo in replication.get("echoes") or []:
        if echo.get("setting"):
            echo["setting"] = convert(echo["setting"])
    for key, fields in (
        ("comparator", ("note", "against", "before", "after")),
        ("later", ("note",)),
        ("paired_incident", ("basis",)),
        ("learns_from_data", ("note",)),
    ):
        part = record.get(key) or {}
        for field in fields:
            if part.get(field):
                part[field] = convert(part[field])
    for part in (record.get("size") or {}).values():
        if isinstance(part, dict):
            for field in ("fact", "reason"):
                if part.get(field):
                    part[field] = convert(part[field])


def _convert_tree(node: Any) -> Any:
    if isinstance(node, dict):
        return {key: _convert_tree(value) for key, value in node.items()}
    if isinstance(node, list):
        return [_convert_tree(value) for value in node]
    return convert(node)


def sync_profile(
    profile: dict[str, Any], before: dict[str, Any], after: dict[str, Any]
) -> None:
    """Carry a record's reordered dates into the answers that copy its fields."""
    for resolution in profile["fields"].values():
        value = resolution.get("value") or {}
        if value.get("kind") == "record_fields":
            stored = value.get("fields") or {}
            for name in stored:
                if name in after and stored[name] == before.get(name):
                    stored[name] = copy.deepcopy(after[name])
        if "display" in resolution:
            resolution["display"] = _convert_tree(resolution["display"])


def reviewed(profile: dict[str, Any]) -> int:
    """How many answers of a profile a source review has settled."""
    return sum(
        resolution.get("review_state") == "reviewed"
        for resolution in profile["fields"].values()
    )


def fits(record: dict[str, Any]) -> bool:
    """The limits still hold, and the key figure is still a verbatim substring."""
    for field, limit in LIMITS.items():
        if record.get(field) and len(record[field]) > limit:
            return False
    metric = record.get("metric")
    return (
        not metric
        or metric in (record.get("summary") or "")
        or metric in (record.get("account") or "")
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--show", type=int, default=0, help="print N changed passages")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    records = json.loads(RECORDS.read_text(encoding="utf-8"))
    bundle = profile_store.read_bundle(PROFILES)
    profile_at = {p["case_id"]: i for i, p in enumerate(bundle["profiles"])}
    changed, skipped, shown = 0, [], 0
    reviews_before = reviews_after = 0
    for index, record in enumerate(records):
        before = copy.deepcopy(record)
        tally = Counter(counts)
        convert_record(record)
        if record == before:
            continue
        if not fits(record):
            records[index] = before
            counts.clear()
            counts.update(tally)
            skipped.append(record["id"])
            continue
        changed += 1
        at = profile_at[record["id"]]
        profile = bundle["profiles"][at]
        reviews_before += reviewed(profile)
        in_records = Counter(counts)
        sync_profile(profile, before, record)
        # The tally reports the dates of the records, not their copies in a profile.
        counts.clear()
        counts.update(in_records)
        bundle["profiles"][at] = refresh_profile(profile, record)
        reviews_after += reviewed(bundle["profiles"][at])
        if shown < args.show and before.get("account") != record.get("account"):
            shown += 1
            print(
                f"{record['id']}\n  - {before['account'][:260]}\n  + {record['account'][:260]}"
            )
    log.info("benefits changed: %d | dates turned: %s", changed, dict(counts))
    log.info(
        "left as they were because a limit or the key figure would break: %s", skipped
    )
    log.info(
        "reviewed answers in the changed profiles: %d before, %d after",
        reviews_before,
        reviews_after,
    )
    if reviews_after != reviews_before:
        raise SystemExit("a review would be lost: nothing written")
    if args.write:
        RECORDS.write_text(
            json.dumps(records, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        dump(PROFILES, bundle)
        log.info("written")


if __name__ == "__main__":
    main()
