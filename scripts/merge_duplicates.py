"""Merge records that describe the same case, keeping the merged identifier as a pointer.

The kept record gains every source of the merged one that it lacks and a dated
revision. The merged record leaves records.json and the profiles, and
data/merged.json maps its identifier to the kept record, so that its page and
citations still lead somewhere.

    uv run python scripts/merge_duplicates.py            # report
    uv run python scripts/merge_duplicates.py --write
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from aibd import profile_store  # noqa: E402
from aibd.models import Record  # noqa: E402
from aibd.requirements import load_profiles, load_requirement_catalog  # noqa: E402
from refresh_profiles import dump, refresh_profile  # noqa: E402

DATE = "2026-11-01"
# kept record, merged record, the reason in one sentence
PAIRS = [
    ("AIBD-0610", "AIBD-0637", "Both records describe the same stepped-wedge trial of Viz.ai LVO detection at four Houston stroke centers."),
    ("AIBD-0669", "AIBD-0616", "Both records describe the same randomized trial of ChatGPT for lesson preparation by science teachers in 68 schools."),
    ("AIBD-0642", "AIBD-0613", "Both records describe the same MASAI trial of Transpara-supported mammography screening in Sweden."),
    ("AIBD-0459", "AIBD-0466", "Both records describe Fondation Hirondelle's AI transcription of community radio in the eastern Democratic Republic of the Congo."),
    ("AIBD-0363", "AIBD-0323", "Both records describe Whale Safe's daily ratings of whale presence and of ship cooperation in the Santa Barbara Channel."),
]


def main() -> None:
    records = json.loads((ROOT / "data/records.json").read_text())
    bundle = profile_store.read_bundle(ROOT / "data/profiles.json")
    at = {r["id"]: r for r in records}
    merged_path = ROOT / "data/merged.json"
    merged = json.loads(merged_path.read_text()) if merged_path.exists() else []
    done = {m["id"] for m in merged}
    for keep_id, drop_id, reason in PAIRS:
        if drop_id in done or drop_id not in at:
            continue
        keep, drop = at[keep_id], at[drop_id]
        have = {(e.get("url"), e.get("quote")) for e in keep["evidence"]}
        moved = [e for e in drop["evidence"] if (e.get("url"), e.get("quote")) not in have]
        keep["evidence"].extend(moved)
        keep["revisions"].append({
            "date": DATE,
            "change": f"Merged {drop_id}, which described the same case, into this record, with {len(moved)} source{'s' if len(moved) != 1 else ''} that it lacked.",
            "source": None,
            "editor": "AIBD",
        })
        Record.model_validate(keep)
        merged.append({"id": drop_id, "into": keep_id, "date": DATE, "reason": reason})
        print(f"{drop_id} -> {keep_id}: moved {len(moved)} sources")
    gone = {m["id"] for m in merged}
    records = [r for r in records if r["id"] not in gone]
    bundle["profiles"] = [p for p in bundle["profiles"] if p["case_id"] not in gone]
    prof_at = {p["case_id"]: i for i, p in enumerate(bundle["profiles"])}
    for keep_id, _, _ in PAIRS:
        if keep_id in prof_at:
            i = prof_at[keep_id]
            bundle["profiles"][i] = refresh_profile(bundle["profiles"][i], at[keep_id])
    catalog = load_requirement_catalog(ROOT / "data/requirements.json")
    check = ROOT / "data/.profiles.check.json"
    check.write_text(json.dumps(bundle, ensure_ascii=False))
    try:
        load_profiles(check, [Record.model_validate(r) for r in records], catalog, ROOT / "data/collections.json")
    finally:
        check.unlink(missing_ok=True)
    print(f"records: {len(records)}; merged identifiers: {len(merged)}")
    if "--write" in sys.argv:
        dump(ROOT / "data/records.json", records)
        dump(ROOT / "data/profiles.json", bundle)
        merged_path.write_text(json.dumps(merged, ensure_ascii=False, indent=2) + "\n")
        print("written")


if __name__ == "__main__":
    main()
