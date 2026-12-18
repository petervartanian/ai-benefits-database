import json
from pathlib import Path
from xml.etree import ElementTree as ET

from aibd.build import soundings
from aibd.data import load_site
from aibd.discovery import dataset_metadata, write_citation_files, write_sitemap
from aibd.models import Record
from tests.test_models import base


def test_timeline_omits_unplaced_dates_and_labels_publication_precision():
    event = Record.model_validate(base(date_basis="event", date_precision="month"))
    publication = event.model_copy(deep=True)
    publication.id = "AIBD-0002"
    publication.date_basis = "unassessed"
    publication.evidence[0].date = publication.date_observed
    accessed = event.model_copy(
        update={"id": "AIBD-0003", "date_basis": "source access"}
    )
    unmatched = event.model_copy(update={"id": "AIBD-0004", "date_basis": "unassessed"})
    chart = soundings([event, publication, accessed, unmatched])
    assert chart["dated_count"] == 2
    assert chart["undated_count"] == 2
    assert [mark["id"] for mark in chart["marks"]] == [event.id, publication.id]
    assert chart["marks"][0]["date"] == "January 2024"
    assert chart["marks"][1]["date"] == "January 1, 2024 (source published)"
    assert soundings([accessed])["undated_count"] == 1
    assert soundings([accessed])["marks"] == []


def test_discovery_points_to_real_formats_and_excludes_duplicate_pages(tmp_path):
    site = load_site(Path(__file__).resolve().parents[1] / "data/site.json")
    record = Record.model_validate(base())
    collection = {
        "slug": "viator",
        "name": "Viator",
        "subtitle": "Cross-border cases",
        "description": "Cases in different jurisdictions.",
    }
    metadata = dataset_metadata(site, [record], [collection], "Fructus", "fructus")
    # Without an archive there is nothing to download.
    assert "distribution" not in metadata["main"]
    assert "distribution" not in metadata["viator"]
    files = site.url + "data/"
    metadata = dataset_metadata(
        site,
        [record],
        [collection],
        "Fructus",
        "fructus",
        link=lambda name: files + name + (".gz" if name == "records.json" else ""),
    )
    # Every file lives on the site; a file above Cloudflare's limit goes out compressed.
    assert metadata["main"]["distribution"] == [
        {
            "@type": "DataDownload",
            "name": "records.csv",
            "encodingFormat": "text/csv",
            "contentUrl": files + "records.csv",
        },
        {
            "@type": "DataDownload",
            "name": "records.json.gz",
            "encodingFormat": "application/gzip",
            "contentUrl": files + "records.json.gz",
        },
    ]
    assert metadata["viator"]["distribution"] == metadata["main"]["distribution"]
    assert all(
        d["contentUrl"].startswith(site.url + "data/")
        for d in metadata["main"]["distribution"]
    )
    # The address carries the Mode's letter, never its slug.
    assert metadata["fructus"]["url"] == site.url + "benefits.html?m=K"
    assert "dateModified" not in metadata["fructus"]
    write_sitemap(tmp_path, site, [record], [collection], "fructus")
    urls = [
        node.text
        for node in ET.parse(tmp_path / "sitemap.xml").iter(
            "{http://www.sitemaps.org/schemas/sitemap/0.9}loc"
        )
    ]
    assert site.url + "benefit/AIBD-0001.html" in urls
    # A collection's old page only redirects to its Mode's view, so the sitemap leaves it out.
    assert site.url + "viator.html" not in urls
    assert not any("assessment" in url or "timeline.html" in url for url in urls)
    assert len(urls) == len(set(urls))


def test_croissant_references_point_at_fields_that_exist(tmp_path):
    # A table that points at a benefit names the key of the records table. A reference to
    # a field that the file does not declare makes the reference library reject the file.
    site = load_site(Path(__file__).resolve().parents[1] / "data/site.json")
    data = tmp_path / "data"
    data.mkdir()
    (data / "records.csv").write_text("id,title\nAIBD-0001,One\n", encoding="utf-8")
    (data / "ratings.csv").write_text("id,group,depth\nAIBD-0001,personal,2\n", encoding="utf-8")
    (data / "echoes.csv").write_text("id,setting\nAIBD-0001,Elsewhere\n", encoding="utf-8")
    (data / "measurements.csv").write_text("case_id,measure\nAIBD-0001,Speed\n", encoding="utf-8")
    write_citation_files(
        tmp_path,
        site,
        [Record.model_validate(base())],
        {"id": "2026-11-03-abc", "sha256": "0" * 64, "date": "2026-11-03"},
        {"concept_doi": "10.57967/hf/1"},
        lambda name: site.url + "data/" + name,
    )
    croissant = json.loads((tmp_path / "croissant.json").read_text(encoding="utf-8"))
    declared = {f["@id"] for table in croissant["recordSet"] for f in table["field"]}
    pointers = [
        f["references"]["field"]["@id"] if isinstance(f["references"].get("field"), dict) else f["references"]["field"]
        for table in croissant["recordSet"]
        for f in table["field"]
        if f.get("references")
    ]
    assert len(pointers) == 3
    assert set(pointers) == {"records/id"} and set(pointers) <= declared


def test_croissant_names_every_archived_file_and_table(tmp_path):
    site = load_site(Path(__file__).resolve().parents[1] / "data/site.json")
    record = Record.model_validate(base())
    data = tmp_path / "data"
    data.mkdir()
    (data / "records.csv").write_text(
        "id,date_observed,sources,title\nAIBD-0001,2024-01-01,2,One\n", encoding="utf-8"
    )
    (data / "records.json").write_text("[]\n", encoding="utf-8")
    # Worklists and the monetary collection's earlier name stay out of the archive.
    for name in ("coverage.csv", "fructus-candidates.csv", "pecunia.csv"):
        (data / name).write_text("id\n", encoding="utf-8")
    edition = {
        "id": "2026-11-03-abc",
        "sha256": "0" * 64,
        "doi": "10.5281/zenodo.123",
        "date": "2026-11-03",
    }
    files = site.url + "data/"
    write_citation_files(
        tmp_path,
        site,
        [record],
        edition,
        {"concept_doi": "10.5281/zenodo.122"},
        lambda name: files + name,
    )
    croissant = json.loads((tmp_path / "croissant.json").read_text(encoding="utf-8"))
    assert [f["name"] for f in croissant["distribution"]] == [
        "records.csv",
        "records.json",
    ]
    assert croissant["distribution"][0]["contentUrl"] == files + "records.csv"
    fields = {f["name"]: f["dataType"] for f in croissant["recordSet"][0]["field"]}
    assert fields == {
        "id": "sc:Text",
        "date_observed": "sc:Date",
        "sources": "sc:Integer",
        "title": "sc:Text",
    }
    # An edition is named by its date and checksum, never by a version number.
    assert "version" not in croissant
    assert {
        "@type": "sc:PropertyValue",
        "propertyID": "edition",
        "name": "Edition",
        "value": edition["id"],
    } in croissant["identifier"]
    assert croissant["sameAs"] == "https://doi.org/10.5281/zenodo.122"
    assert croissant["rai:dataLimitations"].startswith(
        "A count of benefits is not a count of people."
    )


def test_large_files_go_out_compressed_beside_one_zip(tmp_path, monkeypatch):
    import gzip
    import zipfile

    from aibd import discovery

    data = tmp_path / "data"
    data.mkdir()
    (data / "records.json").write_text("[" + "1," * 100 + "1]\n", encoding="utf-8")
    (data / "records.csv").write_text("id\nAIBD-0001\n", encoding="utf-8")
    (data / "coverage.csv").write_text("id\n", encoding="utf-8")
    monkeypatch.setattr(discovery, "SITE_FILE_LIMIT", 100)
    compressed = discovery.write_site_downloads(tmp_path, {"manifest": {"id": "x"}})
    assert compressed == {"records.json"}
    assert (
        gzip.decompress((data / "records.json.gz").read_bytes())
        == (data / "records.json").read_bytes()
    )
    with zipfile.ZipFile(data / discovery.ARCHIVE_ZIP) as bundle:
        assert sorted(bundle.namelist()) == [
            "manifest.json",
            "records.csv",
            "records.json",
        ]
    # Two builds of the same edition write the same bytes.
    first = (data / discovery.ARCHIVE_ZIP).read_bytes()
    discovery.write_site_downloads(tmp_path, {"manifest": {"id": "x"}})
    assert (data / discovery.ARCHIVE_ZIP).read_bytes() == first


def test_signposting_and_markup_describe_every_published_file(tmp_path, monkeypatch):
    from aibd import discovery

    site = load_site(Path(__file__).resolve().parents[1] / "data/site.json")
    record = Record.model_validate(base())
    data = tmp_path / "data"
    data.mkdir()
    (data / "records.json").write_text("[" + "1," * 100 + "1]\n", encoding="utf-8")
    (data / "records.csv").write_text("id\nAIBD-0001\n", encoding="utf-8")
    (data / "viator.csv").write_text("id\nAIBD-0001\n", encoding="utf-8")
    monkeypatch.setattr(discovery, "SITE_FILE_LIMIT", 100)
    compressed = discovery.write_site_downloads(tmp_path, {"manifest": {"id": "x"}})
    files = site.url + "data/"
    link = lambda name: files + name + (".gz" if name in compressed else "")
    downloads = discovery.site_downloads(tmp_path, link)
    names = [d["name"] for d in downloads]
    assert names == [
        "records.csv",
        "records.json.gz",
        "viator.csv",
        "aibd.sqlite",
        "aibd-data.zip",
    ]
    collection = {
        "slug": "viator",
        "name": "Viator",
        "subtitle": "Cross-border cases",
        "description": "Cases in different jurisdictions.",
    }
    metadata = dataset_metadata(
        site,
        [record],
        [collection],
        "Fructus",
        "fructus",
        link=link,
        downloads=downloads,
    )
    main = metadata["main"]
    assert [d["name"] for d in main["distribution"]] == names
    assert all(d["contentSize"].endswith(" B") for d in main["distribution"])
    # A collection offers its own table, and claims none of the database's places.
    assert [d["name"] for d in metadata["viator"]["distribution"]] == ["viator.csv"]
    assert "distribution" not in metadata["fructus"]
    assert "spatialCoverage" not in metadata["viator"]
    # Google needs a Dataset given as a value to carry its required properties.
    assert metadata["viator"]["isPartOf"]["@id"] == main["@id"]
    assert metadata["viator"]["isPartOf"]["description"] == main["description"]
    part = next(p for p in main["hasPart"] if p["@id"] == metadata["viator"]["@id"])
    assert {"@type", "name", "description", "url"} <= set(part)
    assert main["publisher"] == main["creator"]

    links = discovery.landing_links(site, downloads)
    rels = [link["rel"] for link in links]
    assert rels.count("cite-as") == 1 and rels.count("item") == len(downloads)
    assert {"rel": "type", "href": "https://schema.org/AboutPage"} in links
    assert {
        "rel": "license",
        "href": "https://spdx.org/licenses/CC-BY-4.0",
    } in links
    discovery.write_linkset(tmp_path, site, links)
    linkset = json.loads((tmp_path / "linkset.json").read_text(encoding="utf-8"))[
        "linkset"
    ]
    landing = linkset[0]
    assert landing["anchor"] == site.url and "linkset" not in landing
    assert landing["describedby"][0]["profile"] == "http://mlcommons.org/croissant/1.1"
    back = {"href": site.url, "type": "text/html"}
    anchors = {entry["anchor"]: entry for entry in linkset[1:]}
    assert all(anchors[d["contentUrl"]]["collection"] == [back] for d in downloads)
    assert anchors[site.url + "croissant.json"]["describes"] == [back]

    page = site.url + "benefit/AIBD-0001.html"
    assert {"rel": "cite-as", "href": "https://w3id.org/aibd/AIBD-0001"} in discovery.record_links(site, record)
    markup = discovery.record_metadata(site, record, "A headline")
    assert markup["url"] == page and markup["name"] == "A headline"
    assert markup["isPartOf"]["@id"] == main["@id"]

    discovery.write_llms(tmp_path, site, downloads)
    llms = (tmp_path / "llms.txt").read_text(encoding="utf-8")
    assert llms.startswith(f"# {site.name}\n\n> ")
    assert f"- [Every file at once]({files}aibd-data.zip)" in llms
    assert f"({files}records.json.gz)" in llms


def test_sqlite_holds_every_table_with_its_types(tmp_path):
    import sqlite3

    from aibd import discovery

    data = tmp_path / "data"
    data.mkdir()
    (data / "records.csv").write_text(
        "id,date_observed,sources,score,flag,note\n"
        "AIBD-0001,2024-01-01,2,0.5,true,One\n"
        "AIBD-0002,2024-02-01,,1.5,false,\n",
        encoding="utf-8",
    )
    (data / "fructus.csv").write_text("id,amount\nF-1,12\n", encoding="utf-8")
    (data / "coverage.csv").write_text("id\n", encoding="utf-8")
    discovery.write_site_downloads(tmp_path, {})
    database = data / discovery.SQLITE_FILE
    with sqlite3.connect(database) as connection:
        tables = [
            name
            for (name,) in connection.execute(
                "select name from sqlite_master where type = 'table' order by name"
            )
        ]
        assert tables == ["fructus", "records"]
        assert connection.execute("select * from records order by id").fetchall() == [
            ("AIBD-0001", "2024-01-01", 2, 0.5, 1, "One"),
            ("AIBD-0002", "2024-02-01", None, 1.5, 0, None),
        ]
        assert connection.execute("select amount from fructus").fetchone() == (12,)
    # The same tables give the same bytes.
    first = database.read_bytes()
    discovery.write_site_downloads(tmp_path, {})
    assert database.read_bytes() == first


def test_croissant_gives_every_responsible_ai_field(tmp_path):
    site = load_site(Path(__file__).resolve().parents[1] / "data/site.json")
    records = []
    for number, (country, sector) in enumerate(
        [
            ("United States", "Health"),
            ("United Kingdom", "Health"),
            ("India", "Energy"),
        ],
        start=1,
    ):
        record = Record.model_validate(base(location=country))
        record.id = f"AIBD-{number:04d}"
        records.append(record)
    data = tmp_path / "data"
    data.mkdir()
    (data / "records.csv").write_text(
        "id,confidence,sector\n"
        "AIBD-0001,claimed,Health\nAIBD-0002,found,Health\nAIBD-0003,claimed,Energy\n",
        encoding="utf-8",
    )
    write_citation_files(tmp_path, site, records, {}, {}, lambda name: name)
    croissant = json.loads((tmp_path / "croissant.json").read_text(encoding="utf-8"))
    for key in (
        "rai:dataBiases",
        "rai:dataLimitations",
        "rai:dataSocialImpact",
        "rai:dataUseCases",
        "rai:personalSensitiveInformation",
        "prov:wasDerivedFrom",
        "prov:wasGeneratedBy",
    ):
        assert croissant[key], key
    assert croissant["rai:hasSyntheticData"] is False
    biases = croissant["rai:dataBiases"]
    assert "Of the 3 benefits, 2 are supported only by their own parties." in biases
    assert "Health is the largest sector, with 2 benefits." in biases
    assert croissant["prov:wasGeneratedBy"]["@type"] == "prov:Activity"
    assert croissant["@context"]["prov"] == "http://www.w3.org/ns/prov#"


def test_linked_data_gives_each_benefit_an_address_and_links_places(tmp_path):
    from aibd import discovery

    site = load_site(Path(__file__).resolve().parents[1] / "data/site.json")
    record = Record.model_validate(base(location="Kenya"))
    (tmp_path / "data").mkdir()
    target = discovery.write_linked_data(
        tmp_path, site, [record], lambda r: "A headline"
    )
    document = json.loads(target.read_text(encoding="utf-8"))
    benefit = document["hasPart"][0]
    assert benefit["@id"] == site.url + "benefit/AIBD-0001.html#benefit"
    assert benefit["isPartOf"] == {"@id": site.url + "#dataset"}
    assert benefit["name"] == "A headline"
    assert benefit["citation"] and all(c["name"] for c in benefit["citation"])
    places = {p["name"]: p.get("sameAs") for p in benefit.get("spatialCoverage", [])}
    if "Kenya" in places:
        assert places["Kenya"] == "http://www.wikidata.org/entity/Q114"
    assert discovery.place("China")["sameAs"] == "http://www.wikidata.org/entity/Q148"


def test_metadata_jsonld_carries_dcat_terms_for_content_negotiation(tmp_path):
    from aibd import discovery

    site = load_site(Path(__file__).resolve().parents[1] / "data/site.json")
    record = Record.model_validate(base(location="Kenya"))
    main = dataset_metadata(
        site,
        [record],
        [],
        "Fructus",
        "fructus",
        downloads=[
            {
                "name": "records.csv",
                "contentUrl": site.url + "data/records.csv",
                "encodingFormat": "text/csv",
                "contentSize": "10 B",
            }
        ],
        based_on="https://www.scsp.ai/reports/hcai/",
    )["main"]
    assert main["isBasedOn"] == "https://www.scsp.ai/reports/hcai/"
    discovery.write_metadata_jsonld(tmp_path, main)
    doc = json.loads((tmp_path / "metadata.jsonld").read_text(encoding="utf-8"))
    assert doc["@type"] == ["Dataset", "dcat:Dataset"]
    assert doc["dct:title"] == site.name
    assert doc["distribution"][0]["dcat:downloadURL"] == {
        "@id": site.url + "data/records.csv"
    }
    assert doc["distribution"][0]["dcat:mediaType"]["@id"].endswith("/text/csv")
    markup = discovery.record_metadata(site, record, "A headline", ["Health"])
    assert markup["isAccessibleForFree"] is True and markup["keywords"] == ["Health"]
    assert markup["license"]["sameAs"] == "https://spdx.org/licenses/CC-BY-4.0"
