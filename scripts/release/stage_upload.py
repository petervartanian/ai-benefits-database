"""Copy an edition's files into the Hugging Face working folder and write its card.

    stage_upload.py <build dir> <hf dir>

Every file named in the build's manifest is copied, and files that left the manifest are
removed. The card keeps its header and is otherwise written anew at each deposit: the opening
and the datasheet come from the database's approved texts with the edition's own figures, so
that the card, the Harvard record and the data descriptors say the same things in the same
words. Nothing is uploaded.

The datasheet answers the questions of "Datasheets for Datasets" (Gebru and others, 2021).
Each fact has one place on the card.
"""

import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from aibd.curated_collections import case_jurisdictions  # noqa: E402

DOI = "10.7910/DVN/HZ8IIB"
SITE = "https://petervartanian.xyz/aibd/"
DATASHEET_HEAD = "## Datasheet"
EDITOR = "Peter H. Vartanian"
FILES = """## Files

| File | What it has |
|---|---|
| `records.json` | every benefit, with its sources |
| `records.csv`, `ratings.csv`, `echoes.csv` | the same as tables: the benefits, their ratings, the attempts to repeat them |
| `schema.json` | the definition of every field |
| `profiles.json`, `profile-schema.json`, `requirements.json` | the public profile of each benefit, with its definitions |
| `measurements.csv`, `measurements.json`, `research-schema.json` | the measured outcomes |
| `fructus.csv`, `fructus.json`, `fructus-schema.json` | the amounts of money |
| `collections.json`, with a JSON and a CSV file for each collection | the collections |
| `for-*.csv`, `readers.json` | the benefits under the questions of five documents |
| `manifest.json` | a checksum of every file |
| `datapackage.json`, `csv-metadata.json`, `ro-crate-metadata.json` | descriptions for programs |
| `DATASHEET.md` | how the AIBD was made |
"""
MONTHS = [
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]


def month_year(iso: str) -> str:
    year, month, _ = iso.split("-")
    return f"{MONTHS[int(month) - 1]} {year}"


def _sentences(text: str) -> list[str]:
    """Split a paragraph of the approved texts into its sentences."""
    return [
        part for part in re.split(r"(?<=[.”])\s+(?=[A-Z0-9“])", text.strip()) if part
    ]


def countries(records: list[dict]) -> int:
    """How many countries the benefits with a known place are located in."""
    return len(
        {name for record in records for name in case_jurisdictions(record.get("location"))}
    )


def edition_sentence(texts: dict, records: list[dict]) -> str:
    """How many benefits the edition contains, where they are located and when they are dated."""
    first = min(r["date_observed"] for r in records)
    last = max(r["date_observed"] for r in records)
    return texts["abstract_count"].format(
        count=f"{len(records):,}",
        countries=countries(records),
        first=month_year(first),
        last=month_year(last),
    )


def datasheet(croissant: dict, texts: dict) -> str:
    """The seven parts of a datasheet, each answered from the approved texts.

    The texts are lists of sentences, and each fact has one text. A sentence that an earlier
    part has given is not given again."""
    # The text on sources runs from who wrote a source to the four grades; the rest of it
    # says how a benefit is coded.
    grades = next(
        i
        for i, sentence in enumerate(texts["characteristic"])
        if sentence.startswith("The grade “claimed”")
    )
    parts = [
        (
            "Motivation",
            [
                texts["use_cases"][:1]
                + [
                    f"No one pays for it. More on why it exists is on the [About page]({SITE}about.html)."
                ],
            ],
        ),
        (
            "Composition",
            [
                texts["origin"][:2],
                texts["personal_information"] + texts["communities"],
            ],
        ),
        (
            "Collection",
            [
                texts["origin"][2:],
                texts["raw_data"] + texts["characteristic"][: grades + 1],
            ],
        ),
        (
            "Preprocessing and coding",
            [
                texts["characteristic"][grades + 1 :],
                texts["missing_data"],
                texts["preprocessing"],
            ],
        ),
        (
            "Uses",
            [
                texts["use_cases"][1:] + texts["social_impact"],
                texts["limitations"],
                _sentences(croissant["rai:dataBiases"]),
            ],
        ),
        (
            "Distribution",
            [
                [
                    f"The files are on this page and on [the site]({SITE}benefits.html?open=data), under CC BY 4.0."
                ],
            ],
        ),
        (
            "Maintenance",
            [
                texts["preservation"]
                + [
                    f"The way to ask for a change is described in the [privacy notice]({SITE}privacy.html)."
                ],
            ],
        ),
    ]
    lines = [
        DATASHEET_HEAD,
        "",
        "The questions follow Gebru and others, “Datasheets for Datasets” (2021).",
        "",
    ]
    used: set[str] = set()
    for title, paragraphs in parts:
        lines += [f"### {title}", ""]
        for paragraph in paragraphs:
            fresh = [sentence for sentence in paragraph if sentence not in used]
            used.update(fresh)
            if fresh:
                lines += [" ".join(fresh), ""]
    return "\n".join(lines)


def datasheet_file(croissant: dict, texts: dict) -> str:
    """The datasheet as a file of its own beside the data, with its parts one level up."""
    body = datasheet(croissant, texts)
    assert body.startswith(DATASHEET_HEAD + "\n")
    parts = body[len(DATASHEET_HEAD) + 1 :].replace("\n### ", "\n## ")
    return "# Datasheet of the Artificial Intelligence Benefits Database (AIBD)\n" + parts


def card(
    header: str, manifest: dict, records: list[dict], texts: dict, croissant: dict
) -> str:
    """The whole card: its header, the opening, the files and the citation.

    The datasheet is a file of its own beside the data (DATASHEET.md)."""
    opening = [
        "# Artificial Intelligence Benefits Database (AIBD)",
        "",
        f"{texts['abstract']} {edition_sentence(texts, records)} "
        f"Cite the AIBD by its DOI: [https://doi.org/{DOI}](https://doi.org/{DOI}).",
        "",
        f"The AIBD as it stands today is at [petervartanian.xyz/aibd]({SITE}).",
        "",
    ]
    citation = [
        "## Citation",
        "",
        "The citation in BibTeX is as follows.",
        "",
        "```bibtex",
        "@misc{vartanian_aibd,",
        "  author = {Vartanian, Peter H.},",
        "  title = {Artificial Intelligence Benefits Database},",
        f"  year = {{{manifest['date'][:4]}}},",
        f"  url = {{{SITE}}},",
        f"  doi = {{{DOI}}},",
        f"  note = {{Edition {manifest['id']}}}",
        "}",
        "```",
        "",
    ]
    return (
        header
        + "\n"
        + "\n".join(opening)
        + "\n"
        + FILES
        + "\n"
        + "\n".join(citation)
    )


def header_of(text: str) -> str:
    """The card's header between its two rules, which Hugging Face reads as settings."""
    assert text.startswith("---\n"), "the card has no header"
    end = text.index("\n---\n", 4) + len("\n---\n")
    return text[:end]


def stage(build: Path, hf: Path) -> tuple[str, int, int]:
    manifest = json.loads((build / "data" / "manifest.json").read_text())
    names = list(manifest["files"]) + ["manifest.json"]
    copied = 0
    for name in names:
        src = build / "data" / name
        if src.is_file():
            shutil.copy2(src, hf / name)
            copied += 1
        else:
            print("missing", name)
    keep = set(names) | {"README.md", "DATASHEET.md"}
    for path in hf.iterdir():
        if path.is_file() and not path.name.startswith(".") and path.name not in keep:
            path.unlink()
            print("removed", path.name)
    records = json.loads((build / "data" / "records.json").read_text())
    count = len(records)
    path = hf / "README.md"
    texts = json.loads(
        (ROOT / "data" / "archive-texts.json").read_text(encoding="utf-8")
    )
    croissant = json.loads((build / "croissant.json").read_text(encoding="utf-8"))
    path.write_text(
        card(header_of(path.read_text()), manifest, records, texts, croissant)
    )
    (hf / "DATASHEET.md").write_text(datasheet_file(croissant, texts), encoding="utf-8")
    return manifest["id"], count, copied


if __name__ == "__main__":
    edition, count, copied = stage(Path(sys.argv[1]), Path(sys.argv[2]))
    print("edition", edition, "count", count, "copied", copied)
