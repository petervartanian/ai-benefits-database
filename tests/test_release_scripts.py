import gzip
import json
from pathlib import Path

from scripts.release.add_edition import add_edition
from scripts.release.harvard import month_year, record_text
from scripts.release.mirror import mirror
from scripts.release.stage_upload import card, datasheet, datasheet_file, header_of


def test_add_edition_records_the_one_doi_and_refuses_a_duplicate():
    editions = {"editions": []}
    manifest = {
        "id": "2026-12-01-bbbbbbbbbbbb",
        "date": "2026-12-01",
        "sha256": "b" * 64,
        "cases": 1200,
    }
    assert add_edition(editions, manifest, "89abcdef0123", "swh:1:snp:" + "c" * 40)
    entry = editions["editions"][0]
    assert entry["doi"] == "10.7910/DVN/HZ8IIB"
    assert entry["record_url"].endswith("/tree/89abcdef0123")
    assert entry["swhid"].startswith("swh:1:snp:")
    assert not add_edition(editions, manifest, "89abcdef0123", "swh:1:snp:" + "c" * 40)


def test_add_edition_keeps_no_archive_identifier_when_none_is_given():
    editions = {"editions": []}
    manifest = {
        "id": "2026-12-01-bbbbbbbbbbbb",
        "date": "2026-12-01",
        "sha256": "b" * 64,
        "cases": 1200,
    }
    assert add_edition(editions, manifest, "89abcdef0123")
    assert "swhid" not in editions["editions"][0]


def test_mirror_compresses_large_files_and_drops_stale_ones(tmp_path: Path):
    hf, dst = tmp_path / "hf", tmp_path / "mirror"
    hf.mkdir(), dst.mkdir()
    (hf / "small.json").write_text("[]")
    (hf / "big.json").write_bytes(b"x" * 2000)
    (hf / "README.md").write_text("card")
    (dst / "gone.csv").write_text("old")
    kept, removed = mirror(hf, dst, limit=1000)
    assert kept == ["README.md", "big.json.gz", "small.json"]
    assert removed == ["gone.csv"]
    assert gzip.decompress((dst / "big.json.gz").read_bytes()) == b"x" * 2000
    first = (dst / "big.json.gz").read_bytes()
    again, _ = mirror(hf, dst, limit=1000)
    assert again == kept and (dst / "big.json.gz").read_bytes() == first


TEXTS = {
    "abstract": "The database documents the benefits of AI around the world.",
    "abstract_count": "It contains {count} benefits, located in {countries} countries, dated from {first} to {last}.",
    "use_cases": [
        "The database is meant for finding benefits.",
        "The benefits can be filtered.",
    ],
    "origin": [
        "A benefit is a good.",
        "Intended goods are admitted as well.",
        "Candidates are found through searches.",
    ],
    "raw_data": ["The sources of each benefit are given in the field evidence."],
    "characteristic": [
        "Each source is marked according to its author.",
        "The grade “claimed” means that only the parties support the benefit.",
        "Each benefit is one of five kinds.",
    ],
    "missing_data": ["An unrealized outcome receives no depth."],
    "limitations": ["A count of benefits is not a count of people."],
    "preprocessing": ["Every quotation is matched to its source by a program."],
    "social_impact": ["A list of benefits can be read as praise."],
    "personal_information": ["Private individuals are not named."],
    "communities": ["A community can ask for a correction."],
    "preservation": ["Every file has a checksum."],
    "citations": ["Each source has a citation."],
    "requests": ["A person can ask for a change."],
    "formats": ["The data come as JSON."],
    "editions": ["The name of each edition is its date."],
    "license": ["The license is CC BY 4.0."],
    "data_sources": ["Published works about AI systems.", "A report."],
}
RECORDS = [
    {"date_observed": "2001-07-12", "location": "Nairobi, Kenya"},
    {"date_observed": "2026-11-06", "location": "Lima, Peru"},
    {"date_observed": "2020-01-01", "location": None},
]
CROISSANT = {
    "rai:dataBiases": "Of the 3 benefits, 1 are supported only by their own parties."
}


def test_the_harvard_record_is_written_from_the_texts_and_names_the_one_doi():
    manifest = {"id": "2026-12-01-bbbbbbbbbbbb", "date": "2026-12-01"}
    fields = {f["typeName"]: f["value"] for f in record_text(manifest, RECORDS, TEXTS)}
    assert month_year("2001-07-12") == "July 2001"
    assert fields["title"] == "Artificial Intelligence Benefits Database"
    description = fields["dsDescription"][0]["dsDescriptionValue"]["value"]
    assert description == (
        "The database documents the benefits of AI around the world. "
        "It contains 3 benefits, located in 2 countries, dated from July 2001 to "
        "November 2026. The same files are on Hugging Face as the dataset "
        "petervartanian/AIBD."
    )
    # The note names the edition and repeats nothing that the description says.
    assert fields["notesText"] == "Edition 2026-12-01-bbbbbbbbbbbb."
    assert fields["otherId"][0]["otherIdAgency"]["value"] == "Hugging Face"
    assert fields["otherId"][0]["otherIdValue"]["value"] == "petervartanian/AIBD"
    assert fields["dateOfCollection"][0]["dateOfCollectionEnd"]["value"] == "2026-12-01"
    assert fields["dataSources"] == TEXTS["data_sources"]
    assert fields["originOfSources"] == " ".join(TEXTS["origin"])
    judged = fields["characteristicOfSources"]
    assert judged.startswith("Each source is marked according to its author.")
    assert judged.endswith("Every quotation is matched to its source by a program.")
    access = fields["accessToSources"]
    assert access.startswith("Each source has a citation.")
    assert "Private individuals are not named." in access
    # No sentence stands twice on the record.
    sentences = [
        sentence
        for text in (description, fields["originOfSources"], judged, access)
        for sentence in text.split(". ")
    ]
    assert len(sentences) == len(set(sentences))


def test_the_datasheet_uses_the_approved_texts_and_repeats_no_sentence():
    sheet = datasheet(CROISSANT, TEXTS)
    assert sheet.startswith("## Datasheet\n")
    for heading in (
        "Motivation",
        "Composition",
        "Collection",
        "Preprocessing and coding",
        "Uses",
        "Distribution",
        "Maintenance",
    ):
        assert f"### {heading}\n" in sheet
    for text in TEXTS.values():
        if isinstance(text, list):
            for sentence in text:
                assert sheet.count(sentence) <= 1
    coding = sheet.split("### Preprocessing and coding")[1].split("### Uses")[0]
    assert (
        "Each benefit is one of five kinds." in coding
        and "An unrealized outcome receives no depth." in coding
        and "not a count of people" not in coding
    )
    uses = sheet.split("### Uses")[1].split("### Distribution")[0]
    assert "A count of benefits is not a count of people." in uses
    assert "Of the 3 benefits, 1 are supported only by their own parties." in uses
    # The opening of the card gives the count and the DOI; the datasheet gives neither again.
    assert "10.7910/DVN/HZ8IIB" not in sheet and "It contains 3 benefits" not in sheet


def test_the_datasheet_file_stands_alone_with_its_parts_one_level_up():
    sheet = datasheet_file(CROISSANT, TEXTS)
    assert sheet.startswith(
        "# Datasheet of the Artificial Intelligence Benefits Database (AIBD)\n"
    )
    assert "## Motivation\n" in sheet and "## Maintenance\n" in sheet
    assert "###" not in sheet and "## Datasheet" not in sheet


def test_the_card_keeps_its_header_and_says_each_thing_once():
    header = "---\nlicense: cc-by-4.0\n---\n"
    assert header_of(header + "\n# Old card\n") == header
    manifest = {"id": "2026-12-01-bbbbbbbbbbbb", "date": "2026-12-01"}
    text = card(header, manifest, RECORDS, TEXTS, CROISSANT)
    assert text.startswith(header + "\n# Artificial Intelligence Benefits Database (AIBD)\n")
    assert (
        "The database documents the benefits of AI around the world. It contains "
        "3 benefits, located in 2 countries, dated from July 2001 to November 2026. "
        "Cite the AIBD by its DOI: "
    ) in text
    assert text.count("It contains 3 benefits") == 1
    assert "The AIBD as it stands today is at [petervartanian.xyz/aibd]" in text
    # The card is short: the files and the citation follow the opening, and the datasheet
    # is a file of its own.
    assert text.index("## Files") < text.index("## Citation")
    assert "## Datasheet" not in text and "`DATASHEET.md`" in text
    assert len(text.split()) < 330
    # One name for the thing: the full name once in prose, then "it" or "the AIBD".
    body = text.split("## Citation")[0]
    assert "the database" not in body and "edition" not in body.lower() and "dataset" not in body.lower()
    assert "## Evidence" not in text and "each traced" not in text
    assert "note = {Edition 2026-12-01-bbbbbbbbbbbb}" in text and "year = {2026}" in text
    # One DOI, in the sentence that invites the citation and in the citation itself.
    import re

    assert set(re.findall(r"10\.\d{4,5}/[^\s)|\]},]+", text)) == {"10.7910/DVN/HZ8IIB"}
    assert "[https://doi.org/10.7910/DVN/HZ8IIB](https://doi.org/10.7910/DVN/HZ8IIB)." in text
