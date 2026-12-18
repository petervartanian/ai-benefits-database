"""The policy area of each benefit: one subtopic of the Comparative Agendas Project's Master Codebook."""

from __future__ import annotations

import json
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data"


def _load(name: str, empty: list | dict) -> list | dict:
    """Read one data file, or return the empty value when the file does not exist yet."""
    path = DATA / name
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else empty


# The 21 major topics in the codebook's own order, each with its subtopics (data/cap-topics.json).
TOPICS: list[dict] = _load("cap-topics.json", [])
# One reading per benefit: its subtopic and the passage of the entry that shows it (data/policy-areas.json).
READINGS: dict[str, dict] = _load("policy-areas.json", {})
SUBTOPICS: dict[int, tuple[str, str]] = {
    sub["code"]: (topic["name"], sub["name"])
    for topic in TOPICS
    for sub in topic["subtopics"]
}


def policy_of(record_id: str) -> dict | None:
    """The major topic and the subtopic of one benefit, or None while it is not yet read."""
    reading = READINGS.get(record_id)
    if not reading or reading["subtopic"] not in SUBTOPICS:
        return None
    area, subtopic = SUBTOPICS[reading["subtopic"]]
    return {"area": area, "subtopic": subtopic, "code": reading["subtopic"]}


def policy_name(record_id: str) -> str:
    """The major topic of one benefit as the filter's value."""
    reading = policy_of(record_id)
    return reading["area"] if reading else ""


def policy_counts(record_ids: list[str]) -> list[tuple[str, int]]:
    """Every major topic with its number of benefits, in the codebook's order.

    The list is empty until every benefit has a reading, so that no partial list is shown.
    """
    names = [policy_name(record_id) for record_id in record_ids]
    if not names or not all(names):
        return []
    return [(topic["name"], names.count(topic["name"])) for topic in TOPICS]
