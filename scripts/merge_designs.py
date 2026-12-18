"""Merge the editor's confirmed designs into data/designs.json.

Each confirmation names the design of a benefit's lead measurement, with a quotation from
the benefit's own data. Only confirmations marked sure, whose quotation appears verbatim in
the benefit, are kept; the rest stay open.

    uv run python scripts/merge_designs.py OUT_BATCH.json [...] [--write]
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from aibd.certainty import CHANGE_REASON, DESIGNS  # noqa: E402


def main(paths: list[str], write: bool) -> None:
    records = {r["id"]: r for r in json.loads((ROOT / "data/records.json").read_text())}
    target = ROOT / "data" / "designs.json"
    current = json.loads(target.read_text())["designs"] if target.exists() else {}
    kept, dropped = dict(current), {}
    for path in paths:
        for item in json.loads(Path(path).read_text()):
            rid, design = item.get("id"), item.get("design")
            text = json.dumps(records.get(rid, {}), ensure_ascii=False)
            quote = (item.get("quote") or "").strip()
            why = None
            if rid not in records:
                why = "unknown benefit"
            elif design not in DESIGNS:
                why = f"unknown design {design!r}"
            elif not item.get("sure"):
                why = "marked unsure"
            elif not quote or json.dumps(quote, ensure_ascii=False)[1:-1] not in text:
                why = "quotation not found in the benefit"
            if why:
                dropped[rid] = why
                continue
            changes = [
                {k: c[k] for k in ("domain", "levels", "reason", "quote") if k in c}
                for c in item.get("changes", [])
                if c.get("domain") in CHANGE_REASON
                and json.dumps((c.get("quote") or "").strip(), ensure_ascii=False)[1:-1]
                in text
            ]
            kept[rid] = {"design": design, "quote": quote, "where": item.get("where")}
            if changes:
                kept[rid]["changes"] = changes
    reasons = {}
    for why in dropped.values():
        reasons[why] = reasons.get(why, 0) + 1
    print(f"kept {len(kept)} confirmed designs; left open {len(dropped)}: {reasons}")
    if write:
        target.write_text(
            json.dumps(
                {
                    "_note": "The editor's confirmed design of each benefit's lead measurement, with a quotation from the benefit. Benefits whose fields settle the design are not listed.",
                    "designs": dict(sorted(kept.items())),
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--write"]
    main(args, "--write" in sys.argv)
