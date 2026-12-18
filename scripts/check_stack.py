# /// script
# requires-python = ">=3.11"
# dependencies = [
#   "mlcroissant",
#   "frictionless",
#   "csvw",
#   "roc-validator",
#   "datacite",
#   "xmlschema",
#   "rdflib",
#   "cffconvert",
#   "setuptools<81",
# ]
# ///
"""Check every part of the database's stack with the tool that each standard names for itself.

    uv run scripts/check_stack.py BUILD_DIR     a built site, such as /tmp/aibdsess/site-release
    uv run scripts/check_stack.py --live        the site as served, the DOI and the archives

A built site is checked offline: the checksums, each description against its own validator
(Croissant, Data Package, CSV on the Web, RO-Crate, DCAT, DataCite, OpenAPI, CITATION.cff), the
linked data, the SQLite file and the zip. The live check first downloads the published files into
a temporary folder, runs the same checks on them, and then asks the services: the signposted
links and their types, the permanent addresses, the DOI and its record, the Hugging Face viewer,
the copy at Harvard Dataverse, the FAIR score and the Observatory grade.

The exit code is the number of failures. A warning is a fact worth reading that is not a fault.
"""

from __future__ import annotations

import csv
import datetime as dt
import gzip
import hashlib
import json
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import warnings
import zipfile
from pathlib import Path

BASE = "https://petervartanian.xyz/aibd/"
DOI = "10.7910/DVN/HZ8IIB"
HARVARD = f"doi:{DOI}"
DATASET = "petervartanian/AIBD"
UA = "Mozilla/5.0 (compatible; site-check/1.0)"
ROOT_FILES = [
    "croissant.json",
    "metadata.jsonld",
    "dcat.jsonld",
    "vocabulary.jsonld",
    "datacite.json",
    "datacite.xml",
    "openapi.json",
    "linkset.json",
    "llms.txt",
    "sitemap.xml",
    "opensearch.xml",
    "site.webmanifest",
    "CITATION.cff",
    "aibd.bib",
    "aibd.ris",
    "aibd.csl.json",
]
EXTRA_DATA = ["aibd.sqlite", "aibd.jsonld", "aibd-data.zip"]
rows: list[tuple[str, str, str]] = []


def note(name: str, ok: bool | None, detail: str) -> None:
    mark = "PASS" if ok else ("WARN" if ok is None else "FAIL")
    rows.append((mark, name, detail))
    print(f"{mark}  {name}: {detail}", flush=True)


def attempt(name: str):
    """Run one check; an exception inside it is a failure of that check alone."""

    def wrap(fn):
        try:
            fn()
        except Exception as exc:  # noqa: BLE001
            note(name, False, f"{type(exc).__name__}: {str(exc)[:300]}")

    return wrap


def get(
    url: str, method: str = "GET", accept: str | None = None, data: bytes | None = None
):
    headers = {"User-Agent": UA}
    if accept:
        headers["Accept"] = accept
    return urllib.request.urlopen(
        urllib.request.Request(url, headers=headers, method=method, data=data),
        timeout=180,
    )


def get_json(url: str, **kwargs):
    with get(url, **kwargs) as response:
        return json.loads(response.read())


# ---------------------------------------------------------------------------- offline checks


def check_files(out: Path) -> dict:
    data = out / "data"
    manifest = json.loads((data / "manifest.json").read_text(encoding="utf-8"))
    wrong = [
        name
        for name, digest in manifest["files"].items()
        if not (data / name).is_file()
        or hashlib.sha256((data / name).read_bytes()).hexdigest() != digest
    ]
    note(
        "checksums",
        not wrong,
        f"{len(manifest['files']) - len(wrong)} of {len(manifest['files'])} files match the manifest of {manifest['id']}; wrong: {wrong}",
    )
    records = json.loads((data / "records.json").read_text(encoding="utf-8"))
    csv.field_size_limit(10**9)
    with (data / "records.csv").open(newline="", encoding="utf-8") as fh:
        table = sum(1 for _ in csv.DictReader(fh))
    same = len(records) == table == manifest["cases"] == len(manifest["case_versions"])
    note(
        "counts",
        same,
        f"{len(records)} benefits in JSON, {table} in CSV, {manifest['cases']} in the manifest",
    )

    @attempt("SQLite")
    def _():
        con = sqlite3.connect(f"file:{data / 'aibd.sqlite'}?mode=ro", uri=True)
        state = con.execute("pragma integrity_check").fetchone()[0]
        count = con.execute("select count(*) from records").fetchone()[0]
        tables = con.execute(
            "select count(*) from sqlite_master where type='table'"
        ).fetchone()[0]
        con.close()
        note(
            "SQLite",
            state == "ok" and count == len(records),
            f"integrity {state}; {tables} tables; {count} benefits",
        )

    @attempt("zip")
    def _():
        archive = zipfile.ZipFile(data / "aibd-data.zip")
        names = {Path(n).name: n for n in archive.namelist()}
        missing = sorted(set(manifest["files"]) - set(names))
        stale = [
            n
            for n, digest in manifest["files"].items()
            if n in names
            and hashlib.sha256(archive.read(names[n])).hexdigest() != digest
        ]
        note(
            "zip",
            archive.testzip() is None and not missing and not stale,
            f"{len(names)} files; missing {missing}; stale {stale}",
        )

    return manifest


def check_croissant(out: Path) -> None:
    @attempt("Croissant")
    def _():
        import mlcroissant as mlc

        try:
            dataset = mlc.Dataset(jsonld=str(out / "croissant.json"))
        except mlc.ValidationError as exc:
            note("Croissant", False, " ".join(str(exc).split())[:500])
            return
        meta = dataset.metadata
        issues = meta.ctx.issues
        # The database gives no version number by design, which the library only recommends.
        other = [w for w in issues.warnings if "schema.org/version" not in str(w)]
        note(
            "Croissant",
            not issues.errors,
            f"{len(meta.distribution)} files, {len(meta.record_sets)} tables; warnings: {[str(w)[:120] for w in other]}",
        )


def check_data_package(out: Path) -> None:
    @attempt("Data Package")
    def _():
        from frictionless import validate

        report = validate(str(out / "data" / "datapackage.json"))
        bad = [(t.name, t.errors[0].message[:140]) for t in report.tasks if not t.valid]
        note(
            "Data Package",
            report.valid,
            f"{sum(1 for t in report.tasks if t.valid)} of {len(report.tasks)} files valid against their schemas, keys and checksums; {bad[:3]}",
        )


def check_csvw(out: Path) -> None:
    @attempt("CSV on the Web")
    def _():
        from csvw import CSVW

        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            doc = CSVW(str(out / "data" / "csv-metadata.json"), validate=True)
            valid = doc.is_valid
        note(
            "CSV on the Web",
            valid,
            f"{len(doc.tables)} tables; {len(caught)} warnings {[str(w.message)[:120] for w in caught[:2]]}",
        )


def check_ro_crate(out: Path) -> None:
    @attempt("RO-Crate")
    def _():
        tool = shutil.which("rocrate-validator") or str(
            Path(sys.executable).with_name("rocrate-validator")
        )
        with tempfile.TemporaryDirectory() as tmp:
            report = Path(tmp) / "report.json"
            subprocess.run(
                [
                    tool,
                    "validate",
                    "-p",
                    "ro-crate-1.1",
                    "--requirement-severity",
                    "RECOMMENDED",
                    "--no-paging",
                    "-f",
                    "json",
                    "-o",
                    str(report),
                    str(out / "data"),
                ],
                capture_output=True,
                timeout=900,
            )
            result = json.loads(report.read_text())
        totals = result.get("statistics", {})
        issues = [
            (i.get("severity"), (i.get("message") or "")[:120])
            for i in result.get("issues", [])
        ]
        note(
            "RO-Crate",
            bool(result.get("passed")),
            f"{totals.get('total_passed_checks')} of {totals.get('total_checks')} checks at the recommended level; {issues[:3]}",
        )


def check_rdf(out: Path) -> None:
    @attempt("linked data")
    def _():
        import rdflib
        from rdflib.namespace import DCAT, RDF

        sizes = {}
        for name in (
            "dcat.jsonld",
            "metadata.jsonld",
            "vocabulary.jsonld",
            "data/ro-crate-metadata.json",
        ):
            graph = rdflib.Graph()
            graph.parse(out / name, format="json-ld")
            sizes[name] = len(graph)
            if name == "dcat.jsonld":
                distributions = len(list(graph.subjects(RDF.type, DCAT.Distribution)))
        note(
            "linked data",
            all(sizes.values()) and distributions > 0,
            f"triples {sizes}; {distributions} DCAT distributions",
        )


def check_datacite(out: Path, offline: bool) -> None:
    @attempt("DataCite")
    def _():
        from datacite import schema45

        record = json.loads((out / "datacite.json").read_text(encoding="utf-8"))
        errors = [e.message[:140] for e in schema45.validator.iter_errors(record)]
        problems: list[str] = []
        where = "the library's schema"
        if not offline:
            import xmlschema

            xsd = xmlschema.XMLSchema(
                "https://schema.datacite.org/meta/kernel-4.5/metadata.xsd"
            )
            problems = [
                str(e.reason)[:140] for e in xsd.iter_errors(str(out / "datacite.xml"))
            ]
            where = "the library's schema and the kernel 4.5 XSD"
        note(
            "DataCite",
            not errors and not problems,
            f"JSON and XML valid against {where}; {errors[:2]} {problems[:2]}",
        )


def check_openapi(out: Path) -> None:
    @attempt("OpenAPI")
    def _():
        # The validator that knows OpenAPI 3.1 cannot share an environment with the other
        # tools, so it runs in one of its own.
        code = (
            "import json, sys\n"
            "from openapi_spec_validator import validate\n"
            "spec = json.load(open(sys.argv[1], encoding='utf-8'))\n"
            "validate(spec)\n"
            "print(spec['openapi'], len(spec['paths']))\n"
        )
        run = subprocess.run(
            [
                "uv",
                "run",
                "--quiet",
                "--no-project",
                "--with",
                "openapi-spec-validator>=0.7",
                "python",
                "-c",
                code,
                str(out / "openapi.json"),
            ],
            capture_output=True,
            text=True,
            timeout=900,
        )
        if run.returncode:
            note("OpenAPI", False, " ".join(run.stderr.split())[-300:])
            return
        version, paths = run.stdout.split()
        note("OpenAPI", True, f"{version}, {paths} addresses")


def check_citation(out: Path, manifest: dict) -> None:
    @attempt("CITATION.cff")
    def _():
        from cffconvert.cli.create_citation import create_citation

        citation = create_citation(str(out / "CITATION.cff"), None)
        citation.validate()
        text = (out / "CITATION.cff").read_text(encoding="utf-8")
        note(
            "CITATION.cff",
            DOI in text and manifest["sha256"] in text,
            "valid; carries the DOI and the checksum of the data",
        )

    bib = (out / "aibd.bib").read_text(encoding="utf-8")
    ris = (out / "aibd.ris").read_text(encoding="utf-8")
    csl = json.loads((out / "aibd.csl.json").read_text(encoding="utf-8"))
    named = re.search(r"Edition ([0-9a-f-]+)", bib)
    note(
        "citations",
        DOI in bib and DOI in ris and csl[0]["DOI"] == DOI,
        f"BibTeX, RIS and CSL carry the DOI; edition named: {named.group(1) if named else 'none (the build is not deposited)'}",
    )


def check_linkset(out: Path, built: bool = True) -> list[tuple[str, str, str | None]]:
    linkset = json.loads((out / "linkset.json").read_text(encoding="utf-8"))["linkset"]
    landing = next(entry for entry in linkset if entry["anchor"] == BASE)
    links = [
        (rel, t["href"], t.get("type"))
        for rel, targets in landing.items()
        if rel != "anchor"
        for t in targets
    ]
    rels = {rel for rel, _, _ in links}
    need = {
        "cite-as",
        "describedby",
        "item",
        "license",
        "type",
        "author",
        "service-desc",
    }
    missing = []
    for rel, href, _ in links:
        # A fetched copy holds the edition's files only; the live check asks each address.
        if not built:
            break
        if href.startswith(BASE) and rel in ("item", "describedby", "service-desc"):
            local = out / href[len(BASE) :]
            if not local.is_file():
                missing.append(href[len(BASE) :])
    note(
        "signposting",
        need <= rels and not missing,
        f"{len(links)} links; kinds {sorted(rels)}; targets absent from the build: {missing}",
    )
    return links


def offline(out: Path, online: bool = False) -> tuple[dict, list]:
    manifest = check_files(out)
    check_croissant(out)
    check_data_package(out)
    check_csvw(out)
    check_ro_crate(out)
    check_rdf(out)
    check_datacite(out, offline=not online)
    check_openapi(out)
    check_citation(out, manifest)
    links = check_linkset(out, built=not online)
    if (out / "benefit").is_dir():
        pages = {
            p.stem
            for p in (out / "benefit").iterdir()
            if re.fullmatch(r"AIBD-\d{4}\.html", p.name)
        }
        absent = sorted(set(manifest["case_versions"]) - pages)
        retired = len(pages - set(manifest["case_versions"]))
        note(
            "pages",
            not absent,
            f"every one of the {manifest['cases']} benefits has its page; {retired} more pages forward retired numbers; absent: {absent[:5]}",
        )
    return manifest, links


# ------------------------------------------------------------------------------- live checks


def download(out: Path) -> None:
    data = out / "data"
    data.mkdir(parents=True)
    with get(BASE + "data/manifest.json") as response:
        (data / "manifest.json").write_bytes(response.read())
    manifest = json.loads((data / "manifest.json").read_text())
    plain = []
    for name in [*manifest["files"], *EXTRA_DATA]:
        try:
            with get(BASE + "data/" + name) as response:
                body = response.read()
                if body[:2] == b"\x1f\x8b" and not name.endswith(".gz"):
                    body = gzip.decompress(body)
                # The site stores a file above 25 MiB compressed and answers at its plain name.
                if len(body) > 25 * 1024 * 1024:
                    plain.append(name)
        except urllib.error.HTTPError:
            with get(BASE + "data/" + name + ".gz") as response:
                body = gzip.decompress(response.read())
        (data / name).write_bytes(body)
    for name in ROOT_FILES:
        with get(BASE + name) as response:
            (out / name).write_bytes(response.read())
    note(
        "download",
        True,
        f"{len(manifest['files'])} data files and {len(ROOT_FILES)} descriptions fetched; large files answered at their plain address: {plain or 'none'}",
    )


def live(manifest: dict, links: list) -> None:
    @attempt("landing page")
    def _():
        with get(BASE) as response:
            header = response.headers.get("Link", "")
            html = response.read().decode("utf-8")
        note(
            "landing page",
            'rel="cite-as"' in header and "application/ld+json" in html,
            f"Link header of {len(header)} characters; JSON-LD in the page",
        )
        with get(BASE, accept="application/ld+json") as response:
            kind = response.headers.get("Content-Type", "")
        note(
            "content negotiation",
            "ld+json" in kind,
            f"a client that asks for JSON-LD receives {kind}",
        )

    @attempt("Croissant rows")
    def _():
        import itertools
        import shutil

        import mlcroissant as mlc

        # The library keeps each downloaded file under its address. After a new edition the
        # same address serves a new file, and a kept copy of the old one fails the checksum.
        shutil.rmtree(Path.home() / ".cache" / "croissant" / "download", ignore_errors=True)
        dataset = mlc.Dataset(jsonld=BASE + "croissant.json")
        tables = [record_set.uuid for record_set in dataset.metadata.record_sets]
        unread = []
        for table in tables:
            try:
                if not list(itertools.islice(dataset.records(record_set=table), 2)):
                    unread.append(f"{table}: no rows")
            except Exception as exc:  # noqa: BLE001
                unread.append(f"{table}: {type(exc).__name__}")
        note(
            "Croissant rows",
            not unread,
            f"rows read from {len(tables) - len(unread)} of {len(tables)} tables through the Croissant file; unread: {unread}",
        )

    @attempt("served types")
    def _():
        dead, wrong = [], []
        for rel, href, kind in links:
            if not href.startswith(BASE):
                continue
            try:
                with get(href, "HEAD") as response:
                    served = (response.headers.get("Content-Type") or "").replace(
                        " ", ""
                    )
                if kind and served.split(";charset")[0] != kind.replace(" ", ""):
                    wrong.append(f"{href[len(BASE):]}: {served} for {kind}")
            except Exception as exc:  # noqa: BLE001
                dead.append(f"{href[len(BASE):]} ({exc})")
        note(
            "signposted targets",
            not dead,
            f"{sum(1 for _, h, _ in links if h.startswith(BASE))} answer; dead: {dead}",
        )
        note(
            "served types",
            not wrong,
            f"each file is served as the type that its link declares; differences: {wrong}",
        )

    @attempt("permanent addresses")
    def _():
        ends = {}
        for label, url in (
            ("w3id", "https://w3id.org/aibd/"),
            ("w3id benefit", "https://w3id.org/aibd/AIBD-0001"),
            ("old address", BASE + "records/AIBD-0001.html"),
            ("DOI", f"https://doi.org/{DOI}"),
        ):
            with get(url) as response:
                ends[label] = response.geturl()
        good = (
            ends["w3id"] == BASE
            and ends["w3id benefit"].endswith("/benefit/AIBD-0001.html")
            and ends["old address"].endswith("/benefit/AIBD-0001.html")
            and "HZ8IIB" in ends["DOI"]
        )
        note("permanent addresses", good, f"{ends}")

    @attempt("DOI record")
    def _():
        record = get_json(f"https://api.datacite.org/dois/{DOI}")["data"]["attributes"]
        thin = [
            k for k in ("descriptions", "rightsList", "subjects") if not record.get(k)
        ]
        note(
            "DOI record",
            record["state"] == "findable",
            f"findable at DataCite, publisher {record['publisher']}",
        )
        if thin:
            note(
                "DOI record detail",
                None,
                f"the registrant's record still lacks {thin}",
            )

    @attempt("Hugging Face")
    def _():
        valid = get_json(
            f"https://datasets-server.huggingface.co/is-valid?dataset={DATASET}"
        )
        try:
            sizes = get_json(
                f"https://datasets-server.huggingface.co/size?dataset={DATASET}"
            )
            counts = {c["config"]: c["num_rows"] for c in sizes["size"]["configs"]}
        except (urllib.error.HTTPError, KeyError):
            counts = {}
        with get(
            f"https://huggingface.co/datasets/{DATASET}/resolve/main/manifest.json"
        ) as response:
            deposited = json.loads(response.read())
        card = (
            get(f"https://huggingface.co/datasets/{DATASET}/raw/main/README.md")
            .read()
            .decode("utf-8")
        )
        dois = sorted(set(re.findall(r"10\.\d{4,5}/[^\s)|\]},]+", card)))
        ready = [
            k
            for k in ("viewer", "preview", "search", "filter", "statistics")
            if valid.get(k)
        ]
        waiting = [
            k
            for k in ("viewer", "preview", "search", "filter", "statistics")
            if not valid.get(k)
        ]
        level = counts.get("benefits") == deposited["cases"]
        # After a deposit Hugging Face rebuilds its viewer and index, which takes some minutes.
        # Within half an hour of the last upload a missing part is the rebuild, not a fault.
        changed = dt.datetime.fromisoformat(
            get_json(f"https://huggingface.co/api/datasets/{DATASET}")[
                "lastModified"
            ].replace("Z", "+00:00")
        )
        minutes = (dt.datetime.now(dt.timezone.utc) - changed).total_seconds() / 60
        rebuilding = minutes < 30
        works = bool(valid.get("viewer")) and level
        note(
            "Hugging Face",
            True if works else (None if rebuilding else False),
            f"working: {', '.join(ready) or 'nothing yet'}; {counts.get('benefits')} benefits in the viewer for the deposited edition {deposited['id']} ({deposited['cases']}); last upload {minutes:.0f} minutes ago",
        )
        if waiting and works:
            note(
                "Hugging Face index",
                None,
                f"still being rebuilt after the deposit: {', '.join(waiting)}",
            )
        note("Hugging Face card", dois == [DOI], f"the card names these DOIs: {dois}")
        if deposited["id"] != manifest["id"]:
            note(
                "deposit",
                None,
                f"the site shows {manifest['id']} ({manifest['cases']} benefits); the DOI copy is {deposited['id']} ({deposited['cases']}). A deposit brings it level.",
            )
        live.deposited = deposited["id"]

    @attempt("Harvard Dataverse")
    def _():
        record = get_json(
            f"https://dataverse.harvard.edu/api/datasets/:persistentId/?persistentId={HARVARD}"
        )["data"]["latestVersion"]
        fields = {
            f["typeName"]: f["value"]
            for f in record["metadataBlocks"]["citation"]["fields"]
        }
        listed = get_json(
            f"https://dataverse.harvard.edu/api/datasets/:persistentId/versions?persistentId={HARVARD}"
        )["data"]
        edition = re.search(r"Edition ([0-9a-f-]+)", fields.get("notesText", ""))
        level = edition and edition.group(1) == getattr(live, "deposited", None)
        note(
            "Harvard Dataverse",
            record["versionState"] == "RELEASED"
            and len(listed) == 1
            and "10.57967" not in json.dumps(fields),
            f"one public version ({record['versionNumber']}), {len(record['files'])} files, names no other DOI",
        )
        if not level:
            note(
                "Harvard edition",
                None,
                f"Harvard has {edition.group(1) if edition else 'no edition named'}; Hugging Face has {getattr(live, 'deposited', '?')}",
            )

    @attempt("FAIR score")
    def _():
        score = get_json(f"https://fairdata.ai/api/score/{DOI}")
        note(
            "FAIR score",
            None,
            f"fairdata.ai gives {score['overall']} (F {score['findable']}, A {score['accessible']}, I {score['interoperable']}, R {score['reusable']}), from the registrant's DataCite record",
        )

    @attempt("Observatory")
    def _():
        scan = get_json(
            "https://observatory-api.mdn.mozilla.net/api/v2/scan?host=petervartanian.xyz",
            method="POST",
            data=b"",
        )
        note(
            "Observatory",
            scan.get("grade") == "A+",
            f"{scan.get('grade')}, {scan.get('score')}, {scan.get('tests_passed')} of {scan.get('tests_quantity')} tests",
        )


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    if sys.argv[1] == "--live":
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            download(out)
            manifest, links = offline(out, online=True)
            live(manifest, links)
    else:
        offline(Path(sys.argv[1]))
    failures = sum(1 for mark, _, _ in rows if mark == "FAIL")
    warned = sum(1 for mark, _, _ in rows if mark == "WARN")
    print(f"\n{len(rows)} checks: {failures} failures, {warned} warnings")
    return failures


if __name__ == "__main__":
    sys.exit(main())
