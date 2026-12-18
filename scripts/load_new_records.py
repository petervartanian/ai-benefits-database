"""Add checked new cases, with their profiles, without rewriting existing records.

Each candidate must validate and carry verbatim quotations that are found on
their pages; its evidence grade is computed from its sources, as for every case.
A candidate with the title of an existing case, or whose lead quotation cannot
be found, is held back for the editor. New cases are appended with the next free identifiers, and the
collection gains a dated version that describes how they were found.

    AIBD_PAGE_CACHE=/tmp/aibdsess/cache uv run python scripts/load_new_records.py --inputs DIR
    ... --write --report report.json
"""

from __future__ import annotations

import argparse
import copy
import datetime as dt
import json
import logging
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from aibd.models import Record  # noqa: E402
from aibd.requirements import (  # noqa: E402
    load_profiles,
    load_requirement_catalog,
    migrate_snapshot,
)
from load_candidates import readable_url  # noqa: E402
from merge_research import (  # noqa: E402
    KIND_SENTENCE,
    STAGE_SENTENCE,
    evaluation_answers,
    reviewed,
    sentence,
    source_refs,
)
from refresh_profiles import assign_open_questions, dump, refresh_profile  # noqa: E402
from source_text import page_text, quote_found  # noqa: E402
from aibd import profile_store  # noqa: E402

log = logging.getLogger("aibd.new")
DATA = ROOT / "data"
TODAY = dt.date.today().isoformat()
VERSION = TODAY


def norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()


def system_key(raw: dict) -> str:
    words = [w for w in norm(raw.get("system")).split() if len(w) > 2][:3]
    return " ".join(words)


def collection_version(collections: dict) -> dict:
    """A dated version of the main collection for cases found through evidence searches."""
    base = next(
        c
        for c in collections["collections"]
        if c["collection_id"] == "aibd" and c["version"] == "2026-10-25"
    )
    new = copy.deepcopy(base)
    new["version"] = VERSION
    for field in new["fields"].values():
        prov = field.get("provenance") or {}
        if prov.get("reviewed_on"):
            prov["reviewed_on"] = TODAY
            prov["basis"] = (
                "Reviewed against the published admission rules, the editor's guide, and the sources of the "
                f"benefits added through {dt.date.today().strftime('%B %-d, %Y')}."
            )
    asc = new["fields"]["collections[].ascertainment"]
    asc["value"]["text"] = (
        "Candidates came from searches by subject, source citations, and reviews of the ITU AI for Good "
        "publication and the Local Government Association case-study bank. Benefits added on October 29, 2026, "
        "came from searches for independent evaluations: randomized and controlled studies in Europe PMC, "
        "FDA De Novo decision summaries, and reports by regulators, auditors and courts. The retained research "
        "files do not provide a complete log of queries, search dates, languages, or rejected search results. "
        "Benefits added on October 31, 2026, came from searches for findings by bodies outside the makers and "
        "deployers: regulators' decision documents, reports of auditors and inspectors general, judgments, "
        "inquiry reports, health technology assessments, clearinghouse ratings, evaluation offices' reports "
        "and the verifications of national weather services. Benefits added on November 10, 2026, came from "
        "a reading of every account in two ITU reports, the AI for Good Innovate for Impact Final Report "
        "of 2024 and the Interim Report of 2026. The project teams wrote those accounts. Thirty-five more came "
        "from the sources of deployments and studies that McKinsey's two reports on AI for social good name. "
        "A further set came from a reading of every account in six casebooks that the Government of India "
        "issued for its AI Impact Summit in February 2026, on agriculture, gender, accessibility, energy, "
        "health and education. "
        "The teams behind the solutions wrote or supplied those accounts, and committees selected them. "
        "Another set came from a reading of every spotlight in the GSMA's four reports of 2024 under the "
        "title AI for Africa: Use cases delivering impact, on Kenya, Nigeria and South Africa. The GSMA "
        "wrote those accounts from desk research and interviews. A further set came from a reading of "
        "every project account in the Global Top 100 list of the International Research Centre on "
        "Artificial Intelligence under the auspices of UNESCO, in its rounds of 2021, 2022 and 2025. "
        "The project teams wrote those accounts. A further set came from a reading of every project "
        "that 53 United Nations entities described in the report United Nations Activities on "
        "Artificial Intelligence (AI) 2024, which ITU issued in 2025. The entities wrote those accounts. "
        "A further set came from a reading of every pilot page that the Inter-American Development "
        "Bank published under its fAIr LAC initiative, with one search for later reports on each "
        "pilot. The bank's team wrote those accounts. A further set came from the later sources of "
        "the projects that Google.org funded through its AI Impact Challenge of 2018 and 2019 and "
        "through AI for the Global Goals in 2023, with one search for each project. The projects' "
        "own teams wrote most of those accounts. A further set came from the finalists of the AI for "
        "Good Impact Awards that ITU gave in 2025 and 2026, and from the stories that the companies "
        "in the UNICEF Venture Fund's portfolio published on the fund's site, with one search for "
        "each project. The projects' own teams wrote most of those accounts as well. Ten more came "
        "from searches for trials and studies of hospital warning systems that measured deaths, and "
        "from leads met in the search for outside sources of benefits already listed. A further set "
        "came from the trials that four outside reviews of AI in health care list, each read in the "
        "trial's own report, and from four leads met earlier. Another set came from the studies that "
        "six further outside reviews name, on clinical documentation, colonoscopy, dental education, "
        "foodborne illness, diabetic eye disease and lung screening, and from the World Bank's World "
        "Development Report 2026, each read in the study's own report, and from three leads met earlier. "
        "A further set came from the summaries that the U.S. Food and Drug Administration wrote for the "
        "De Novo and premarket approval decisions on its list of AI-enabled medical devices, from the "
        "guidance of the United Kingdom's National Institute for Health and Care Excellence on AI "
        "technologies, and from a final report of Germany's Institute for Quality and Efficiency in "
        "Health Care. A further set came from assessments by the evaluation service of Spain's "
        "Canary Islands Health Service and by Ontario Health, and from two studies that reviews for "
        "the U.S. Agency for Healthcare Research and Quality name. "
        "Benefits added on December 14 and 15, 2026, came from a sweep for reports dated from November 12 "
        "to December 15, 2026: news searches in 22 markets, news feeds, research indexes (Europe PMC, "
        "Crossref, and medRxiv), and the registers of GOV.UK and the U.S. Federal Register. Of the 220 "
        "events that the titles yielded, each was read in its sources where a page opened. "
        "Benefits added on December 16, 2026, came from a reading of the seven documents behind "
        "the pages that Stanford HAI's AI Benefits Index cites, which are the AI Index 2026 "
        "report, the State of AI Report 2026, the Social Good AI Hub, the ITU report on United "
        "Nations activities, a Common Sense Media survey, the Anthropic Economic Index, and an "
        "APA survey. Those documents name studies and deployments without recording them, and "
        "each benefit here was then read in the study's or the maker's own report."
    )
    return new


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--inputs", type=Path, nargs="+", required=True)
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    records = json.loads((DATA / "records.json").read_text())
    bundle = profile_store.read_bundle(DATA / "profiles.json")
    collections = json.loads((DATA / "collections.json").read_text())
    catalog = load_requirement_catalog(DATA / "requirements.json")
    existing_titles = {norm(r["title"]) for r in records}
    existing_systems = {}
    for r in records:
        existing_systems.setdefault(system_key(r), []).append(r["id"])
    next_number = max(int(r["id"].split("-")[1]) for r in records) + 1

    candidates = []
    for path in args.inputs:
        files = sorted(path.glob("*.json")) if path.is_dir() else [path]
        for f in files:
            payload = json.loads(f.read_text())
            for c in payload.get("candidates", []):
                candidates.append((f.stem, c))

    added, held = [], []
    seen_systems: dict[str, str] = {}
    for theme, cand in candidates:
        extras = cand.pop("extras", {}) or {}
        cand.pop("verdicts", None)
        title = cand.get("title", "")
        reasons = []
        for e in cand.get("evidence", []):
            e["url"] = readable_url(e.get("url"))
        good = []
        for position, e in enumerate(cand.get("evidence", [])):
            if e.get("quote") and e.get("url"):
                text = page_text(e["url"])
                if not (text and quote_found(e["quote"], text)):
                    if position == 0:
                        # The lead source carries the case; without it the case waits.
                        reasons.append(f"lead quotation not found at {e['url']}")
                    else:
                        log.info(
                            "dropped a source whose quotation was not found: %s",
                            e["url"],
                        )
                    continue
            good.append(e)
        cand["evidence"] = good
        if not any(e.get("quote") for e in good):
            # No gate on strength: the grade is computed from the sources. A case
            # still needs one quotation found on its page.
            reasons.append("no source with a checked quotation")
        key = system_key(cand)
        if norm(title) in existing_titles:
            reasons.append("same title as an existing case")
        if key and key in existing_systems:
            # Another study or deployment of a recorded system is its own case.
            log.info(
                "same system as %s: %s",
                ", ".join(existing_systems[key][:3]),
                title[:80],
            )
        if key and key in seen_systems:
            # A second study of the same system is its own case; the editor sees the pairing.
            log.info("same system as new case %s: %s", seen_systems[key], title[:80])
        for field in ("comparator", "later"):
            if cand.get(field) and cand[field].get("url"):
                cand[field]["url"] = readable_url(cand[field]["url"])
        cand["id"] = f"AIBD-{next_number:04d}"
        try:
            Record.model_validate(cand)
        except Exception as exc:  # noqa: BLE001
            reasons.append("invalid: " + str(exc).splitlines()[0])
        if reasons:
            held.append({"theme": theme, "title": title, "why": reasons})
            continue
        seen_systems[key] = cand["id"]
        added.append((cand, extras))
        next_number += 1

    if added:
        ref = {"collection_id": "aibd", "version": VERSION}
        # The day's version is written afresh on every load, so that a second load on the same
        # day carries the current account of how the benefits were found.
        collections["collections"] = [
            c
            for c in collections["collections"]
            if not (c["collection_id"] == "aibd" and c["version"] == VERSION)
        ]
        collections["collections"].append(collection_version(collections))
        new_profiles, _ = migrate_snapshot([c for c, _ in added], catalog)
        by_id = {
            p.case_id: json.loads(p.model_dump_json(exclude_none=True))
            for p in new_profiles.profiles
        }
        for cand, extras in added:
            prof = by_id[cand["id"]]
            prof["collection_refs"] = [ref]
            record = Record.model_validate(cand)
            answers = {}
            stage = extras.get("deployment_stage") or {}
            if stage.get("value") in STAGE_SENTENCE:
                answer = f"{STAGE_SENTENCE[stage['value']]} {sentence(stage.get('reason'))}".strip()
                answers["deployment_stage"] = reviewed(
                    {
                        "kind": "structured",
                        "data": {
                            "classification": stage["value"],
                            "answer": answer,
                            "scope": "The period and activity described in the case.",
                        },
                    },
                    answer,
                    source_refs(record, []) or [f"{record.id}-source-0001"],
                    ["account", "evidence"],
                )
            kind = extras.get("case_kind") or {}
            if kind.get("value") in KIND_SENTENCE:
                answer = f"{KIND_SENTENCE[kind['value']]} {sentence(kind.get('reason'))}".strip()
                answers["case_kind"] = reviewed(
                    {
                        "kind": "structured",
                        "data": {
                            "classification": kind["value"],
                            "answer": answer,
                            "scope": "The period and activity described in the case.",
                        },
                    },
                    answer,
                    [f"{record.id}-source-0001"],
                    ["account", "evidence"],
                )
            answers["claims[].evidence_strength"] = reviewed(
                {
                    "kind": "structured",
                    "data": {
                        "answer": f"{record.claim_status}. {record.claim_basis}",
                        "evidence_word": record.evidence_word,
                        "claim_status": record.claim_status,
                    },
                },
                f"{record.claim_status}. {record.claim_basis}",
                [
                    f"{record.id}-source-{i:04d}"
                    for i in range(1, len(record.evidence) + 1)
                ],
                ["evidence"],
            )
            evals = extras.get("evaluations") or []
            if evals:
                answers.update(evaluation_answers(prof, record, evals))
            # Every public question gets an answer or an explicit open disposition.
            prof = assign_open_questions(refresh_profile(prof, cand, answers))
            records.append(cand)
            bundle["profiles"].append(prof)
            log.info("added %s %s", cand["id"], cand["title"][:90])
    for h in held:
        log.warning("held: %s | %s", h["title"][:80], "; ".join(h["why"])[:200])

    tmp = DATA / ".profiles.check.json"
    tmpc = DATA / ".collections.check.json"
    dump(tmp, bundle)
    dump(tmpc, collections)
    try:
        load_profiles(tmp, records, catalog, tmpc)
    finally:
        tmp.unlink(missing_ok=True)
        tmpc.unlink(missing_ok=True)
    log.info("added %d, held %d", len(added), len(held))
    if args.report:
        args.report.write_text(
            json.dumps(
                {"added": [c["id"] + " " + c["title"] for c, _ in added], "held": held},
                ensure_ascii=False,
                indent=1,
            )
        )
    if args.write:
        dump(DATA / "records.json", records)
        dump(DATA / "profiles.json", bundle)
        dump(DATA / "collections.json", collections)
        log.info("written")


if __name__ == "__main__":
    main()
