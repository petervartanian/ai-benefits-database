from html import unescape
from pathlib import Path
import csv
import json
import datetime as dt
import re

import pytest
from markupsafe import escape

from aibd.modes import MODE_NAV, mode_letter
from pydantic import HttpUrl

from aibd.build import (
    KIND_LABELS,
    LINE_END,
    LINE_START,
    build,
    case_date_review,
    compare_fields,
    door_features,
    fmt_date,
    headline_html,
    home_sources,
    home_metadata,
    latest,
    latest_item,
    plain,
    source_groups,
    timeline_marks,
)
from aibd.data import DatasetError, load_records, load_taxonomy
from aibd.curated_collections import build_curated_collections
from aibd.requirements import (
    Provenance,
    Resolution,
    load_profiles,
    load_requirement_catalog,
    migrate_snapshot,
)

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"


@pytest.fixture(scope="module")
def dated_case():
    records = load_records(DATA / "records.json", load_taxonomy(DATA / "taxonomy.json"))
    return next(record for record in records if record.id == "AIBD-0209")


def test_latest_orders_case_dates_instead_of_induction_dates(dated_case) -> None:
    older = dated_case.model_copy(
        update={
            "id": "AIBD-9998",
            "date_observed": dt.date(2024, 12, 31),
            "revisions": [
                dated_case.revisions[0].model_copy(
                    update={"date": dt.date(2026, 10, 24)}
                )
            ],
        }
    )
    newer = dated_case.model_copy(
        update={
            "id": "AIBD-9999",
            "date_observed": dt.date(2025, 6, 9),
            "revisions": [
                dated_case.revisions[0].model_copy(
                    update={"date": dt.date(2025, 6, 10)}
                )
            ],
        }
    )
    groups = latest([older, newer])
    assert [group["year"] for group in groups] == [2025, 2024]
    assert [item["r"].id for group in groups for item in group["items"]] == [
        newer.id,
        older.id,
    ]
    assert latest([older, newer], n=1)[0]["items"][0]["r"].id == newer.id


@pytest.mark.parametrize(
    ("status", "label"),
    [
        (None, "Category not assigned"),
        ("reported", "Realized"),
        ("intended", "Intended"),
        ("mixed", "Partly realized"),
        ("unclear", "Unclear"),
    ],
)
def test_comparison_preserves_the_recorded_benefit_category(
    dated_case, status, label
) -> None:
    record = dated_case.model_copy(update={"benefit_status": status})
    assert compare_fields(record)["status"] == label
    assert record.benefit_status == status


@pytest.mark.parametrize("state", ["value_present", "unresolved"])
def test_record_view_does_not_invent_an_unassigned_benefit_status(
    dated_case, state
) -> None:
    from aibd.record_view import record_view

    record = dated_case.model_copy(update={"benefit_status": None})
    basis = {"answer": "The source describes the benefit as planned."}
    profile = {
        "fields": {
            "outcomes[].status": {
                "state": state,
                "review_state": "reviewed",
                "display": basis if state == "value_present" else None,
            }
        },
        "families": {},
    }
    view = record_view(record, profile, [], [], [], fmt_date)
    assert view["status"] == "Not assigned"
    assert view["status_basis"] == (basis["answer"] if state == "value_present" else "")
    assert record.benefit_status is None


def test_source_groups_keep_every_quote_with_the_document_count(dated_case) -> None:
    first = dated_case.evidence[0].model_copy(
        update={
            "kind": "news report",
            "written_by": "independent",
            "url": "https://example.org/interview",
            "quote": "First passage.",
        }
    )
    second = first.model_copy(
        update={"url": "http://www.example.org/interview/", "quote": "Second passage."}
    )
    record = dated_case.model_copy(update={"evidence": [first, second]})

    groups = source_groups(record)
    assert len(groups) == 1
    assert groups[0]["quotes"] == ["First passage.", "Second passage."]
    assert record.claim_basis.startswith("Sources: one independent news report.")


@pytest.fixture
def reviewed_source_order(dated_case):
    original = dated_case.evidence[0].model_copy(
        update={
            "kind": "press release",
            "written_by": "deployer",
            "url": HttpUrl("https://example.org/original"),
            "date": dated_case.date_observed,
        }
    )
    additional = original.model_copy(
        update={
            "kind": "news report",
            "written_by": "independent",
            "url": HttpUrl("https://example.org/additional-reporting"),
        }
    )
    record = dated_case.model_copy(
        update={
            "evidence": [original, additional],
            "date_basis": "unassessed",
            "date_precision": "unassessed",
        }
    )
    catalog = load_requirement_catalog(DATA / "requirements.json")
    profiles, _ = migrate_snapshot([record.model_dump(mode="json")], catalog)
    profile = profiles.profiles[0]
    profile.fields["sources[].upstream_sources"] = Resolution.model_validate(
        {
            "state": "value_present",
            "review_state": "reviewed",
            "coverage": "complete",
            "value": {
                "kind": "structured",
                "data": {
                    "origins": [
                        {
                            "source_refs": profile.source_ids[:1],
                            "display_name": "U.S. Central Command",
                        }
                    ]
                },
            },
            "provenance": {
                "kind": "source_review",
                "basis": "Both sources were read and their contributions assessed.",
                "source_refs": profile.source_ids,
                "record_fields": ["evidence"],
                "reviewed_on": dt.date(2026, 10, 24),
            },
        }
    )
    return record, profile


def test_reviewed_source_order_leads_without_changing_confidence(
    reviewed_source_order,
) -> None:
    record, profile = reviewed_source_order
    profiles = {record.id: profile}
    original = str(record.evidence[0].url)
    additional = str(record.evidence[1].url)

    assert [source["url"] for source in source_groups(record, profile)] == [
        original,
        additional,
    ]
    assert source_groups(record)[0]["url"] == additional
    assert source_groups(record, profile)[0]["display_name"] == "U.S. Central Command"
    assert source_groups(record, profile)[1]["display_name"] == record.evidence[1].title
    assert [source["url"] for source in home_sources(record, profile)] == [original]
    assert latest_item(record, profile)["source"]["url"] == original
    assert (
        latest([record], profiles=profiles)[0]["items"][0]["source"]["url"] == original
    )
    unrated = record.model_copy(
        update={
            "ratings": [
                rating.model_copy(update={"depth": None}) for rating in record.ratings
            ]
        }
    )
    assert (
        door_features([unrated], profiles=profiles)[1][0]["source"]["url"] == original
    )
    assert record.confidence == "medium"
    assert record.evidence_word == "reported"


def test_homepage_supporting_sources_keep_the_lead_and_each_publication_date(
    reviewed_source_order,
) -> None:
    record, profile = reviewed_source_order
    record.evidence[1].date = record.date_observed - dt.timedelta(days=365)
    before = latest_item(record, profile)
    profile.fields["sources[].upstream_sources"].value.data["homepage_source_refs"] = [
        profile.source_ids[1],
        profile.source_ids[0],
        profile.source_ids[1],
    ]

    shown = home_sources(record, profile, lead_source=before["source"])
    assert [source["url"] for source in shown] == [
        str(evidence.url) for evidence in record.evidence
    ]
    assert [source["date"] for source in shown] == [
        evidence.date for evidence in record.evidence
    ]
    assert latest_item(record, profile) == before
    assert record.source_count == 2


def test_unreviewed_homepage_selection_cannot_add_a_source(
    reviewed_source_order,
) -> None:
    record, profile = reviewed_source_order
    review = profile.fields["sources[].upstream_sources"]
    review.value.data["homepage_source_refs"] = profile.source_ids
    review.review_state = "record_mapped"

    selected = home_sources(record, profile)
    assert len(selected) == 1
    assert selected[0]["url"] == source_groups(record)[0]["url"]
    assert selected[0]["source_refs"] == [profile.source_ids[1]]


def test_newest_keeps_the_unreviewed_source_that_establishes_chronology(
    reviewed_source_order,
) -> None:
    record, profile = reviewed_source_order
    profile.fields["sources[].upstream_sources"].review_state = "record_mapped"
    record.evidence[1].date = record.date_observed + dt.timedelta(days=1)
    item = latest_item(record, profile)

    assert source_groups(record, profile)[0]["url"] == str(record.evidence[1].url)
    assert item["source"]["url"] == str(record.evidence[0].url)
    shown = home_sources(record, profile, lead_source=item["source"])
    assert len(shown) == 1
    assert shown[0]["url"] == str(record.evidence[0].url)
    assert shown[0]["date"] == record.date_observed


@pytest.mark.parametrize("refs", [["unknown-source"], "not-a-list", [None]])
def test_invalid_homepage_source_selection_stops_publication(
    reviewed_source_order, refs
) -> None:
    record, profile = reviewed_source_order
    profile.fields["sources[].upstream_sources"].value.data[
        "homepage_source_refs"
    ] = refs

    with pytest.raises(ValueError, match=record.id):
        home_sources(record, profile)


def test_homepage_source_excerpts_do_not_repeat_the_same_work(
    reviewed_source_order,
) -> None:
    record, profile = reviewed_source_order
    record.evidence[1] = record.evidence[0].model_copy(
        update={"quote": "Another passage from the same work."}
    )
    profile.fields["sources[].upstream_sources"].value.data["homepage_source_refs"] = [
        profile.source_ids[1],
        profile.source_ids[0],
    ]

    shown = home_sources(record, profile)
    assert len(shown) == 1
    assert shown[0]["source_refs"] == profile.source_ids
    assert shown[0]["url"] == str(record.evidence[0].url)
    assert "Another passage from the same work." in shown[0]["quotes"]
    assert record.source_count == 1


@pytest.mark.parametrize(
    "change",
    [
        {"review_state": "record_mapped"},
        {"coverage": "partial"},
        {"provenance": {"kind": "curatorial"}},
        {"provenance": {"reviewed_on": None}},
    ],
)
def test_incomplete_source_review_retains_existing_rank(reviewed_source_order, change):
    record, profile = reviewed_source_order
    review = profile.fields["sources[].upstream_sources"]
    if "provenance" in change:
        change = {
            "provenance": review.provenance.model_copy(update=change["provenance"])
        }
    profile.fields["sources[].upstream_sources"] = review.model_copy(update=change)

    assert source_groups(record, profile)[0]["url"] == str(record.evidence[1].url)


def test_reviewed_lead_and_chronology_keep_their_own_sources(
    reviewed_source_order,
) -> None:
    record, profile = reviewed_source_order
    record.evidence[0].date = record.date_observed + dt.timedelta(days=1)

    assert source_groups(record, profile)[0]["url"] == str(record.evidence[0].url)
    item = latest_item(record, profile)
    assert item["source"]["url"] == str(record.evidence[0].url)
    assert item["date_source"]["url"] == str(record.evidence[1].url)
    assert item["date"] == record.date_observed


def test_partial_access_can_preserve_explicitly_reviewed_order(reviewed_source_order):
    record, profile = reviewed_source_order
    review = profile.fields["sources[].upstream_sources"]
    profile.fields["sources[].upstream_sources"] = Resolution.model_validate(
        {
            **review.model_dump(),
            "coverage": "partial",
            "value": {
                "kind": "structured",
                "data": {
                    "lead_source_ref": profile.source_ids[0],
                    "retained_source_order": profile.source_ids,
                    "limitations": ["The original appendix remains unavailable."],
                },
            },
        }
    )
    assert source_groups(record, profile)[0]["url"] == str(record.evidence[0].url)
    profile.fields["sources[].upstream_sources"].value.data[
        "retained_source_order"
    ] = []
    assert source_groups(record, profile)[0]["url"] == str(record.evidence[1].url)


def test_publication_date_can_link_an_earlier_version_without_counting_it_twice(
    reviewed_source_order,
):
    record, profile = reviewed_source_order
    for source in record.evidence:
        source.date = record.date_observed + dt.timedelta(days=5)
    review = profile.fields["sources[].upstream_sources"]
    profile.fields["sources[].upstream_sources"] = Resolution.model_validate(
        {
            **review.model_dump(),
            "value": {
                "kind": "structured",
                "data": {
                    "chronology_source": {
                        "url": "https://example.org/first-version",
                        "title": "Original version",
                        "date": record.date_observed.isoformat(),
                    }
                },
            },
        }
    )
    item = latest_item(record, profile)
    assert item["source"]["url"] == str(record.evidence[0].url)
    assert item["date_source"]["url"] == "https://example.org/first-version"
    assert item["date"] == record.date_observed
    assert record.source_count == 2


def test_latest_excludes_source_access_even_with_matching_evidence(dated_case) -> None:
    checked = dt.date(2026, 10, 24)
    record = dated_case.model_copy(
        update={
            "date_observed": checked,
            "date_basis": "source access",
            "evidence": [dated_case.evidence[0].model_copy(update={"date": checked})],
        }
    )
    assert latest_item(record) is None
    assert latest([record]) == []


def test_latest_uses_matching_publication_not_newer_unrelated_evidence(
    dated_case,
) -> None:
    published = dt.date(2025, 6, 9)
    matching = dated_case.evidence[0].model_copy(
        update={
            "date": published,
            "url": "https://example.org/case",
            "kind": "news report",
        }
    )
    unrelated = dated_case.evidence[0].model_copy(
        update={
            "date": dt.date(2026, 10, 24),
            "url": "https://example.org/background",
            "kind": "peer-reviewed study",
        }
    )
    record = dated_case.model_copy(
        update={
            "date_observed": published,
            "date_basis": "unassessed",
            "date_precision": "unassessed",
            "evidence": [unrelated, matching],
        }
    )
    item = latest_item(record)
    assert item is not None
    assert item["date"] == published
    assert item["date_display"] == "June 9, 2025"
    assert item["date_iso"] == "2025-06-09"
    assert item["date_label"] == "Source published"
    assert item["source"]["url"] == "https://example.org/case"


def test_latest_excludes_an_unassessed_date_without_matching_evidence(
    dated_case,
) -> None:
    record = dated_case.model_copy(
        update={
            "date_observed": dt.date(2026, 10, 24),
            "date_basis": "unassessed",
            "date_precision": "unassessed",
        }
    )
    assert latest_item(record) is None
    assert latest([record]) == []


@pytest.mark.parametrize(
    ("basis", "precision", "observed", "display", "iso", "label"),
    [
        ("event", "year", dt.date(2025, 1, 1), "2025", "2025", "Observed"),
        (
            "source information",
            "month",
            dt.date(2026, 7, 1),
            "July 2026",
            "2026-07",
            "Source information as of",
        ),
        (
            "source publication",
            "day",
            dt.date(2026, 7, 14),
            "July 14, 2026",
            "2026-07-14",
            "Source published",
        ),
    ],
)
def test_latest_preserves_assessed_date_basis_and_precision(
    dated_case, basis, precision, observed, display, iso, label
) -> None:
    record = dated_case.model_copy(
        update={
            "date_observed": observed,
            "date_basis": basis,
            "date_precision": precision,
        }
    )
    item = latest_item(record)
    assert item is not None
    assert item["date"] == observed
    assert item["date_display"] == display
    assert item["date_iso"] == iso
    assert item["date_label"] == label


def test_case_date_review_does_not_use_revision_or_unrelated_review_dates() -> None:
    raw = json.loads((DATA / "records.json").read_text())[0]
    catalog = load_requirement_catalog(DATA / "requirements.json")
    profiles, _ = migrate_snapshot([raw], catalog)
    profile = profiles.profiles[0]
    assert case_date_review(profile) is None
    resolution = profile.fields["record_dates"]
    provenance = Provenance(
        kind="source_review",
        basis="The source establishes the event date.",
        record_fields=["date_observed", "date_basis", "date_precision"],
        source_refs=profile.source_ids[:1],
        reviewed_on=dt.date(2026, 10, 23),
    )
    profile.fields["record_dates"] = resolution.model_copy(
        update={"review_state": "reviewed", "provenance": provenance}
    )
    assert case_date_review(profile) == dt.date(2026, 10, 23)
    profile.fields["record_dates"].provenance = provenance.model_copy(
        update={"record_fields": ["revisions"]}
    )
    assert case_date_review(profile) is None
    profile.fields["record_dates"].provenance = provenance
    profile.fields["record_dates"].review_state = "record_mapped"
    assert case_date_review(profile) is None


def test_home_metadata_preserves_date_basis_and_unknown_geography(dated_case) -> None:
    record = dated_case.model_copy(
        update={
            "developer_country": "South Korea",
            "location": "Not stated in the read reports",
            "date_basis": "source publication",
            "date_precision": "month",
            "date_observed": dt.date(2026, 10, 1),
        }
    )
    metadata = home_metadata(record)
    assert metadata["date_label"] == "≤"
    assert metadata["chronology"]["date_display"] == "October 2026"
    assert metadata["chronology"]["date_iso"] == "2026-10"
    assert metadata["places"][0]["countries"] == ["South Korea"]
    assert metadata["places"][1]["countries"] == []
    record.date_basis = "event"
    assert home_metadata(record)["date_label"] == ""
    record.date_basis = "source access"
    assert home_metadata(record)["chronology"] is None


def test_home_metadata_requires_review_for_geographic_overrides(dated_case) -> None:
    catalog = load_requirement_catalog(DATA / "requirements.json")
    profiles, _ = migrate_snapshot([dated_case.model_dump(mode="json")], catalog)
    profile = profiles.profiles[0]
    profile.fields["places[]"] = Resolution.model_validate(
        {
            "state": "value_present",
            "review_state": "reviewed",
            "value": {
                "kind": "structured",
                "data": {
                    "developer_jurisdictions": ["Austria", "Italy", "Austria"],
                    "case_jurisdictions": [],
                    "location_label": "Research location",
                },
            },
            "provenance": {
                "kind": "source_review",
                "basis": "Original research geography reviewed.",
                "source_refs": profile.source_ids,
                "reviewed_on": dt.date(2026, 10, 25),
            },
        }
    )
    places = home_metadata(dated_case, profile)["places"]
    assert places[0]["countries"] == ["Austria", "Italy"]
    assert places[1]["countries"] == []
    assert places[1]["label"] == "Research location"
    profile.fields["places[]"].value.data["case_jurisdictions"] = ["Atlantis"]
    with pytest.raises(ValueError, match="invalid reviewed case_jurisdictions"):
        home_metadata(dated_case, profile)
    profile.fields["places[]"].review_state = "record_mapped"
    actual = home_metadata(dated_case, profile)
    fallback = home_metadata(dated_case)
    assert actual["places"] == fallback["places"]
    assert actual["date_label"] == fallback["date_label"]
    assert actual["chronology"]["date"] == fallback["chronology"]["date"]
    assert (
        actual["chronology"]["source"]["url"] == fallback["chronology"]["source"]["url"]
    )


def test_front_page_uses_deepest_eligible_and_distinct_cases() -> None:
    records = load_records(DATA / "records.json", load_taxonomy(DATA / "taxonomy.json"))
    profiles = load_profiles(
        DATA / "profiles.json",
        records,
        load_requirement_catalog(DATA / "requirements.json"),
    )
    deep, recent = door_features(records, profiles=profiles)
    deep_ids = {r.id for r in deep}
    recent_ids = {item["r"].id for item in recent}
    assert len(deep) == 5 and len(recent) == 3
    assert all(r.deepest == 5 for r in deep)
    assert (
        "AIBD-0328" not in deep_ids
    )  # Its claimed AI contribution remains unresolved.
    assert deep_ids.isdisjoint(recent_ids)
    assert all(item["source"] for item in recent)


def test_front_page_orders_depth_then_evidence_and_handles_small_collections() -> None:
    records = load_records(DATA / "records.json", load_taxonomy(DATA / "taxonomy.json"))
    by_id = {r.id: r for r in records}
    studied = by_id["AIBD-0023"]
    found = by_id["AIBD-0042"].model_copy(
        update={
            "evidence": [
                by_id["AIBD-0042"]
                .evidence[0]
                .model_copy(
                    update={"kind": "regulatory document", "written_by": "independent"}
                )
            ]
        }
    )
    reported = by_id["AIBD-0328"].model_copy(
        update={"date_basis": "event", "date_precision": "day"}
    )
    lower = found.model_copy(
        update={
            "id": "AIBD-9999",
            "ratings": [
                found.ratings[0].model_copy(update={"depth": 1}),
            ],
        }
    )
    deep, recent = door_features([studied, reported, lower, found])
    assert [r.id for r in deep] == [found.id, studied.id, reported.id, lower.id]
    assert recent == []
    assert door_features([]) == ([], [])
    assert door_features([found]) == ([found], [])


@pytest.mark.parametrize("source_kind", ["case report", "news report"])
def test_reviewed_highlight_decision_preserves_case_and_chronology(
    reviewed_source_order, source_kind
) -> None:
    record, profile = reviewed_source_order
    record.evidence[1].kind = source_kind
    profile.fields["editorial.inclusion_decision"] = Resolution.model_validate(
        {
            "state": "value_present",
            "review_state": "reviewed",
            "coverage": "complete",
            "value": {
                "kind": "structured",
                "data": {
                    "included": True,
                    "highlight_eligible": False,
                    "reason": "The source does not establish an AI contribution.",
                },
            },
            "provenance": {
                "kind": "source_review",
                "basis": "Original clinical account reviewed.",
                "source_refs": profile.source_ids,
                "reviewed_on": dt.date(2026, 10, 24),
            },
        }
    )
    profiles = {record.id: profile}
    assert door_features([record], profiles=profiles) == ([], [])
    assert latest([record], profiles=profiles)[0]["items"][0]["r"] == record
    profile.fields["editorial.inclusion_decision"].review_state = "not_assessed"
    assert any(door_features([record], profiles=profiles))


def test_site_builds(tmp_path: Path) -> None:
    retired_fragments = ("atlas.html", "timeline.html", "entities.html")
    for name in retired_fragments:
        (tmp_path / name).write_text("Previous explorer fragment", encoding="utf-8")
    records = build(
        DATA / "records.json", tmp_path, DATA / "taxonomy.json", DATA / "site.json"
    )
    assert records
    assert all(not (tmp_path / name).exists() for name in retired_fragments)
    # Older open tabs still need the previous search index.
    assert json.loads((tmp_path / "search.json").read_text())
    from jsonschema import Draft202012Validator
    from aibd.requirements import INTERNAL_KEYS, profile_summary

    # The profiles cover every benefit in the data, also those that the site does not show for now.
    from aibd.data import load_records as _load_records, load_taxonomy as _load_taxonomy

    every_record = _load_records(
        DATA / "records.json", _load_taxonomy(DATA / "taxonomy.json")
    )
    source_profiles = load_profiles(
        DATA / "profiles.json",
        every_record,
        load_requirement_catalog(DATA / "requirements.json"),
        DATA / "collections.json",
    )

    public_records = json.loads((tmp_path / "data/records.json").read_text())
    validator = Draft202012Validator(
        json.loads((tmp_path / "data/schema.json").read_text())
    )
    for item in public_records:
        validator.validate(item)
        assert len(item["profile"]["fields"]) == 87
        assert not (set(item["profile"]["fields"]) & INTERNAL_KEYS)
        # The download keeps answers and their sources, not the review bookkeeping.
        assert "summary" not in item["profile"]
        for resolution in item["profile"]["fields"].values():
            assert not {"review_state", "coverage", "provenance"} & set(resolution)
    public_by_id = {item["id"]: item for item in public_records}
    method_page = (tmp_path / "fields.html").read_text()
    # Review states are the editor's bookkeeping, so the fields page does not explain them.
    assert 'id="review-coverage"' not in method_page
    assert "Fully reviewed" not in method_page
    assert "review-symbol" not in method_page
    assert "review-coverage-table" not in method_page
    assert "Answers and remaining gaps" not in method_page
    assert "public questions have an answer" not in method_page
    # Each collection is one Mode's view of the benefits page. Its old pages, and the money
    # page, only redirect there; the view carries the collection's grouping as a chart.
    cases_page = (tmp_path / "benefits.html").read_text(encoding="utf-8")
    browse_rows = json.loads((tmp_path / "browse.json").read_text(encoding="utf-8"))
    at_lens = browse_rows["keys"].index("lens")
    lens_by_id = {
        row[0]: (row[at_lens] or "").split("|") for row in browse_rows["rows"]
    }
    for slug in ["fructus"] + [c["slug"] for c in build_curated_collections(records)]:
        for prefix in ("", "all-"):
            redirect = (tmp_path / f"{prefix}{slug}.html").read_text()
            # The redirect sends the reader to the Mode by its letter.
            assert f'data-target="benefits.html?m={mode_letter(slug)}"' in redirect
            assert f"url=benefits.html?m={mode_letter(slug)}" in redirect
            assert "data-collection-row" not in redirect
        assert f'class="mode-banner mode-banner-{slug} mode-view"' in cases_page
    assert (
        "See the collection" not in cases_page and "Turn off Viator" not in cases_page
    )

    def sheet(slug: str) -> str:
        return re.search(
            rf'<section class="mode-banner mode-banner-{slug} mode-view".*?</section>',
            cases_page,
            flags=re.S,
        ).group(0)

    # Each Mode's numbers are drawn in the form of its own document. The first six sheets:
    # the frontier of the routes, with one line for each route of three benefits or more.
    limes = sheet("limes")
    lines = re.findall(
        r'<g class="route" data-pair="made:([^|"]+)\|country:([^"]+)"', limes
    )
    assert lines and 'class="mode-chart mode-frontier"' in limes
    named = set(
        re.findall(
            r'<g class="frontier-name" data-facet="(?:made|country)" data-value="([^"]+)"',
            limes,
        )
    )
    assert {unescape(name) for pair in lines for name in pair} <= {
        unescape(name) for name in named
    }
    assert all(maker != user for maker, user in lines)
    # The alarms' counts stand on the strip: five brackets of time and a count beside each lane.
    alarms = sheet("chanticleer")
    assert len(re.findall(r'class="strip-band" data-facet="soon"', alarms)) == 5
    assert 'class="strip-unstated" data-facet="soon" data-value="none"' in alarms
    assert (
        len(
            re.findall(
                r'class="strip-row-label strip-sense" data-facet="sense"', alarms
            )
        )
        == 3
    )
    assert ">How soon</p>" not in alarms and ">Which way</p>" not in alarms
    # What happened later: lines of five lengths under each outcome, in place of a grid.
    later = sheet("annalist")
    assert (
        'class="mode-chart mode-spans"' in later and '<table class="grid' not in later
    )
    blocks = re.findall(r'<div class="span-block">(.*?)</div>', later, flags=re.S)
    assert blocks and all(
        len(
            re.findall(
                r'data-pair="later:[a-z]+\|since:(?:same|1|2|3to5|over5)"', block
            )
        )
        == 5
        for block in blocks
    )
    # What is new: the calendar is the whole head, with each month named once.
    new = sheet("tabella")
    assert 'class="mode-bar"' not in new and 'class="ranked week-calendar"' in new
    months = re.findall(
        r'<th scope="rowgroup" class="month" rowspan="(\d+)"><span class="full">([^<]+)</span>',
        new,
    )
    assert months and len({name for _, name in months}) == len(months)
    assert sum(int(weeks) for weeks, _ in months) == len(
        re.findall(r"<tr>(?:<th scope=\"rowgroup\"|<td class=\"day)", new)
    )
    # Whom each benefit reached: the grid is drawn in figures.
    reached = sheet("portio")
    assert "grid-figures" in reached and reached.count('class="figs"') == 15
    assert all(
        f'data-figures="{kind}"' in reached
        for kind in ("personal", "organizational", "societal")
    )
    assert "data-stack=" not in reached and "data-stack=" in later
    # The second six sheets. The pleading's grid is its docket, with the stage named in each cell.
    justice = sheet("amicus")
    assert "grid-docket" in justice and 'data-col="In routine use"' in justice
    # The signature page: three blocks, four lines of support under each, and a line for each sector.
    say = sheet("arbiter")
    assert [
        value
        for value in re.findall(
            r'class="signature" data-facet="say" data-value="(\w+)"', say
        )
    ] == ["person", "system", "unstated"]
    assert (
        say.count('class="sig-line"') == 12
        and 'data-pair="say:person|evidence:found"' in say
    )
    assert (
        say.count('class="register-row"') >= 10
        and "proportion-bar" not in say
        and "<table" not in say
    )
    blocks = [
        int(n.replace(",", ""))
        for n in re.findall(
            r'class="signature".*?<span class="n" data-n>([\d,]+)</span>',
            say,
            flags=re.S,
        )
    ]
    assert sum(blocks) == len(records)
    # The wall: one tablet for each danger averted, in the order of the years, and two keys.
    wall = sheet("votum")
    tablets = re.findall(
        r'<a class="tablet depth-([45])[^"]*" role="listitem" href="benefit/(AIBD-\d{4})\.html" data-strip-id="\2"',
        wall,
    )
    deep = {record.id for record in records if record.deepest and record.deepest >= 4}
    assert {record_id for _, record_id in tablets} == deep and len(tablets) == len(deep)
    years = [
        int(year)
        for year in re.findall(r'<span class="tablet-year">(\d{4})</span>', wall)
    ]
    assert years == sorted(years) and wall.count('class="wall-key depth-') == 2
    assert not re.search(r'class="tablet-place">[^<]*\d', wall)
    # The three measuring columns: impact times likelihood gives the magnitude.
    size = sheet("nilometer")
    measured = [record for record in records if record.magnitude is not None]
    assert (
        size.count('class="notch"') == len(measured)
        and size.count('class="band"') == 10
    )
    assert sum(
        int(n)
        for n in re.findall(
            r'data-facet="likelihood" data-value="\d+".*?<span class="n" data-n>(\d+)</span>',
            size,
            flags=re.S,
        )
    ) == sum(
        1
        for record in records
        if record.size_bands["probability"] is not None
        and record.size_bands["frequency"] is not None
    )
    assert sum(
        int(n)
        for n in re.findall(
            r'data-facet="impact" data-value="\d+".*?<span class="n" data-n>(\d+)</span>',
            size,
            flags=re.S,
        )
    ) == sum(
        1
        for record in records
        if all(
            record.size_bands[key] is not None
            for key in ("scale", "reach", "duration", "distribution")
        )
    )
    at_impact, at_likelihood = browse_rows["keys"].index("impact"), browse_rows[
        "keys"
    ].index("likelihood")
    by_id = {record.id: record for record in records}
    for row in browse_rows["rows"]:
        bands = by_id[row[0]].size_bands
        if row[at_impact] != "none" and row[at_likelihood] != "none":
            assert (
                int(row[at_impact]) * int(row[at_likelihood])
                == by_id[row[0]].magnitude_points
            )
            assert all(value is not None for value in bands.values())
    # The exchange board: one row for each currency of the ledger, with its units to the dollar.
    money = sheet("fructus")
    assert 'class="board-row" data-facet="lens" data-value="fructus:US dollar"' in money
    assert re.search(
        r'<span class="code">USD</span><span class="v">US dollar</span><span class="n" data-n>\d+</span><span class="rate">1\.00</span>',
        money,
    )
    assert (
        sum(
            int(n)
            for n in re.findall(
                r'class="board-row".*?<span class="n" data-n>(\d+)</span>',
                money,
                flags=re.S,
            )
        )
        == money.count("<tr") - 1
    )
    # One small fan for each sector, in place of the grid.
    change = sheet("adyt")
    fans = re.findall(
        r'<button type="button" class="fan" data-facet="sector" data-value="([^"]+)"',
        change,
    )
    assert len(fans) >= 10 and len(set(fans)) == len(fans) and "<table" not in change
    # The third six sheets. The leaflet lists each kind of cost once, under how common it is.
    cost = sheet("pharmakon")
    kinds = re.findall(
        r'class="leaflet-item" data-facet="cost" data-value="(\w+)"', cost
    )
    assert (
        kinds
        and len(set(kinds)) == len(kinds)
        and 'class="leaflet-group leaflet-very-common"' in cost
    )
    # The claim and its check face each other: a red bar for each party, four stretches beside it.
    check = sheet("querist")
    parties = re.findall(
        r'class="facing-claim" data-share-bar data-facet="party" data-value="(\w+)"',
        check,
    )
    assert (
        parties[0] == "makers"
        and check.count('class="facing-side side-') == 4 * len(parties)
        and "<table" not in check
    )
    for party in parties:
        whole = int(
            re.search(
                rf'data-facet="party" data-value="{party}".*?<span class="n" data-n>(\d+)</span>',
                check,
                flags=re.S,
            ).group(1)
        )
        parts = [
            int(n)
            for n in re.findall(
                rf'data-pair="party:{party}\|evidence:\w+".*?<span class="n" data-n>(\d+)</span>',
                check,
                flags=re.S,
            )
        ]
        assert sum(parts) == whole
    # The band of missing facts: seven lines, each named and counted, and one drawing.
    gaps = sheet("obelus")
    assert re.findall(
        r'class="band-name" data-facet="gap" data-value="(\w+)"', gaps
    ) == ["comparison", "later", "share", "independent", "learns", "system", "cost"]
    assert (
        'data-gap-band="comparison later share independent learns system cost"' in gaps
    )
    # The languages in their own scripts, the largest first.
    tongues = sheet("glossa")
    sizes = [
        int(n)
        for n in re.findall(
            r'class="tongue" data-facet="language" data-value="\w+" aria-pressed="false" style="--size: (\d+)px"',
            tongues,
        )
    ]
    assert (
        sizes
        and sizes == sorted(sizes, reverse=True)
        and 'lang="zh" dir="auto">中文<' in tongues
    )
    # The sieves, one for each level of certainty: each is as wide as the number that reached it, and what stays adds up.
    sure = sheet("lydius")
    reach = [
        int(n.replace(",", ""))
        for n in re.findall(
            r'<span class="sieve-enters">([\d,]+) reach it</span>', sure
        )
    ]
    stay = [
        int(n.replace(",", ""))
        for n in re.findall(
            r'class="sieve-stays"><span class="v">[^<]+</span><span class="n" data-n>([\d,]+)</span>',
            sure,
        )
    ]
    assert (
        len(reach) >= 4
        and reach == sorted(reach, reverse=True)
        and sum(stay) == reach[0]
    )
    assert all(reach[i + 1] == reach[i] - stay[i] for i in range(len(reach) - 1))
    assert "proportion-bar" not in sure
    # The coding form keeps its three fields and its grid.
    coded = sheet("norma")
    assert coded.count('class="mode-chart"') == 2 and 'data-row-key="kind"' in coded
    # The fourth six sheets. The parts catalog: a plate for each maker with two benefits or more.
    makers = sheet("faber")
    plates = re.findall(
        r'<button type="button" class="plate" data-facet="developer" data-value="([^"]+)"',
        makers,
    )
    assert (
        len(plates) >= 12 and len(set(plates)) == len(plates) and "<table" not in makers
    )
    counts = [
        int(n)
        for n in re.findall(
            r'class="plate" data-facet="developer".*?<span class="n" data-n>(\d+)</span>',
            makers,
            flags=re.S,
        )
    ]
    assert counts == sorted(counts, reverse=True) and counts[-1] >= 2
    # The concordance: each word once, each line with its word in the middle and a benefit behind it.
    purposes = sheet("propositum")
    keys = re.findall(
        r'class="conc-key" data-facet="word" data-value="([a-z-]+)" aria-pressed="false"><span class="v">[a-z-]+</span><span class="n" data-n>(\d+)</span>',
        purposes,
    )
    assert 5 <= len(keys) <= 10 and len({key[:4] for key, _ in keys}) == len(keys)
    # A word's count is the number of benefits that its press lists.
    at_word = browse_rows["keys"].index("word")
    for key, n in keys:
        assert int(n) == sum(
            1 for row in browse_rows["rows"] if key in (row[at_word] or "").split("|")
        )
    keys = [key for key, _ in keys]
    lines = re.findall(
        r'<a class="conc-line" href="benefit/(AIBD-\d{4})\.html"><span class="conc-left">([^<]*)</span><b>([^<]+)</b><span class="conc-right">([^<]*)</span></a>',
        purposes,
    )
    assert len(lines) >= 2 * len(keys) and len(
        {record_id for record_id, *_ in lines}
    ) == len(lines)
    purpose_of = {
        record.id: " ".join((record.purpose or "").split()) for record in records
    }
    for record_id, left, mid, right in lines:
        assert unescape(mid) in purpose_of[record_id]
        assert (
            unescape(left).strip("… ") in purpose_of[record_id]
            and unescape(right).strip("… ") in purpose_of[record_id]
        )
    # The brief: ten points, each a benefit that a body with authority found, deepest first.
    brief = sheet("policymakers")
    points = re.findall(
        r'<li><a href="benefit/(AIBD-\d{4})\.html">.*?</a><span class="brief-body">Found by ([^<]+), (\d{4})\. Depth (\d)\.(?: Later: [a-z, ]+\.)?</span></li>',
        brief,
    )
    by_id = {record.id: record for record in records}
    assert len(points) == 10 and all(
        by_id[record_id].evidence_word == "found" for record_id, *_ in points
    )
    depths = [int(depth) for *_, depth in points]
    assert depths == sorted(depths, reverse=True) and depths[0] == max(
        record.deepest or 0 for record in records if record.evidence_word == "found"
    )
    # A finding that was later challenged or withdrawn says so in its point.
    for record_id, *_ in points:
        status = by_id[record_id].later.status if by_id[record_id].later else "unknown"
        point = re.search(
            rf'<li><a href="benefit/{record_id}\.html">.*?</li>', brief
        ).group(0)
        assert ("Later: " in point) == (status != "unknown")
    # The stems: three outcomes, four pairs of leaves on each, and the counts of a stem add up to it.
    again = sheet("talea")
    stems = re.findall(
        r'<div class="stem stem-(\w+)"><button type="button" class="stem-name" data-facet="lens" data-value="talea:[^"]+" aria-pressed="false"><span class="v">[^<]+</span><span class="n" data-n>(\d+)</span></button>(.*?)</div>',
        again,
        flags=re.S,
    )
    assert [kind for kind, _, _ in stems] == [
        "again",
        "not",
        "unknown",
    ] and "<table" not in again
    for _, whole, leaves in stems:
        assert sum(
            int(n) for n in re.findall(r'<span class="n" data-n>(\d+)</span>', leaves)
        ) == int(whole)
    # The remedy: the two ways of answering a harm face each other, and they add up to the sheet.
    remedy = sheet("remedium")
    sides = [
        int(n)
        for n in re.findall(
            r'class="balance-side side-\w+" data-facet="remedy".*?<span class="n" data-n>(\d+)</span>',
            remedy,
            flags=re.S,
        )
    ]
    assert len(sides) == 2 and sum(sides) == sum(
        1 for record in records if record.paired_incident
    )
    # No strip of questions and letters stands above a Mode, and no Mode says what its own picture shows.
    assert (
        'class="mode-tabs"' not in cases_page
        and 'class="mode-caption"' not in cases_page
    )
    at_modes = browse_rows["keys"].index("modes")
    modes_by_id = {row[0]: (row[at_modes] or "").split() for row in browse_rows["rows"]}
    for collection in build_curated_collections(records):
        slug = collection["slug"]
        expected_ids = [record.id for record in collection["records"]]
        # The view holds every benefit of the old collection.
        assert all(slug in modes_by_id[record_id] for record_id in expected_ids)
        if slug in ("querist", "chanticleer"):
            for group in collection["presentation"]["groups"]:
                for record_id in group["record_ids"]:
                    assert f"{slug}:{group['label']}" in lens_by_id[record_id]
        download = json.loads((tmp_path / "data" / f"{slug}.json").read_text())
        assert download["count"] == len(expected_ids)
        assert [case["case_id"] for case in download["cases"]] == expected_ids
        for case in download["cases"]:
            assert case["record"] == public_by_id[case["case_id"]]
            assert case["reason"] == collection["entries"][case["case_id"]]["reason"]
        with (tmp_path / "data" / f"{slug}.csv").open(newline="") as fh:
            rows = list(csv.DictReader(fh))
        assert [row["id"] for row in rows] == expected_ids
        assert all(row["collection"] == collection["name"] for row in rows)
    amounts = json.loads((tmp_path / "data/fructus.json").read_text())
    assert amounts
    door = (tmp_path / "index.html").read_text(encoding="utf-8")
    # The front page: the band with the Database's own painting, the search, the download,
    # the taxonomy's domains as bars, and the benefits as a table that opens newest first.
    assert (
        "data-mode-select" not in door
        and 'id="home-search"' in door
        and "data-benefit-next" not in door
        and "Deepest benefits" not in door
        and "<li data-row" not in door
    )
    assert (
        f'<h2 id="list-heading" data-count aria-live="polite">{len(records):,} benefits</h2>'
        in door
    )
    # The band shows the Database's own painting: a still picture first, over which the page
    # draws the painting itself. Such a painting has no credit, so the band has no tooltip.
    assert '<figure class="art" data-art>' in door
    band = door.split('<figure class="art" data-art>', 1)[1].split("</figure>", 1)[0]
    assert (
        '<canvas data-live aria-hidden="true"></canvas>' in band and "data-veil" in band
    )
    # The band has no button: the painting moves slowly, and stays still for a reader who asks for less motion.
    assert "<button" not in band
    assert "data-credit" not in band and 'alt="A horn of plenty.' in band
    head = door.split("</head>")[0]
    assert (
        head.index("front.js?v=")
        < head.index("front/banner-paintings.js?v=")
        < head.index("front/banner.js?v=")
    )
    assert "tabindex" not in door.split("<figure", 1)[1].split(">", 1)[0]
    # One information symbol stands for the four links, and its list names them.
    assert '<a class="info" href="about.html" role="button" data-info' in door
    info_list = door.split('<ul class="info-list" id="info-list" hidden>')[1].split(
        "</ul>"
    )[0]
    assert [name for name in ("About", "Guide", "Data", "Contact") if f">{name}</a>" in info_list] == [
        "About", "Guide", "Data", "Contact",
    ]  # fmt: skip
    # The head of the page: a question, its answer, and the ground for the answer.
    assert '<h2 class="lede">How is AI benefiting the world today?</h2>' in door
    assert (
        '<p class="say">AI systems already help people, organizations, and societies '
        "on every inhabited continent.</p>"
    ) in door
    assert (
        '<p class="ground">The Artificial Intelligence Benefits Database documents the benefits '
        '<br class="fold">that researchers, '
        # A space on each side of a dash; the space before a dash does not break.
        "auditors, and reporters\u00a0\u2014 with\u00a0no\u00a0stake\u00a0in\u00a0those\u00a0systems\u00a0\u2014 have checked.</p>"
    ) in door
    # The answer stays true: each kind of beneficiary has a rated benefit on every inhabited continent.
    region_of = json.loads((DATA / "regions.json").read_text(encoding="utf-8"))
    south_america = {
        "Argentina", "Bolivia", "Brazil", "Chile", "Colombia", "Ecuador", "Guyana",
        "Paraguay", "Peru", "Suriname", "Uruguay", "Venezuela",
    }  # fmt: skip
    kinds_by_continent: dict[str, set[str]] = {}
    rated = {
        record.id: {
            rating.group.value for rating in record.ratings if rating.depth is not None
        }
        for record in records
    }
    front_file = json.loads((tmp_path / "front.json").read_text(encoding="utf-8"))
    key = {name: place for place, name in enumerate(front_file["keys"])}
    for row in front_file["rows"]:
        country = row[key["place"]]
        if not row[key["flag"]]:
            continue
        # A country that the regions table does not list cannot count for a continent.
        continent = region_of.get(country)
        if continent is None:
            continue
        if continent == "Latin America and the Caribbean":
            continent = "South America" if country in south_america else "North America"
        elif continent == "Northern America":
            continent = "North America"
        kinds_by_continent.setdefault(continent, set()).update(rated[row[key["id"]]])
    assert set(kinds_by_continent) == {
        "Africa", "Asia", "Europe", "North America", "South America", "Oceania",
    }  # fmt: skip
    assert all(
        kinds == {"personal", "organizational", "societal"}
        for kinds in kinds_by_continent.values()
    ), kinds_by_continent
    # No found painting is on the page, so no credit is either.
    assert (
        "Delaunay" not in door
        and "<cite" not in door.split("<main", 1)[1].split('<div class="wrap">', 1)[0]
    )
    # Each domain's bar has its color, each unit its square, and the last column names the beneficiary.
    assert "--color: #ec4060" in door and '<i class="sq" style="--color: ' in door
    assert '<th scope="col" class="col-who">Beneficiary</th>' in door
    assert '<th scope="col" class="col-unit">Outcome</th>' in door
    # A search narrows the table on the page itself, through the site's search worker.
    assert "data-find>" in door and 'data-search-worker="search-worker.js?v=' in door
    assert '<p class="empty" data-empty hidden>No benefits match.</p>' in door
    # The description for search engines is the Database's one sentence.
    assert (
        '<meta name="description" content="The Artificial Intelligence Benefits Database documents the '
        'benefits of artificial intelligence around the world.">'
    ) in door
    assert '<a class="download" href="' in door and ">Download the data</a>" in door
    assert door.count('<button type="button" class="domain"') == 12
    assert 'data-domain="H"' in door and ">Health</span>" in door
    assert door.count('<td class="col-benefit">') == min(len(records), 25)
    assert 'data-sort="day">Reported</button>' in door and "door-kind" not in door
    front = json.loads((tmp_path / "front.json").read_text(encoding="utf-8"))
    assert len(front["rows"]) == len(records) and front["keys"][0] == "id"
    assert [row[0] for row in front["rows"]] == [
        row[0]
        for row in json.loads((tmp_path / "browse.json").read_text(encoding="utf-8"))[
            "rows"
        ]
    ]
    # Each shown domain's tones and painting and each unit's tones stand in the page itself, so that
    # the script changes the page at once. The painting has its still picture at both widths, and
    # the numbers of a domain and of a unit name their paintings to the band's script.
    from aibd.front import load_domain_paintings, painting_note, theme_of

    domain_paintings = load_domain_paintings()
    shown_domains = {unit[2] for unit in front["units"].values()}
    page_facts = json.loads(
        door.split('<script type="application/json" id="front-facts">', 1)[1].split(
            "</script>", 1
        )[0]
    )
    assert set(page_facts["domains"]) == shown_domains and set(
        page_facts["units"]
    ) == set(front["units"])
    assert "paintings" not in front and "colors" not in front
    assert page_facts["domains"]["H"]["theme"] == theme_of("#ec4060")
    for code, unit in page_facts["units"].items():
        assert unit["domain"] == front["units"][code][2]
        assert unit["theme"] == theme_of(front["units"][code][3])
        assert unit["number"] == front["units"][code][0]
    for key, domain in page_facts["domains"].items():
        painting = domain["painting"]
        assert (
            painting["note"] == painting_note(domain_paintings[key]) == ""
            and painting["caption"] == ""
        )
        assert (
            painting["alt"] == domain_paintings[key].alt and domain["number"].isdigit()
        )
        for address in [
            painting["jpg"],
            *[part.split(" ")[0] for part in painting["webp"].split(", ")],
        ]:
            name, version = address.split("?v=")
            assert (tmp_path / name).is_file() and len(version) == 10, address
    banner = json.loads(
        (tmp_path / "front/banner-paintings.js")
        .read_text(encoding="utf-8")
        .split("window.AIBD_PAINTINGS = ", 1)[1]
        .rstrip(";\n")
    )
    assert {domain["number"] for domain in page_facts["domains"].values()} <= set(
        banner["nodes"]
    )
    assert (
        banner["first"] in banner["nodes"]
        and (tmp_path / "front/banner.js").is_file()
    )
    assert (
        '<link rel="preload" as="image" type="image/webp" href="front/painting-1440.webp?v='
        in door
    )
    # The front page opens white; a benefit's page opens in the tones of its domain.
    assert '<html lang="en">' in door
    # Every shown benefit has its unit of the taxonomy.
    assert all(
        row[front["keys"].index("unit")] in front["units"] for row in front["rows"]
    )
    for asset in (
        "front.css",
        "front.js",
        "front/painting-1440.webp",
        "front/painting-2880.jpg",
        "fonts/FrontSerif-Regular.woff2",
        "fonts/FrontSans-Regular.woff2",
        "fonts/OFL-Source.txt",
    ):
        assert (tmp_path / asset).is_file(), asset
    # The masthead offers Data, which opens the downloads, and the menu, which opens the
    # list in every view. Rows carry the fields that Modes lift.
    listed = (tmp_path / "benefits.html").read_text(encoding="utf-8")
    assert (
        '<hr><option value="data">download or cite the data</option></select>' in listed
    )
    # The Modes stand on the front page as one menu: each line opens the list at that Mode's letter.
    menu = door.split(
        '<select data-need data-list="benefits.html" aria-label="I need to">', 1
    )[1].split("</select>", 1)[0]
    assert menu.startswith(
        '<option value="" selected disabled>I need to…</option><option value="all">see every benefit</option>'
    )
    assert menu.count("<option value=") == len(MODE_NAV) + 3
    for mode in MODE_NAV:
        assert (
            f'<option value="{mode["slug"]}" data-letter="{mode_letter(mode["slug"])}">'
            in menu
        )
    assert menu.endswith('<hr><option value="data">download or cite the data</option>')
    # The list of benefits has the top of the new manner: its skin after the old stylesheet, the shared
    # script, and one information symbol in place of the four links of the foot.
    list_head = listed.split("</head>")[0]
    assert "shell.js?v=" in list_head and "list.css?v=" in list_head
    assert list_head.index("style.css?v=") < list_head.index("list.css?v=")
    assert '<a class="info" href="about.html" role="button" data-info' in listed
    list_foot = listed.split('<footer class="footer">', 1)[1]
    assert ">About</a>" not in list_foot and ">Privacy</a>" in list_foot
    assert (tmp_path / "list.css").is_file()
    assert "mast-data" not in door and "mast-branch" not in door
    # The wordmark links home on every page, the home page included. app.js does not carry
    # the Mode onto it, so it also turns a Mode off.
    assert '<h1 class="wordmark"><a class="wordmark-home" href="./">' in door
    # The Modes menu is the system's own select. It rests on "I want to…", then offers
    # every benefit and a task that finishes the sentence for each Mode. On the list it
    # rests on "see every benefit", and a plain clear mark turns a Mode off.
    menu = re.search(
        r'<select class="mode-select" data-mode-select[^>]*>(.*?)</select>', listed
    )
    assert menu and menu.group(1).startswith(
        '<option value="" disabled>…</option>'
        '<option value="all" selected>see every benefit</option>'
    )
    # Three fixed options (the prompt, every benefit, the data) plus one per listed Mode.
    assert menu.group(1).count("<option value=") == 3 + len(MODE_NAV)
    cases = listed = (tmp_path / "benefits.html").read_text(encoding="utf-8")
    assert '<html lang="en" data-list>' in listed
    assert '<option value="all" selected>see every benefit</option>' in listed
    assert 'class="mode-clear" data-mode-off aria-label="Turn off this view"' in listed
    assert "mode-off-chain" not in listed
    browse = json.loads((tmp_path / "browse.json").read_text(encoding="utf-8"))
    modes_at = browse["keys"].index("modes")
    lifted = [row[modes_at].split() for row in browse["rows"]]
    assert all("policymakers" in modes for modes in lifted)
    # Fructus bands only money that a benefit gained: references, transfers and sales stay off.
    assert sum("fructus" in modes for modes in lifted) >= 30
    # Every Fructus band carries its currency's colors and a drawn note of that currency.
    assert any(
        'class="mode-field mode-fructus note-band has-note" style="--note-tint:' in html
        and '<img class="note-specimen" src="notes/' in html
        for html in browse["html"]
    )
    broad_page = (tmp_path / "broad-benefits.html").read_text(encoding="utf-8")
    assert (
        broad_page.count('<tr id="scsp-') == 14
        and 'id="scsp-physical_health"' in broad_page
    )
    # The name lies over the logo as text, so that a reader can select and copy it.
    assert (
        '<svg class="wordmark-text"' in door
        and ">Database</tspan></text></svg>" in door
    )
    # The policy areas keep a page of their own, in the codebook's order.
    assert "door-area-list" not in door
    areas_page = (tmp_path / "policy-areas.html").read_text(encoding="utf-8")
    assert areas_page.count('<tr id="cap-') == 21
    assert areas_page.index('id="cap-macroeconomics"') < areas_page.index(
        'id="cap-culture"'
    )
    assert (
        'class="broad-formula"' not in areas_page
        and ">Magnitude</th>" not in areas_page
    )
    assert 'class="broad-formula"' in broad_page and ">Magnitude</th>" in broad_page
    # Only SCSP and APL's categories remain: no switch, no other scheme.
    assert "data-lens-button" not in broad_page
    for scheme in ("iso", "trustible", "onet"):
        assert f'<tr id="{scheme}-' not in broad_page
    assert "Trustible" not in broad_page and "O*NET" not in broad_page
    explorer = (tmp_path / "benefits.html").read_text(encoding="utf-8")
    # While the claimed benefits are hidden, the switch for independent evidence stands lit and fixed.
    if len(every_record) > len(records):
        assert (
            'role="switch" aria-checked="true" aria-disabled="true" disabled'
            in explorer
        )
    else:
        assert 'role="switch" aria-checked="false" data-facet="independent"' in explorer
    assert 'data-facet="learns"' in explorer
    learned = next((r for r in records if r.learns_from_data), None)
    if learned is not None:
        page = (tmp_path / "benefit" / f"{learned.id}.html").read_text(encoding="utf-8")
        assert ">Learns from data</a></dt>" in page
        word = "Shown" if learned.learns_from_data.value == "shown" else "Not shown"
        assert f"<dd><p>{word}. " in page
    unread = next((r for r in records if r.learns_from_data is None), None)
    if unread is not None:
        page = (tmp_path / "benefit" / f"{unread.id}.html").read_text(encoding="utf-8")
        assert "Not yet checked" not in page
    assert 'href="broad-benefits.html"' in listed
    assert (
        'Curated by <a href="https://www.linkedin.com/in/petervartanian">Peter H. Vartanian</a> @ <a class="fruition-credit"'
        in listed
    )
    listed = (tmp_path / "benefits.html").read_text(encoding="utf-8")
    # Each Mode is one view: no line on the list of benefits sends a reader to another page.
    for slug in ("fructus", "querist", "viator", "adyt", "chanticleer"):
        assert f'href="{slug}.html"' not in listed
        assert f'id="mode-widget-{slug}"' in listed
    assert "No benefits yet." not in listed
    assert "review-coverage-note" not in listed
    assert "Across the database:" not in listed
    assert "public questions have an answer" not in listed
    browse = json.loads((tmp_path / "browse.json").read_text(encoding="utf-8"))
    assert len(browse["rows"]) == len(browse["html"]) == len(records)
    assert browse["keys"][0] == "id" and len(browse["rows"][0]) == len(browse["keys"])
    assert [row[0] for row in browse["rows"]] == [
        html.split('data-id="', 1)[1].split('"', 1)[0] for html in browse["html"]
    ]
    assert "browse.json?v=" in listed and "search-worker.js?v=" in listed
    # A Mode that only some benefits carry has its own list, with each row's place in the full one.
    at_modes = browse["keys"].index("modes")
    versions = json.loads(
        unescape(listed.split('data-browse-modes="', 1)[1].split('"', 1)[0])
    )
    for slug, version in versions.items():
        part = json.loads(
            (tmp_path / f"browse-{slug}.json").read_text(encoding="utf-8")
        )
        assert part["ranks"] == [
            rank
            for rank, row in enumerate(browse["rows"])
            if slug in (row[at_modes] or "").split()
        ]
        assert part["rows"] == [browse["rows"][rank] for rank in part["ranks"]]
        assert part["html"] == [browse["html"][rank] for rank in part["ranks"]]
        assert 0 < len(part["rows"]) < len(browse["rows"]) and len(version) == 10
    for name in ("search-main.json", "search-more.json"):
        tier = json.loads((tmp_path / name).read_text(encoding="utf-8"))
        assert tier["version"] == 2 and len(tier["records"]) == len(records)
    assert not (tmp_path / "search-fields.json").exists()
    assert "data-explorer-view" not in listed and 'data-tool-panel="map"' not in listed
    for case in (item for item in public_records if item["benefit_status"] is None):
        record_page = (tmp_path / "benefit" / f"{case['id']}.html").read_text()
        status = record_page.split('<div id="field-outcomes-status">', 1)[1].split(
            "</div>", 1
        )[0]
        assert "Not assigned." in status
        assert case["benefit_status"] is None
    from html.parser import HTMLParser

    class InitialRows(HTMLParser):
        def __init__(self):
            super().__init__()
            self.in_template = False
            self.visible = 0
            self.inert = 0

        def handle_starttag(self, tag, attrs):
            attrs = dict(attrs)
            if tag == "template":
                self.in_template = True
            if "data-row" in attrs:
                if self.in_template:
                    self.inert += 1
                else:
                    self.visible += 1

        def handle_endtag(self, tag):
            if tag == "template":
                self.in_template = False

    initial = InitialRows()
    initial.feed(cases)
    assert initial.visible == min(40, len(records))
    assert initial.inert == 0
    assert 'href="all-benefits.html"' in cases
    assert (tmp_path / "all-benefits.html").read_text().count("<li data-row") == len(
        records
    )
    assert "front.js?v=" in door.split("</head>")[0] and "app.js" not in door
    assert "requirements.css" not in door
    # A benefit's page has the manner of the front page: the shared shell, its place in the
    # taxonomy over a rule in its domain's color, and one row of the table's facts.
    benefit_page = (tmp_path / "benefit" / f"{records[0].id}.html").read_text(
        encoding="utf-8"
    )
    benefit_head = benefit_page.split("</head>")[0]
    assert "front.css?v=" in benefit_head and "benefit.css?v=" in benefit_head
    assert "shell.js?v=" in benefit_head and "record.js?v=" in benefit_head
    for old_asset in ("style.css", "requirements.css", "app.js", "mode.js"):
        assert old_asset not in benefit_head, old_asset
    assert "shell.js?v=" in door.split("</head>")[0]
    assert (
        '<a class="info" href="../about.html" role="button" data-info' in benefit_page
    )
    assert '<a class="wordmark wordmark-home" href="../">' in benefit_page
    at = {name: place for place, name in enumerate(front["keys"])}
    for row in front["rows"]:
        page = (tmp_path / "benefit" / f"{row[at['id']]}.html").read_text(
            encoding="utf-8"
        )
        code = row[at["unit"]]
        number, name, domain, color = front["units"][code]
        line = page.split('<nav class="outcome-line"', 1)[1].split("</nav>", 1)[0]
        assert (
            f'href="../?domain={domain}"' in line and f'href="../?unit={code}"' in line
        )
        assert f"<span>{number}</span> {escape(name)}</a>" in line
        assert '<a class="outcome-all" href="../">All benefits</a>' in line
        facts = page.split('<dl class="benefit-facts">', 1)[1].split("</dl>", 1)[0]
        assert [
            label
            for label in (
                "Outcome",
                "Reported",
                "Place",
                "Evidence",
                "Depth",
                "Beneficiary",
            )
            if f"<dt>{label}</dt>" in facts
        ] == ["Outcome", "Reported", "Place", "Evidence", "Depth", "Beneficiary"]
        assert f'style="--color: {color}"></i>{number} {escape(name)}</dd>' in facts
        tones_of_page = page_facts["domains"][domain]["theme"]
        assert (
            f'<html lang="en" data-accent style="--accent: {tones_of_page["accent"]}; '
            f'--ground: {tones_of_page["ground"]}; --surface: {tones_of_page["surface"]}; '
            f'--rule: {tones_of_page["rule"]}; --ink: {tones_of_page["ink"]}">'
        ) in page
        assert '<h2 id="trust-title">How sure it is</h2>' in page
        assert '<h2 id="system-title">The system and its use</h2>' in page
        assert "data-keep" not in page and "meta-certainty" not in page
    for asset in ("benefit.css", "shell.js"):
        assert (tmp_path / asset).is_file(), asset
    for directory in ("optimized", "logos/thumbs", "fonts/optimized"):
        assert list((tmp_path / directory).iterdir())
    assert cases.count("data-facet-group") >= 6
    # The filters hold six depths; the views' charts carry their own buttons.
    filters_only = re.sub(
        r'<section class="mode-banner.*?</section>', "", cases, flags=re.S
    )
    assert filters_only.count('data-facet="depth"') == 6
    first = records[0]
    assert (tmp_path / "benefit" / f"{first.id}.html").exists()
    record_page = (tmp_path / "benefit" / f"{first.id}.html").read_text()
    assert record_page.count("wordmark.svg?v=") == 1
    assert "wordmark-left.svg" not in record_page and "wordmark-mark" not in record_page
    assert not (tmp_path / "wordmark-left.svg").exists()
    assert "fruition-mark.png?v=" in record_page and "fruition-logo" not in record_page
    # Fruition's cornucopia stands only at the foot of the page, inside the credit.
    assert record_page.index("fruition-mark.png?v=") > record_page.index(
        '<footer class="foot">'
    )
    assert (tmp_path / "benefit" / f"{first.id}.json").exists()
    for name in (
        "records.json",
        "records.csv",
        "ratings.csv",
        "echoes.csv",
        "schema.json",
        "profiles.json",
        "requirements.json",
        "coverage.csv",
        "collections.json",
        "fructus.json",
        "fructus.csv",
        "fructus-candidates.json",
    ):
        assert (tmp_path / "data" / name).exists()
    for page in (
        "benefit/AIBD-0001.html",
        "style.css",
        "app.js",
        "fructus.html",
        "fields.html",
    ):
        assert (tmp_path / page).exists()


def test_empty_dataset_builds_a_bare_axis(tmp_path: Path) -> None:
    empty = tmp_path / "records.json"
    empty.write_text("[]\n", encoding="utf-8")
    build(empty, tmp_path / "site", DATA / "taxonomy.json", DATA / "site.json")
    for name in ("index.html", "benefits.html"):
        page = (tmp_path / "site" / name).read_text(encoding="utf-8")
        assert "No benefits yet." in page
    for slug in ("querist", "viator", "adyt", "chanticleer"):
        data = json.loads((tmp_path / "site" / "data" / f"{slug}.json").read_text())
        assert data["count"] == 0 and data["cases"] == []


def test_benefit_type_outside_taxonomy_stops_the_build(tmp_path: Path) -> None:
    taxonomy = load_taxonomy(DATA / "taxonomy.json")
    records = (DATA / "records.json").read_text(encoding="utf-8")
    broken = tmp_path / "broken.json"
    broken.write_text(
        records.replace("Improved Learning", "Improved Nothing"), encoding="utf-8"
    )
    with pytest.raises(DatasetError, match="not in the taxonomy"):
        load_records(broken, taxonomy)


def test_timeline_marks_stay_on_the_line() -> None:
    taxonomy = load_taxonomy(DATA / "taxonomy.json")
    for record in load_records(DATA / "records.json", taxonomy):
        marks = timeline_marks(record)
        assert len(marks) == 1 + len(record.replication.echoes)
        assert marks[0]["kind"] == "event"
        xs = [mark["x"] for mark in marks]
        assert xs == sorted(xs)
        assert xs[0] == LINE_START
        assert xs[-1] <= LINE_END


def test_headline_asterisks_set_names_in_italics() -> None:
    assert (
        headline_html("*Ghost Murmur* may have found <an> officer")
        == "<em>Ghost Murmur</em> may have found &lt;an&gt; officer"
    )
    assert plain("*Ghost Murmur* may have found") == "Ghost Murmur may have found"


def test_collection_case_preserves_status_date_precision_and_all_shapes(
    tmp_path: Path,
) -> None:
    sample = json.loads((DATA / "records.json").read_text())[0]
    sample.update(
        date_observed="2025-06-01",
        date_basis="source information",
        date_precision="month",
        benefit_status="intended",
        source_collection="Example collection",
        source_entry="EXAMPLE-001",
        category="program",
        evidence=[
            {
                "kind": "report",
                "citation": "Contributor account",
                "written_by": "makers",
            }
        ],
        ratings=[
            {
                "group": group,
                "depth": None,
                "reason": "Intended benefit; depth unassessed.",
            }
            for group in ("personal", "organizational", "societal")
        ],
    )
    path = tmp_path / "input.json"
    path.write_text(json.dumps([sample]))
    catalog = load_requirement_catalog(DATA / "requirements.json")
    profiles, collections = migrate_snapshot([sample], catalog)
    (tmp_path / "profiles.json").write_text(profiles.model_dump_json(exclude_none=True))
    (tmp_path / "collections.json").write_text(
        collections.model_dump_json(exclude_none=True)
    )
    build(path, tmp_path / "site", DATA / "taxonomy.json", DATA / "site.json")
    page = (tmp_path / "site" / "benefit" / f"{sample['id']}.html").read_text()
    assert "June 2025</time>, the date of the source’s information" in page
    assert "June 2025" in page and "June 1, 2025" not in page
    assert "Intended benefit" in page
    # The page says in words that no kind of beneficiary has a depth yet.
    assert page.count('<span class="finding-depth">Not rated</span>') == 3
    # How a benefit reached the editor stays out of its page and its search text.
    assert "EXAMPLE-001" not in page
    values = []
    for name in ("search-main.json", "search-more.json"):
        search = json.loads((tmp_path / "site" / name).read_text())
        values += [
            search["values"][pair[1]] for pair in search["records"][sample["id"]]
        ]
    assert "EXAMPLE-001" not in values


def test_nonempty_build_rejects_missing_mandatory_profiles(tmp_path: Path) -> None:
    sample = json.loads((DATA / "records.json").read_text())[0]
    path = tmp_path / "records.json"
    path.write_text(json.dumps([sample]))
    with pytest.raises(DatasetError, match="mandatory coverage"):
        build(path, tmp_path / "site", DATA / "taxonomy.json", DATA / "site.json")
    assert not (tmp_path / "site" / "index.html").exists()


def test_only_the_egg_on_artifacts_links_to_fruition() -> None:
    """The site's rule: a reader reaches /fruition/ only through the egg on Artifacts."""
    for template in sorted((ROOT / "aibd/templates").glob("*.html")):
        text = template.read_text(encoding="utf-8")
        assert "petervartanian.xyz/fruition" not in text, template.name
        assert 'href="/fruition/' not in text, template.name
