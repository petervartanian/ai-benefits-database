"""Descriptions of the data in the formats that other tools read.

Three travel with the data files, in the same folder, so that any copy of the folder describes
itself: datapackage.json (Frictionless Data Package), csv-metadata.json (W3C CSV on the Web) and
ro-crate-metadata.json (RO-Crate). Four describe the database at its address on the site:
dcat.jsonld (W3C DCAT), datacite.json and datacite.xml (the DataCite schema for the one DOI) and
openapi.json (the files that a program can ask the site for).

Every figure in them is read from the files themselves: sizes, checksums, columns and types.
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import urljoin
from xml.etree import ElementTree as ET

from .discovery import (
    AUTHOR_ORCID,
    AUTHOR_URL,
    FIRST_PUBLISHED,
    TEXTS,
    _column_type,
    archive_files,
)

# The three descriptions that sit beside the data files.
DATA_PACKAGE = "datapackage.json"
CSVW_METADATA = "csv-metadata.json"
RO_CRATE = "ro-crate-metadata.json"
BUNDLE = (DATA_PACKAGE, CSVW_METADATA, RO_CRATE)
# The descriptions at the database's address, each with the media type that its readers expect.
SITE_DESCRIPTIONS = [
    ("dcat.jsonld", "application/ld+json", "http://www.w3.org/ns/dcat#"),
    (
        "vocabulary.jsonld",
        "application/ld+json",
        "http://www.w3.org/2004/02/skos/core#",
    ),
    ("datacite.json", "application/vnd.datacite.datacite+json", None),
    ("datacite.xml", "application/vnd.datacite.datacite+xml", None),
]
OPENAPI = "openapi.json"
OPENAPI_TYPE = "application/vnd.oai.openapi+json;version=3.1"
BUNDLE_TYPES = {
    DATA_PACKAGE: (
        "application/json",
        "https://datapackage.org/profiles/2.0/datapackage.json",
    ),
    CSVW_METADATA: ("application/csvm+json", "http://www.w3.org/ns/csvw"),
    RO_CRATE: ("application/ld+json", "https://w3id.org/ro/crate/1.1"),
}

PERMANENT = "https://w3id.org/aibd/"
# The registrant of the database's DOI, as its DataCite record names it.
DOI_PUBLISHER = {
    "@id": "https://dataverse.harvard.edu/",
    "@type": "Organization",
    "name": "Harvard Dataverse",
    "url": "https://dataverse.harvard.edu/",
}
# The editor's imprint, as the archive copy at Harvard Dataverse gives it.
AFFILIATION = {
    "@id": "https://petervartanian.xyz/fruition/",
    "@type": "Organization",
    "name": "Fruition",
    "url": "https://petervartanian.xyz/fruition/",
}
LICENSE_NAME = "Creative Commons Attribution 4.0 International"
LICENSE_SPDX = "CC-BY-4.0"
KEYWORDS = [
    "artificial intelligence",
    "AI benefits",
    "evidence grading",
    "technology assessment",
]
TABLE_TYPES = {
    "sc:Text": "string",
    "sc:Integer": "integer",
    "sc:Float": "number",
    "sc:Date": "date",
    "sc:Boolean": "boolean",
}
# Columns that name a benefit by its number.
BENEFIT_COLUMNS = ("id", "case_id")
MEDIA_TYPES = {".csv": "text/csv", ".json": "application/json"}
FILE_NOTES = {
    "records.json": "The dataset: every benefit with its sources.",
    "records.csv": "One row per benefit.",
    "ratings.csv": "One row for each rated kind of beneficiary.",
    "echoes.csv": "One row per attempt to make a benefit happen again.",
    "measurements.csv": "One row per measured outcome.",
    "measurements.json": "The measured outcomes.",
    "schema.json": "The definition of every field of a benefit.",
    "profiles.json": "The public profile of each benefit.",
    "profile-schema.json": "The definition of a profile.",
    "requirements.json": "The dictionary of the fields of a profile.",
    "research-schema.json": "The definition of the table of measured outcomes.",
    "collections.json": "The profiles of the collections.",
    "readers.json": "The document, passage and address behind each file of one reader's questions.",
    "fructus.csv": "One row per amount of money that a benefit gained.",
    "fructus.json": "The amounts of money, each with its sources.",
    "fructus-schema.json": "The definition of the table of amounts of money.",
    "manifest.json": "The SHA-256 of every file.",
    DATA_PACKAGE: "This folder as a Frictionless Data Package.",
    CSVW_METADATA: "The tables as W3C CSV on the Web metadata.",
    RO_CRATE: "This folder as an RO-Crate.",
}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _texts() -> dict:
    return json.loads(TEXTS.read_text(encoding="utf-8"))


def _license_url(site) -> str:
    return (
        str(site.license_url)
        if site.license_url
        else "https://creativecommons.org/licenses/by/4.0/"
    )


# Lookups that the pages use for flags and logos. The site serves them, and no edition holds them.
SITE_HELPERS = {"flags.json", "logos.json"}


def data_files(out: Path) -> list[Path]:
    """The files of an edition that the descriptions describe.

    They are the files that every copy of an edition holds, so the descriptions stay true on
    Hugging Face, at Harvard and in the zip. The descriptions do not describe themselves.
    """
    return [
        path
        for path in archive_files(out)
        if path.name not in BUNDLE and path.name not in SITE_HELPERS
    ]


def file_note(path: Path, out: Path) -> str:
    """One sentence on what a file holds."""
    name = path.name
    if name in FILE_NOTES:
        return FILE_NOTES[name]
    data = out / "data"
    if name.startswith("for-"):
        readers = data / "readers.json"
        if readers.is_file():
            reader = json.loads(readers.read_text(encoding="utf-8")).get(path.stem[4:])
            if reader:
                return f"The benefits under the questions of one document: {reader['document']}, {reader['section']}."
        return "The benefits under the questions of one document."
    collection = data / f"{path.stem}.json"
    if collection.is_file() and path.suffix in MEDIA_TYPES:
        try:
            described = json.loads(collection.read_text(encoding="utf-8"))
        except ValueError:
            described = None
        if isinstance(described, dict) and described.get("name"):
            return f"The benefits of the collection {described['name']}."
    return f"The file {name}."


def read_table(path: Path) -> tuple[list[str], list[list[str]]]:
    with path.open(newline="", encoding="utf-8") as fh:
        rows = list(csv.reader(fh))
    return (rows[0], rows[1:]) if rows else ([], [])


def _field_notes(out: Path) -> dict[str, str]:
    """The description of each field of a benefit, from the published schema."""
    schema = out / "data" / "schema.json"
    if not schema.is_file():
        return {}
    properties = json.loads(schema.read_text(encoding="utf-8")).get("properties", {})
    return {
        name: spec["description"]
        for name, spec in properties.items()
        if isinstance(spec, dict) and spec.get("description")
    }


def describe_tables(out: Path) -> list[dict]:
    """Each CSV file with its columns, their types and the links between the tables."""
    notes = _field_notes(out)
    tables = []
    benefit_ids: set[str] = set()
    for path in data_files(out):
        if path.suffix != ".csv":
            continue
        columns, rows = read_table(path)
        if not columns:
            continue
        values = {
            column: [row[i] if i < len(row) else "" for row in rows]
            for i, column in enumerate(columns)
        }
        if path.name == "records.csv":
            benefit_ids = set(values.get("id", []))
        tables.append(
            {
                "path": path,
                "name": path.stem,
                "columns": [
                    {
                        "name": column,
                        "type": TABLE_TYPES[_column_type(column, values[column])],
                        "note": notes.get(column),
                    }
                    for column in columns
                ],
                "values": values,
                "rows": len(rows),
            }
        )
    for table in tables:
        table["key"] = None
        table["points_at_benefit"] = []
        if table["name"] == "records":
            table["key"] = "id"
            continue
        for column in BENEFIT_COLUMNS:
            present = [v for v in table["values"].get(column, []) if v != ""]
            if present and benefit_ids and set(present) <= benefit_ids:
                table["points_at_benefit"].append(column)
        own = table["values"].get("id", [])
        if own and len(set(own)) == len(own) and all(own):
            table["key"] = "id"
    return tables


def _safe_name(column: str) -> str:
    """A column's name without the characters that CSV on the Web keeps out of names."""
    return re.sub(r"[^A-Za-z0-9]+", "_", column).strip("_") or "column"


def data_package(out: Path, site, doi: str | None) -> dict:
    """The folder as a Frictionless Data Package, with a Table Schema for each CSV file."""
    tables = {t["path"].name: t for t in describe_tables(out)}
    resources = []
    for path in data_files(out):
        common = {
            "path": path.name,
            "title": path.name,
            "description": file_note(path, out),
            "format": path.suffix[1:],
            "mediatype": MEDIA_TYPES[path.suffix],
            "encoding": "utf-8",
            "bytes": path.stat().st_size,
            "hash": f"sha256:{_sha256(path)}",
        }
        table = tables.get(path.name)
        if table is None:
            # Frictionless guesses what an untyped JSON file is from its name and keys, and takes
            # schema.json, or a file with a key such as "fields", for one of its own descriptors.
            # Naming the type stops the guess. The standard itself names only the type "table".
            resources.append(
                {"name": f"{path.stem}-json".lower(), "type": "json", **common}
            )
            continue
        schema: dict = {
            "fields": [
                {
                    "name": column["name"],
                    "type": column["type"],
                    **({"description": column["note"]} if column["note"] else {}),
                    **(
                        {"constraints": {"required": True, "unique": True}}
                        if column["name"] == table["key"]
                        else {}
                    ),
                }
                for column in table["columns"]
            ],
            "missingValues": [""],
        }
        if table["key"]:
            schema["primaryKey"] = [table["key"]]
        if table["points_at_benefit"]:
            schema["foreignKeys"] = [
                {
                    "fields": [column],
                    "reference": {"resource": "records", "fields": ["id"]},
                }
                for column in table["points_at_benefit"]
            ]
        resources.append(
            {"name": table["name"].lower(), "type": "table", **common, "schema": schema}
        )
    return {
        "$schema": "https://datapackage.org/profiles/2.0/datapackage.json",
        "name": "aibd",
        **({"id": f"https://doi.org/{doi}"} if doi else {}),
        "title": site.name,
        "description": _texts()["abstract"],
        "homepage": str(site.url),
        "licenses": [
            {"name": LICENSE_SPDX, "path": _license_url(site), "title": LICENSE_NAME}
        ],
        "contributors": [
            {"title": site.author, "path": AUTHOR_ORCID, "roles": ["creator"]}
        ],
        "keywords": KEYWORDS,
        "resources": resources,
    }


def csvw_metadata(out: Path, site, doi: str | None) -> dict:
    """The tables in the W3C's CSV on the Web vocabulary. A row of the main table is a benefit."""
    described = []
    for table in describe_tables(out):
        columns = [
            {
                "name": _safe_name(column["name"]),
                "titles": column["name"],
                "datatype": column["type"],
                **({"dc:description": column["note"]} if column["note"] else {}),
                **({"required": True} if column["name"] == table["key"] else {}),
            }
            for column in table["columns"]
        ]
        schema: dict = {"columns": columns}
        if table["key"]:
            schema["primaryKey"] = _safe_name(table["key"])
        if table["name"] == "records":
            schema["aboutUrl"] = PERMANENT + "{id}"
        if table["points_at_benefit"]:
            schema["foreignKeys"] = [
                {
                    "columnReference": _safe_name(column),
                    "reference": {"resource": "records.csv", "columnReference": "id"},
                }
                for column in table["points_at_benefit"]
            ]
        described.append(
            {
                "url": table["path"].name,
                "dc:title": table["path"].name,
                "dc:description": file_note(table["path"], out),
                "tableSchema": schema,
            }
        )
    return {
        "@context": ["http://www.w3.org/ns/csvw", {"@language": "en"}],
        "dc:title": site.name,
        "dc:description": _texts()["abstract"],
        "dc:creator": {"@id": AUTHOR_ORCID},
        "dc:license": {"@id": _license_url(site)},
        **({"dc:identifier": f"https://doi.org/{doi}"} if doi else {}),
        "dcat:keyword": KEYWORDS,
        "tables": described,
    }


def ro_crate(out: Path, site, doi: str | None, modified: str | None) -> dict:
    """The folder as an RO-Crate: the dataset, each file, its license and its editor."""
    data = out / "data"
    parts = []
    for path in [*data_files(out), data / DATA_PACKAGE, data / CSVW_METADATA]:
        if not path.is_file():
            continue
        part = {
            "@id": path.name,
            "@type": "File",
            "name": path.name,
            "description": file_note(path, out),
            "encodingFormat": MEDIA_TYPES.get(path.suffix, "application/octet-stream"),
            "contentSize": str(path.stat().st_size),
            "sha256": _sha256(path),
        }
        if path.name in BUNDLE_TYPES:
            part["encodingFormat"] = BUNDLE_TYPES[path.name][0]
            part["conformsTo"] = {"@id": BUNDLE_TYPES[path.name][1]}
        parts.append(part)
    # The list of checksums is written after this file, so it is named without a checksum.
    parts.append(
        {
            "@id": "manifest.json",
            "@type": "File",
            "name": "manifest.json",
            "description": FILE_NOTES["manifest.json"],
            "encodingFormat": "application/json",
        }
    )
    license_url = _license_url(site)
    root = {
        "@id": "./",
        "@type": "Dataset",
        "name": site.name,
        "alternateName": "AIBD",
        "description": _texts()["abstract"],
        "datePublished": FIRST_PUBLISHED,
        **({"dateModified": modified} if modified else {}),
        "license": {"@id": license_url},
        "author": {"@id": AUTHOR_ORCID},
        # The publisher is the one that the DOI's own record names.
        "publisher": {"@id": DOI_PUBLISHER["@id"]},
        "url": str(site.url),
        **(
            {
                "identifier": f"https://doi.org/{doi}",
                "cite-as": f"https://doi.org/{doi}",
            }
            if doi
            else {}
        ),
        "inLanguage": "en",
        "keywords": KEYWORDS,
        "hasPart": [{"@id": part["@id"]} for part in parts],
    }
    return {
        # The 1.1 context does not define a checksum, so schema.org's term is added.
        "@context": [
            "https://w3id.org/ro/crate/1.1/context",
            {"sha256": "http://schema.org/sha256"},
        ],
        "@graph": [
            {
                "@id": RO_CRATE,
                "@type": "CreativeWork",
                "conformsTo": {"@id": "https://w3id.org/ro/crate/1.1"},
                "about": {"@id": "./"},
            },
            root,
            *parts,
            {
                "@id": license_url,
                "@type": "CreativeWork",
                "name": LICENSE_NAME,
                "identifier": LICENSE_SPDX,
            },
            {
                "@id": AUTHOR_ORCID,
                "@type": "Person",
                "name": site.author,
                "url": AUTHOR_URL,
                "affiliation": {"@id": AFFILIATION["@id"]},
            },
            AFFILIATION,
            DOI_PUBLISHER,
            *(
                {"@id": profile, "@type": "CreativeWork", "name": name}
                for profile, name in (
                    (BUNDLE_TYPES[DATA_PACKAGE][1], "Data Package"),
                    (BUNDLE_TYPES[CSVW_METADATA][1], "CSV on the Web"),
                )
            ),
        ],
    }


def _dump(path: Path, value: dict) -> None:
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def write_bundle_descriptions(
    out: Path, site, doi: str | None, modified: str | None = None
) -> list[Path]:
    """Write the three descriptions beside the data files. They then count as files of the data."""
    data = out / "data"
    _dump(data / DATA_PACKAGE, data_package(out, site, doi))
    _dump(data / CSVW_METADATA, csvw_metadata(out, site, doi))
    _dump(data / RO_CRATE, ro_crate(out, site, doi, modified))
    return [data / name for name in BUNDLE]


def _media_uri(kind: str) -> str:
    return "https://www.iana.org/assignments/media-types/" + kind


def dcat(
    site,
    downloads: list[dict],
    doi: str | None,
    first: str | None,
    last: str | None,
    modified: str | None,
) -> dict:
    """The database as a DCAT dataset with one distribution for each file on the site."""
    license_url = _license_url(site)
    person = {
        "@id": AUTHOR_ORCID,
        "@type": "foaf:Person",
        "foaf:name": site.author,
        "foaf:homepage": {"@id": AUTHOR_URL},
    }
    distributions = []
    for file in downloads:
        size = str(file["contentSize"]).split()[0]
        kind = file["encodingFormat"]
        distributions.append(
            {
                "@id": file["contentUrl"],
                "@type": "dcat:Distribution",
                "dct:title": file["name"],
                "dcat:downloadURL": {"@id": file["contentUrl"]},
                "dcat:accessURL": {
                    "@id": urljoin(str(site.url), "benefits.html?open=data")
                },
                "dcat:mediaType": {"@id": _media_uri(kind)},
                "dcat:byteSize": {"@value": size, "@type": "xsd:nonNegativeInteger"},
                "dct:license": {"@id": license_url},
                "spdx:checksum": {
                    "@type": "spdx:Checksum",
                    "spdx:algorithm": {"@id": "spdx:checksumAlgorithm_sha256"},
                    "spdx:checksumValue": {
                        "@value": file["sha256"],
                        "@type": "xsd:hexBinary",
                    },
                },
            }
        )
    return {
        "@context": {
            "dcat": "http://www.w3.org/ns/dcat#",
            "dct": "http://purl.org/dc/terms/",
            "foaf": "http://xmlns.com/foaf/0.1/",
            "spdx": "http://spdx.org/rdf/terms#",
            "vcard": "http://www.w3.org/2006/vcard/ns#",
            "xsd": "http://www.w3.org/2001/XMLSchema#",
        },
        "@id": PERMANENT,
        "@type": "dcat:Dataset",
        "dct:title": {"@value": site.name, "@language": "en"},
        "dct:description": {"@value": _texts()["abstract"], "@language": "en"},
        **({"dct:identifier": f"https://doi.org/{doi}"} if doi else {}),
        "dct:creator": person,
        "dct:publisher": {"@id": AUTHOR_ORCID},
        "dct:license": {"@id": license_url},
        "dct:issued": {"@value": FIRST_PUBLISHED, "@type": "xsd:date"},
        **(
            {"dct:modified": {"@value": modified, "@type": "xsd:date"}}
            if modified
            else {}
        ),
        "dct:language": {"@id": "http://id.loc.gov/vocabulary/iso639-1/en"},
        "dct:accrualPeriodicity": {"@id": "http://purl.org/cld/freq/irregular"},
        **(
            {
                "dct:temporal": {
                    "@type": "dct:PeriodOfTime",
                    "dcat:startDate": {"@value": first, "@type": "xsd:date"},
                    "dcat:endDate": {"@value": last, "@type": "xsd:date"},
                }
            }
            if first and last
            else {}
        ),
        "dcat:keyword": KEYWORDS,
        "dcat:landingPage": {"@id": str(site.url)},
        "dcat:contactPoint": {
            "@type": "vcard:Individual",
            "vcard:fn": site.author,
            "vcard:hasURL": {"@id": urljoin(AUTHOR_URL, "contact/")},
        },
        "dcat:distribution": distributions,
    }


def datacite(
    site,
    doi: str,
    records: int,
    first_year: str,
    modified: str | None,
    formats: list[str],
) -> dict:
    """The record that the DataCite schema asks for, for the database's one DOI."""
    family, given = site.author.split(" ")[-1], " ".join(site.author.split(" ")[:-1])
    texts = _texts()
    return {
        "doi": doi,
        "creators": [
            {
                "name": f"{family}, {given}",
                "nameType": "Personal",
                "givenName": given,
                "familyName": family,
                "nameIdentifiers": [
                    {
                        "nameIdentifier": AUTHOR_ORCID,
                        "nameIdentifierScheme": "ORCID",
                        "schemeUri": "https://orcid.org",
                    }
                ],
            }
        ],
        "titles": [
            {"title": site.name, "lang": "en"},
            {"title": "AIBD", "titleType": "AlternativeTitle"},
        ],
        "publisher": {"name": "Harvard Dataverse"},
        "publicationYear": first_year,
        "types": {"resourceTypeGeneral": "Dataset", "resourceType": "Database"},
        "subjects": [{"subject": keyword, "lang": "en"} for keyword in KEYWORDS],
        "dates": [
            {"date": FIRST_PUBLISHED, "dateType": "Issued"},
            *([{"date": modified, "dateType": "Updated"}] if modified else []),
        ],
        "language": "en",
        "alternateIdentifiers": [
            {"alternateIdentifier": PERMANENT, "alternateIdentifierType": "URL"}
        ],
        "relatedIdentifiers": [
            {
                "relatedIdentifier": urljoin(str(site.url), page),
                "relatedIdentifierType": "URL",
                "relationType": "IsDocumentedBy",
            }
            for page in ("", "guide.html", "fields.html")
        ],
        "sizes": [f"{records:,} benefits"],
        "formats": formats,
        "rightsList": [
            {
                "rights": LICENSE_NAME,
                "rightsUri": "https://creativecommons.org/licenses/by/4.0/legalcode",
                "rightsIdentifier": "cc-by-4.0",
                "rightsIdentifierScheme": "SPDX",
                "schemeUri": "https://spdx.org/licenses/",
                "lang": "en",
            }
        ],
        "descriptions": [
            {
                "description": texts["abstract"],
                "descriptionType": "Abstract",
                "lang": "en",
            },
            {
                "description": " ".join(texts["origin"]),
                "descriptionType": "Methods",
                "lang": "en",
            },
        ],
        "schemaVersion": "http://datacite.org/schema/kernel-4",
    }


def datacite_xml(record: dict) -> str:
    """The same record in DataCite's XML, kernel 4."""
    ns = "http://datacite.org/schema/kernel-4"
    xsi = "http://www.w3.org/2001/XMLSchema-instance"
    xml = "http://www.w3.org/XML/1998/namespace"
    ET.register_namespace("", ns)
    ET.register_namespace("xsi", xsi)
    root = ET.Element(
        f"{{{ns}}}resource",
        {
            f"{{{xsi}}}schemaLocation": f"{ns} https://schema.datacite.org/meta/kernel-4.5/metadata.xsd"
        },
    )

    def add(parent, tag, text=None, **attrs):
        node = ET.SubElement(
            parent, f"{{{ns}}}{tag}", {k: v for k, v in attrs.items() if v}
        )
        if text is not None:
            node.text = text
        return node

    add(root, "identifier", record["doi"], identifierType="DOI")
    creators = add(root, "creators")
    for person in record["creators"]:
        creator = add(creators, "creator")
        add(creator, "creatorName", person["name"], nameType=person["nameType"])
        add(creator, "givenName", person["givenName"])
        add(creator, "familyName", person["familyName"])
        for identifier in person["nameIdentifiers"]:
            add(
                creator,
                "nameIdentifier",
                identifier["nameIdentifier"],
                nameIdentifierScheme=identifier["nameIdentifierScheme"],
                schemeURI=identifier["schemeUri"],
            )
    titles = add(root, "titles")
    for title in record["titles"]:
        node = add(titles, "title", title["title"], titleType=title.get("titleType"))
        if title.get("lang"):
            node.set(f"{{{xml}}}lang", title["lang"])
    add(root, "publisher", record["publisher"]["name"])
    add(root, "publicationYear", record["publicationYear"])
    add(
        root,
        "resourceType",
        record["types"]["resourceType"],
        resourceTypeGeneral=record["types"]["resourceTypeGeneral"],
    )
    subjects = add(root, "subjects")
    for subject in record["subjects"]:
        add(subjects, "subject", subject["subject"]).set(
            f"{{{xml}}}lang", subject["lang"]
        )
    dates = add(root, "dates")
    for date in record["dates"]:
        add(dates, "date", date["date"], dateType=date["dateType"])
    add(root, "language", record["language"])
    alternates = add(root, "alternateIdentifiers")
    for alternate in record["alternateIdentifiers"]:
        add(
            alternates,
            "alternateIdentifier",
            alternate["alternateIdentifier"],
            alternateIdentifierType=alternate["alternateIdentifierType"],
        )
    related = add(root, "relatedIdentifiers")
    for item in record["relatedIdentifiers"]:
        add(
            related,
            "relatedIdentifier",
            item["relatedIdentifier"],
            relatedIdentifierType=item["relatedIdentifierType"],
            relationType=item["relationType"],
        )
    sizes = add(root, "sizes")
    for size in record["sizes"]:
        add(sizes, "size", size)
    formats = add(root, "formats")
    for kind in record["formats"]:
        add(formats, "format", kind)
    rights_list = add(root, "rightsList")
    for rights in record["rightsList"]:
        add(
            rights_list,
            "rights",
            rights["rights"],
            rightsURI=rights["rightsUri"],
            rightsIdentifier=rights["rightsIdentifier"],
            rightsIdentifierScheme=rights["rightsIdentifierScheme"],
            schemeURI=rights["schemeUri"],
        ).set(f"{{{xml}}}lang", rights["lang"])
    descriptions = add(root, "descriptions")
    for description in record["descriptions"]:
        add(
            descriptions,
            "description",
            description["description"],
            descriptionType=description["descriptionType"],
        ).set(f"{{{xml}}}lang", description["lang"])
    ET.indent(root)
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        + ET.tostring(root, encoding="unicode")
        + "\n"
    )


def openapi(site, downloads: list[dict], sample_id: str, built: str) -> dict:
    """The files that a program can ask the site for, as an OpenAPI description."""
    base = str(site.url).rstrip("/")
    paths = {
        "/benefit/{id}.json": {
            "get": {
                "operationId": "getBenefit",
                "summary": "One benefit with its sources",
                "parameters": [
                    {
                        "name": "id",
                        "in": "path",
                        "required": True,
                        "description": "The number of the benefit.",
                        "schema": {"type": "string", "pattern": "^AIBD-\\d{4}$"},
                        "example": sample_id,
                    }
                ],
                "responses": {
                    "200": {
                        "description": "The benefit.",
                        "content": {
                            "application/json": {
                                "schema": {"$ref": f"{base}/data/schema.json"}
                            }
                        },
                    },
                    "404": {"description": "No benefit has this number."},
                },
            }
        },
        "/benefit/{id}.bib": {
            "get": {
                "operationId": "getBenefitCitation",
                "summary": "The citation of one benefit in BibTeX",
                "parameters": [
                    {
                        "name": "id",
                        "in": "path",
                        "required": True,
                        "description": "The number of the benefit.",
                        "schema": {"type": "string", "pattern": "^AIBD-\\d{4}$"},
                        "example": sample_id,
                    }
                ],
                "responses": {
                    "200": {
                        "description": "The citation.",
                        "content": {"application/x-bibtex": {}},
                    },
                    "404": {"description": "No benefit has this number."},
                },
            }
        },
    }
    for file in sorted(downloads, key=lambda f: f["name"]):
        address = file["contentUrl"]
        if not address.startswith(base + "/"):
            continue
        name = re.sub(r"[^A-Za-z0-9]+", " ", file["name"]).title().replace(" ", "")
        paths[address[len(base) :]] = {
            "get": {
                "operationId": f"get{name}",
                "summary": f"The file {file['name']}",
                "responses": {
                    "200": {
                        "description": "The file.",
                        "content": {file["encodingFormat"]: {}},
                    },
                },
            }
        }
    paths["/data/manifest.json"] = {
        "get": {
            "operationId": "getManifest",
            "summary": "The SHA-256 of every data file",
            "responses": {
                "200": {"description": "The list.", "content": {"application/json": {}}}
            },
        }
    }
    return {
        "openapi": "3.1.0",
        "info": {
            "title": site.name,
            "summary": "The database's files, for programs",
            "description": _texts()["abstract"],
            # OpenAPI requires a version of this description. It carries the date of the data.
            "version": built,
            "license": {"name": LICENSE_NAME, "identifier": LICENSE_SPDX},
            "contact": {"name": site.author, "url": urljoin(AUTHOR_URL, "contact/")},
        },
        "servers": [{"url": base}],
        "externalDocs": {
            "description": "What the fields mean",
            "url": f"{base}/fields.html",
        },
        "paths": paths,
    }


def write_site_descriptions(
    out: Path, site, downloads: list[dict], records, doi: str | None, built: str
) -> list[str]:
    """Write the descriptions at the database's own address. Returns the names written."""
    dates = sorted(r.date_observed.isoformat() for r in records)
    modified = max(r.updated for r in records).isoformat() if records else None
    first, last = (dates[0], dates[-1]) if dates else (None, None)
    _dump(out / "dcat.jsonld", dcat(site, downloads, doi, first, last, modified))
    written = ["dcat.jsonld"]
    if doi:
        formats = sorted({f["encodingFormat"] for f in downloads})
        record = datacite(
            site, doi, len(records), FIRST_PUBLISHED[:4], modified, formats
        )
        _dump(out / "datacite.json", record)
        (out / "datacite.xml").write_text(datacite_xml(record), encoding="utf-8")
        written += ["datacite.json", "datacite.xml"]
    if records:
        _dump(out / OPENAPI, openapi(site, downloads, records[0].id, built))
        written.append(OPENAPI)
    return written
