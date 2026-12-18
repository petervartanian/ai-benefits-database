from pathlib import Path

from aibd.build import source_groups
from aibd.data import load_records, load_taxonomy

DATA = Path(__file__).resolve().parents[1] / "data"


def sample():
    return load_records(DATA / "records.json", load_taxonomy(DATA / "taxonomy.json"))[0]


def test_context_and_contrary_sources_are_not_presented_as_support():
    record = sample()
    context = record.evidence[0].model_copy(
        update={"supports_benefit": False, "written_by": "independent"}
    )
    groups = source_groups(record.model_copy(update={"evidence": [context]}))
    assert groups[0]["authorship_label"] == "By authors with no tie to the system"
    assert groups[0]["supports_benefit"] is False


def test_multiple_passages_do_not_become_multiple_publications():
    record = sample()
    first = record.evidence[0].model_copy(
        update={"supports_benefit": False, "quote": "A methodological limitation."}
    )
    second = first.model_copy(
        update={"supports_benefit": True, "quote": "The reported finding."}
    )
    groups = source_groups(record.model_copy(update={"evidence": [first, second]}))
    assert len(groups) == 1
    assert groups[0]["supports_benefit"] is True
    assert groups[0]["quotes"] == [first.quote, second.quote]


def test_developer_authorship_is_not_renamed_as_independent():
    record = sample()
    evidence = record.evidence[0].model_copy(update={"written_by": "makers"})
    group = source_groups(record.model_copy(update={"evidence": [evidence]}))[0]
    assert group["authorship_label"] == "By the makers"
