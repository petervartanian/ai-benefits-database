"""Apply the editor's revisions to benefits already in the database.

A revision file is a list of entries, one for each benefit:

    {"id": "AIBD-0789",
     "set": {"summary": "..."},
     "account_replace": [{"old": "...", "new": "..."}],
     "account_append": "One or more sentences for the end of the account.",
     "ratings": [{"group": "personal", "depth": 5, "reason": "..."}],
     "add_evidence": [{"kind": "...", "citation": "...", "title": "...", "url": "...",
                       "date": "2024-08-06", "written_by": "makers", "quote": "..."}],
     "set_evidence": [{"url": "...", "supports_benefit": true, "quote": "..."}],
     "design": {"design": "no comparison", "quote": "...", "where": "account"},
     "revision": {"change": "...", "source": "..."}}

Every key but id and revision is optional. A rating replaces the rating of its group. Each
quotation of an added or changed source, and of a later outcome or a comparison set through
"set", is checked against its page, and an entry with a quotation that is not found there is
left out whole and reported. A design's quotation must
stand in the benefit's own text. A changed benefit must still validate.

    AIBD_PAGE_CACHE=... uv run python scripts/revise_records.py FILE.json [...]            # report
    AIBD_PAGE_CACHE=... uv run python scripts/revise_records.py FILE.json [...] --write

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

from aibd.certainty import CHANGE_REASON, DESIGNS, certainty_of  # noqa: E402
from aibd.models import Record  # noqa: E402
from source_text import page_text, quote_found  # noqa: E402

RECORDS = ROOT / "data" / "records.json"
DESIGNS_FILE = ROOT / "data" / "designs.json"
GROUPS = ("personal", "organizational", "societal")


def state(record: dict, designs: dict) -> dict:
    """What a reader sees of the benefit: grade, deepest depth, certainty and magnitude."""
    checked = Record.model_validate(record)
    depths = [rating.depth for rating in checked.ratings if rating.depth is not None]
    return {
        "grade": checked.evidence_word,
        "depth": max(depths) if depths else None,
        "certainty": certainty_of(checked, designs)["level"],
        "magnitude": checked.magnitude,
    }


def quotation_stands(url: str, quote: str) -> bool:
    text = page_text(url)
    return bool(text) and quote_found(quote, text)


def revise(record: dict, entry: dict, designs: dict, today: str) -> tuple[dict | None, dict | None, str | None]:
    """The revised benefit and its design, or the reason why the entry was left out."""
    trial = json.loads(json.dumps(record))
    for key, value in (entry.get("set") or {}).items():
        if key in ("id", "evidence", "ratings", "revisions"):
            return None, None, f"the field {key} is not set this way"
        if key in ("later", "comparator") and isinstance(value, dict) and value.get("quote") and value.get("url"):
            if not quotation_stands(value["url"], value["quote"]):
                return None, None, f"the quotation of the {key} was not found on its page: {value['quote'][:70]!r}"
        trial[key] = value
    if entry.get("account_append"):
        trial["account"] = trial.get("account", "").rstrip() + " " + entry["account_append"].strip()
    for swap in entry.get("account_replace") or []:
        if trial.get("account", "").count(swap["old"]) != 1:
            return None, None, f"the account does not hold this passage once: {swap['old'][:60]!r}"
        trial["account"] = trial["account"].replace(swap["old"], swap["new"])
    for rating in entry.get("ratings") or []:
        group, depth, reason = rating.get("group"), rating.get("depth"), (rating.get("reason") or "").strip()
        if group not in GROUPS or not reason or not (depth is None or (isinstance(depth, int) and 1 <= depth <= 5)):
            return None, None, "a rating needs a group, a reason and a depth from 1 to 5 or none"
        kept = [r for r in trial.get("ratings") or [] if r.get("group") != group]
        trial["ratings"] = kept + [{"group": group, "depth": depth, "reason": reason}]
    for source in entry.get("add_evidence") or []:
        url, quote = (source.get("url") or "").strip(), (source.get("quote") or "").strip()
        if not url or not quote:
            return None, None, "an added source needs its address and a quotation"
        if not quotation_stands(url, quote):
            return None, None, f"the quotation was not found on its page: {quote[:70]!r} at {url}"
        trial.setdefault("evidence", []).append(source)
    for change in entry.get("set_evidence") or []:
        matches = [e for e in trial.get("evidence") or [] if e.get("url") == change.get("url")]
        if not matches:
            return None, None, f"no source on file at {change.get('url')}"
        for source in matches:
            if "quote" in change:
                if not quotation_stands(change["url"], change["quote"]):
                    return None, None, f"the quotation was not found on its page: {change['quote'][:70]!r}"
                source["quote"] = change["quote"]
            for key in ("supports_benefit", "kind", "written_by", "citation", "title"):
                if key in change:
                    source[key] = change[key]
            if source.get("supports_benefit") is True:
                source.pop("supports_benefit")
    design = None
    if entry.get("design"):
        design = {k: entry["design"][k] for k in ("design", "quote", "where") if k in entry["design"]}
        text = json.dumps(trial, ensure_ascii=False)
        if design.get("design") not in DESIGNS:
            return None, None, f"unknown design {design.get('design')!r}"
        if json.dumps(design.get("quote") or "", ensure_ascii=False)[1:-1] not in text or not design.get("quote"):
            return None, None, "the design's quotation does not stand in the benefit"
        changes = [
            {k: c[k] for k in ("domain", "levels", "reason", "quote") if k in c}
            for c in entry["design"].get("changes", [])
        ]
        for change in changes:
            if change.get("domain") not in CHANGE_REASON or json.dumps(change.get("quote") or "", ensure_ascii=False)[1:-1] not in text:
                return None, None, "a change of level needs one of the listed reasons and a quotation from the benefit"
        if changes:
            design["changes"] = changes
    note = entry.get("revision") or {}
    if not (note.get("change") or "").strip():
        return None, None, "a revision needs a sentence that says what changed"
    trial.setdefault("revisions", []).append(
        {"date": today, "change": note["change"].strip(), "source": note.get("source"), "editor": "AIBD"}
    )
    try:
        Record.model_validate(trial)
    except Exception as error:  # noqa: BLE001
        return None, None, f"the revised benefit does not validate: {str(error)[:240]}"
    return trial, design, None


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("files", nargs="+", type=Path)
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()

    records = json.loads(RECORDS.read_text(encoding="utf-8"))
    by_id = {record["id"]: record for record in records}
    stored = json.loads(DESIGNS_FILE.read_text(encoding="utf-8"))
    designs = stored["designs"]
    today = dt.date.today().isoformat()
    report = {"changed": [], "left_out": []}
    for path in args.files:
        for entry in json.loads(path.read_text(encoding="utf-8")):
            record = by_id.get(entry.get("id"))
            if record is None:
                report["left_out"].append({"id": entry.get("id"), "why": "no such benefit"})
                continue
            before = state(record, designs)
            revised, design, why = revise(record, entry, designs, today)
            if why:
                report["left_out"].append({"id": record["id"], "why": why})
                continue
            if design:
                designs[record["id"]] = design
            record.clear()
            record.update(revised)
            report["changed"].append({"id": record["id"], "before": before, "after": state(record, designs)})

    print(f"{len(report['changed'])} benefits revised, {len(report['left_out'])} entries left out")
    for item in report["changed"]:
        moved = {k: (item["before"][k], item["after"][k]) for k in item["before"] if item["before"][k] != item["after"][k]}
        print("  revised", item["id"], "|", ", ".join(f"{k} {a} -> {b}" for k, (a, b) in moved.items()) or "no grade, depth or certainty moved")
    for item in report["left_out"]:
        print("  left out", item["id"], "|", item["why"])
    if args.report:
        args.report.write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    if args.write and report["changed"]:
        RECORDS.write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        stored["designs"] = dict(sorted(designs.items()))
        DESIGNS_FILE.write_text(json.dumps(stored, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("wrote", RECORDS, "and", DESIGNS_FILE)


if __name__ == "__main__":
    main()
