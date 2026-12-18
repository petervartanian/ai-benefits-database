"""Spell out abbreviated months in record prose, leaving quotations, citations and source titles verbatim.

uv run python scripts/expand_months.py [--write]
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MONTHS = {
    "Jan": "January",
    "Feb": "February",
    "Mar": "March",
    "Apr": "April",
    "Jun": "June",
    "Jul": "July",
    "Aug": "August",
    "Sep": "September",
    "Sept": "September",
    "Oct": "October",
    "Nov": "November",
    "Dec": "December",
}
DATE = re.compile(
    r"\b(\d{1,2}) (Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sept|Sep|Oct|Nov|Dec)\.? (\d{4})\b"
)
QUOTED = re.compile(
    r"“[^”]*”|\"[^\"]*\"|‘[^’]*’|(?<![A-Za-z0-9])'(?:[^']|'(?=[a-z]))*?'(?![A-Za-z0-9])"
)
FIELDS = (
    "title",
    "summary",
    "headline",
    "metric",
    "account",
    "purpose",
    "taxonomy_note",
    "brief",
    "unrated_because",
)
counts: Counter = Counter()


def convert(text):
    if not isinstance(text, str) or not text:
        return text
    keep: dict[str, str] = {}

    def shield(m):
        key = f"\x00{len(keep)}\x00"
        keep[key] = m.group(0)
        return key

    shielded = QUOTED.sub(shield, text)

    def rep(m):
        counts[m.group(2)] += 1
        return f"{m.group(1)} {MONTHS[m.group(2)]} {m.group(3)}"

    out = DATE.sub(rep, shielded)
    for key, val in keep.items():
        out = out.replace(key, val)
    return out


def convert_record(r: dict) -> None:
    for f in FIELDS:
        if r.get(f):
            r[f] = convert(r[f])
    if r.get("brief_notes"):
        r["brief_notes"] = [convert(x) for x in r["brief_notes"]]
    r["ai_role"]["statement"] = convert(r["ai_role"]["statement"])
    for rt in r["ratings"]:
        rt["reason"] = convert(rt["reason"])
    rep = r["replication"]
    rep["produced_by"] = [convert(x) for x in rep["produced_by"]]
    rep["must_hold"] = [convert(x) for x in rep["must_hold"]]
    for ec in rep["echoes"]:
        ec["setting"] = convert(ec["setting"])
    for key in ("comparator", "later"):
        if r.get(key) and r[key].get("note"):
            r[key]["note"] = convert(r[key]["note"])
    if r.get("comparator") and r["comparator"].get("against"):
        r["comparator"]["against"] = convert(r["comparator"]["against"])
    if r.get("paired_incident") and r["paired_incident"].get("basis"):
        r["paired_incident"]["basis"] = convert(r["paired_incident"]["basis"])


LIMITS = {"summary": 300, "headline": 90, "metric": 100}


def fits(r: dict) -> bool:
    """The record's limits still hold and the metric is still a verbatim substring."""
    for f, n in LIMITS.items():
        if r.get(f) and len(r[f]) > n:
            return False
    m = r.get("metric")
    return not m or m in r["summary"] or m in r["account"]


def main(write: bool) -> None:
    import copy

    path = ROOT / "data" / "records.json"
    recs = json.loads(path.read_text())
    skipped = []
    for i, r in enumerate(recs):
        before = copy.deepcopy(r)
        convert_record(r)
        if not fits(r):
            recs[i] = before
            skipped.append(r["id"])
    print("replacements:", sum(counts.values()), "| by month:", counts.most_common())
    print("records left as they were because a limit would break:", skipped)
    if write:
        path.write_text(json.dumps(recs, indent=2, ensure_ascii=False) + "\n")
        print("written")


if __name__ == "__main__":
    main("--write" in sys.argv)
