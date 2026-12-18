"""Merge headline, metric and function from an enrichment batch into the records.

Every headline is checked for added facts: a token with a digit, or a capitalised
token after the first word, must appear in the record's own text. Every metric must
be an exact substring of the summary or account. Rows that fail are reported and
skipped, never merged.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

FUNCTIONS = {
    "detection",
    "forecasting",
    "triage and alerting",
    "targeting and allocation",
    "decoding and translation",
    "discovery and proof",
    "design and generation",
    "control and assistance",
    "reconstruction and restoration",
}


def record_text(r: dict) -> str:
    return " ".join(
        str(r.get(k) or "")
        for k in ("title", "summary", "account", "system", "developer", "purpose")
    )


def headline_problems(headline: str, text: str) -> list[str]:
    problems = []
    if len(headline) > 64:
        problems.append(f"too long ({len(headline)})")
    if headline.endswith("."):
        problems.append("ends with a period")
    tokens = re.findall(r"[A-Za-z0-9][A-Za-z0-9.\-'’%/+]*", headline)
    for i, tok in enumerate(tokens):
        core = re.sub(r"(['’]s|['’]|[.,;:]+)$", "", tok)
        if not core:
            continue
        needs = any(ch.isdigit() for ch in core) or (i > 0 and core[0].isupper())
        if needs and core not in text:
            problems.append(f"'{core}' not in record text")
    return problems


def main(batch_path: str, records_path: str = "data/records.json") -> int:
    batch = json.loads(Path(batch_path).read_text())["records"]
    records = json.loads(Path(records_path).read_text())
    by_id = {r["id"]: r for r in records}
    merged = skipped = 0
    for row in batch:
        r = by_id.get(row["id"])
        if r is None:
            print("unknown id", row["id"])
            skipped += 1
            continue
        text = record_text(r)
        bad = headline_problems(row["headline"], text)
        metric = row.get("metric")
        if metric and metric not in (r["summary"] + " " + r["account"]):
            bad.append("metric is not a verbatim substring")
        if metric and len(metric) > 90:
            bad.append(f"metric too long ({len(metric)})")
        if bad:
            print(row["id"], "SKIPPED:", "; ".join(bad))
            skipped += 1
            continue
        r["headline"] = row["headline"]
        r["metric"] = metric
        merged += 1
    Path(records_path).write_text(json.dumps(records, indent=1, ensure_ascii=False))
    print(f"merged={merged} skipped={skipped}")
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
