"""Search metadata for the published datasets and their canonical pages."""

from collections import Counter
import csv
import gzip
import hashlib
import io
import json
from pathlib import Path
import re
import sqlite3
from urllib.parse import quote, urljoin
from xml.etree import ElementTree as ET
import zipfile

from .modes import mode_letter
from .geography import country_values
from .policy import policy_counts
from .releases import W3ID, persistent_url

AUTHOR_URL = "https://petervartanian.xyz/"
AUTHOR_ORCID = "https://orcid.org/0009-0009-8538-5811"
# FAIR Signposting asks for the SPDX address of the license.
SPDX_LICENSES = {"CC BY 4.0": "https://spdx.org/licenses/CC-BY-4.0"}
CROISSANT_PROFILE = "http://mlcommons.org/croissant/1.1"
RAI_PROFILE = "http://mlcommons.org/croissant/RAI/1.0"
# Tables whose rows have a key, and the columns that point at a benefit.
CROISSANT_KEYS = {"records": "id", "fructus": "id"}
CROISSANT_REFERENCES = {
    ("ratings", "id"): "records/id",
    ("echoes", "id"): "records/id",
    ("measurements", "case_id"): "records/id",
    ("fructus", "case_id"): "records/id",
}
FIRST_PUBLISHED = "2026-10-20"
DATE_COLUMNS = {"date_observed", "later_date", "updated"}
INTEGER_COLUMNS = {"deepest", "sources", "echoes"}
TEXTS = Path(__file__).resolve().parents[1] / "data" / "archive-texts.json"
# Wikidata entities for the places named in the benefits.
PLACES = Path(__file__).resolve().parents[1] / "data" / "places.json"
WIKIDATA = "http://www.wikidata.org/entity/"
# Cloudflare serves files up to 25 MiB; a larger data file is published compressed.
SITE_FILE_LIMIT = 25 * 1024 * 1024
ARCHIVE_ZIP = "aibd-data.zip"
# The tables as one database, for SQL in the browser (Datasette Lite) or on a desktop.
SQLITE_FILE = "aibd.sqlite"
SQL_TYPES = {"sc:Integer": "INTEGER", "sc:Float": "REAL", "sc:Boolean": "INTEGER"}
# Every benefit as linked data, with its places linked to Wikidata.
LINKED_DATA_FILE = "aibd.jsonld"
# The Croissant context, with the vocabularies for responsible AI and provenance.
CROISSANT_CONTEXT = {
    "@language": "en",
    "@vocab": "https://schema.org/",
    "citeAs": "cr:citeAs",
    "column": "cr:column",
    "conformsTo": "dct:conformsTo",
    "cr": "http://mlcommons.org/croissant/",
    "rai": "http://mlcommons.org/croissant/RAI/",
    "prov": "http://www.w3.org/ns/prov#",
    "data": {"@id": "cr:data", "@type": "@json"},
    "dataType": {"@id": "cr:dataType", "@type": "@vocab"},
    "equivalentProperty": "cr:equivalentProperty",
    "samplingRate": "cr:samplingRate",
    "dct": "http://purl.org/dc/terms/",
    "examples": {"@id": "cr:examples", "@type": "@json"},
    "extract": "cr:extract",
    "field": "cr:field",
    "fileProperty": "cr:fileProperty",
    "fileObject": "cr:fileObject",
    "fileSet": "cr:fileSet",
    "format": "cr:format",
    "includes": "cr:includes",
    "isLiveDataset": "cr:isLiveDataset",
    "jsonPath": "cr:jsonPath",
    "key": "cr:key",
    "md5": "cr:md5",
    "parentField": "cr:parentField",
    "path": "cr:path",
    "recordSet": "cr:recordSet",
    "references": "cr:references",
    "regex": "cr:regex",
    "repeated": "cr:repeated",
    "replace": "cr:replace",
    "sc": "https://schema.org/",
    "separator": "cr:separator",
    "source": "cr:source",
    "subField": "cr:subField",
    "transform": "cr:transform",
}


def archive_files(out: Path) -> list[Path]:
    """The data files that each edition deposits in the archive beside its manifest."""
    return sorted(
        path
        for path in (out / "data").iterdir()
        if path.is_file()
        and path.suffix in {".json", ".csv"}
        and path.name != "coverage.csv"
        # The editor's worklists stay in the build and out of the archive.
        and "-candidates." not in path.name
        # The monetary collection's earlier name; its files repeat fructus.* byte for byte.
        and not path.name.startswith("pecunia") and path.name != "manifest.json"
    )


def write_site_downloads(out: Path, edition: dict) -> set[str]:
    """Write the manifest, the compressed copies of large files and one zip of everything.

    Returns the names of the files that the site publishes compressed."""
    data = out / "data"
    manifest = edition.get("manifest")
    if manifest:
        (data / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    compressed = set()
    files = archive_files(out)
    for path in files:
        if path.stat().st_size > SITE_FILE_LIMIT:
            # mtime=0 keeps the compressed bytes identical from build to build.
            path.with_name(path.name + ".gz").write_bytes(
                gzip.compress(path.read_bytes(), compresslevel=9, mtime=0)
            )
            compressed.add(path.name)
    bundle = io.BytesIO()
    with zipfile.ZipFile(bundle, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path in [*files, *([data / "manifest.json"] if manifest else [])]:
            info = zipfile.ZipInfo(path.name, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, path.read_bytes())
    (data / ARCHIVE_ZIP).write_bytes(bundle.getvalue())
    write_sqlite(out)
    return compressed


def _sql_value(value: str, kind: str):
    if value == "":
        return None
    try:
        if kind == "sc:Integer":
            return int(value)
        if kind == "sc:Float":
            return float(value)
    except ValueError:
        return value
    if kind == "sc:Boolean":
        return 1 if value == "true" else 0
    return value


def write_sqlite(out: Path) -> Path | None:
    """One table for each published CSV, with the column types of the Croissant file."""
    tables = [path for path in archive_files(out) if path.suffix == ".csv"]
    if not tables:
        return None
    target = out / "data" / SQLITE_FILE
    target.unlink(missing_ok=True)
    connection = sqlite3.connect(target)
    try:
        for path in tables:
            with path.open(newline="", encoding="utf-8") as fh:
                rows = list(csv.reader(fh))
            if not rows:
                continue
            columns, body = rows[0], rows[1:]
            body = [row + [""] * (len(columns) - len(row)) for row in body]
            kinds = [
                _column_type(column, [row[i] for row in body])
                for i, column in enumerate(columns)
            ]
            table = path.stem.replace("-", "_")
            definition = ", ".join(
                f'"{column}" {SQL_TYPES.get(kind, "TEXT")}'
                + (" PRIMARY KEY" if table == "records" and column == "id" else "")
                for column, kind in zip(columns, kinds)
            )
            connection.execute(f'CREATE TABLE "{table}" ({definition})')
            connection.executemany(
                f'INSERT INTO "{table}" VALUES ({", ".join("?" * len(columns))})',
                (
                    [_sql_value(row[i], kind) for i, kind in enumerate(kinds)]
                    for row in body
                ),
            )
        connection.commit()
        connection.execute("VACUUM")
    finally:
        connection.close()
    return target


# Country names that take "the" in running text.
THE_COUNTRIES = {
    "Bahamas",
    "Comoros",
    "Gambia",
    "Maldives",
    "Netherlands",
    "Philippines",
}


def _country_in_text(name: str) -> str:
    article = (
        name.startswith("United ")
        or name in THE_COUNTRIES
        or "Republic" in name
        or name.endswith(" Islands")
    )
    return f"the {name}" if article else name


def _alternatives(names: list[str]) -> str:
    if len(names) < 3:
        return " or ".join(names)
    return ", ".join(names[:-1]) + " or " + names[-1]


def rai_biases(out: Path, records, texts) -> str:
    """The approved sentences on bias, with this edition's figures."""
    figures = {"benefits": f"{len(records):,}"}
    table = out / "data" / "records.csv"
    rows = []
    if table.exists():
        with table.open(newline="", encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
    if rows and "confidence" in rows[0]:
        claimed = sum(1 for row in rows if row["confidence"] == "claimed")
        figures["claimed"] = f"{claimed:,}"
    sectors = Counter(
        row["sector"] for row in rows if row.get("sector") not in (None, "", "Other")
    )
    if sectors:
        sector, count = sectors.most_common(1)[0]
        figures |= {"sector": sector, "sector_count": f"{count:,}"}
    placed = [set(country_values(r)) - {"Unstated"} for r in records]
    placed = [places for places in placed if places]
    if placed:
        leading = [
            name
            for name, _ in Counter(n for places in placed for n in places).most_common(
                3
            )
        ]
        named = sum(1 for places in placed if places & set(leading))
        sentence = texts["biases_places"][
            "majority" if 2 * named > len(placed) else "count"
        ]
        figures["places"] = sentence.format(
            names=_alternatives([_country_in_text(n) for n in leading]),
            count=f"{named:,}",
            placed=f"{len(placed):,}",
        )
    sources = sum(len(r.evidence) for r in records)
    if sources:
        translated = sum(1 for r in records for e in r.evidence if e.quote_translation)
        figures |= {"sources": f"{sources:,}", "translated": f"{translated:,}"}
    sentences = []
    for sentence in texts["biases"]:
        try:
            sentences.append(sentence.format(**figures))
        except KeyError:
            # A figure that this edition cannot give drops its sentence.
            continue
    return " ".join(sentences)


def bibtex(site, edition=None) -> str:
    """The database's citation in BibTeX, as Croissant 1.1 prefers."""
    names = site.author.split(" ")
    edition = edition or {}
    year = (edition.get("date") or FIRST_PUBLISHED)[:4]
    # The site runs ahead of the deposited editions. Only a deposited edition can be
    # fetched again, so only a deposited edition is named.
    named = edition.get("id") and edition.get("deposited", True)
    note = f",\n  note = {{Edition {edition['id']}}}" if named else ""
    doi = citation_doi(edition)
    doi_line = f",\n  doi = {{{doi}}}" if doi else ""
    return (
        f"@misc{{vartanian_aibd,\n  author = {{{names[-1]}, {' '.join(names[:-1])}}},\n"
        f"  title = {{{site.name}}},\n  year = {{{year}}},\n  url = {{{site.url}}}{doi_line}{note}\n}}"
    )


def citation_doi(edition: dict) -> str | None:
    """The DOI that cites an edition: its own once deposited, else the database's one DOI."""
    own = edition.get("doi") if edition.get("deposited", True) else None
    return own or edition.get("cite_doi")


def credit_text(site, doi=None) -> str:
    return f"{site.author}, {site.name}, " + (
        f"https://doi.org/{doi}" if doi else str(site.url)
    )


def write_citation_files(
    out: Path, site, records, edition=None, editions=None, link=None
) -> None:
    """A citation file and a Croissant description beside the downloads."""
    modified = max(r.updated for r in records).isoformat() if records else ""
    names = site.author.split(" ")
    edition = edition or {}
    concept_doi = (editions or {}).get("concept_doi")
    # A deposited edition is cited by its own DOI; the concept DOI names all editions.
    doi = citation_doi(edition)
    archive = (
        f"https://doi.org/{concept_doi}"
        if concept_doi
        else urljoin(site.url, "benefits.html?open=data")
    )
    identifiers = []
    if concept_doi and concept_doi != doi:
        identifiers += [
            "  - type: doi",
            f'    value: "{concept_doi}"',
            '    description: "The DOI resolves to the current data."',
        ]
    if edition.get("swhid"):
        identifiers += [
            "  - type: swh",
            f'    value: "{edition['swhid']}"',
            '    description: "The Software Heritage archive of the edition"',
        ]
    if edition.get("sha256") and edition.get("id"):
        identifiers += [
            "  - type: other",
            f'    value: "sha256:{edition["sha256"]}"',
            '    description: "Checksum of the current data files"',
        ]
    cff = "\n".join(
        [
            "cff-version: 1.2.0",
            'message: "Please cite the AI Benefits Database as follows."',
            "type: dataset",
            f'title: "{site.name}"',
            "authors:",
            f'  - family-names: "{names[-1]}"',
            f'    given-names: "{" ".join(names[:-1])}"',
            f'    orcid: "{AUTHOR_ORCID}"',
            f'url: "{site.url}"',
            f'repository-artifact: "{archive}"',
            *([f'doi: "{doi}"'] if doi else []),
            *(["identifiers:", *identifiers] if identifiers else []),
            f'license: "{"CC-BY-4.0" if "4.0" in site.license else site.license}"',
            f"date-released: {edition.get('date') or modified}",
            "keywords:",
            '  - "artificial intelligence"',
            '  - "AI benefits"',
            '  - "evidence grading"',
            "",
        ]
    )
    (out / "CITATION.cff").write_text(cff, encoding="utf-8")

    texts = json.loads(TEXTS.read_text(encoding="utf-8"))
    croissant = {
        "@context": CROISSANT_CONTEXT,
        "@type": "sc:Dataset",
        "conformsTo": [CROISSANT_PROFILE, RAI_PROFILE],
        "name": site.name,
        "alternateName": "AIBD",
        "description": texts["abstract"],
        "url": site.url,
        **({"sameAs": f"https://doi.org/{concept_doi}"} if concept_doi else {}),
        "license": str(site.license_url) if site.license_url else site.license,
        "creator": {
            "@type": "Person",
            "name": site.author,
            "url": AUTHOR_URL,
            "sameAs": AUTHOR_ORCID,
        },
        "publisher": {
            "@type": "sc:Person",
            "name": site.author,
            "url": AUTHOR_URL,
            "sameAs": AUTHOR_ORCID,
        },
        "datePublished": FIRST_PUBLISHED,
        "dateModified": modified,
        **(
            {
                "temporalCoverage": f"{min(r.date_observed for r in records).isoformat()}/"
                f"{max(r.date_observed for r in records).isoformat()}"
            }
            if records
            else {}
        ),
        "inLanguage": "en",
        "isAccessibleForFree": True,
        "usageInfo": {
            "@type": "sc:CreativeWork",
            "name": "Communities in the benefits",
            "url": urljoin(site.url, "privacy.html#communities"),
        },
        "isLiveDataset": False,
        "keywords": [
            "artificial intelligence",
            "AI benefits",
            "evidence grading",
            "technology assessment",
        ],
        **(
            {
                "identifier": [
                    *([f"https://doi.org/{doi}"] if doi else []),
                    {
                        "@type": "sc:PropertyValue",
                        "propertyID": "sha256",
                        "name": "Checksum of the current data files",
                        "value": edition["sha256"],
                    },
                    # Croissant keeps version for numbers; an edition is named by date and checksum.
                    {
                        "@type": "sc:PropertyValue",
                        "propertyID": "edition",
                        "name": "Edition",
                        "value": edition["id"],
                    },
                ],
            }
            if edition.get("sha256") and edition.get("id")
            else {}
        ),
        **(
            {"isPartOf": f"https://doi.org/{concept_doi}"}
            if concept_doi and concept_doi != doi
            else {}
        ),
        "citeAs": bibtex(site, edition),
        "publishingPrinciples": {
            "@type": "sc:CreativeWork",
            "text": " ".join(texts["preservation"]),
        },
        "rai:dataCollection": " ".join(texts["origin"]),
        "rai:dataLimitations": " ".join(texts["limitations"]),
        "rai:dataBiases": rai_biases(out, records, texts),
        "rai:dataUseCases": " ".join(texts["use_cases"]),
        "rai:dataSocialImpact": " ".join(texts["social_impact"]),
        "rai:personalSensitiveInformation": " ".join(
            texts["personal_information"] + texts["communities"]
        ),
        "rai:dataCollectionType": ["Secondary Data analysis", "Document analysis"],
        "rai:dataCollectionRawData": " ".join(texts["raw_data"]),
        "rai:dataCollectionMissingData": " ".join(texts["missing_data"]),
        "rai:dataPreprocessingProtocol": texts["preprocessing"],
        # The benefits describe real events in published sources.
        "rai:hasSyntheticData": False,
        "prov:wasDerivedFrom": [
            {
                "@type": "sc:CreativeWork",
                **{
                    key: (
                        {"@type": "sc:Organization", "name": value}
                        if key in {"author", "publisher"}
                        else value
                    )
                    for key, value in source.items()
                },
            }
            for source in texts["derived_from"]
        ],
        "prov:wasGeneratedBy": {
            "@type": "prov:Activity",
            "prov:startedAtTime": f"{FIRST_PUBLISHED}T00:00:00Z",
            "prov:wasAssociatedWith": {
                "@type": "sc:Person",
                "name": site.author,
                "url": AUTHOR_URL,
                "sameAs": AUTHOR_ORCID,
            },
        },
        "distribution": _croissant_files(out, link),
        "recordSet": _croissant_record_sets(out),
    }
    (out / "croissant.json").write_text(
        json.dumps(croissant, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _croissant_id(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", text).strip("_")


def _croissant_files(out: Path, link=None) -> list[dict]:
    """Every published data file at its address on the site, compressed where the site compresses it."""
    files = []
    for path in archive_files(out):
        url = link(path.name) if link else f"data/{path.name}"
        published = path.with_name(path.name + ".gz") if url.endswith(".gz") else path
        files.append(
            {
                "@type": "cr:FileObject",
                "@id": path.name,
                "name": published.name,
                "contentUrl": url,
                "contentSize": f"{published.stat().st_size} B",
                "encodingFormat": (
                    "application/gzip"
                    if published.suffix == ".gz"
                    else "text/csv" if path.suffix == ".csv" else "application/json"
                ),
                "sha256": _sha256(published),
            }
        )
    return files


def _column_type(column: str, values: list[str]) -> str:
    present = [value for value in values if value != ""]
    # A column known by name keeps its type even when it is empty. The same name can hold
    # something else in another table (sources is a count in one and a list in another), so
    # the name decides only while the values agree with it.
    if column in DATE_COLUMNS and all(
        re.fullmatch(r"\d{4}-\d{2}-\d{2}", value) for value in present
    ):
        return "sc:Date"
    if column in INTEGER_COLUMNS and all(
        re.fullmatch(r"-?\d+", value) for value in present
    ):
        return "sc:Integer"
    if not present:
        return "sc:Text"
    if all(re.fullmatch(r"-?\d+", value) for value in present):
        return "sc:Integer"
    if all(re.fullmatch(r"-?\d+(\.\d+)?", value) for value in present):
        return "sc:Float"
    if all(re.fullmatch(r"\d{4}-\d{2}-\d{2}", value) for value in present):
        return "sc:Date"
    if all(value in {"true", "false"} for value in present):
        return "sc:Boolean"
    return "sc:Text"


def _croissant_record_sets(out: Path) -> list[dict]:
    """One record set for each table, with a field for each column."""
    sets = []
    for path in archive_files(out):
        if path.suffix != ".csv":
            continue
        with path.open(newline="", encoding="utf-8") as fh:
            rows = list(csv.reader(fh))
        if not rows:
            continue
        columns, body = rows[0], rows[1:]
        set_id = _croissant_id(path.stem)
        sets.append(
            {
                "@type": "cr:RecordSet",
                "@id": set_id,
                "name": set_id,
                "description": f"One row per line of {path.name}.",
                **(
                    {"key": [{"@id": f"{set_id}/{CROISSANT_KEYS[set_id]}"}]}
                    if set_id in CROISSANT_KEYS
                    else {}
                ),
                "field": [
                    {
                        "@type": "cr:Field",
                        "@id": f"{set_id}/{_croissant_id(column)}",
                        "name": column,
                        "dataType": _column_type(
                            column, [row[i] if i < len(row) else "" for row in body]
                        ),
                        "source": {
                            "fileObject": {"@id": path.name},
                            "extract": {"column": column},
                        },
                        **(
                            {
                                "references": {
                                    "field": CROISSANT_REFERENCES[(set_id, column)]
                                }
                            }
                            if (set_id, column) in CROISSANT_REFERENCES
                            else {}
                        ),
                    }
                    for i, column in enumerate(columns)
                ],
            }
        )
    return sets


# The database in one sentence, in the same words as its archives and its data descriptors.
DATASET_DESCRIPTION = json.loads(TEXTS.read_text(encoding="utf-8"))["abstract"]


def dataset_node(site) -> dict:
    """The database, described fully enough to stand as a value (Google requires it)."""
    return {
        "@type": "Dataset",
        "@id": urljoin(site.url, "#dataset"),
        "name": site.name,
        "description": DATASET_DESCRIPTION,
        "url": str(site.url),
    }


def person(site) -> dict:
    return {
        "@type": "Person",
        "name": site.author,
        "url": AUTHOR_URL,
        "sameAs": [AUTHOR_ORCID],
    }


def _wikidata() -> dict[str, str]:
    if not PLACES.exists():
        return {}
    places = json.loads(PLACES.read_text(encoding="utf-8"))["places"]
    return {name: entry["wikidata"] for name, entry in places.items()}


def place(name: str, wikidata: dict[str, str] | None = None) -> dict:
    """A named place, linked to its Wikidata entity where one is known."""
    wikidata = _wikidata() if wikidata is None else wikidata
    return {
        "@type": "Place",
        "name": name,
        **({"sameAs": WIKIDATA + wikidata[name]} if name in wikidata else {}),
    }


def _date_at_precision(record) -> str:
    day = record.date_observed
    if record.date_precision == "year":
        return f"{day.year}"
    if record.date_precision == "month":
        return f"{day.year}-{day.month:02d}"
    return day.isoformat()


def write_linked_data(out: Path, site, records, name_of) -> Path:
    """Every benefit at its own address, with its system, sources and places."""
    wikidata = _wikidata()
    dataset = urljoin(site.url, "#dataset")
    graph = []
    for record in records:
        page = urljoin(site.url, f"benefit/{record.id}.html")
        places = [c for c in country_values(record) if c != "Unstated"]
        system = {"@type": "SoftwareApplication", "name": record.system}
        if record.developer:
            system["creator"] = {"@type": "Organization", "name": record.developer}
        graph.append(
            {
                "@id": page + "#benefit",
                "@type": "CreativeWork",
                "identifier": record.id,
                "name": name_of(record),
                "description": record.summary,
                "url": page,
                "sameAs": persistent_url(record.id),
                "temporalCoverage": _date_at_precision(record),
                "dateModified": record.updated.isoformat(),
                "isPartOf": {"@id": dataset},
                "about": system,
                **(
                    {"spatialCoverage": [place(p, wikidata) for p in places]}
                    if places
                    else {}
                ),
                "citation": [
                    {
                        "@type": "CreativeWork",
                        "name": e.title or e.citation,
                        **({"url": str(e.url)} if e.url else {}),
                        **({"datePublished": e.date.isoformat()} if e.date else {}),
                    }
                    for e in record.evidence
                ],
            }
        )
    document = {
        "@context": "https://schema.org",
        "@id": dataset,
        "@type": "Dataset",
        "name": site.name,
        "url": str(site.url),
        **({"license": str(site.license_url)} if site.license_url else {}),
        "hasPart": graph,
    }
    target = out / "data" / LINKED_DATA_FILE
    target.write_text(
        json.dumps(document, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
    )
    return target


def site_downloads(out: Path, link) -> list[dict]:
    """Every file that the site offers for download, with its size and checksum."""
    files = _croissant_files(out, link)
    linked = out / "data" / LINKED_DATA_FILE
    if linked.exists():
        files.append(
            {
                "@type": "cr:FileObject",
                "@id": LINKED_DATA_FILE,
                "name": LINKED_DATA_FILE,
                "contentUrl": link(LINKED_DATA_FILE),
                "contentSize": f"{linked.stat().st_size} B",
                "encodingFormat": "application/ld+json",
                "sha256": _sha256(linked),
            }
        )
    database = out / "data" / SQLITE_FILE
    if database.exists():
        files.append(
            {
                "@type": "cr:FileObject",
                "@id": SQLITE_FILE,
                "name": SQLITE_FILE,
                "contentUrl": link(SQLITE_FILE),
                "contentSize": f"{database.stat().st_size} B",
                "encodingFormat": "application/vnd.sqlite3",
                "sha256": _sha256(database),
            }
        )
    bundle = out / "data" / ARCHIVE_ZIP
    if bundle.exists():
        files.append(
            {
                "@type": "cr:FileObject",
                "@id": ARCHIVE_ZIP,
                "name": ARCHIVE_ZIP,
                "contentUrl": link(ARCHIVE_ZIP),
                "contentSize": f"{bundle.stat().st_size} B",
                "encodingFormat": "application/zip",
                "sha256": _sha256(bundle),
            }
        )
    return files


def dataset_metadata(
    site,
    records,
    collections,
    monetary_name,
    monetary_slug,
    concept_doi=None,
    link=None,
    downloads=None,
    based_on=None,
):
    """Describe the downloadable data without inventing coverage or results."""
    main = {
        "@context": "https://schema.org",
        "@type": "Dataset",
        "@id": urljoin(site.url, "#dataset"),
        "name": site.name,
        "description": DATASET_DESCRIPTION,
        "url": site.url,
        "alternateName": "AIBD",
        "creator": person(site),
        # The editor publishes the database himself.
        "publisher": person(site),
        "publishingPrinciples": {
            "@type": "CreativeWork",
            "text": " ".join(
                json.loads(TEXTS.read_text(encoding="utf-8"))["preservation"]
            ),
        },
        "datePublished": FIRST_PUBLISHED,
        **(
            {
                "identifier": f"https://doi.org/{concept_doi}",
                "sameAs": [f"https://doi.org/{concept_doi}", W3ID],
            }
            if concept_doi
            else {"sameAs": W3ID}
        ),
        "creditText": credit_text(site, doi=concept_doi),
        "keywords": [
            "artificial intelligence",
            "AI benefits",
            "AI impact",
            "evidence grading",
        ],
        "variableMeasured": [
            "status of the benefit",
            "stage of use",
            "type of benefit",
            "kind of beneficiary",
            "depth of benefit",
            "grade of evidence",
            "authors of the sources",
            "comparator",
            "later outcome",
        ],
        "inLanguage": "en",
        "isAccessibleForFree": True,
        "measurementTechnique": urljoin(site.url, "fields.html#collection-aibd"),
        "maintainer": person(site),
        "citation": credit_text(site, doi=concept_doi),
        "usageInfo": {
            "@type": "CreativeWork",
            "name": "Communities in the benefits",
            "url": urljoin(site.url, "privacy.html#communities"),
        },
        "thumbnailUrl": urljoin(site.url, "share.png"),
        **(
            {
                "includedInDataCatalog": {
                    "@type": "DataCatalog",
                    "name": "Harvard Dataverse",
                    "url": "https://dataverse.harvard.edu/",
                }
            }
            if concept_doi
            else {}
        ),
        **({"size": f"{len(records):,} benefits"} if records else {}),
    }
    if based_on:
        # The broad benefits take their names and their magnitude from this framework.
        main["isBasedOn"] = based_on
    if downloads:
        main["distribution"] = [
            {
                "@type": "DataDownload",
                "name": file["name"],
                "encodingFormat": file["encodingFormat"],
                "contentUrl": file["contentUrl"],
                "contentSize": file["contentSize"],
            }
            for file in downloads
        ]
    elif link:
        # The two forms of the dataset, as the site publishes them.
        main["distribution"] = [
            {
                "@type": "DataDownload",
                "name": link(name).rsplit("/", 1)[1],
                "encodingFormat": (
                    "application/gzip" if link(name).endswith(".gz") else mime
                ),
                "contentUrl": link(name),
            }
            for name, mime in [
                ("records.csv", "text/csv"),
                ("records.json", "application/json"),
            ]
        ]
    if site.license_url:
        main["license"] = str(site.license_url)
    if records:
        main["dateModified"] = max(r.updated for r in records).isoformat()
        first = min(r.date_observed for r in records)
        last = max(r.date_observed for r in records)
        main["temporalCoverage"] = f"{first.isoformat()}/{last.isoformat()}"
        places = sorted({p for r in records for p in country_values(r)} - {"Unstated"})
        if places:
            wikidata = _wikidata()
            main["spatialCoverage"] = [place(p, wikidata) for p in places]
    descriptions = [
        {
            "slug": monetary_slug,
            "name": monetary_name,
            "subtitle": "Monetary outcomes",
            "description": (
                "Monetary statements linked to reported benefits of AI, with "
                "source amounts, currencies, periods, and accounting boundaries. "
                "Value created or saved and money paid are shown separately."
            ),
        },
        *collections,
    ]
    specialized = {}
    for collection in descriptions:
        slug = collection["slug"]
        specialized[slug] = {
            **main,
            "@id": urljoin(site.url, f"{slug}.html#dataset"),
            "name": collection["subtitle"],
            "description": collection["description"],
            # The collection is read as a Mode's view of the benefits page.
            "url": urljoin(site.url, f"benefits.html?m={mode_letter(slug)}"),
            "isBasedOn": dataset_node(site),
            "isPartOf": dataset_node(site),
            "measurementTechnique": urljoin(site.url, f"fields.html#collection-{slug}"),
        }
        # Case revision dates do not establish when monetary statements changed.
        specialized[slug].pop("dateModified", None)
        # A collection is part of the database; the database's DOI is not its own.
        specialized[slug].pop("identifier", None)
        specialized[slug].pop("sameAs", None)
        # The database's places are not all the collection's places.
        specialized[slug].pop("spatialCoverage", None)
        if downloads:
            # A collection's own tables, where the site publishes them.
            own = [
                d
                for d in main["distribution"]
                if d["name"] in {f"{slug}.csv", f"{slug}.json"}
            ]
            if own:
                specialized[slug]["distribution"] = own
            else:
                specialized[slug].pop("distribution", None)
    if specialized:
        main["hasPart"] = [
            {
                "@type": "Dataset",
                "@id": part["@id"],
                "name": part["name"],
                "description": part["description"],
                "url": part["url"],
            }
            for part in specialized.values()
        ]
    return {"main": main, **specialized}


def write_metadata_jsonld(out: Path, main: dict) -> None:
    """The landing page's description as JSON-LD, for clients that ask for it."""

    def iri(url):
        return {"@id": url}

    document = {
        **main,
        "@context": [
            "https://schema.org",
            {
                "dcat": "http://www.w3.org/ns/dcat#",
                "dct": "http://purl.org/dc/terms/",
                "prov": "http://www.w3.org/ns/prov#",
            },
        ],
        "@type": ["Dataset", "dcat:Dataset"],
        "dct:title": main["name"],
        "dct:description": main["description"],
        **({"dct:license": iri(main["license"])} if main.get("license") else {}),
        "dcat:landingPage": iri(main["url"]),
        "prov:wasAttributedTo": iri(AUTHOR_ORCID),
        "distribution": [
            {
                **d,
                "@type": ["DataDownload", "dcat:Distribution"],
                "dcat:downloadURL": iri(d["contentUrl"]),
                "dcat:mediaType": iri(
                    "https://www.iana.org/assignments/media-types/"
                    + d["encodingFormat"]
                ),
            }
            for d in main.get("distribution", [])
        ],
        "spatialCoverage": [
            {**p, "sameAs": iri(p["sameAs"])} if p.get("sameAs") else p
            for p in main.get("spatialCoverage", [])
        ],
    }
    if main.get("identifier"):
        document["dct:identifier"] = main["identifier"]
    (out / "metadata.jsonld").write_text(
        json.dumps(document, ensure_ascii=False) + "\n", encoding="utf-8"
    )


DATASET_CITATIONS = [
    ("aibd.bib", "application/x-bibtex"),
    ("aibd.ris", "application/x-research-info-systems"),
    ("aibd.csl.json", "application/vnd.citationstyles.csl+json"),
]


def write_dataset_citations(out: Path, site, edition=None) -> None:
    """The whole database as one citation, in BibTeX, RIS and CSL-JSON."""
    names = site.author.split(" ")
    family, given = names[-1], " ".join(names[:-1])
    year = ((edition or {}).get("date") or FIRST_PUBLISHED)[:4]
    edition = edition or {}
    doi = citation_doi(edition)
    (out / "aibd.bib").write_text(bibtex(site, edition) + "\n", encoding="utf-8")
    ris = [
        "TY  - DATA",
        f"AU  - {family}, {given}",
        f"TI  - {site.name}",
        f"PY  - {year}",
        f"UR  - {site.url}",
        *([f"DO  - {doi}"] if doi else []),
        "LA  - en",
        "ER  - ",
        "",
    ]
    (out / "aibd.ris").write_text("\r\n".join(ris), encoding="utf-8")
    csl = [
        {
            "id": "aibd",
            "type": "dataset",
            "title": site.name,
            "author": [{"family": family, "given": given}],
            "issued": {"date-parts": [[int(year)]]},
            "URL": str(site.url),
            **({"DOI": doi} if doi else {}),
            "language": "en",
        }
    ]
    (out / "aibd.csl.json").write_text(
        json.dumps(csl, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def write_opensearch(out: Path, site) -> None:
    """Lets browsers offer the AIBD's search, which takes its words in q."""
    template = urljoin(site.url, "benefits.html") + "?q={searchTerms}"
    (out / "opensearch.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<OpenSearchDescription xmlns="http://a9.com/-/spec/opensearch/1.1/">\n'
        "  <ShortName>AIBD</ShortName>\n"
        f"  <Description>Search the {site.name}</Description>\n"
        "  <InputEncoding>UTF-8</InputEncoding>\n"
        f'  <Url type="text/html" template="{template}"/>\n'
        "</OpenSearchDescription>\n",
        encoding="utf-8",
    )


def landing_links(site, downloads, doi=None) -> list[dict]:
    """FAIR Signposting links from the database's landing page (Level 1)."""
    from .packages import BUNDLE_TYPES, OPENAPI, OPENAPI_TYPE, SITE_DESCRIPTIONS

    links = [
        {"rel": "cite-as", "href": f"https://doi.org/{doi}" if doi else str(site.url)},
        {"rel": "author", "href": AUTHOR_ORCID},
        {
            "rel": "describedby",
            "href": urljoin(site.url, "croissant.json"),
            "type": "application/ld+json",
            "profile": CROISSANT_PROFILE,
        },
        *(
            {"rel": "item", "href": file["contentUrl"], "type": file["encodingFormat"]}
            for file in downloads
            if file["name"] not in BUNDLE_TYPES
        ),
        *(
            [{"rel": "license", "href": SPDX_LICENSES[site.license]}]
            if site.license in SPDX_LICENSES
            else []
        ),
        *(
            {"rel": "describedby", "href": urljoin(site.url, name), "type": kind}
            for name, kind in DATASET_CITATIONS
        ),
        # The data described in other formats: three files beside the data, three here.
        *(
            {
                "rel": "describedby",
                "href": file["contentUrl"],
                "type": BUNDLE_TYPES[file["name"]][0],
                "profile": BUNDLE_TYPES[file["name"]][1],
            }
            for file in downloads
            if file["name"] in BUNDLE_TYPES
        ),
        *(
            {
                "rel": "describedby",
                "href": urljoin(site.url, name),
                "type": kind,
                **({"profile": profile} if profile else {}),
            }
            for name, kind, profile in SITE_DESCRIPTIONS
            if doi or not name.startswith("datacite")
        ),
        {
            "rel": "service-desc",
            "href": urljoin(site.url, OPENAPI),
            "type": OPENAPI_TYPE,
        },
        {"rel": "type", "href": "https://schema.org/Dataset"},
        {"rel": "type", "href": "https://schema.org/AboutPage"},
        {
            "rel": "privacy-policy",
            "href": urljoin(site.url, "privacy.html"),
            "type": "text/html",
        },
        {
            "rel": "linkset",
            "href": urljoin(site.url, "linkset.json"),
            "type": "application/linkset+json",
        },
    ]
    return links


def write_linkset(out: Path, site, links) -> None:
    """The same links as one Link Set (Level 2), with the files linking back."""
    landing = str(site.url)
    entry = {"anchor": landing}
    for link in links:
        if link["rel"] == "linkset":
            continue
        target = {key: value for key, value in link.items() if key != "rel"}
        entry.setdefault(link["rel"], []).append(target)
    back = {"href": landing, "type": "text/html"}
    linkset = [
        entry,
        *(
            {"anchor": link["href"], "collection": [back]}
            for link in links
            if link["rel"] == "item"
        ),
        *(
            {"anchor": link["href"], "describes": [back]}
            for link in links
            if link["rel"] == "describedby"
        ),
    ]
    (out / "linkset.json").write_text(
        json.dumps({"linkset": linkset}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def record_links(site, record) -> list[dict]:
    """Signposting links from a benefit's page to its citation and data."""
    page = urljoin(site.url, f"benefit/{record.id}.html")
    return [
        {"rel": "cite-as", "href": persistent_url(record.id)},
        {"rel": "author", "href": AUTHOR_ORCID},
        {
            "rel": "describedby",
            "href": urljoin(site.url, f"benefit/{record.id}.bib"),
            "type": "application/x-bibtex",
        },
        {
            "rel": "item",
            "href": urljoin(site.url, f"benefit/{record.id}.json"),
            "type": "application/json",
        },
        *(
            [{"rel": "license", "href": SPDX_LICENSES[site.license]}]
            if site.license in SPDX_LICENSES
            else []
        ),
        {"rel": "type", "href": "https://schema.org/CreativeWork"},
        {"rel": "type", "href": "https://schema.org/AboutPage"},
        {"rel": "collection", "href": str(site.url), "type": "text/html"},
        {
            "rel": "privacy-policy",
            "href": urljoin(site.url, "privacy.html"),
            "type": "text/html",
        },
    ]


def licence(site) -> dict:
    return {
        "@type": "CreativeWork",
        "@id": str(site.license_url),
        "name": site.license,
        "url": str(site.license_url),
        **(
            {"sameAs": SPDX_LICENSES[site.license]}
            if site.license in SPDX_LICENSES
            else {}
        ),
    }


def record_metadata(site, record, name: str, keywords=()) -> dict:
    """A benefit's page as part of the database, in the words the page shows."""
    page = urljoin(site.url, f"benefit/{record.id}.html")
    return {
        "@context": "https://schema.org",
        "@type": "CreativeWork",
        "@id": page + "#benefit",
        "identifier": record.id,
        "name": name,
        "description": record.summary,
        "url": page,
        "sameAs": persistent_url(record.id),
        "dateModified": record.updated.isoformat(),
        "inLanguage": "en",
        "author": person(site),
        "isAccessibleForFree": True,
        **({"keywords": list(keywords)} if keywords else {}),
        **({"license": licence(site)} if site.license_url else {}),
        "isPartOf": dataset_node(site),
    }


def _size(contentSize: str) -> str:
    size = int(contentSize.split()[0])
    for unit in ("B", "KB", "MB"):
        if size < 1000 or unit == "MB":
            return f"{size:.1f} {unit}" if unit != "B" else f"{size} B"
        size /= 1000
    return contentSize


def write_llms(out: Path, site, downloads) -> None:
    """A plain index of the database for language models, at /aibd/llms.txt."""
    texts = json.loads(TEXTS.read_text(encoding="utf-8"))
    files = sorted(downloads, key=lambda f: (f["name"] != ARCHIVE_ZIP, f["name"]))
    lines = [
        f"# {site.name}",
        "",
        f"> {texts['abstract']}",
        "",
        f"Editor: {site.author}. License: {site.license}.",
        "",
        "## Data",
        "",
        *(
            f"- [{'Every file at once' if f['name'] == ARCHIVE_ZIP else f['name']}]"
            f"({f['contentUrl']}): {_size(f['contentSize'])}"
            for f in files
        ),
        "",
        "## Descriptions",
        "",
        f"- [Croissant]({urljoin(site.url, 'croissant.json')}): the files and their columns",
        f"- [Data Package]({urljoin(site.url, 'data/datapackage.json')}): the tables, their columns and keys",
        f"- [CSV on the Web]({urljoin(site.url, 'data/csv-metadata.json')}): the same tables in the W3C's vocabulary",
        f"- [RO-Crate]({urljoin(site.url, 'data/ro-crate-metadata.json')}): the folder of files as one research object",
        f"- [DCAT]({urljoin(site.url, 'dcat.jsonld')}): the database as a catalog entry",
        f"- [DataCite]({urljoin(site.url, 'datacite.json')}): the record of the database's DOI",
        f"- [OpenAPI]({urljoin(site.url, 'openapi.json')}): the files that a program can ask for",
        f"- [Vocabulary]({urljoin(site.url, 'vocabulary.jsonld')}): the database’s own terms, each with its address",
        f"- [Fields]({urljoin(site.url, 'fields.html')}): what each field means",
        f"- [Citation]({urljoin(site.url, 'CITATION.cff')})",
        "",
        "## Pages",
        "",
        f"- [Benefits]({urljoin(site.url, 'benefits.html')})",
        f"- [About]({urljoin(site.url, 'about.html')})",
        f"- [Guide]({urljoin(site.url, 'guide.html')})",
        "",
    ]
    (out / "llms.txt").write_text("\n".join(lines), encoding="utf-8")


def write_sitemap(out: Path, site, records, collections, monetary_slug):
    """List full canonical pages, excluding fragments and duplicate assessments."""
    ns = "http://www.sitemaps.org/schemas/sitemap/0.9"
    ET.register_namespace("", ns)
    root = ET.Element(f"{{{ns}}}urlset")
    paths = [
        "",
        "benefits.html",
        "all-benefits.html",
        "about.html",
        "guide.html",
        "fields.html",
        "broad-benefits.html",
        *(["policy-areas.html"] if policy_counts([r.id for r in records]) else []),
        "privacy.html",
        # The collections are views of the benefits page now; their old pages only redirect.
        *(f"benefit/{r.id}.html" for r in records),
    ]
    # A record page changes with its latest revision; other pages with the edition.
    revised = {
        f"benefit/{r.id}.html": max(str(v.date) for v in r.revisions)
        for r in records
        if r.revisions
    }
    edition = max(revised.values(), default=None)
    for path in dict.fromkeys(paths):
        item = ET.SubElement(root, f"{{{ns}}}url")
        ET.SubElement(item, f"{{{ns}}}loc").text = urljoin(site.url, path)
        if lastmod := revised.get(path, edition):
            ET.SubElement(item, f"{{{ns}}}lastmod").text = lastmod[:10]
    ET.indent(root)
    ET.ElementTree(root).write(
        out / "sitemap.xml", encoding="utf-8", xml_declaration=True
    )
