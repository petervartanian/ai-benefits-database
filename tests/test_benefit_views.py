from aibd import profile_store
import csv
from html.parser import HTMLParser
import json
from pathlib import Path

from jinja2 import Environment, FileSystemLoader
import pytest

from aibd.benefits import BENEFIT_FIELD, benefits_from_profile
from aibd.requirements import SCHEMES_WITHHELD
from aibd.build import (
    COMPARISON_LABELS,
    GROUP_WORDS,
    LATER_LABELS,
    comparison_key,
    exact_magnitude,
    field_answer_html,
    flag_of,
    independent_key,
    learns_key,
    later_key,
    logo_box,
    logo_thumb,
    fmt_date,
    headline_html,
    home_text_html,
    mobile,
    sector_icon,
    broad_icon,
    reported,
    mark_words,
    plain,
    search_fields,
    source_groups,
)
from aibd.field_views import profile_groups
from aibd.record_view import record_view
from aibd.export import write_exports
from aibd.models import Record
from aibd.requirements import (
    CASE_KEYS,
    INTERNAL_KEYS,
    CaseProfile,
    load_collections,
    load_requirement_catalog,
    public_profile,
)

ROOT = Path(__file__).resolve().parents[1]


class Markup(HTMLParser):
    """Inspect visible benefit items and their ancestors without a browser."""

    def __init__(self, html):
        super().__init__()
        self.nodes = []
        self.stack = []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        node = {
            "tag": tag,
            "attrs": dict(attrs),
            "ancestors": list(self.stack),
            "text": [],
        }
        self.nodes.append(node)
        if tag not in {"br", "img", "input", "hr", "meta", "link"}:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        self.handle_endtag(tag)

    def handle_endtag(self, tag):
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index]["tag"] == tag:
                self.stack = self.stack[:index]
                return

    def handle_data(self, value):
        for node in self.stack:
            node["text"].append(value)

    def with_class(self, name):
        return [
            node
            for node in self.nodes
            if name in node["attrs"].get("class", "").split()
        ]

    def within(self, parent, tag=None):
        return [
            node
            for node in self.nodes
            if any(ancestor is parent for ancestor in node["ancestors"])
            and (tag is None or node["tag"] == tag)
        ]


@pytest.fixture
def example():
    raw_record = next(
        r
        for r in json.loads((ROOT / "data/records.json").read_text())
        if r["id"] == "AIBD-0042"
    )
    raw_profile = next(
        p
        for p in profile_store.read_bundle(ROOT / "data/profiles.json")["profiles"]
        if p["case_id"] == "AIBD-0042"
    )
    record = Record.model_validate(raw_record)
    profile = CaseProfile.model_validate_json(json.dumps(raw_profile))
    catalog = load_requirement_catalog(ROOT / "data/requirements.json")
    return record, profile, catalog


def environment(sources):
    env = Environment(loader=FileSystemLoader(ROOT / "aibd/templates"), autoescape=True)
    env.filters.update(
        sources=lambda record: sources,
        headline_html=headline_html,
        home_text_html=home_text_html,
        field_answer_html=field_answer_html,
        plain=plain,
        chronology=lambda record: None,
        sector=lambda record: record.domain,
        region_map=lambda label: None,
        row_place=lambda record: (
            {"kind": "countries", "countries": [record.location], "title": ""}
            if record.location
            else {"kind": "none"}
        ),
        country=lambda record: record.location,
        countries=lambda record: [record.location] if record.location else ["Unstated"],
        developer=lambda record: record.developer,
        deployer_short=lambda record: record.deployer,
        evidence=lambda record: record.evidence_word,
        evidence_phrase=lambda word: word,
        blob=lambda record: record.summary,
        comparison_key=comparison_key,
        later_key=later_key,
        independent_key=independent_key,
        learns_key=learns_key,
        exact_magnitude=exact_magnitude,
        flag=flag_of,
        logo_thumb=logo_thumb,
        logo_box=logo_box,
        reported=reported,
    )
    env.globals.update(
        group_words=GROUP_WORDS,
        comparison_labels=COMPARISON_LABELS,
        later_labels=LATER_LABELS,
        mobile=mobile,
        sector_icon=sector_icon,
        broad_icon=broad_icon,
        mark_words=mark_words,
        identity=lambda *args: "",
        country=lambda *args: "",
        case_date=lambda *args: "",
        review_dates=lambda *args: "",
    )
    return env


def context(example, sources=None):
    record, profile, catalog = example
    sources = sources if sources is not None else source_groups(record, profile)
    public = public_profile(profile)
    return {
        "r": record,
        "root": "",
        "page": "cases",
        "case_profile": public,
        "profile_groups": profile_groups(catalog, public, record),
        "record_sources": sources,
        "benefit_bundles": {record.id: benefits_from_profile(public)},
        "place_keys": {record.id: ("United Kingdom", "United Kingdom")},
    }


def assert_separate_marks(markup):
    items = markup.with_class("benefit-item")
    assert len(items) == 2
    for item, depth in zip(items, (5, 2)):
        marks = markup.within(item, "svg")
        assert len(marks) == 1
        assert f"Depth {depth} for a person" in marks[0]["attrs"]["aria-label"]
        groups = markup.within(item, "g")
        assert len(groups) == 1
        # Both benefits were studied: independent, so drawn in a plain outline.
        assert groups[0]["attrs"]["class"] == f"d{depth} conf-medium"
        assert not any(
            ancestor["tag"] in {"details", "template"} or "hidden" in ancestor["attrs"]
            for ancestor in item["ancestors"]
        )
    return items


def assert_one_mark(markup):
    """A row with several benefits lists like every other row: one mark, one summary (7 Nov 2026)."""
    assert not markup.with_class("benefit-item")
    guides = markup.with_class("case-rating-guide")
    assert len(guides) == 1
    assert len(markup.within(guides[0], "svg")) == 1
    return guides[0]


def test_data_list_keeps_the_bundled_record_in_one_ordinary_row(example):
    ctx = context(example)
    html = environment(ctx["record_sources"]).get_template("_case_row.html").render(ctx)
    markup = Markup(html)
    parents = [node for node in markup.nodes if "data-row" in node["attrs"]]
    assert len(parents) == 1
    assert parents[0]["attrs"]["data-id"] == "AIBD-0042"
    assert_one_mark(markup)
    assert markup.with_class("case-summary")
    assert len(markup.with_class("case-select")) == 1


def test_bundled_case_keeps_benefits_in_the_table_title_cell(example):
    ctx = context(example)
    html = environment(ctx["record_sources"]).get_template("_case_row.html").render(ctx)
    markup = Markup(html)
    heading = markup.with_class("case-heading")[0]
    assert not markup.with_class("benefit-bundle")
    assert not markup.with_class("case-status")
    assert len(markup.within(heading, "h3")) == 1
    assert len(markup.with_class("meta")) == 1
    meta = [
        "".join(span["text"])
        for span in markup.within(markup.with_class("meta")[0], "span")
    ]
    # Field and date, then a later outcome only when it is a warning. The evidence grade is
    # not written out, because the row's mark draws it.
    assert ctx["r"].claim_status not in meta
    # The row's countries close the line, after the later outcome.
    place = ctx["r"].location
    facts = [text for text in meta if place not in text]
    assert facts[-1] == "Later challenged"
    assert place in meta[-1]
    # Field, date, then the warning. The magnitude stays off the row; Nilometer carries it.
    assert len(facts) == 3
    assert not any(text.startswith("Magnitude") for text in meta)
    assert_one_mark(markup)


def test_row_mark_draws_the_record_not_a_benefit(example):
    ctx = context(example)
    record = ctx["r"]
    assert (record.evidence_word, record.confidence) == ("studied", "medium")
    benefits = ctx["benefit_bundles"][record.id]
    benefits[1] = benefits[1].model_copy(update={"evidence_word": "claimed"})
    html = environment(ctx["record_sources"]).get_template("_case_row.html").render(ctx)
    markup = Markup(html)
    # The row draws the record's own mark: its deepest rating and its grade, not a benefit's.
    guide = assert_one_mark(markup)
    assert markup.within(guide, "g")[0]["attrs"]["class"] == "d5 conf-medium"
    paths = [path["attrs"]["class"] for path in markup.within(guide, "path")]
    assert paths[-3:] == ["mk-ground", "evidence-hatch", "evidence-line line-solid"]


@pytest.mark.parametrize("slug", ["querist", "viator", "adyt", "chanticleer"])
def test_collection_rows_keep_the_bundle_visible_before_other_details(example, slug):
    ctx = context(example)
    ctx.update(
        collection={"slug": slug},
        entry={"filters": {}, "reason": "", "details": []},
        item={
            "summary_label": "Evidence",
            "summary": "The trial measured recovery and mortality.",
            "summary_url": None,
            "jurisdictions": ["United Kingdom"],
            "comparison": {"available": False},
            "documents": [],
        },
        benefit_names={},
        evidence_names={"studied": "Independently studied"},
    )
    html = (
        environment(ctx["record_sources"])
        .get_template("_collection_case.html")
        .render(ctx)
    )
    markup = Markup(html)
    assert (
        len([node for node in markup.nodes if "data-collection-row" in node["attrs"]])
        == 1
    )
    assert_separate_marks(markup)


def test_findings_link_each_benefit_to_its_reordered_sources(example):
    record, profile, catalog = example
    public = public_profile(profile)
    sources = list(reversed(source_groups(record, profile)))
    benefits = benefits_from_profile(public)
    view = record_view(
        record,
        public,
        profile_groups(catalog, public, record),
        sources,
        benefits,
        fmt_date,
    )
    benefit_rows = [row for row in view["findings"] if row["id"]]
    assert [row["id"] for row in benefit_rows] == [b.id for b in benefits]
    # Groups that no benefit covers follow, each with the record's own rating.
    covered = {rating.group for benefit in benefits for rating in benefit.ratings}
    assert [row["marks"][0]["group"] for row in view["findings"] if not row["id"]] == [
        rating.group.value for rating in record.ratings if rating.group not in covered
    ]
    for row, benefit in zip(benefit_rows, benefits):
        expected = [
            index
            for index, source in enumerate(sources, 1)
            if set(source["source_refs"]) & set(benefit.source_refs)
        ]
        assert row["sources"] == expected
        assert [mark["group"] for mark in row["marks"]] == [
            rating.group.value for rating in benefit.ratings
        ]


def test_search_contains_each_benefit_even_when_display_summary_is_stale(example):
    record, profile, catalog = example
    public = public_profile(profile)
    public["fields"][BENEFIT_FIELD]["display"] = {"answer": "Old combined summary."}
    groups = profile_groups(catalog, public, record)
    indexed = search_fields(record, groups)
    answer = next(
        field["answer"]
        for group in groups
        for field in group["fields"]
        if field["key"] == BENEFIT_FIELD
    )
    for benefit in benefits_from_profile(public):
        assert benefit.title in answer and benefit.statement in answer
        assert any(
            benefit.title in value and benefit.statement in value
            for _, value in indexed
        )
    assert "Old combined summary." not in answer


def test_withheld_benefits_never_enter_html_or_search(example):
    record, profile, catalog = example
    raw = profile.model_dump(mode="json")
    resolution = raw["fields"][BENEFIT_FIELD]
    resolution["state"] = "withheld"
    resolution["reason"] = "Publication permission was withdrawn."
    resolution["display"] = {"answer": "PRIVATE BENEFIT SUMMARY"}
    for benefit in resolution["value"]["data"]["benefits"]:
        benefit["title"] = "PRIVATE BENEFIT TITLE"
        benefit["statement"] = "PRIVATE BENEFIT SENTENCE"
    private_profile = CaseProfile.model_validate_json(json.dumps(raw))
    ctx = context((record, private_profile, catalog))
    view = record_view(
        record,
        ctx["case_profile"],
        ctx["profile_groups"],
        ctx["record_sources"],
        benefits_from_profile(ctx["case_profile"]),
        fmt_date,
    )
    html = (
        environment(ctx["record_sources"])
        .get_template("_record_details.html")
        .render({**ctx, "record_view": view})
    )
    indexed = search_fields(record, ctx["profile_groups"])
    assert all(not row["id"] for row in view["findings"])
    assert "PRIVATE BENEFIT" not in html
    assert "PRIVATE BENEFIT" not in json.dumps(view, default=str)
    assert "PRIVATE BENEFIT" not in json.dumps(indexed)
    assert "PRIVATE BENEFIT" not in json.dumps(ctx["case_profile"])


def test_csv_and_json_keep_benefits_bundled_under_one_record(example, tmp_path):
    record, profile, catalog = example
    collections = load_collections(ROOT / "data/collections.json", catalog)
    write_exports([record], tmp_path, {record.id: profile}, catalog, collections)
    with (tmp_path / "data/records.csv").open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 1
    assert rows[0]["id"] == record.id
    csv_benefits = json.loads(rows[0]["benefits"])
    # The CSV leaves out the other schemes' fields, as the published profile does.
    expected = [
        {
            k: v
            for k, v in item.model_dump(mode="json").items()
            if k not in SCHEMES_WITHHELD
        }
        for item in benefits_from_profile(profile)
    ]
    assert csv_benefits == expected
    exported = json.loads((tmp_path / "data/records.json").read_text())
    assert len(exported) == 1
    assert benefits_from_profile(exported[0]["profile"]) == [
        benefit.model_copy(update={"benefit_type": None})
        for benefit in benefits_from_profile(profile)
    ]
