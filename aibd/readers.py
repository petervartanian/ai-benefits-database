"""One CSV for each reader whose document asks about the benefits of AI.

Each reader in data/readers.json names its document, the passage that the columns
answer, the benefits in scope and the columns, headed in the document's own words.
A cell reads "not in the sources" when the sources were read for its question and do
not answer it, and "not checked" when no one has read them for it yet.
"""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path

from .models import Record
from .record_view import GROUP_WORDS, STATUS_WORDS

ROOT = Path(__file__).resolve().parents[1]
READERS = json.loads((ROOT / "data" / "readers.json").read_text(encoding="utf-8"))
AMICUS = json.loads((ROOT / "data" / "amicus.json").read_text(encoding="utf-8"))
EMPTY = "not in the sources"
UNCHECKED = "not checked"
# The profile field whose review shows that the sources were read for a Mode's column.
REVIEWED_BY = {
    "mode:pharmakon": "outcomes[].tradeoffs",
    "mode:obelus": "claims[].missingness",
}
LATER_WORDS = {
    "persisted": "Persisted",
    "scaled": "Expanded",
    "challenged": "Challenged",
    "litigated": "Taken to court",
    "reversed": "Reversed",
    "withdrawn": "Withdrawn",
    "declined": "Declined after a pilot",
    "undelivered": "Promised, not delivered",
}
INDEPENDENT = {
    "Independently reported",
    "Independently studied",
    "Found by a regulator",
    "Found by an assessment body",
    "Found by an auditor",
}


def in_scope(slug: str, row: dict) -> bool:
    if slug == "clinical-use":
        return row["sector"] == "Health"
    if slug == "court-use":
        return row["id"] in AMICUS
    return True


def unchecked(source: str, record: Record, profile) -> bool:
    """Whether no one has yet read the sources for the question that a column asks."""
    if source == "later":
        # A later outcome that was looked for and not found reads "unknown".
        return record.later is None
    if source == "csv:design":
        # A benefit without a design still awaits the editor.
        return True
    kind, _, key = source.partition(":")
    field = key if kind == "profile" else REVIEWED_BY.get(source)
    if field is None:
        return False
    resolution = profile.fields.get(field) if profile is not None else None
    return resolution is None or resolution.review_state == "not_assessed"


def _profile_line(profile, key: str) -> str:
    """The answer a benefit's page gives for a profile field, or the editor's note."""
    if profile is None:
        return ""
    resolution = profile.fields.get(key)
    display = resolution.display if resolution else None
    if display is None:
        return ""
    if resolution.state == "value_present" and not display.inferred:
        return display.answer or ""
    if display.editor_note:
        return f"Editor's note: {display.editor_note}"
    return ""


def _mode_value(modes: dict, path: str) -> str:
    name, _, part = path.partition(".")
    value = modes.get(name)
    if isinstance(value, dict):
        if part:
            return value.get(part) or ""
        text = value.get("text") or ""
        return f"Editor's note: {text}" if value.get("note") and text else text
    return ""


def cell(source: str, record: Record, row: dict, profile, modes: dict) -> str:
    kind, _, key = source.partition(":")
    if kind == "csv":
        return row.get(key) or ""
    if kind == "profile":
        return _profile_line(profile, key)
    if kind == "mode":
        return _mode_value(modes, key)
    if source == "purpose":
        return record.purpose
    if source == "later":
        later = record.later
        if later is None or later.status not in LATER_WORDS:
            return ""
        day = f", {later.date.isoformat()}" if later.date else ""
        return f"{LATER_WORDS[later.status]}{day}"
    if source == "savings":
        amount = row.get("value_amount") or ""
        what = row.get("value_what") or ""
        if not amount:
            return "no savings stated"
        estimate = " (an estimate)" if row.get("value_estimate") == "True" else ""
        return f"{amount} {what}".strip() + estimate
    if source == "independent_review":
        status = row.get("claim_status") or ""
        return status if status in INDEPENDENT else "no independent review on record"
    if source == "deployment":
        place = row.get("location") or ""
        by = row.get("deployer") or ""
        return "; ".join(part for part in (by, place) if part)
    if source == "groups":
        kinds = [k.strip() for k in (row.get("groups") or "").split(";") if k.strip()]
        return "; ".join(GROUP_WORDS.get(k, k) for k in kinds)
    if source == "status":
        return STATUS_WORDS.get(record.benefit_status or "", "")
    raise ValueError(f"Unknown reader column source: {source}")


def write_reader_exports(
    records: list[Record], out: Path, profiles: dict, mode_rows: dict, site_url: str
) -> dict[str, int]:
    """Write data/for-<reader>.csv for each reader, and data/readers.json describing them."""
    data = out / "data"
    with (data / "records.csv").open(newline="", encoding="utf-8") as fh:
        rows = {row["id"]: row for row in csv.DictReader(fh)}
    by_id = {record.id: record for record in records}
    counts: dict[str, int] = {}
    published = {}
    for slug, reader in READERS.items():
        headers = (
            ["id", "benefit"] + [column[0] for column in reader["columns"]] + ["link"]
        )
        path = data / f"for-{slug}.csv"
        count = 0
        with path.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh)
            writer.writerow(headers)
            for record_id, row in rows.items():
                if not in_scope(slug, row):
                    continue
                # The table holds every benefit; these files follow what the site shows.
                record = by_id.get(record_id)
                if record is None:
                    continue
                profile = profiles.get(record_id)
                values = [
                    cell(
                        column[1], record, row, profile, mode_rows.get(record_id, {})
                    ).strip()
                    or (
                        UNCHECKED
                        if unchecked(column[1], record, profile)
                        else column[2] if len(column) > 2 else EMPTY
                    )
                    for column in reader["columns"]
                ]
                writer.writerow(
                    [record_id, re.sub(r"\*", "", row.get("headline") or record.title)]
                    + values
                    + [f"{site_url}benefit/{record_id}.html"]
                )
                count += 1
        counts[slug] = count
        published[slug] = {
            key: reader[key]
            for key in (
                "label",
                "reader",
                "document",
                "date",
                "section",
                "url",
                "passage",
                "scope",
                "note",
            )
            if key in reader
        } | {"file": path.name, "benefits": count, "columns": headers}
    (data / "readers.json").write_text(
        json.dumps(published, ensure_ascii=False, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )
    return counts
