"""Cut the benefits that still need a new headline and description into batches for rewriters.

    uv run python scripts/wording_batches.py --out DIR --ids FILE [--done FILE ...] [--size 30]

FILE for --ids is a JSON list of benefit numbers in the order to work through them. Each
--done file is a list of patches whose benefits are left out. Each batch is written as
DIR/bNN_input.json with the entry's own facts, as docs/procedures/wording.md asks.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from wording_guards import ai_grounds  # noqa: E402

log = logging.getLogger("aibd.wording.batches")
RECORDS = ROOT / "data" / "records.json"
ACCOUNT_MAX = 1500


def compact(record: dict[str, Any]) -> dict[str, Any]:
    """What a rewriter needs of one entry."""
    learns = record.get("learns_from_data") or {}
    later = record.get("later") or {}
    metric = record.get("metric")
    return {
        "id": record["id"],
        "headline_now": record.get("headline"),
        "description_now": record.get("summary"),
        "metric": metric,
        "metric_is_in_the_account": bool(metric)
        and metric in (record.get("account") or ""),
        "ground_for_AI": ai_grounds(record),
        "account": (record.get("account") or "")[:ACCOUNT_MAX],
        "purpose": record.get("purpose"),
        "system": record.get("system"),
        "developer": record.get("developer"),
        "deployer": record.get("deployer"),
        "location": record.get("location"),
        "date_observed": record.get("date_observed"),
        "benefit_status": record.get("benefit_status"),
        "later": {k: later.get(k) for k in ("status", "note")} if later else None,
        "learns_from_data": learns.get("note") if learns else None,
        "sources": [
            {
                "kind": source.get("kind"),
                "written_by": source.get("written_by"),
                "title": (source.get("title") or source.get("citation") or "")[:160],
            }
            for source in record.get("evidence", [])[:4]
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--ids", type=Path, required=True)
    parser.add_argument("--done", type=Path, nargs="*", default=[])
    parser.add_argument("--size", type=int, default=30)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    records = {r["id"]: r for r in json.loads(RECORDS.read_text(encoding="utf-8"))}
    done = {
        p["id"]
        for path in args.done
        for p in json.loads(path.read_text(encoding="utf-8"))
    }
    todo = [
        i
        for i in json.loads(args.ids.read_text(encoding="utf-8"))
        if i in records and i not in done
    ]
    args.out.mkdir(parents=True, exist_ok=True)
    batches = [todo[i : i + args.size] for i in range(0, len(todo), args.size)]
    if len(batches) > 1 and len(batches[-1]) < args.size // 3:
        batches[-2].extend(batches.pop())
    for number, ids in enumerate(batches, start=1):
        path = args.out / f"b{number:02d}_input.json"
        path.write_text(
            json.dumps(
                [compact(records[i]) for i in ids], ensure_ascii=False, indent=1
            ),
            encoding="utf-8",
        )
    log.info(
        "%d benefits in %d batches, written to %s", len(todo), len(batches), args.out
    )


if __name__ == "__main__":
    main()
