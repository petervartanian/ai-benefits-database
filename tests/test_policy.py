import json
from pathlib import Path

from aibd import policy

ROOT = Path(__file__).resolve().parents[1]


def test_codebook_lists_each_subtopic_under_one_major_topic():
    topics = json.loads((ROOT / "data/cap-topics.json").read_text(encoding="utf-8"))
    assert len(topics) == 21
    codes = [sub["code"] for topic in topics for sub in topic["subtopics"]]
    assert len(codes) == len(set(codes)) == 213
    for topic in topics:
        assert all(sub["code"] // 100 == topic["code"] for sub in topic["subtopics"])


def test_counts_wait_until_every_benefit_is_read(monkeypatch):
    monkeypatch.setattr(policy, "READINGS", {"AIBD-0001": {"subtopic": 333}})
    assert policy.policy_of("AIBD-0001") == {
        "area": "Health",
        "subtopic": policy.SUBTOPICS[333][1],
        "code": 333,
    }
    assert policy.policy_name("AIBD-0002") == ""
    assert policy.policy_counts(["AIBD-0001", "AIBD-0002"]) == []
    counts = policy.policy_counts(["AIBD-0001"])
    assert len(counts) == 21
    assert dict(counts)["Health"] == 1
    assert sum(n for _, n in counts) == 1


def test_readings_name_real_subtopics_and_quote_the_entry():
    for record_id, reading in policy.READINGS.items():
        assert reading["subtopic"] in policy.SUBTOPICS, record_id
        assert reading["quote"].strip(), record_id
        assert reading["field"] in ("headline", "summary", "purpose"), record_id


def test_every_region_in_the_rows_has_its_map():
    from aibd.places import region_countries

    maps = json.loads((ROOT / "data/region-maps.json").read_text(encoding="utf-8"))
    for label, name in maps.items():
        assert (ROOT / "aibd/static/regions" / name).is_file(), label
        assert region_countries(label), label
    assert len(region_countries("Sub-Saharan Africa")) < len(region_countries("Africa"))


def test_hidden_grades_leave_the_data_whole(tmp_path):
    import csv

    from aibd.build import build

    data = ROOT / "data"
    shown = build(data / "records.json", tmp_path, data / "taxonomy.json", data / "site.json")
    site = json.loads((data / "site.json").read_text(encoding="utf-8"))
    hidden = set(site.get("hidden_grades") or [])
    assert all(record.evidence_word not in hidden for record in shown)
    with (tmp_path / "data/records.csv").open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    every = json.loads((data / "records.json").read_text(encoding="utf-8"))
    every = every["records"] if isinstance(every, dict) else every
    # The table keeps every benefit, and each hidden one keeps its address.
    assert len(rows) == len(every)
    if hidden:
        gone = next(row["id"] for row in rows if row["id"] not in {record.id for record in shown})
        page = (tmp_path / "benefit" / f"{gone}.html").read_text(encoding="utf-8")
        assert "is not shown for now" in page and 'name="robots" content="noindex"' in page
        door = (tmp_path / "index.html").read_text(encoding="utf-8")
        assert f">{len(shown):,} benefit" in door
