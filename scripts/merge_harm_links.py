"""Link records to comparable incidents in the AI Incident Database.

Each pairing names an incident about the same kind of system harming the same
kind of stakeholder. Pairings come from reviewed JSON lists; titles are taken
from the incident table itself, never from the review notes.

    uv run python scripts/merge_harm_links.py --pairings DIR --incidents incidents.csv
    ... --write
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from aibd.models import PairedIncident, Record  # noqa: E402
from aibd.requirements import load_profiles, load_requirement_catalog  # noqa: E402
from refresh_profiles import dump, refresh_profile  # noqa: E402
from aibd import profile_store  # noqa: E402

log = logging.getLogger("aibd.harm")
RECORDS = ROOT / "data" / "records.json"
PROFILES = ROOT / "data" / "profiles.json"
TODAY = "2026-10-29"
DATABASE = "AI Incident Database"
SNAPSHOT = "26 October 2026"


def sentence(text: str) -> str:
    text = (text or "").strip()
    return text if not text or text[-1] in '.!?”"' else text + "."


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pairings", type=Path, required=True)
    parser.add_argument("--incidents", type=Path, required=True)
    parser.add_argument(
        "--min-confidence", default="medium", choices=["high", "medium", "low"]
    )
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    csv.field_size_limit(10**9)
    incidents = {
        row["incident_id"]: row
        for row in csv.DictReader(args.incidents.open(newline="", encoding="utf-8"))
    }
    rank = {"high": 3, "medium": 2, "low": 1}
    floor = rank[args.min_confidence]

    records = json.loads(RECORDS.read_text())
    bundle = profile_store.read_bundle(PROFILES)
    at = {r["id"]: i for i, r in enumerate(records)}
    prof_at = {p["case_id"]: i for i, p in enumerate(bundle["profiles"])}
    added = replaced = removed = kept = skipped = 0
    for path in sorted(args.pairings.glob("*.json")):
        for item in json.loads(path.read_text()):
            rid = item.get("id")
            if rid not in at:
                continue
            raw = records[at[rid]]
            current = raw.get("paired_incident")
            incident_id = item.get("incident_id")
            incident_id = (
                str(incident_id) if incident_id not in (None, "", "null") else None
            )
            confident = rank.get(item.get("confidence") or "low", 1) >= floor
            if incident_id and (
                incident_id not in incidents
                or not confident
                or not item.get("basis")
                or not item.get("group")
            ):
                skipped += 1
                continue
            if not incident_id:
                if current:
                    # A rejected pairing leaves the record; the reason is in the revision.
                    raw["paired_incident"] = None
                    reason = sentence(
                        item.get("why_not")
                        or "The incident does not concern the same kind of system and stakeholder"
                    )
                    raw["revisions"].append(
                        {
                            "date": TODAY,
                            "change": f"Removed the link to {DATABASE} incident {current['identifier']}. {reason}",
                            "source": current.get("url"),
                            "editor": "AIBD",
                        }
                    )
                    removed += 1
            else:
                row = incidents[incident_id]
                pairing = PairedIncident.model_validate(
                    {
                        "database": DATABASE,
                        "identifier": incident_id,
                        "title": row["title"].strip(),
                        "url": f"https://incidentdatabase.ai/cite/{incident_id}",
                        "severity": None,
                        "group": item["group"],
                        "basis": sentence(item["basis"]),
                    }
                ).model_dump(mode="json")
                if current and current.get("identifier") == incident_id:
                    if (
                        current.get("basis") != pairing["basis"]
                        or current.get("group") != pairing["group"]
                    ):
                        raw["paired_incident"] = pairing
                        raw["revisions"].append(
                            {
                                "date": TODAY,
                                "change": f"Restated why {DATABASE} incident {incident_id} is comparable.",
                                "source": pairing["url"],
                                "editor": "AIBD",
                            }
                        )
                    kept += 1
                else:
                    raw["paired_incident"] = pairing
                    verb = "Replaced the link with" if current else "Linked"
                    raw["revisions"].append(
                        {
                            "date": TODAY,
                            "change": f"{verb} a comparable incident in the {DATABASE} (incident {incident_id}).",
                            "source": pairing["url"],
                            "editor": "AIBD",
                        }
                    )
                    if current:
                        replaced += 1
                    else:
                        added += 1
            Record.model_validate(raw)
            links = raw.get("paired_incident")
            answers = {}
            if links:
                answers["case_links[]"] = {
                    "state": "value_present",
                    "value": {
                        "kind": "structured",
                        "data": {
                            "answer": links["basis"],
                            "links": [
                                {
                                    **{
                                        k: links[k]
                                        for k in (
                                            "database",
                                            "identifier",
                                            "title",
                                            "url",
                                            "group",
                                            "basis",
                                        )
                                    },
                                    "relation": "comparable_harm",
                                }
                            ],
                        },
                    },
                    "provenance": {
                        "kind": "curatorial",
                        "basis": f"Compared with the incidents in the {DATABASE} snapshot of {SNAPSHOT}; a second reading confirmed that the incident concerns the same kind of system and stakeholder.",
                        "record_fields": ["paired_incident"],
                        "source_refs": [links["url"]],
                    },
                    "review_state": "reviewed",
                    "coverage": "complete",
                    "display": {"answer": links["basis"]},
                }
            else:
                answers["case_links[]"] = {
                    "state": "unresolved",
                    "reason": f"No incident in the {DATABASE} snapshot of {SNAPSHOT} concerns the same kind of system harming the same kind of stakeholder.",
                    "provenance": {
                        "kind": "curatorial",
                        "basis": f"Compared with the incidents in the {DATABASE} snapshot of {SNAPSHOT}.",
                        "record_fields": ["paired_incident"],
                        "source_refs": [],
                    },
                    "review_state": "reviewed",
                    "coverage": "partial",
                }
            bundle["profiles"][prof_at[rid]] = refresh_profile(
                bundle["profiles"][prof_at[rid]], raw, answers
            )
    catalog = load_requirement_catalog(ROOT / "data" / "requirements.json")
    tmp = ROOT / "data" / ".profiles.check.json"
    dump(tmp, bundle)
    try:
        load_profiles(tmp, records, catalog, ROOT / "data" / "collections.json")
    finally:
        tmp.unlink(missing_ok=True)
    log.info(
        "added %d, replaced %d, kept %d, removed %d, skipped %d",
        added,
        replaced,
        kept,
        removed,
        skipped,
    )
    if args.write:
        dump(RECORDS, records)
        dump(PROFILES, bundle)
        log.info("written")


if __name__ == "__main__":
    main()
