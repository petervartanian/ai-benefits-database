from aibd import profile_store
from copy import deepcopy
import datetime as dt
import hashlib
import json
from pathlib import Path
import zipfile

import pytest

from aibd.build import atlas_legend, compare_fields, facets, places_of
from aibd.data import load_site, load_taxonomy
from aibd.export import _dump, compact_generated_json
from aibd.geography import countries_of, country_values
from aibd.models import Record
from aibd.releases import (
    bind_public_versions,
    current_edition,
    load_editions,
    public_case_fingerprint,
    record_citation,
    write_package,
    write_release_index,
)
from aibd.requirements import (
    FieldDisplay,
    INTERNAL_KEYS,
    Resolution,
    load_requirement_catalog,
    migrate_snapshot,
)
from aibd import releases
from tests.test_models import base

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def cases():
    raw = json.loads((ROOT / "data/records.json").read_text())
    return {item["id"]: Record.model_validate(item) for item in raw}


@pytest.fixture
def sample():
    record = Record.model_validate(base())
    catalog = load_requirement_catalog(ROOT / "data/requirements.json")
    bundle, _ = migrate_snapshot([record.model_dump(mode="json")], catalog)
    return record, bundle.profiles[0]


def test_multicountry_case_matches_every_jurisdiction(cases):
    assert countries_of(cases["AIBD-0191"]) == ["Kenya", "Tanzania"]
    assert countries_of(cases["AIBD-0349"]) == [
        "Turkey",
        "Greece",
        "Romania",
        "Bulgaria",
    ]
    taxonomy = load_taxonomy(ROOT / "data/taxonomy.json")
    values = next(
        f for f in facets([cases["AIBD-0191"]], taxonomy) if f["key"] == "country"
    )["values"]
    assert {v["value"]: v["count"] for v in values} == {"Kenya": 1, "Tanzania": 1}
    assert set(compare_fields(cases["AIBD-0191"])["countries"]) == {"Kenya", "Tanzania"}


def test_reviewed_trial_jurisdictions_take_precedence(cases):
    profiles = profile_store.read_bundle(ROOT / "data/profiles.json")["profiles"]
    profile = next(p for p in profiles if p["case_id"] == "AIBD-0042")
    countries = countries_of(cases["AIBD-0042"], profile)
    assert len(countries) == 14
    assert {"Argentina", "India", "United Kingdom", "United States"} <= set(countries)
    empty = deepcopy(profile)
    empty["fields"]["places[]"]["value"]["data"]["case_jurisdictions"] = []
    assert country_values(cases["AIBD-0042"], empty) == ["Unstated"]


@pytest.mark.parametrize(
    ("location", "expected"),
    [
        ("New South Wales, Australia", ["Australia"]),
        ("Benin City, Nigeria", ["Nigeria"]),
        ("Georgia, United States", ["United States"]),
        ("Gulf of Mexico", []),
        ("Location not stated; authors affiliated in Japan", []),
    ],
)
def test_geographic_names_do_not_create_spurious_countries(sample, location, expected):
    record, _ = sample
    assert countries_of(record.model_copy(update={"location": location})) == expected


def test_map_points_and_case_counts_share_the_same_jurisdictions(cases):
    for case_id in ["AIBD-0191", "AIBD-0349"]:
        record = cases[case_id]
        assert {point["country"] for point in places_of(record)} == set(
            countries_of(record)
        )
        assert atlas_legend([record])["stated"] == 1


def test_profile_only_inference_changes_public_version(sample):
    record, profile = sample
    original = public_case_fingerprint(record, profile)
    changed = profile.model_copy(deep=True)
    changed.fields["systems[].model_name"].display = FieldDisplay(
        answer="A documented candidate model.",
        inferred=True,
        editor_note="The system description supports this identification.",
    )
    assert public_case_fingerprint(record, changed) != original
    assert changed.source_fingerprint == profile.source_fingerprint
    bound = bind_public_versions({record.id: changed}, [record])[record.id]
    assert bound.fields["version"].value.identifiers == [
        public_case_fingerprint(record, bound)
    ]
    again = bind_public_versions({record.id: bound}, [record])[record.id]
    assert public_case_fingerprint(record, again) == public_case_fingerprint(
        record, bound
    )
    assert (
        bound.fields["systems[].model_name"].review_state
        == changed.fields["systems[].model_name"].review_state
    )
    assert (
        bound.fields["version"].review_state == profile.fields["version"].review_state
    )


def test_internal_status_does_not_change_public_version(sample):
    record, profile = sample
    changed = profile.model_copy(deep=True)
    changed.curation_complete = not changed.curation_complete
    assert public_case_fingerprint(record, changed) == public_case_fingerprint(
        record, profile
    )


def test_rendered_answer_changes_only_the_affected_case_version(sample, monkeypatch):
    record, profile = sample
    other = record.model_copy(update={"id": "AIBD-9999"})
    original = public_case_fingerprint(record, profile)
    other_original = public_case_fingerprint(other, profile)
    render = releases.profile_groups

    def adjusted(catalog, public, case):
        groups = render(catalog, public, case)
        if case["id"] == record.id:
            groups[0]["fields"][0]["answer"] += " A supported clarification."
        return groups

    monkeypatch.setattr(releases, "profile_groups", adjusted)
    assert public_case_fingerprint(record, profile) != original
    assert public_case_fingerprint(other, profile) == other_original


def test_archive_payload_excludes_private_and_withheld_content(sample):
    record, profile = sample
    private = profile.model_copy(deep=True)
    hidden = Resolution.model_validate(
        {
            "state": "withheld",
            "value": {"kind": "text", "text": "SECRET_PAYLOAD"},
            "reason": "SECRET_REASON",
            "provenance": {"kind": "curatorial", "basis": "SECRET_BASIS"},
            "review_state": "reviewed",
            "coverage": "complete",
        }
    )
    for key in INTERNAL_KEYS | {"systems[].model_name"}:
        private.fields[key] = hidden.model_copy(deep=True)
    payload = _dump(record, private)
    text = json.dumps(payload)
    assert "SECRET_" not in text
    assert not (set(payload["profile"]["fields"]) & INTERNAL_KEYS)
    assert payload["profile"]["fields"]["systems[].model_name"] == {"state": "withheld"}


NO_EDITIONS = {
    "concept_doi": None,
    "editions": [],
    "superseded": [],
    "case_versions": {},
}


def _edition_site(tmp_path, record, profiles):
    payload = _dump(record, profiles[record.id])
    (tmp_path / "data").mkdir()
    (tmp_path / "benefit").mkdir()
    (tmp_path / "fonts").mkdir()
    (tmp_path / "benefit" / f"{record.id}.html").write_text(
        '<html><head><link href="../style.css?v=1"></head><body>Original answer'
        f'<a href="{record.id}.json">Data</a><a href="../logos/x.png">Logo</a></body></html>'
    )
    (tmp_path / "benefit" / f"{record.id}.json").write_text(json.dumps(payload))
    (tmp_path / "benefit" / f"{record.id}.assessment.html").write_text("<html></html>")
    (tmp_path / "benefit" / f"{record.id}.bib").write_text("@misc{x}")
    # A page left behind by a removed case must stay out of the deposit.
    (tmp_path / "benefit" / "AIBD-9999.html").write_text("<html>Removed</html>")
    (tmp_path / "logos").mkdir()
    (tmp_path / "logos" / "x.png").write_bytes(b"logo")
    (tmp_path / "style.css").write_text('@font-face{src:url("fonts/Serif.woff2")}')
    (tmp_path / "fonts" / "Serif.woff2").write_bytes(b"font")
    (tmp_path / "fonts" / "OFL-Serif.txt").write_text("SIL Open Font License")
    (tmp_path / "data/records.json").write_text(json.dumps([payload]))
    (tmp_path / "data/records.csv").write_text("id,title\n" + record.id + ",Example\n")
    compact_generated_json(tmp_path)
    return payload


def test_edition_package_archives_complete_exports_and_record_pages(tmp_path, sample):
    record, profile = sample
    site = load_site(ROOT / "data/site.json")
    profiles = bind_public_versions({record.id: profile}, [record])
    payload = _edition_site(tmp_path, record, profiles)
    edition = current_edition(
        [record], profiles, tmp_path, site, dt.date(2026, 10, 28), NO_EDITIONS
    )
    assert edition["id"] == "2026-10-28-" + edition["sha256"][:12]
    assert not edition["deposited"] and edition["doi"] is None
    version = public_case_fingerprint(record, profiles[record.id])
    assert edition["manifest"]["case_versions"] == {record.id: version}
    files = write_package(tmp_path, tmp_path / "package", edition)
    assert [path.name for path in files] == [
        "manifest.json",
        f"aibd-{edition['id']}-site-1-of-1.zip",
    ]
    manifest = json.loads(files[0].read_text())
    assert manifest["sha256"] == edition["sha256"]
    with zipfile.ZipFile(files[1]) as archive:
        names = set(archive.namelist())
        assert {
            f"benefit/{record.id}.html",
            f"benefit/{record.id}.json",
            "style.css",
            "fonts/Serif.woff2",
            "data/records.json",
        } <= names
        # Third-party marks stay with the website.
        assert not any(name.startswith("logos/") for name in names)
        assert len(names) <= 1000
        assert {info.date_time for info in archive.infolist()} == {
            (1980, 1, 1, 0, 0, 0)
        }
        assert {info.create_system for info in archive.infolist()} == {3}
        assert (
            json.loads(archive.read("data/records.json"))[0]["profile"]
            == payload["profile"]
        )
        assert (
            manifest["files"]["records.json"]
            == hashlib.sha256(archive.read("data/records.json")).hexdigest()
        )
    before = [path.read_bytes() for path in files]
    again = write_package(tmp_path, tmp_path / "package", edition)
    assert [path.read_bytes() for path in again] == before
    citation = record_citation(record, profiles[record.id], site, edition)
    assert citation["version_url"] == citation["canonical_url"]
    assert citation["text"].endswith(citation["persistent_url"])
    assert "Edition" not in citation["bibtex"] and "Version" not in citation["bibtex"]
    assert "doi =" not in citation["bibtex"]


def test_edition_not_yet_deposited_is_cited_by_the_one_doi(tmp_path, sample):
    # The database keeps one DOI for every edition, so an edition whose files have not
    # reached the archive yet still cites it, and still says that it is not deposited.
    from aibd.discovery import bibtex

    record, profile = sample
    site = load_site(ROOT / "data/site.json")
    profiles = bind_public_versions({record.id: profile}, [record])
    _edition_site(tmp_path, record, profiles)
    editions = {**NO_EDITIONS, "concept_doi": "10.57967/hf/1"}
    edition = current_edition(
        [record], profiles, tmp_path, site, dt.date(2026, 11, 6), editions
    )
    assert not edition["deposited"] and edition["doi"] is None
    assert edition["cite_doi"] == "10.57967/hf/1"
    assert "doi = {10.57967/hf/1}" in bibtex(site, edition)
    # Only a deposited edition can be fetched again, so only a deposited edition is named.
    assert "Edition" not in bibtex(site, edition)
    assert f"note = {{Edition {edition['id']}}}" in bibtex(site, {**edition, "deposited": True})


def test_deposited_edition_keeps_its_identifier_and_is_cited_by_doi(tmp_path, sample):
    record, profile = sample
    site = load_site(ROOT / "data/site.json")
    profiles = bind_public_versions({record.id: profile}, [record])
    _edition_site(tmp_path, record, profiles)
    first = current_edition(
        [record], profiles, tmp_path, site, dt.date(2026, 10, 28), NO_EDITIONS
    )
    deposited = {
        **NO_EDITIONS,
        "concept_doi": "10.5281/zenodo.100",
        "editions": [
            {
                "id": first["id"],
                "date": "2026-10-28",
                "sha256": first["sha256"],
                "cases": 1,
                "doi": "10.5281/zenodo.101",
                "record_url": "https://zenodo.org/records/101",
            }
        ],
    }
    later = current_edition(
        [record], profiles, tmp_path, site, dt.date(2026, 11, 2), deposited
    )
    assert (later["id"], later["date"], later["deposited"]) == (
        first["id"],
        "2026-10-28",
        True,
    )
    assert later["manifest"]["doi"] == "10.5281/zenodo.101"
    assert later["manifest"]["concept_doi"] == "10.5281/zenodo.100"
    citation = record_citation(record, profiles[record.id], site, later)
    assert citation["version_url"] == "https://doi.org/10.5281/zenodo.101"
    # The record's own address comes first; the archive follows it.
    assert citation["text"].endswith(
        f"{citation['persistent_url']} (archived at https://doi.org/10.5281/zenodo.101)"
    )
    assert "doi =" not in citation["bibtex"]
    assert "archived at https://doi.org/10.5281/zenodo.101" in citation["bibtex"]
    assert f"url = {{{citation['persistent_url']}}}" in citation["bibtex"]
    listed = write_release_index(tmp_path, deposited, later)
    assert [(entry["status"], entry["current"]) for entry in listed] == [
        ("deposited", True)
    ]
    assert "files" not in listed[0]
    registered = {
        **deposited,
        "editions": [{**deposited["editions"][0], "doi": None}],
    }
    unarchived = current_edition(
        [record], profiles, tmp_path, site, dt.date(2026, 11, 2), registered
    )
    rows = write_release_index(tmp_path, registered, unarchived)
    assert [(row["status"], row["current"]) for row in rows] == [
        ("not yet deposited", True)
    ]
    index = json.loads((tmp_path / "releases/index.json").read_text())
    assert index["concept_doi"] == "10.5281/zenodo.100"
    pending = write_release_index(tmp_path, NO_EDITIONS, first)
    assert [entry["status"] for entry in pending] == ["not yet deposited"]


def test_compaction_changes_only_current_export_whitespace(tmp_path):
    payload = {
        "answer": "Text with  spaces, a newline\nand café.",
        "numbers": [1, 1.5, True, None],
    }
    current = tmp_path / "data/records.json"
    history = tmp_path / "versions/old.json"
    current.parent.mkdir()
    history.parent.mkdir()
    original = (json.dumps(payload, indent=2) + "\n").encode()
    current.write_bytes(original)
    history.write_bytes(original)
    compact_generated_json(tmp_path)
    assert json.loads(current.read_bytes()) == payload
    assert current.stat().st_size < len(original)
    assert history.read_bytes() == original
    compacted = current.read_bytes()
    compact_generated_json(tmp_path)
    assert current.read_bytes() == compacted


def test_new_immutable_json_is_compact_and_preserves_json_types(tmp_path):
    path = tmp_path / "new.json"
    releases._immutable_json(path, {"number": 1, "label": "A case"})
    assert path.read_bytes() == b'{"label":"A case","number":1}\n'
    with pytest.raises(ValueError, match="Immutable published artifact"):
        releases._immutable_json(path, {"number": True, "label": "A case"})


def test_editions_of_one_date_list_the_latest_registered_first(tmp_path):
    first = {
        "id": "2026-10-29-93a3a967f7f6",
        "date": "2026-10-29",
        "sha256": "93a3",
        "cases": 1,
        "doi": "10.5281/zenodo.1",
        "record_url": "https://zenodo.org/records/1",
    }
    second = {
        "id": "2026-10-29-888d484ad8d7",
        "date": "2026-10-29",
        "sha256": "888d",
        "cases": 1,
        "doi": "10.5281/zenodo.2",
        "record_url": "https://zenodo.org/records/2",
    }
    old = {
        "id": "2026-10-28-1fdadeeeb12e",
        "date": "2026-10-28",
        "sha256": "1fda",
        "cases": 1,
        "superseded_on": "2026-10-29",
    }
    editions = {
        "concept_doi": "10.5281/zenodo.0",
        "editions": [first, second],
        "superseded": [old],
    }
    rows = write_release_index(tmp_path, editions, second)
    assert [row["id"] for row in rows] == [second["id"], first["id"], old["id"]]
    assert [row["current"] for row in rows] == [True, False, False]


def test_the_citation_names_the_archive_without_a_version(tmp_path, sample):
    record, profile = sample
    site = load_site(ROOT / "data/site.json")
    profiles = bind_public_versions({record.id: profile}, [record])
    edition = {"id": "e9", "doi": "10.7910/DVN/TEST", "archive_version": "1.0"}
    citation = record_citation(record, profiles[record.id], site, edition)
    assert citation["text"].endswith(
        f"{citation['persistent_url']} (archived at https://doi.org/10.7910/DVN/TEST)"
    )
    assert "archived at https://doi.org/10.7910/DVN/TEST" in citation["bibtex"]
    assert "1.0" not in citation["text"] and "1.0" not in citation["bibtex"]
    assert "e9" not in citation["text"] and "e9" not in citation["bibtex"]
