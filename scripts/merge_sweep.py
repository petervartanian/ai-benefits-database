"""Merge the field sweep into records.json, admitting only quotes found on their source page.

python3 merge_sweep.py            # verify and report, write nothing
python3 merge_sweep.py --write    # apply verified fields to data/records.json
"""

from __future__ import annotations

import datetime as dt
import glob
import hashlib
import html
import json
import re
import subprocess
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

TMP = Path(__file__).resolve().parent
CACHE = TMP / "pagecache"
RECORDS = Path(__file__).resolve().parents[1] / "data" / "records.json"
TODAY = "2026-10-21"
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Safari/605.1.15"


def norm(text: str) -> str:
    text = html.unescape(text)
    text = text.replace("\u2013", "-").replace("\u2014", "-").replace("\u2026", "...")
    for ch in (
        "\u00a0",
        "\u2009",
        "\u202f",
        "\u2007",
        "\u2008",
        "\u200a",
        "\u2002",
        "\u2003",
    ):
        text = text.replace(ch, " ")
    for ch in ("\u00ad", "\u200b", "\u200c", "\u200d", "\ufeff"):
        text = text.replace(ch, "")
    text = (
        text.replace("\ufb01", "fi")
        .replace("\ufb02", "fl")
        .replace("\u2011", "-")
        .replace("\u2010", "-")
    )
    text = re.sub(r"[\u2018\u2019\u201a\u2032]", "'", text)
    text = re.sub(r"[\u201c\u201d\u201e\u2033]", '"', text)
    text = re.sub(r"\s+", " ", text)
    return text.strip().lower()


PMC_PAGE = re.compile(
    r"https?://(?:pmc\.ncbi\.nlm\.nih\.gov/articles|europepmc\.org/article/PMC|www\.ncbi\.nlm\.nih\.gov/pmc/articles)/(PMC\d+)"
)
MED_PAGE = re.compile(r"https?://europepmc\.org/(?:abstract|article)/MED/(\d+)")
PUBMED = re.compile(r"https?://pubmed\.ncbi\.nlm\.nih\.gov/(\d+)")


def api_url(url: str) -> str:
    """PubMed Central and Europe PMC pages block scripts; their open API serves the same text."""
    m = PMC_PAGE.match(url)
    if m:
        return (
            f"https://www.ebi.ac.uk/europepmc/webservices/rest/{m.group(1)}/fullTextXML"
        )
    m = MED_PAGE.match(url) or PUBMED.match(url)
    if m:
        return f"https://www.ebi.ac.uk/europepmc/webservices/rest/search?query=EXT_ID:{m.group(1)}%20AND%20SRC:MED&resultType=core&format=json"
    return url


def page_text(url: str) -> str | None:
    """The page as text, cached; None when it cannot be fetched. PubMed Central pages are read both directly and through the API."""
    if PMC_PAGE.match(url):
        direct = _fetch_text(url)
        api = _fetch_text(api_url(url))
        parts = [t for t in (direct, api) if t and len(t) > 300]
        return " ".join(parts) if parts else None
    return _fetch_text(api_url(url))


def _fetch_text(url: str) -> str | None:
    """One URL as text, cached."""
    key = CACHE / (hashlib.sha256(url.encode()).hexdigest() + ".txt")
    if key.exists():
        text = key.read_text()
        return None if text == "__UNFETCHABLE__" else text
    try:
        run = subprocess.run(
            [
                "curl",
                "-sL",
                "--max-time",
                "40",
                "-A",
                UA,
                "-H",
                "Accept: text/html,application/pdf,*/*",
                "-w",
                "\\n__CTYPE__%{content_type}",
                url,
            ],
            capture_output=True,
            timeout=60,
        )
        raw, _, tail = run.stdout.rpartition(b"\n__CTYPE__")
        ctype = tail.decode("utf-8", errors="replace") if tail else ""
        if run.returncode != 0 or not raw.strip():
            raise RuntimeError("curl failed")
    except Exception:
        key.write_text("__UNFETCHABLE__")
        return None
    if "pdf" in ctype.lower() or raw[:5] == b"%PDF-":
        pdf = key.with_suffix(".pdf")
        pdf.write_bytes(raw)
        try:
            text = subprocess.run(
                ["pdftotext", "-layout", str(pdf), "-"],
                capture_output=True,
                text=True,
                timeout=60,
            ).stdout
        except Exception:
            text = ""
        if not text.strip():
            key.write_text("__UNFETCHABLE__")
            return None
    else:
        body = raw.decode("utf-8", errors="replace")
        body = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", body)
        body = re.sub(r"(?s)<[^>]+>", " ", body)
        text = body
    text = norm(text)
    key.write_text(text)
    return text


def found(quote: str, text: str) -> bool:
    q = norm(quote)
    if len(q) < 12:
        return False
    if q in text:
        return True
    if len(q) >= 100 and q[:45] in text and q[-45:] in text:
        return True
    words = q.split()
    if len(words) >= 6:
        shingles = [" ".join(words[i : i + 5]) for i in range(len(words) - 4)]
        hit = sum(1 for s in shingles if s in text)
        return hit / len(shingles) >= 0.8
    return False


def check(url: str | None, quote: str | None) -> str:
    if not url or not quote:
        return "no quote"
    text = page_text(url)
    if text is None:
        return "unchecked"
    return "verified" if found(quote, text) else "not found"


def main() -> None:
    write = "--write" in sys.argv
    data = json.load(open(RECORDS))
    recs = data["records"] if isinstance(data, dict) and "records" in data else data
    by_id = {r["id"]: r for r in recs}
    entries = []
    for f in sorted(glob.glob(str(TMP / "sweep_out" / "batch_*.json"))):
        if "part" in Path(f).name:
            continue
        try:
            entries += json.load(open(f)).get("records", [])
        except Exception as err:
            print("unreadable", f, err)
    seen = {}
    for e in entries:
        cur = seen.get(e["id"])
        if cur is None:
            seen[e["id"]] = dict(e)
            continue
        for field in ("comparator", "later", "model_version", "value"):
            if isinstance(e.get(field), dict) and e[field].get("quote"):
                cur[field] = e[field]
            elif cur.get(field) is None and e.get(field) is not None:
                cur[field] = e[field]
        for key in ("sources_read", "unreachable", "new_sources"):
            cur[key] = list(cur.get(key) or []) + [
                x for x in (e.get(key) or []) if x not in (cur.get(key) or [])
            ]
    entries = list(seen.values())
    print("entries:", len(entries))
    jobs = []
    for e in entries:
        for field in ("comparator", "later", "model_version", "value"):
            v = e.get(field)
            if isinstance(v, dict) and v.get("quote"):
                jobs.append((e["id"], field, v.get("url"), v["quote"]))
    urls = sorted({j[2] for j in jobs if j[2]})
    print("quotes to check:", len(jobs), "pages:", len(urls))
    with ThreadPoolExecutor(max_workers=12) as pool:
        list(pool.map(page_text, urls))
    status = {(rid, field): check(url, quote) for rid, field, url, quote in jobs}
    tally: dict[str, dict[str, int]] = {}
    for (rid, field), s in status.items():
        tally.setdefault(field, {}).setdefault(s, 0)
        tally[field][s] += 1
    print("verification:", json.dumps(tally, indent=1))
    shown = 0
    for rid, field, url, quote in jobs:
        if status[(rid, field)] == "not found" and shown < 8:
            text = page_text(url) or ""
            head = " ".join(norm(quote).split()[:5])
            print(
                f"  NOT FOUND {rid} {field} | first five words present: {head in text} | {quote[:80]!r} | {url[:70]}"
            )
            shown += 1
    unverified = []
    applied = {
        "comparator": 0,
        "later": 0,
        "later_unknown": 0,
        "model_version": 0,
        "value": 0,
        "new_sources": 0,
    }
    for e in entries:
        r = by_id.get(e["id"])
        if not r:
            print("unknown id", e["id"])
            continue
        changes = []
        urls_used = []
        already = bool(r.get("comparator") or r.get("later") or r.get("value"))
        comp = e.get("comparator")
        if isinstance(comp, dict) and comp.get("against") and comp.get("quote"):
            if status.get((e["id"], "comparator")) == "verified" and comp.get(
                "basis"
            ) in ("measured", "assumed"):
                r["comparator"] = {
                    k: comp.get(k)
                    for k in ("against", "before", "after", "basis", "quote", "url")
                }
                applied["comparator"] += 1
                changes.append("what the benefit is measured against")
                urls_used.append(comp.get("url"))
            else:
                unverified.append(
                    {
                        "id": e["id"],
                        "field": "comparator",
                        "status": status.get((e["id"], "comparator")),
                        "data": comp,
                    }
                )
        later = e.get("later")
        if isinstance(later, dict) and later.get("status"):
            if later["status"] == "unknown":
                r["later"] = {
                    "status": "unknown",
                    "date": None,
                    "note": later.get("note") or "Nothing later was found.",
                    "quote": None,
                    "url": None,
                }
                applied["later_unknown"] += 1
            elif status.get((e["id"], "later")) == "verified" and later.get("note"):
                d = later.get("date")
                if d and not (
                    re.match(r"^\d{4}-\d{2}-\d{2}$", d) and d >= r["date_observed"]
                ):
                    d = None
                r["later"] = {
                    "status": later["status"],
                    "date": d,
                    "note": later["note"],
                    "quote": later.get("quote"),
                    "url": later.get("url"),
                }
                applied["later"] += 1
                changes.append("what happened since")
                urls_used.append(later.get("url"))
            else:
                unverified.append(
                    {
                        "id": e["id"],
                        "field": "later",
                        "status": status.get((e["id"], "later")),
                        "data": later,
                    }
                )
        mv = e.get("model_version")
        if isinstance(mv, dict) and mv.get("value"):
            if status.get((e["id"], "model_version")) == "verified":
                if not r.get("model_version"):
                    r["model_version"] = mv["value"]
                    applied["model_version"] += 1
                    changes.append("the model version")
                    urls_used.append(mv.get("url"))
            else:
                unverified.append(
                    {
                        "id": e["id"],
                        "field": "model_version",
                        "status": status.get((e["id"], "model_version")),
                        "data": mv,
                    }
                )
        val = e.get("value")
        if isinstance(val, dict) and val.get("amount") and val.get("quote"):
            if (
                status.get((e["id"], "value")) == "verified"
                and val.get("what")
                and isinstance(val.get("estimate"), bool)
            ):
                r["value"] = {
                    k: val.get(k)
                    for k in ("amount", "what", "who", "estimate", "quote", "url")
                }
                applied["value"] += 1
                changes.append("the value as stated")
                urls_used.append(val.get("url"))
            else:
                unverified.append(
                    {
                        "id": e["id"],
                        "field": "value",
                        "status": status.get((e["id"], "value")),
                        "data": val,
                    }
                )
        have = {ev.get("url") for ev in r["evidence"]}
        for ns in e.get("new_sources") or []:
            if (
                not isinstance(ns, dict)
                or not ns.get("url")
                or ns["url"] in have
                or ns["url"] not in urls_used
            ):
                continue
            kind = (
                ns.get("kind")
                if ns.get("kind")
                in (
                    "peer-reviewed study",
                    "case report",
                    "preprint",
                    "regulatory document",
                    "court document",
                    "news report",
                    "registry label",
                    "dataset",
                    "report",
                    "descriptive report",
                    "press release",
                    "other",
                )
                else "other"
            )
            wb = (
                ns.get("written_by")
                if ns.get("written_by")
                in ("makers", "deployer", "beneficiary", "independent")
                else "independent"
            )
            date = (
                ns.get("date")
                if ns.get("date")
                and re.match(r"^\d{4}-\d{2}-\d{2}$", str(ns.get("date")))
                else None
            )
            r["evidence"].append(
                {
                    "kind": kind,
                    "citation": ns.get("citation") or ns.get("title") or ns["url"],
                    "title": ns.get("title"),
                    "url": ns["url"],
                    "date": date,
                    "written_by": wb,
                    "quote": None,
                }
            )
            have.add(ns["url"])
            applied["new_sources"] += 1
        if changes and write and not already:
            r["revisions"].append(
                {
                    "date": TODAY,
                    "change": "Added "
                    + ", ".join(changes)
                    + " from the cited sources.",
                    "source": "; ".join(u for u in urls_used if u),
                    "editor": "AIBD",
                }
            )
    print("applied:", applied, "| unverified:", len(unverified))
    (TMP / "sweep_unverified.json").write_text(
        json.dumps(unverified, indent=1, ensure_ascii=False)
    )
    if write:
        json.dump(data, open(RECORDS, "w"), indent=2, ensure_ascii=False)
        open(RECORDS, "a").write("\n")
        print("written", RECORDS)


if __name__ == "__main__":
    main()
