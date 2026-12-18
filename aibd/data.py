"""Loading and checking the dataset files."""

from __future__ import annotations
import re
import json

import logging
from pathlib import Path

from pydantic import TypeAdapter, ValidationError

from .models import Record, Rejection, Site, Taxonomy

log = logging.getLogger("aibd.data")

RECORDS = TypeAdapter(list[Record])
REJECTIONS = TypeAdapter(list[Rejection])


class DatasetError(ValueError):
    """A dataset file breaks a rule. The message names the record and the rule."""


def load_site(path: Path) -> Site:
    return Site.model_validate_json(path.read_text(encoding="utf-8"))


def load_taxonomy(path: Path) -> Taxonomy:
    return Taxonomy.model_validate_json(path.read_text(encoding="utf-8"))


# Only the unambiguous editorial codes are rewritten. Hurricane categories
# ("a Category 1 start") and scientific names ("the serotonin 2A receptor")
# keep their own words.
_CODE = re.compile(r"\b([Cc])ategory\s*(2A|2B)\b")
_WORDS = {
    "1": "benefit created or restored",
    "2A": "specific harm prevented",
    "2B": "protective response with prevention unproven",
    "3": "general benefit without an event",
}


def plain_words(text: str) -> str:
    """Editorial codes in prose become the words they stand for."""

    def sub(m: re.Match) -> str:
        word = _WORDS[m.group(2)]
        return word[0].upper() + word[1:] if m.group(1) == "C" else word

    return _CODE.sub(sub, text)


def _plain(obj):
    if isinstance(obj, str):
        return plain_words(obj)
    if isinstance(obj, list):
        return [_plain(x) for x in obj]
    if isinstance(obj, dict):
        return {k: (v if k == "category" else _plain(v)) for k, v in obj.items()}
    return obj


def load_records(path: Path, taxonomy: Taxonomy) -> list[Record]:
    """Validate every record and the rules that span records."""
    try:
        raw = _plain(json.loads(path.read_text(encoding="utf-8")))
        records = RECORDS.validate_python(raw)
    except ValidationError as err:
        raise DatasetError(f"{path}: {err}") from err

    ids = [record.id for record in records]
    duplicates = sorted({record_id for record_id in ids if ids.count(record_id) > 1})
    if duplicates:
        raise DatasetError(f"{path}: duplicate ids {duplicates}")

    unknown = [
        (record.id, record.benefit_type)
        for record in records
        if record.benefit_type not in taxonomy.names
    ]
    if unknown:
        raise DatasetError(f"{path}: benefit types not in the taxonomy {unknown}")

    log.info("records loaded path=%s count=%d", path, len(records))
    return sorted(records, key=lambda record: (record.date_observed, record.id))


def load_work_activities(path: Path) -> dict:
    """O*NET's generalized work activities, which the AIBD uses as broad benefits."""
    data = json.loads(path.read_text(encoding="utf-8"))
    data["by_id"] = {a["id"]: a for a in data["activities"]}
    return data


def load_rejections(path: Path) -> list[Rejection]:
    if not path.exists():
        return []
    return REJECTIONS.validate_json(path.read_text(encoding="utf-8"))
