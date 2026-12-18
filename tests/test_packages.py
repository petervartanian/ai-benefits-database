import json
from pathlib import Path
from xml.etree import ElementTree as ET

from aibd.data import load_site
from aibd.discovery import landing_links, site_downloads
from aibd.models import Record
from aibd.packages import (
    BUNDLE,
    data_files,
    describe_tables,
    write_bundle_descriptions,
    write_site_descriptions,
)
from tests.test_models import base

ROOT = Path(__file__).resolve().parents[1]
DOI = "10.57967/hf/1"


def _folder(tmp_path: Path) -> Path:
    data = tmp_path / "data"
    data.mkdir()
    (data / "records.csv").write_text(
        "id,date_observed,sources,title\nAIBD-0001,2024-01-01,2,One\nAIBD-0002,2024-02-01,1,Two\n",
        encoding="utf-8",
    )
    (data / "ratings.csv").write_text(
        "id,group,depth\nAIBD-0001,personal,2\nAIBD-0001,social,\nAIBD-0002,personal,3\n",
        encoding="utf-8",
    )
    (data / "fructus.csv").write_text(
        'id,case_id,sources\nmoney-1,AIBD-0002,"[{""url"":""https://example.org""}]"\n',
        encoding="utf-8",
    )
    (data / "for-court-use.csv").write_text(
        "id,for whom\nAIBD-0001,Litigants\n", encoding="utf-8"
    )
    (data / "records.json").write_text("[]\n", encoding="utf-8")
    (data / "schema.json").write_text(
        json.dumps(
            {"properties": {"title": {"description": "The benefit in one line."}}}
        ),
        encoding="utf-8",
    )
    return tmp_path


def test_tables_get_types_keys_and_links_from_their_own_rows(tmp_path):
    tables = {t["name"]: t for t in describe_tables(_folder(tmp_path))}
    assert (
        tables["records"]["key"] == "id" and not tables["records"]["points_at_benefit"]
    )
    # A benefit has several ratings, so the number is a link there and not a key.
    assert tables["ratings"]["key"] is None and tables["ratings"][
        "points_at_benefit"
    ] == ["id"]
    # The table of money has its own key and points at a benefit through case_id.
    assert tables["fructus"]["key"] == "id" and tables["fructus"][
        "points_at_benefit"
    ] == ["case_id"]
    types = {c["name"]: c["type"] for c in tables["records"]["columns"]}
    assert types == {
        "id": "string",
        "date_observed": "date",
        "sources": "integer",
        "title": "string",
    }
    # The same column name holds a list in another table, and is typed by what it holds.
    assert {c["name"]: c["type"] for c in tables["fructus"]["columns"]}[
        "sources"
    ] == "string"


def test_the_folder_describes_itself_in_three_formats(tmp_path):
    out = _folder(tmp_path)
    site = load_site(ROOT / "data/site.json")
    written = write_bundle_descriptions(out, site, DOI, "2026-11-10")
    assert [p.name for p in written] == list(BUNDLE)
    # The descriptions are files of the data, and they do not describe themselves.
    assert not {p.name for p in data_files(out)} & set(BUNDLE)
    # A lookup that only the site serves is in no edition, so no description names it.
    (out / "data" / "flags.json").write_text("{}", encoding="utf-8")
    assert "flags.json" not in {p.name for p in data_files(out)}
    (out / "data" / "flags.json").unlink()

    package = json.loads((out / "data/datapackage.json").read_text(encoding="utf-8"))
    resources = {r["name"]: r for r in package["resources"]}
    assert (
        package["id"] == f"https://doi.org/{DOI}"
        and package["licenses"][0]["name"] == "CC-BY-4.0"
    )
    assert resources["records"]["schema"]["primaryKey"] == ["id"]
    assert resources["ratings"]["schema"]["foreignKeys"] == [
        {"fields": ["id"], "reference": {"resource": "records", "fields": ["id"]}}
    ]
    assert (
        resources["records"]["hash"].startswith("sha256:")
        and resources["records"]["bytes"] > 0
    )
    described = {
        f["name"]: f.get("description")
        for f in resources["records"]["schema"]["fields"]
    }
    assert described["title"] == "The benefit in one line."
    # A plain JSON file is named as JSON, so that no reader takes schema.json for a descriptor.
    assert (
        resources["schema-json"]["type"] == "json"
        and "schema" not in resources["schema-json"]
    )

    csvw = json.loads((out / "data/csv-metadata.json").read_text(encoding="utf-8"))
    tables = {t["url"]: t["tableSchema"] for t in csvw["tables"]}
    assert tables["records.csv"]["primaryKey"] == "id"
    assert tables["records.csv"]["aboutUrl"] == "https://w3id.org/aibd/{id}"
    assert tables["fructus.csv"]["foreignKeys"][0]["reference"] == {
        "resource": "records.csv",
        "columnReference": "id",
    }
    # A header with a space keeps its words as the title and gets a name without the space.
    column = tables["for-court-use.csv"]["columns"][1]
    assert (column["name"], column["titles"]) == ("for_whom", "for whom")

    crate = json.loads(
        (out / "data/ro-crate-metadata.json").read_text(encoding="utf-8")
    )
    graph = {node["@id"]: node for node in crate["@graph"]}
    root = graph["./"]
    assert graph["ro-crate-metadata.json"]["about"] == {"@id": "./"}
    assert root["identifier"] == f"https://doi.org/{DOI}" and root["datePublished"]
    parts = {part["@id"] for part in root["hasPart"]}
    assert {
        "records.csv",
        "records.json",
        "datapackage.json",
        "csv-metadata.json",
        "manifest.json",
    } <= parts
    assert all(part in graph for part in parts)
    assert graph["records.csv"]["sha256"] and "sha256" not in graph["manifest.json"]
    assert graph[root["license"]["@id"]]["identifier"] == "CC-BY-4.0"
    assert graph[root["publisher"]["@id"]]["@type"] == "Organization"


def test_the_site_describes_the_database_for_catalogs_the_doi_and_programs(tmp_path):
    out = _folder(tmp_path)
    site = load_site(ROOT / "data/site.json")
    write_bundle_descriptions(out, site, DOI)
    records = [Record.model_validate(base())]
    downloads = site_downloads(out, lambda name: site.url + "data/" + name)
    written = write_site_descriptions(out, site, downloads, records, DOI, "2026-11-10")
    assert written == ["dcat.jsonld", "datacite.json", "datacite.xml", "openapi.json"]

    dcat = json.loads((out / "dcat.jsonld").read_text(encoding="utf-8"))
    assert (
        dcat["@type"] == "dcat:Dataset"
        and dcat["dct:identifier"] == f"https://doi.org/{DOI}"
    )
    assert len(dcat["dcat:distribution"]) == len(downloads)
    assert all(
        d["dcat:downloadURL"]["@id"].startswith(site.url)
        for d in dcat["dcat:distribution"]
    )

    record = json.loads((out / "datacite.json").read_text(encoding="utf-8"))
    assert record["doi"] == DOI and record["types"]["resourceTypeGeneral"] == "Dataset"
    assert (
        record["creators"][0]["nameIdentifiers"][0]["nameIdentifierScheme"] == "ORCID"
    )
    assert record["rightsList"][0]["rightsIdentifier"] == "cc-by-4.0"
    # The schema asks for no version, and the database gives none.
    assert "version" not in record
    xml = ET.parse(out / "datacite.xml").getroot()
    ns = {"d": "http://datacite.org/schema/kernel-4"}
    assert xml.findtext("d:identifier", namespaces=ns) == DOI
    assert xml.findtext("d:titles/d:title", namespaces=ns) == site.name

    api = json.loads((out / "openapi.json").read_text(encoding="utf-8"))
    assert api["openapi"].startswith("3.1") and api["servers"] == [
        {"url": site.url.rstrip("/")}
    ]
    assert "/benefit/{id}.json" in api["paths"] and "/data/records.csv" in api["paths"]
    operations = [
        op["operationId"] for path in api["paths"].values() for op in path.values()
    ]
    assert len(operations) == len(set(operations))

    links = landing_links(site, downloads, DOI)
    described = {link["href"]: link for link in links if link["rel"] == "describedby"}
    for name in (
        "data/datapackage.json",
        "data/csv-metadata.json",
        "data/ro-crate-metadata.json",
        "dcat.jsonld",
        "datacite.json",
        "datacite.xml",
    ):
        assert site.url + name in described
    # A description of the data is not offered as an item of the data.
    assert not any(
        link["rel"] == "item" and link["href"].endswith(BUNDLE) for link in links
    )
    assert [link["href"] for link in links if link["rel"] == "service-desc"] == [
        site.url + "openapi.json"
    ]


def test_the_terms_have_addresses_and_only_approved_definitions():
    from aibd.build import CATEGORIES, GROUP_WORDS
    from aibd.field_views import BENEFIT_STATUSES
    from aibd.vocabulary import BASE, vocabulary

    site = load_site(ROOT / "data/site.json")
    graph = vocabulary(site, CATEGORIES, BENEFIT_STATUSES, GROUP_WORDS)["@graph"]
    ids = [node["@id"] for node in graph]
    assert len(ids) == len(set(ids)) and all(i.startswith(BASE + "#") for i in ids)
    concepts = {
        n["@id"].split("#")[1]: n for n in graph if n["@type"] == "skos:Concept"
    }
    # The word "reported" is a grade and a status, and each has its own address.
    assert {"grade-reported", "status-reported"} <= set(concepts)
    texts = json.loads((ROOT / "data/archive-texts.json").read_text(encoding="utf-8"))
    approved = set(texts["characteristic"]) | {
        definition for _, _, definition, _ in CATEGORIES
    }
    defined = [n["skos:definition"]["@value"] for n in graph if "skos:definition" in n]
    assert defined and set(defined) <= approved
    assert concepts["grade-found"]["skos:definition"]["@value"].startswith(
        "The grade “found” means"
    )
    assert len([c for c in concepts if c.startswith("benefit-")]) == len(CATEGORIES)
