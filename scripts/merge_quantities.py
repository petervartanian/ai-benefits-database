"""Merge quantities that a second reading found in a benefit's own sources: depth and size inputs.

A patch file is a list of entries, one for each benefit:

    {"id": "AIBD-1256",
     "ratings": [{"group": "organizational", "depth": 2, "reason": "..."}],
     "size": {"duration": {"band": 4, "fact": "...", "quote": "...", "url": "..."}}}

Only what the record lacks is filled: a size input that has no band, and the depth of a group
that has none. A banded input or a rated group is left as it stands. Every quotation is checked
against its page before anything is applied, and an input whose quotation is not found there is
dropped and reported. A changed record must still validate, and it gains a dated revision.

    AIBD_PAGE_CACHE=... uv run python scripts/merge_quantities.py PATCH.json [...]            # report
    AIBD_PAGE_CACHE=... uv run python scripts/merge_quantities.py PATCH.json [...] --write

Run scripts/refresh_profiles.py --write afterwards.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from aibd.models import Record  # noqa: E402
from source_text import page_text, quote_found  # noqa: E402

RECORDS = ROOT / "data" / "records.json"
INPUTS = ("reach", "duration", "distribution", "frequency")
GROUPS = ("personal", "organizational", "societal")
WORDS = {"reach": "reach", "duration": "duration", "distribution": "distribution", "frequency": "frequency"}


def join_words(words: list[str]) -> str:
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("patches", nargs="+", type=Path)
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()

    data = json.loads(RECORDS.read_text(encoding="utf-8"))
    records = data["records"] if isinstance(data, dict) else data
    by_id = {record["id"]: record for record in records}
    entries = [entry for path in args.patches for entry in json.loads(path.read_text(encoding="utf-8"))]
    today = dt.date.today().isoformat()
    report = {"entries": len(entries), "changed": [], "dropped": [], "unknown": [], "invalid": []}
    magnitudes_before = sum(1 for record in records if Record.model_validate(record).magnitude is not None)

    for entry in entries:
        record = by_id.get(entry.get("id"))
        if record is None:
            report["unknown"].append(entry.get("id"))
            continue
        before = json.dumps(record, sort_keys=True)
        trial = json.loads(before)
        filled, urls = [], []
        for name in INPUTS:
            new = (entry.get("size") or {}).get(name)
            if not new:
                continue
            old = (trial.get("size") or {}).get(name) or {}
            if old.get("band") is not None:
                report["dropped"].append({"id": record["id"], "input": name, "why": "the record already bands it"})
                continue
            band, fact, quote, url = new.get("band"), (new.get("fact") or "").strip(), (new.get("quote") or "").strip(), (new.get("url") or "").strip()
            if not (isinstance(band, int) and 1 <= band <= 5 and fact and quote and url):
                report["dropped"].append({"id": record["id"], "input": name, "why": "a band needs its fact, quote and url"})
                continue
            text = page_text(url)
            if not text or not quote_found(quote, text):
                report["dropped"].append({"id": record["id"], "input": name, "why": "the quotation was not found on its page", "quote": quote[:120], "url": url})
                continue
            trial.setdefault("size", {})[name] = {"band": band, "fact": fact, "quote": quote, "url": url}
            filled.append(WORDS[name])
            urls.append(url)
        rated = []
        for rating in entry.get("ratings") or []:
            group, depth, reason = rating.get("group"), rating.get("depth"), (rating.get("reason") or "").strip()
            if group not in GROUPS or not (isinstance(depth, int) and 1 <= depth <= 5) or not reason:
                report["dropped"].append({"id": record["id"], "input": f"depth for {group}", "why": "a rating needs a group, a depth from 1 to 5 and a reason"})
                continue
            current = next((r for r in trial.get("ratings") or [] if r.get("group") == group), None)
            if current is not None and current.get("depth") is not None:
                report["dropped"].append({"id": record["id"], "input": f"depth for {group}", "why": "the record already rates it"})
                continue
            if current is None:
                trial.setdefault("ratings", []).append({"group": group, "depth": depth, "reason": reason})
            else:
                current["depth"], current["reason"] = depth, reason
            rated.append(group)
        if not filled and not rated:
            continue
        parts = []
        if rated:
            parts.append("the depth of the benefit")
        if filled:
            parts.append("its " + join_words(filled))
        trial.setdefault("revisions", []).append(
            {"date": today, "change": f"Added {join_words(parts)} from the cited sources.", "source": "; ".join(dict.fromkeys(urls)) or None, "editor": "AIBD"}
        )
        try:
            checked = Record.model_validate(trial)
        except Exception as error:  # noqa: BLE001
            report["invalid"].append({"id": record["id"], "error": str(error)[:300]})
            continue
        record.clear()
        record.update(trial)
        report["changed"].append({"id": record["id"], "inputs": filled, "depth": rated, "magnitude": checked.magnitude})

    magnitudes_after = sum(1 for record in records if Record.model_validate(record).magnitude is not None)
    report["magnitudes"] = {"before": magnitudes_before, "after": magnitudes_after}
    print(
        f"{len(entries)} entries: {len(report['changed'])} benefits changed, {len(report['dropped'])} inputs dropped, "
        f"{len(report['invalid'])} invalid, {len(report['unknown'])} unknown; magnitudes {magnitudes_before} -> {magnitudes_after}"
    )
    for item in report["dropped"][:12]:
        print("  dropped", item["id"], item["input"], "|", item["why"])
    for item in report["invalid"][:6]:
        print("  invalid", item["id"], "|", item["error"][:160])
    if args.report:
        args.report.write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    if args.write and report["changed"]:
        from refresh_profiles import dump  # the records file keeps the loader's own layout

        dump(RECORDS, data)
        print("wrote", RECORDS)


if __name__ == "__main__":
    main()
