"""Publish the deposited edition as the one live version of the archive copy at Harvard Dataverse.

    harvard.py <hf dir>            dry run: shows what would be sent
    harvard.py <hf dir> --go       edits the record, replaces the files, publishes, and
                                   deaccessions the version before it

The Harvard record is the database's DOI, and the same files are on Hugging Face, which the record
names. Only one version is ever public: once the new version is out,
the one before it is deaccessioned with a notice that points to the record.

The token is read from ~/.config/aibd/dataverse_token and never printed. Harvard answers only
clients that look like browsers, so the calls go through curl with a browser's name.
"""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from aibd.curated_collections import case_jurisdictions  # noqa: E402

API = "https://dataverse.harvard.edu/api"
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Safari/605.1.15"
DATASET_ID = 14420600
PID = "doi:10.7910/DVN/HZ8IIB"
HUGGING_FACE = "petervartanian/AIBD"
FIRST_COLLECTED = "2026-10-20"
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
REPLACED = {
    "deaccessionReason": "The current version of the dataset replaces this version.",
    "deaccessionForwardURL": "https://doi.org/10.7910/DVN/HZ8IIB",
}


def month_year(iso: str) -> str:
    year, month, _ = iso.split("-")
    return f"{MONTHS[int(month) - 1]} {year}"


def primitive(name: str, value: str) -> dict:
    return {
        "typeName": name,
        "multiple": False,
        "typeClass": "primitive",
        "value": value,
    }


def compound(name: str, parts: dict) -> dict:
    return {
        "typeName": name,
        "multiple": True,
        "typeClass": "compound",
        "value": [{key: primitive(key, value) for key, value in parts.items()}],
    }


def countries(records: list[dict]) -> int:
    """How many countries the benefits with a known place are located in."""
    return len(
        {name for record in records for name in case_jurisdictions(record.get("location"))}
    )


def record_text(manifest: dict, records: list[dict], texts: dict) -> list[dict]:
    """The fields of the Harvard record, written from the approved texts at each deposit."""
    first = min(r["date_observed"] for r in records)
    last = max(r["date_observed"] for r in records)
    description = " ".join(
        [
            texts["abstract"],
            texts["abstract_count"].format(
                count=f"{len(records):,}",
                countries=countries(records),
                first=month_year(first),
                last=month_year(last),
            ),
            f"The same files are on Hugging Face as the dataset {HUGGING_FACE}.",
        ]
    )
    # The note names the edition, by which the next run sees that this one is deposited.
    notes = f"Edition {manifest['id']}."
    return [
        # The record bears the database's own name, as its other copies do.
        primitive("title", "Artificial Intelligence Benefits Database"),
        compound("dsDescription", {"dsDescriptionValue": description}),
        primitive("notesText", notes),
        compound("otherId", {"otherIdAgency": "Hugging Face", "otherIdValue": HUGGING_FACE}),
        compound(
            "timePeriodCovered",
            {"timePeriodCoveredStart": first, "timePeriodCoveredEnd": last},
        ),
        compound(
            "dateOfCollection",
            {
                "dateOfCollectionStart": FIRST_COLLECTED,
                "dateOfCollectionEnd": manifest["date"],
            },
        ),
        {
            "typeName": "dataSources",
            "multiple": True,
            "typeClass": "primitive",
            "value": texts["data_sources"],
        },
        primitive("originOfSources", " ".join(texts["origin"])),
        # Harvard has one field for how sources are judged. It takes the grading and the
        # coding, then the gaps, the limits and the checks, each from its own text.
        primitive(
            "characteristicOfSources",
            " ".join(
                texts["characteristic"]
                + texts["missing_data"]
                + texts["limitations"]
                + texts["preprocessing"]
            ),
        ),
        primitive(
            "accessToSources",
            " ".join(
                texts["citations"]
                + texts["personal_information"]
                + texts["requests"]
                + texts["formats"]
                + texts["editions"]
                + texts["license"]
            ),
        ),
    ]


def staged_files(folder: Path) -> list[Path]:
    return sorted(
        p for p in folder.iterdir() if p.is_file() and not p.name.startswith(".")
    )


def main() -> int:
    folder = Path(sys.argv[1])
    go = "--go" in sys.argv
    manifest = json.loads((folder / "manifest.json").read_text())
    records = json.loads((folder / "records.json").read_text(encoding="utf-8"))
    texts = json.loads((ROOT / "data" / "archive-texts.json").read_text(encoding="utf-8"))
    fields = record_text(manifest, records, texts)
    files = staged_files(folder)
    print(
        "edition", manifest["id"], "|", len(records), "benefits |", len(files), "files"
    )
    print(fields[1]["value"][0]["dsDescriptionValue"]["value"])
    if not go:
        print("dry run; pass --go")
        return 0
    token = (Path.home() / ".config/aibd/dataverse_token").read_text().strip()

    def call(method, path, body=None, form=None):
        args = [
            "curl",
            "-sS",
            "-A",
            UA,
            "-H",
            f"X-Dataverse-key: {token}",
            "-X",
            method,
            f"{API}{path}",
        ]
        if body is not None:
            args += [
                "-H",
                "Content-Type: application/json",
                "--data-binary",
                json.dumps(body),
            ]
        for key, value in form or []:
            args += ["-F", f"{key}={value}"]
        out = subprocess.run(args, capture_output=True, text=True, timeout=1800).stdout
        try:
            return json.loads(out)
        except ValueError:
            return {"status": "RAW", "raw": out[:300]}

    versions = call("GET", f"/datasets/:persistentId/versions?persistentId={PID}").get(
        "data", []
    )
    before = [
        (v["versionNumber"], v["versionMinorNumber"])
        for v in versions
        if v["versionState"] == "RELEASED"
    ]
    current = call("GET", f"/datasets/{DATASET_ID}/versions/:latest-published").get(
        "data", {}
    )
    notes = next(
        (
            f["value"]
            for f in current.get("metadataBlocks", {})
            .get("citation", {})
            .get("fields", [])
            if f["typeName"] == "notesText"
        ),
        "",
    )
    # AIBD_HARVARD_AGAIN=1 sends the staged files once more under the same edition name,
    # which a correction to a file outside the checksum (the manifest) calls for.
    if manifest["id"] in notes and not os.environ.get("AIBD_HARVARD_AGAIN"):
        print("Harvard already has this edition")
        return 0

    result = call(
        "PUT",
        f"/datasets/:persistentId/editMetadata?persistentId={PID}&replace=true",
        body={"fields": fields},
    )
    if result.get("status") != "OK":
        print("HARVARD FAILED: the record could not be edited:", str(result)[:300])
        return 1
    old = call("GET", f"/datasets/{DATASET_ID}/versions/:draft/files").get("data", [])
    ids = [f["dataFile"]["id"] for f in old]
    for i in range(0, len(ids), 100):
        call("PUT", f"/datasets/{DATASET_ID}/deleteFiles", body=ids[i : i + 100])
    failed = []
    for path in files:
        meta = {
            "description": f"{path.name} of edition {manifest['id']}",
            "tabIngest": False,
        }
        result = call(
            "POST",
            f"/datasets/{DATASET_ID}/add",
            form=[("file", f"@{path}"), ("jsonData", json.dumps(meta))],
        )
        if result.get("status") != "OK":
            failed.append(path.name)
            print("upload failed", path.name, str(result)[:200], flush=True)
            time.sleep(5)
    names = sorted(
        f["dataFile"]["filename"]
        for f in call("GET", f"/datasets/{DATASET_ID}/versions/:draft/files").get(
            "data", []
        )
    )
    if failed or names != [p.name for p in files]:
        print(
            f"HARVARD FAILED: the draft does not hold exactly the {len(files)} staged files; nothing was published"
        )
        return 1
    result = call("POST", f"/datasets/{DATASET_ID}/actions/:publish?type=major")
    if result.get("status") != "OK":
        print("HARVARD FAILED: not published:", str(result)[:300])
        return 1
    time.sleep(30)
    latest = (
        call("GET", f"/datasets/{DATASET_ID}").get("data", {}).get("latestVersion", {})
    )
    if latest.get("versionState") != "RELEASED":
        print(
            "HARVARD: the new version is not out yet; the earlier version stays public"
        )
        return 1
    # Only one version is public: the earlier ones give way to the new one.
    for major, minor in before:
        result = call(
            "POST",
            f"/datasets/:persistentId/versions/{major}.{minor}/deaccession?persistentId={PID}",
            body=REPLACED,
        )
        print(f"deaccessioned {major}.{minor}:", result.get("status"))
    print("HARVARD", latest.get("versionNumber"), manifest["id"], len(files), "files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
