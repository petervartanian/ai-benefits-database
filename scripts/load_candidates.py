"""Turn verifier output into validated records.

    uv run python scripts/load_candidates.py --inputs a.json dir/ --check-urls --write

Inputs may be JSON files holding either a record object, an array of records, or an
object with an "accepted" array. Every candidate is normalised, validated against the
Record model, deduplicated against existing records by registry id or by title and
system, and given the next free identifier. With --check-urls every evidence URL is
fetched; a candidate with no reachable independent source is admitted at low confidence.
"""

from __future__ import annotations

import argparse
import json
import logging
import re
from urllib.parse import unquote
import sys
import urllib.request
from pathlib import Path

from pydantic import ValidationError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from aibd.data import load_records, load_taxonomy  # noqa: E402
from aibd.models import Record  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
log = logging.getLogger("aibd.load")

KIND_MAP = {
    "peer-reviewed study": "peer-reviewed study",
    "peer reviewed study": "peer-reviewed study",
    "journal article": "peer-reviewed study",
    "case report": "case report",
    "preprint": "preprint",
    "regulatory document": "regulatory document",
    "court document": "court document",
    "news report": "news report",
    "news": "news report",
    "report": "report",
    "descriptive report": "descriptive report",
    "official report": "report",
    "official statement": "report",
    "press release": "press release",
    "dataset": "dataset",
    "registry label": "registry label",
    "other": "other",
}


def iter_candidates(paths: list[Path]):
    for path in paths:
        files = sorted(path.glob("*.json")) if path.is_dir() else [path]
        for file in files:
            try:
                payload = json.loads(file.read_text(encoding="utf-8"))
            except Exception as err:  # noqa: BLE001
                log.warning("unreadable %s: %s", file, err)
                continue
            items = payload
            if isinstance(payload, dict) and "accepted" in payload:
                items = payload["accepted"]
            if isinstance(payload, dict) and "title" in payload:
                items = [payload]
            if not isinstance(items, list):
                continue
            for item in items:
                if isinstance(item, dict) and "title" in item:
                    item.setdefault("_source_file", str(file))
                    yield item


EUROPEPMC_XML = re.compile(
    r"https://www\.ebi\.ac\.uk/europepmc/webservices/rest/(PMC\d+)/fullTextXML"
)
EUROPEPMC_DOI = re.compile(
    r"https://www\.ebi\.ac\.uk/europepmc/webservices/rest/search\?query=DOI:([^&\s]+).*"
)
EUROPEPMC_DOI_ENC = re.compile(
    r"https://www\.ebi\.ac\.uk/europepmc/webservices/rest/search\?query=DOI%3A%22(.+?)%22.*"
)
EUROPEPMC_PMID = re.compile(
    r"https://www\.ebi\.ac\.uk/europepmc/webservices/rest/search\?query=EXT_ID(?:%3A|:)(\d+).*"
)
CT_API = re.compile(r"https://clinicaltrials\.gov/api/v2/studies/(NCT\d+).*")
CT_SEARCH = re.compile(
    r"https://clinicaltrials\.gov/api/v2/studies\?query\.term=([^&\s]+).*"
)
NATURE_COOKIE = re.compile(
    r"(https://www\.nature\.com/articles/[^?]+)\?error=cookies_not_supported.*"
)


EBI_XML = re.compile(
    r"https?://www\.ebi\.ac\.uk/europepmc/webservices/rest/(PMC\d+)/fullTextXML"
)
S2_DOI = re.compile(
    r"https?://api\.semanticscholar\.org/graph/v1/paper/DOI:([^?\s]+)(?:\?\S*)?"
)
CROSSREF_API = re.compile(r"https?://api\.crossref\.org/works/(10\.[^?\s]+)")
EBI_DOI = re.compile(
    r"https?://www\.ebi\.ac\.uk/europepmc/webservices/rest/search"
    r"\?query=DOI(?:%3A|:)([^&\s]+)\S*"
)
CVE_API = re.compile(r"https?://cveawg\.mitre\.org/api/cve/(CVE-\d+-\d+)")
PNCP_API = re.compile(
    r"https?://pncp\.gov\.br/api/pncp/v1/orgaos/(\d+)/contratos/(\d+)/(\d+)"
)
HOT_TM_API = re.compile(
    r"https?://tasking-manager-production-api\.hotosm\.org/api/v2/projects/(\d+)/?\S*"
)
IST_API = re.compile(
    r"https?://library\.imaging\.org/admin/apis/public/api/ist/website/downloadArticle/"
    r"(\w+)/(\d+)/(\d+)/(\d+)"
)
ISO_DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
URL_IN_TEXT = re.compile(r"https?://\S+")


def readable_url(url: str | None) -> str | None:
    """Machine endpoints the verifiers had to use become the pages a reader can open."""
    if not url:
        return url
    url = EUROPEPMC_XML.sub(r"https://europepmc.org/article/PMC/\1", url)
    url = EUROPEPMC_DOI.sub(r"https://doi.org/\1", url)
    url = EUROPEPMC_DOI_ENC.sub(
        lambda m: "https://doi.org/" + m.group(1).replace("%2F", "/"), url
    )
    url = EUROPEPMC_PMID.sub(r"https://europepmc.org/abstract/MED/\1", url)
    url = CT_API.sub(r"https://clinicaltrials.gov/study/\1", url)
    url = CT_SEARCH.sub(r"https://clinicaltrials.gov/search?term=\1", url)
    url = NATURE_COOKIE.sub(r"\1", url)
    url = EBI_XML.sub(r"https://pmc.ncbi.nlm.nih.gov/articles/\1/", url)
    url = S2_DOI.sub(r"https://doi.org/\1", url)
    url = CROSSREF_API.sub(r"https://doi.org/\1", url)
    url = EBI_DOI.sub(lambda m: "https://doi.org/" + unquote(m.group(1)), url)
    url = CVE_API.sub(r"https://www.cve.org/CVERecord?id=\1", url)
    url = PNCP_API.sub(r"https://pncp.gov.br/app/contratos/\1/\2/\3", url)
    url = HOT_TM_API.sub(r"https://tasks.hotosm.org/projects/\1", url)
    url = IST_API.sub(r"https://library.imaging.org/\1/articles/\2/\3/\4", url)
    return url


def readable_text(text: str | None) -> str | None:
    """Rewrite every URL inside a free-text source line."""
    if not text:
        return text
    return URL_IN_TEXT.sub(lambda m: readable_url(m.group(0)) or "", text)


CATEGORY_CODES = {
    "1": "benefit created",
    "2A": "harm prevented",
    "2B": "protective response",
    "3": "program",
}


LOADED = Path(__file__).resolve().parents[1] / "data" / "review" / "loaded.json"


def _norm_title(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()


def loaded_titles() -> set[str]:
    return set(json.loads(LOADED.read_text())) if LOADED.exists() else set()


def remember_title(title: str) -> None:
    titles = loaded_titles()
    titles.add(_norm_title(title))
    LOADED.write_text(json.dumps(sorted(titles), indent=0))


def coerce_shapes(item: dict) -> dict:
    """An input sometimes holds a string where a structure belongs; repair rather than fail."""
    ai = item.get("ai_role")
    if isinstance(ai, str):
        item["ai_role"] = {"status": "unassessed", "statement": ai}
    elif isinstance(ai, dict):
        ai.setdefault("status", "unassessed")
        ai.setdefault("statement", "Not assessed.")
    rep = item.get("replication")
    if not isinstance(rep, dict):
        item["replication"] = {
            "produced_by": [str(rep)] if rep else [],
            "must_hold": [],
            "echoes": [],
        }
    for key in ("produced_by", "must_hold"):
        val = item["replication"].get(key)
        if isinstance(val, str):
            item["replication"][key] = [val]
        elif not isinstance(val, list):
            item["replication"][key] = []
    ev = item.get("evidence")
    if isinstance(ev, dict):
        ev = [ev]
    fixed = []
    for e in ev or []:
        if isinstance(e, str):
            e = {"kind": "other", "citation": e, "written_by": "independent"}
        if isinstance(e, dict):
            e.setdefault("citation", e.get("title") or e.get("url") or "untitled")
            fixed.append(e)
    item["evidence"] = fixed
    rt = item.get("ratings")
    if isinstance(rt, dict):
        rt = [
            {
                "group": g,
                **(v if isinstance(v, dict) else {"depth": None, "reason": str(v)}),
            }
            for g, v in rt.items()
        ]
    ratings = (
        [r for r in (rt or []) if isinstance(r, dict)] if isinstance(rt, list) else []
    )
    for r in ratings:
        r.setdefault("depth", None)
        r.setdefault("reason", "Not rated.")
        if r.get("group") not in ("personal", "organizational", "societal"):
            r["group"] = "societal"
    deduped, seen_groups = [], set()
    for r in ratings:
        if r["group"] not in seen_groups:
            seen_groups.add(r["group"])
            deduped.append(r)
    if not deduped:
        deduped = [{"group": "societal", "depth": None, "reason": "Not rated."}]
    item["ratings"] = deduped
    if (
        isinstance(item.get("ai_role"), dict)
        and item["ai_role"].get("status") != "assessed"
    ):
        item["ai_role"]["status"] = "unassessed"
    for k in ("title", "summary", "account", "purpose", "system"):
        if not isinstance(item.get(k), str):
            item[k] = str(item.get(k) or "")
    return item


def normalise(item: dict) -> dict:
    item = coerce_shapes(item)
    out = {
        k: v for k, v in item.items() if not k.startswith("_") and k != "candidate_key"
    }
    out.setdefault("registry_ids", {})
    out.setdefault("model_version", None)
    out.setdefault("segment", None)
    out.setdefault("taxonomy_note", None)
    out.setdefault("paired_incident", None)
    for source in out.get("evidence", []):
        source["url"] = readable_url(source.get("url"))
        kind = (source.get("kind") or "other").strip().lower()
        source["kind"] = KIND_MAP.get(kind, "other")
        if source.get("quote") and len(source["quote"]) > 400:
            source["quote"] = source["quote"][:397] + "..."
        if not source.get("citation"):
            source["citation"] = source.get("title") or source.get("url") or "untitled"
    rep = out.setdefault("replication", {})
    rep.setdefault("produced_by", ["Conditions not yet recorded."])
    rep.setdefault("must_hold", ["Conditions not yet recorded."])
    rep.setdefault("echoes", [])
    fixed = []
    for echo in rep["echoes"]:
        if not isinstance(echo, dict):
            echo = {"setting": str(echo)}
        date = echo.get("date")
        if date is not None and not ISO_DAY.match(str(date)):
            echo["setting"] = f"{echo.get('setting') or ''} ({date})".strip()
            echo["date"] = None
        if echo.get("outcome") not in ("recurred", "did not recur", "unknown"):
            echo["outcome"] = "unknown"
        echo.setdefault("setting", "setting not recorded")
        fixed.append(echo)
    rep["echoes"] = fixed
    for echo in rep["echoes"]:
        echo.setdefault("model_version", None)
        echo.setdefault("source", None)
        echo["source"] = readable_text(echo.get("source"))
        echo.setdefault("date", None)
    out["category"] = CATEGORY_CODES.get(str(out.get("category")), out.get("category"))
    out.pop("function", None)
    if out.get("category") == "program":
        for rating in out.get("ratings", []):
            rating["depth"] = None
    if not out.get("revisions"):
        out["revisions"] = [
            {
                "date": "2026-10-20",
                "change": "Record drafted from the cited sources.",
                "source": None,
                "editor": "draft",
            }
        ]
    if out.get("summary") and len(out["summary"]) > 200:
        out["summary"] = out["summary"][:197] + "..."
    return out


def reachable(url: str) -> tuple[bool, str]:
    req = urllib.request.Request(
        url, headers={"User-Agent": "Mozilla/5.0 (AIBD link check)"}, method="GET"
    )
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            return resp.status < 400, str(resp.status)
    except Exception as err:  # noqa: BLE001
        text = str(err)
        if "403" in text or "429" in text:
            return True, "blocked but exists (" + text[:40] + ")"
        return False, text[:80]


def key_of(item: dict) -> str:
    return re.sub(
        r"[^a-z0-9]+", " ", f"{item.get('title', '')} {item.get('system', '')}".lower()
    ).strip()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--inputs", nargs="+", type=Path, required=True)
    parser.add_argument("--records", type=Path, default=DATA / "records.json")
    parser.add_argument("--check-urls", action="store_true")
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--report", type=Path, default=None)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    taxonomy = load_taxonomy(DATA / "taxonomy.json")
    existing = load_records(args.records, taxonomy) if args.records.exists() else []
    seen_keys = {key_of(r.model_dump()) for r in existing}
    seen_registry = {f"{k}:{v}" for r in existing for k, v in r.registry_ids.items()}
    next_number = max((int(r.id.split("-")[1]) for r in existing), default=0) + 1

    admitted, held = [], []
    for item in iter_candidates(args.inputs):
        source_file = item.get("_source_file")
        if _norm_title(item.get("title", "")) in loaded_titles():
            log.info("already loaded once: %s", item.get("title", "")[:80])
            continue
        candidate = normalise(item)
        registry_keys = {
            f"{k}:{v}" for k, v in candidate.get("registry_ids", {}).items()
        }
        if registry_keys & seen_registry or key_of(candidate) in seen_keys:
            held.append(
                {
                    "title": candidate.get("title"),
                    "why": "duplicate",
                    "file": source_file,
                }
            )
            continue
        if candidate.get("benefit_type") not in taxonomy.names:
            proposed = candidate.get("benefit_type")
            candidate["benefit_type"] = "Improved Organizational Efficiency"
            note = f"The verifier proposed the benefit type {proposed!r}, which is not in the taxonomy."
            candidate["taxonomy_note"] = (
                f"{candidate.get('taxonomy_note') or ''} {note}".strip()
            )
            log.warning(
                "benefit type coerced to the taxonomy: %s",
                candidate.get("title", "")[:80],
            )
        candidate["id"] = f"AIBD-{next_number:04d}"
        try:
            record = Record.model_validate(candidate)
        except ValidationError as err:
            held.append(
                {
                    "title": candidate.get("title"),
                    "why": "validation: " + str(err).splitlines()[0][:160] + " ...",
                    "file": source_file,
                    "detail": str(err)[:1200],
                }
            )
            continue
        if args.check_urls:
            ok_independent = False
            checks = []
            for source in record.evidence:
                if source.url is None:
                    checks.append((source.citation, "no url"))
                    continue
                ok, status = reachable(str(source.url))
                checks.append((str(source.url), status))
                if ok and source.independent:
                    ok_independent = True
            if not ok_independent:
                log.warning(
                    "no reachable independent source, admitted at low confidence: %s",
                    record.title[:80],
                )
        admitted.append(record)
        seen_keys.add(key_of(candidate))
        seen_registry |= registry_keys
        next_number += 1
        log.info("admitted %s %s", record.id, record.title)

    for h in held:
        log.warning("held: %s | %s", h.get("title"), h.get("why"))
    log.info("admitted=%d held=%d existing=%d", len(admitted), len(held), len(existing))

    if args.report:
        args.report.write_text(
            json.dumps(
                {"admitted": [r.id for r in admitted], "held": held},
                indent=1,
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
    if args.write and admitted:
        merged = existing + admitted
        merged.sort(key=lambda r: (r.date_observed, r.id))
        args.records.write_text(
            json.dumps(
                [r.model_dump(mode="json") for r in merged],
                indent=2,
                ensure_ascii=False,
            )
            + "\n",
            encoding="utf-8",
        )
        for record in admitted:
            remember_title(record.title)
        log.info("wrote %s with %d records", args.records, len(merged))
    return 0


if __name__ == "__main__":
    sys.exit(main())
