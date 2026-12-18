"""The lazy search index contains public answers, with their field labels."""

import json
from pathlib import Path
import shutil
import subprocess

import pytest

from aibd.build import search_fields, search_index, SEARCH_SKIP_LABELS
from aibd.data import load_records, load_taxonomy
from aibd.field_views import profile_groups
from aibd.requirements import (
    Resolution,
    load_profiles,
    load_requirement_catalog,
    public_profile,
)

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"


def test_search_includes_public_field_answers_and_notes_without_raw_profile_values():
    catalog = load_requirement_catalog(DATA / "requirements.json")
    records = load_records(DATA / "records.json", load_taxonomy(DATA / "taxonomy.json"))
    record = records[0]
    profiles = load_profiles(
        DATA / "profiles.json", [r.model_dump(mode="json") for r in records], catalog
    )
    profile = profiles[record.id].model_copy(deep=True)
    profile.fields["systems[].model_name"] = Resolution.model_validate(
        {
            "state": "withheld",
            "review_state": "reviewed",
            "coverage": "complete",
            "value": {"kind": "text", "text": "SecretModelDoNotPublish"},
            "reason": "PrivateSourceDoNotPublish",
            "provenance": {"kind": "curatorial", "basis": "PrivateBasisDoNotPublish"},
        }
    )
    groups = profile_groups(catalog, public_profile(profile), record)
    fields = search_fields(record, groups)
    index = search_index({record.id: fields})
    serialized = json.dumps(index)
    assert "SecretModelDoNotPublish" not in serialized
    assert "PrivateSourceDoNotPublish" not in serialized
    assert "PrivateBasisDoNotPublish" not in serialized
    for group in groups:
        for field in group["fields"]:
            if field["display_label"] in SEARCH_SKIP_LABELS:
                # The generated grade sentence stays out of the index.
                assert not any(label == field["display_label"] for label, _ in fields)
                continue
            assert any(label == field["display_label"] for label, _ in fields)
            if field["editor_note"]:
                assert any(label.endswith("editor’s note") for label, _ in fields)
    assert len(index["labels"]) >= 80
    assert index["version"] == 2
    assert record.id in index["records"]


def test_search_pools_repeated_answers_without_merging_field_labels():
    index = search_index(
        {
            "AIBD-0001": [("System", "Not reported"), ("Model", "Not reported")],
            "AIBD-0002": [("Model", "Not reported"), ("System", "Named product")],
        }
    )
    assert index["values"] == ["Not reported", "Named product"]
    assert index["labels"] == ["System", "Model"]
    assert index["records"]["AIBD-0001"] == [[0, 0], [1, 0]]


@pytest.mark.skipif(
    not shutil.which("node"), reason="Node.js is required for the pure search checks."
)
def test_browser_search_logic():
    subprocess.run(["node", str(ROOT / "tests/browser/search.test.cjs")], check=True)
