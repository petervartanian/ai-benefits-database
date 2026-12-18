from aibd import profile_store
from aibd.build import title_shown
from html import unescape
from pathlib import Path
import re

from jinja2 import Environment, FileSystemLoader
import pytest

ROOT = Path(__file__).resolve().parents[1]


def environment():
    env = Environment(loader=FileSystemLoader(ROOT / "aibd/templates"), autoescape=True)
    env.filters["field_answer_html"] = lambda text, key: text
    env.filters["home_text_html"] = lambda text: text
    env.filters["title_shown"] = title_shown
    return env


def test_field_citations_follow_display_order_not_source_id_suffixes():
    field = {
        "key": "systems[].model_name",
        "label": "Model",
        "answer": "A named model.",
        "editor_note": "",
        "source_refs": ["AIBD-0001-source-0007"],
        "links": [],
    }
    output = (
        environment()
        .get_template("_record_details.html")
        .render(
            record_view={
                "details": {
                    "sections": [{"name": "System", "fields": [field]}],
                    "absent": [],
                    "unchecked": [],
                    "withheld": [],
                }
            },
            record_sources=[
                {"source_refs": ["AIBD-0001-source-0007", "AIBD-0001-source-0009"]},
                {"source_refs": ["AIBD-0001-source-0001"]},
            ],
        )
    )
    assert 'href="#source-1"' in output
    assert 'aria-label="Source 1 for Model"' in output
    assert 'href="#source-7"' not in output
    assert 'href="#source-2"' not in output


def test_record_citation_keeps_every_word_and_links_only_the_title():
    env = environment()
    citation = (
        'A. Author. "A long study title." Journal 30(2):3982–3989 (2016). '
        "doi:10.0000/example, § 4."
    )
    output = env.get_template("_record_source.html").render(
        source_number=1,
        s={
            "citation": citation,
            "title": "A long study title.",
            "url": "https://example.org/study",
            "origin_notes": [
                {
                    "url": "https://example.org/study",
                    "contribution": "Reports the original results.",
                    "locator": "Table 2; § 4.",
                    "access_url": "https://archive.example.org/study",
                }
            ],
        },
    )
    text = unescape(re.sub(r"<[^>]+>", "", output))
    assert citation in text
    assert (
        '<a href="https://example.org/study" rel="noopener">A long study title.</a>'
        in output
    )
    assert "Reports the original results." in text
    assert "Table 2; § 4." in text
    assert 'href="https://archive.example.org/study"' in output
    assert "Access copy" in text


def test_citation_without_exact_title_retains_full_reference():
    env = environment()
    citation = "A. Author, differently capitalized title, Journal 5:23 (2026)."
    output = env.get_template("_record_source.html").render(
        source_number=1,
        s={
            "citation": citation,
            "title": "Differently Capitalized Title",
            "url": "https://example.org/study",
        },
    )
    assert citation in unescape(re.sub(r"<[^>]+>", "", output))


@pytest.mark.parametrize("title", ["Supplement", "Supplement.", "What changed?"])
def test_supporting_source_title_keeps_single_ending_punctuation(title):
    output = (
        environment()
        .get_template("_record_source.html")
        .render(
            source_number=1,
            s={
                "citation": "The original study.",
                "url": "https://example.org/study",
                "origin_notes": [
                    {
                        "title": title,
                        "url": "https://example.org/supplement",
                        "contribution": "Reports the sensitivity analysis.",
                    }
                ],
            },
        )
    )
    expected = title if title.endswith((".", "!", "?")) else title + "."
    text = unescape(re.sub(r"<[^>]+>", "", output))
    assert f"{expected} Reports the sensitivity analysis." in text
    assert ".." not in text
    assert "?." not in text


def test_harvard_study_supplement_and_repository_remain_one_numbered_work():
    import json

    from aibd.build import source_groups
    from aibd.data import load_records, load_taxonomy
    from aibd.requirements import CaseProfile

    data = ROOT / "data"
    records = load_records(data / "records.json", load_taxonomy(data / "taxonomy.json"))
    record = next(record for record in records if record.id == "AIBD-0039")
    profile = CaseProfile.model_validate_json(
        json.dumps(
            next(
                profile
                for profile in profile_store.read_bundle(data / "profiles.json")[
                    "profiles"
                ]
                if profile["case_id"] == record.id
            )
        )
    )
    source = source_groups(record, profile)[0]
    notes = source["origin_notes"]
    assert len(notes) == 3
    output = (
        environment()
        .get_template("_record_source.html")
        .render(s=source, source_number=1)
    )
    assert output.count('<li id="source-') == 1
    assert output.count('class="source-note"') == 3
    text = unescape(re.sub(r"<[^>]+>", "", output))
    for note in notes:
        assert note["contribution"] in text
        assert note["locator"] in text
        if note["url"] != source["url"]:
            assert f'href="{note["url"]}"' in output
            assert note["title"] in text


def test_reviewed_source_order_covers_every_source():
    """A source added after the review must not hide the reviewed source notes."""
    import json

    profiles = profile_store.read_bundle(ROOT / "data" / "profiles.json")["profiles"]
    short = []
    for profile in profiles:
        field = profile["fields"].get("sources[].upstream_sources") or {}
        data = (field.get("value") or {}).get("data") or {}
        order = data.get("retained_source_order")
        ids = profile.get("source_ids") or []
        if isinstance(order, list) and order and ids[: len(order)] == order:
            if len(order) < len(ids):
                short.append(profile["case_id"])
    assert short == []
