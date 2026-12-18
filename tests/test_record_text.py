"""Checks on the text of the published records."""

import json
import re
from pathlib import Path

RECORDS = json.loads(
    (Path(__file__).resolve().parents[1] / "data" / "records.json").read_text(
        encoding="utf-8"
    )
)


def test_every_key_figure_is_verbatim_in_its_summary_or_account():
    misplaced = [
        r["id"]
        for r in RECORDS
        if r.get("metric")
        and r["metric"] not in f"{r.get('summary', '')} {r.get('account', '')}"
    ]
    assert misplaced == []


def test_no_record_cites_another_database():
    pattern = re.compile(
        r"oecd\.ai/|incidentdatabase\.ai/|OECD AI (?:Incidents|Monitor)|AI Incident Database"
    )
    cited = [
        r["id"] for r in RECORDS if pattern.search(json.dumps(r, ensure_ascii=False))
    ]
    assert cited == []


def test_every_record_names_its_broad_benefits():
    assert [r["id"] for r in RECORDS if not r.get("work_activities")] == []
