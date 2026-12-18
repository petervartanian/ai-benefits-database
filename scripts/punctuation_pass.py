"""Curly quotation marks and en-dash ranges in record prose; quotations keep their words.

uv run python scripts/punctuation_pass.py [--write]
"""

from __future__ import annotations

import copy
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SINGLE = re.compile(r"(?<![A-Za-z0-9])'((?:[^'\n]|'(?=[a-z]))*?)'(?![A-Za-z0-9])")
DOUBLE = re.compile(r'"([^"\n]*?)"')
RANGE = re.compile(r"(?<!\d-)(?<![A-Za-z])(\d[\d.,]*%?)-(\d[\d.,]*)(?!-\d)")
ISO = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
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
LIMITS = {"summary": 300, "headline": 90, "metric": 100}
ADDRESS = re.compile(r"https?://[^\s\"<>)\]]+|\bdoi:\s*10\.\d{4,9}/[^\s\"<>)\]]+|\b10\.\d{4,9}/[^\s\"<>)\]]+")
counts: Counter = Counter()


def convert(text):
    if not isinstance(text, str) or not text:
        return text
    keep = {}

    def shield(m):
        key = f"\x00{len(keep)}\x00"
        keep[key] = m.group(0)
        return key

    out = ISO.sub(shield, text)
    # Addresses and identifiers keep their hyphens.
    out = ADDRESS.sub(shield, out)

    def dq(m):
        counts["double quotes"] += 1
        return "\u201c" + m.group(1) + "\u201d"

    out = DOUBLE.sub(dq, out)

    def sq(m):
        counts["single quotes"] += 1
        return "\u201c" + m.group(1) + "\u201d"

    out = SINGLE.sub(sq, out)

    def rg(m):
        counts["ranges"] += 1
        return m.group(1) + "\u2013" + m.group(2)

    out = RANGE.sub(rg, out)
    for key, val in keep.items():
        out = out.replace(key, val)
    return out


def convert_record(r):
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
    for v in r["revisions"]:
        v["change"] = convert(v["change"])


def fits(r):
    for f, n in LIMITS.items():
        if r.get(f) and len(r[f]) > n:
            return False
    m = r.get("metric")
    return not m or m in r["summary"] or m in r["account"]


def main(write):
    path = ROOT / "data" / "records.json"
    recs = json.loads(path.read_text())
    skipped = []
    for i, r in enumerate(recs):
        before = copy.deepcopy(r)
        convert_record(r)
        if not fits(r):
            recs[i] = before
            skipped.append(r["id"])
    print("changes:", dict(counts), "| left as they were:", skipped)
    if write:
        path.write_text(json.dumps(recs, indent=2, ensure_ascii=False) + "\n")
        print("written")


if __name__ == "__main__":
    main("--write" in sys.argv)
