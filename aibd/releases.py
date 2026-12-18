"""Complete public-case versions and immutable, dated dataset releases."""

from __future__ import annotations

import datetime as dt
import hashlib
import io
import json
from pathlib import Path
import re
import shutil
from urllib.parse import urljoin
import zipfile

from .certainty import certainty_of, load_designs
from .geography import countries_of
from .requirements import (
    SCHEMES_WITHHELD,
    withhold_schemes,
    Resolution,
    public_export_profile,
    public_profile,
    load_requirement_catalog,
)
from .field_views import profile_groups
from functools import lru_cache

_PACKAGE = Path(__file__).resolve().parent


@lru_cache(maxsize=1)
def _public_catalog():
    return load_requirement_catalog(_PACKAGE.parent / "data/requirements.json")


def presentation_fingerprint(record, profile: dict) -> str:
    """Version the case's displayed meaning, independent of layout and code."""
    fields = {}
    for group in profile_groups(_public_catalog(), profile, record):
        for field in group["fields"]:
            if field["key"] == "version":
                continue
            fields[field["key"]] = {
                key: field.get(key)
                for key in (
                    "display_label",
                    "answer",
                    "editor_note",
                    "qualifications",
                    "review",
                    "review_status",
                    "source_refs",
                    "links",
                )
            }
    content = json.dumps(
        fields, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


@lru_cache(maxsize=1)
def _designs() -> dict:
    return load_designs()


def published_case_payload(record, profile=None) -> dict:
    data = record.model_dump(mode="json")
    for name in ("revisions", "source_collection", "source_entry"):
        data.pop(name, None)
    withhold_schemes(data)
    data.update(
        confidence=record.evidence_word,
        shade=record.confidence,
        claim_status=record.claim_status,
        claim_basis=record.claim_basis,
        case_jurisdictions=countries_of(record, profile),
    )
    rating = certainty_of(record, _designs())
    data.update(
        design=rating["design"],
        certainty=rating["level"],
        certainty_reasons=rating["reasons"],
    )
    if profile is not None:
        data["profile"] = public_export_profile(profile)
    return data


def public_case_fingerprint(record, profile) -> str:
    """Hash public content while excluding only the version's own identifier."""
    payload = published_case_payload(record, profile)
    # What the page shows belongs to the version, though the payload omits its hash.
    payload["presentation"] = presentation_fingerprint(payload, payload["profile"])
    version = payload["profile"]["fields"].get("version", {})
    version.get("value", {}).pop("identifiers", None)
    # This summary is mechanically derived from the fields, including version.
    payload["profile"].pop("summary", None)
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def bind_public_versions(profiles, records):
    """Replace the legacy record-only public version after every profile binder."""
    result = dict(profiles)
    for record in records:
        profile = profiles[record.id].model_copy(deep=True)
        previous = profile.fields["version"]
        profile.fields["version"] = Resolution.model_validate(
            {
                "state": "value_present",
                "value": {
                    "kind": "identifiers",
                    "identifiers": ["0" * 64],
                    "role": "SHA-256 of the complete public record and its assessments",
                },
                "review_state": (
                    previous.review_state
                    if previous.state == "value_present"
                    else "record_mapped"
                ),
                "coverage": (
                    previous.coverage
                    if previous.state == "value_present"
                    else "complete"
                ),
                "provenance": {
                    "kind": "curatorial",
                    "basis": "SHA-256 of the public record, its assessments, and its displayed answers and notes, excluding its own identifier and the derived coverage summary.",
                    "record_fields": [],
                    "source_refs": [],
                },
            }
        )
        profile.fields["version"].value.identifiers = [
            public_case_fingerprint(record, profile)
        ]
        result[record.id] = profile
    return result


DOI_RESOLVER = "https://doi.org/"
# The permanent addresses, registered at w3id.org, redirect to wherever the site lives.
W3ID = "https://w3id.org/aibd/"


def persistent_url(record_id: str) -> str:
    """A benefit's permanent address."""
    return W3ID + record_id


def record_citation(record, profile, site, edition: dict | None = None) -> dict:
    """Cite the record at its permanent address, with the archive that keeps the data."""
    version = public_case_fingerprint(record, profile)
    title = re.sub(r"\*([^*]+)\*", r"\1", record.headline or record.title)
    canonical_url = urljoin(site.url, f"benefit/{record.id}.html")
    stable_url = persistent_url(record.id)
    doi = (edition or {}).get("doi")
    version_url = DOI_RESOLVER + doi if doi else canonical_url
    year = record.updated.year
    # The database is one living version, so a citation names no edition or version.
    text = (
        f"{site.author}. ({year}). {title} ({record.id}). {site.name}. {stable_url}"
    )
    if doi:
        text += f" (archived at {version_url})"

    def escape_bib(value):
        return (
            str(value)
            .replace("\\", r"\textbackslash{} ")
            .replace("{", r"\{")
            .replace("}", r"\}")
            .replace("%", r"\%")
            .replace("&", r"\&")
        )

    fields = {
        "author": site.author,
        "title": title,
        "year": year,
        "publisher": site.name,
        "url": stable_url,
    }
    # A doi field would make many styles print the edition's DOI in place of
    # the record's address, so the archive is named in the note.
    fields["note"] = record.id + (f", archived at {version_url}" if doi else "")
    bibtex = (
        "@misc{"
        + record.id.replace("-", "")
        + ",\n"
        + ",\n".join(
            f"  {key} = {{{escape_bib(value)}}}" for key, value in fields.items()
        )
        + "\n}\n"
    )
    return {
        "version": version,
        "version_short": version[:12],
        "title": title,
        "author": site.author,
        "year": year,
        "canonical_url": canonical_url,
        "persistent_url": stable_url,
        "version_url": version_url,
        "doi": doi,
        "edition": {key: (edition or {}).get(key) for key in ("id", "date", "doi")},
        "text": text,
        "bibtex": bibtex,
    }


def _immutable(path: Path, content: bytes) -> None:
    if path.exists():
        if path.read_bytes() != content:
            raise ValueError(f"Immutable published artifact would change: {path}")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)


def _immutable_json(path: Path, payload: dict) -> None:
    """Keep earlier bytes when only their JSON formatting differs."""
    content = (
        json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        + "\n"
    )
    if path.exists():
        try:
            previous = (
                json.dumps(
                    json.loads(path.read_bytes()),
                    ensure_ascii=False,
                    sort_keys=True,
                    separators=(",", ":"),
                )
                + "\n"
            )
        except (ValueError, UnicodeDecodeError) as error:
            raise ValueError(f"Invalid immutable JSON artifact: {path}") from error
        if previous != content:
            raise ValueError(f"Immutable published artifact would change: {path}")
        return
    _immutable(path, content.encode("utf-8"))


def load_editions(path: Path) -> dict:
    """The archived editions, and the case versions that each one published."""
    data = {"concept_doi": None, "editions": [], "superseded": [], "legacy_dir": None}
    if path.exists():
        data.update(json.loads(path.read_text(encoding="utf-8")))
    folder = path.with_suffix("")
    # Files published on the site before the editions moved to an outside archive, kept verbatim.
    data["legacy_dir"] = folder / "legacy"
    data["case_versions"] = {}
    for entry in [*data["editions"], *data["superseded"]]:
        if not entry.get("version_pages_on_site"):
            continue
        # These addresses were handed out in citations; losing the list loses them.
        listing = folder / f"{entry['id']}.json"
        if not listing.exists():
            raise ValueError(
                f"Missing case versions for edition {entry['id']}: {listing}"
            )
        data["case_versions"][entry["id"]] = json.loads(
            listing.read_text(encoding="utf-8")
        )["case_versions"]
    return data


def edition_files(out: Path) -> dict[str, bytes]:
    """The exported files whose checksums identify an edition."""
    return {
        path.name: path.read_bytes()
        for path in sorted((out / "data").iterdir())
        if path.is_file()
        and path.suffix in {".json", ".csv"}
        and path.name
        not in {"logos.json", "flags.json", "coverage.csv", "manifest.json"}
        and not path.name.startswith("pecunia")
        # The editor's worklists stay in the build and out of the archive.
        and "-candidates." not in path.name
    }


def current_edition(records, profiles, out: Path, site, released_on, editions) -> dict:
    """Identify the edition that the current exports make, deposited or not."""
    files = edition_files(out)
    file_hashes = {
        name: hashlib.sha256(content).hexdigest() for name, content in files.items()
    }
    digest = hashlib.sha256(
        json.dumps(file_hashes, sort_keys=True).encode()
    ).hexdigest()
    known = next(
        (entry for entry in editions["editions"] if entry.get("sha256") == digest),
        None,
    )
    edition = {
        "id": known["id"] if known else f"{released_on.isoformat()}-{digest[:12]}",
        "date": known["date"] if known else released_on.isoformat(),
        "sha256": digest,
        "cases": len(records),
        "doi": (known or {}).get("doi"),
        "record_url": (known or {}).get("record_url"),
        "archive_version": (known or {}).get("archive_version"),
        "swhid": (known or {}).get("swhid"),
        "deposited": bool(known and known.get("doi")),
        # The database keeps one DOI for every edition. An edition is cited by it even
        # before its files reach the archive.
        "cite_doi": (known or {}).get("doi") or editions.get("concept_doi"),
    }
    edition["manifest"] = {
        "id": edition["id"],
        "date": edition["date"],
        "sha256": digest,
        "cases": len(records),
        "license": site.license,
        **({"doi": edition["doi"]} if edition["doi"] else {}),
        **(
            {"concept_doi": editions["concept_doi"]}
            if editions.get("concept_doi")
            else {}
        ),
        "files": file_hashes,
        "case_versions": {
            r.id: public_case_fingerprint(r, profiles[r.id]) for r in records
        },
    }
    return edition


def _deterministic_zip(entries: dict[str, bytes]) -> bytes:
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as bundle:
        for name, content in entries.items():
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            bundle.writestr(info, content)
    return archive.getvalue()


# The archive unpacks each ZIP into its files, up to 1,000 files at a time.
FILES_PER_ARCHIVE = 990


def write_package(out: Path, package_dir: Path, edition: dict) -> list[Path]:
    """Write the manifest and the whole published site, in ZIPs that the archive unpacks."""
    package_dir.mkdir(parents=True, exist_ok=True)
    manifest = edition["manifest"]
    files = edition_files(out)
    if {
        name: hashlib.sha256(content).hexdigest() for name, content in files.items()
    } != manifest["files"]:
        raise ValueError("The exports changed after the edition was identified")
    for case_id in manifest["case_versions"]:
        for suffix in (".html", ".assessment.html", ".json", ".bib"):
            if not (out / "benefit" / f"{case_id}{suffix}").is_file():
                raise ValueError(
                    f"Missing record file for the edition: {case_id}{suffix}"
                )
    manifest_path = package_dir / "manifest.json"
    manifest_path.write_bytes(
        (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode()
    )
    # Logos stay out: they are other organizations' marks, outside the CC BY licence.
    # The marks of SCSP, APL, Trustible and O*NET sit beside the site's own files.
    third_party_marks = {
        "apl-mark.svg",
        "onet-in-it.svg",
        "scsp-mark.png",
        "trustible-logo.png",
    }
    site_files = sorted(
        path.relative_to(out).as_posix()
        for path in out.rglob("*")
        if path.is_file()
        and path.name != ".DS_Store"
        and path.relative_to(out).parts[0] not in {"logos", "notes", "releases"}
        and path.relative_to(out).as_posix() not in third_party_marks
        and path.name != "coverage.csv"
        and "-candidates." not in path.name
        and not path.resolve().is_relative_to(package_dir.resolve())
    )
    chunks = [
        site_files[i : i + FILES_PER_ARCHIVE]
        for i in range(0, len(site_files), FILES_PER_ARCHIVE)
    ]
    written = [manifest_path]
    for number, chunk in enumerate(chunks, 1):
        path = package_dir / f"aibd-{edition['id']}-site-{number}-of-{len(chunks)}.zip"
        path.write_bytes(
            _deterministic_zip({name: (out / name).read_bytes() for name in chunk})
        )
        written.append(path)
    return written


def write_release_index(out: Path, editions: dict, edition: dict) -> list[dict]:
    """List every edition with its archive; the files themselves live in the archive."""
    listed = []
    for entry in editions["editions"]:
        row = {
            key: entry.get(key)
            for key in ("id", "date", "sha256", "cases", "doi", "record_url")
        } | {"status": "deposited" if entry.get("doi") else "not yet deposited"}
        if entry.get("archive_version"):
            # The archive keeps one DOI for the dataset and numbers its versions.
            row["archive_version"] = entry["archive_version"]
        if entry.get("withdrawn_on"):
            # The archive keeps a withdrawn version's citation and reason, without its files.
            row["status"] = "withdrawn"
            row["withdrawn_on"] = entry["withdrawn_on"]
        listed.append(row)
    if edition["id"] not in {entry["id"] for entry in listed}:
        listed.append(
            {key: edition[key] for key in ("id", "date", "sha256", "cases")}
            | {"status": "not yet deposited"}
        )
    for entry in editions["superseded"]:
        listed.append(
            {key: entry.get(key) for key in ("id", "date", "sha256", "cases")}
            | {"status": "superseded", "superseded_on": entry.get("superseded_on")}
        )
    # Editions of one date are ordered as they were registered, the latest first.
    order = {entry["id"]: i for i, entry in enumerate(editions["editions"])}
    order[edition["id"]] = order.get(edition["id"], len(editions["editions"]))
    for i, entry in enumerate(editions["superseded"]):
        order.setdefault(entry["id"], -1 - i)
    listed.sort(key=lambda entry: (entry["date"], order[entry["id"]]), reverse=True)
    for entry in listed:
        # The edition that the site's own data makes, deposited or not.
        entry["current"] = entry["id"] == edition["id"]
    index = out / "releases" / "index.json"
    index.parent.mkdir(parents=True, exist_ok=True)
    index.write_text(
        json.dumps(
            {"concept_doi": editions.get("concept_doi"), "releases": listed},
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return listed

