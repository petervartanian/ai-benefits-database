from aibd import profile_store
import json
from math import hypot
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest

from aibd.benefits import benefits_from_profile
from aibd.build import SHAPES, mobile
from aibd.models import Record

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def baricitinib():
    raw_record = next(
        record
        for record in json.loads((ROOT / "data/records.json").read_text())
        if record["id"] == "AIBD-0042"
    )
    profile = next(
        profile
        for profile in profile_store.read_bundle(ROOT / "data/profiles.json")[
            "profiles"
        ]
        if profile["case_id"] == "AIBD-0042"
    )
    return Record.model_validate(raw_record), benefits_from_profile(profile)


def with_class(element, name):
    return [node for node in element.iter() if name in node.get("class", "").split()]


def point(line, end):
    return float(line.get(f"x{end}")), float(line.get(f"y{end}"))


def on_segment(point_, start, end):
    x, y = point_
    x1, y1 = start
    x2, y2 = end
    return (
        min(x1, x2) <= x <= max(x1, x2)
        and min(y1, y2) <= y <= max(y1, y2)
        and abs((x - x1) * (y2 - y1) - (y - y1) * (x2 - x1)) < 1e-8
    )


def test_baricitinib_has_two_personal_leaves_and_retains_other_beneficiaries(
    baricitinib,
):
    record, benefits = baricitinib
    svg = ET.fromstring(str(mobile(record, benefits=benefits)))
    assert "mobile-bundled" in svg.get("class", "").split()
    groups = with_class(svg, "mobile-beneficiary")
    assert [group.get("data-beneficiary") for group in groups] == [
        "personal",
        "organizational",
        "societal",
    ]
    leaves = with_class(svg, "mobile-leaf")
    assert [(leaf.get("data-group"), leaf.get("data-depth")) for leaf in leaves] == [
        ("personal", "5"),
        ("personal", "2"),
        ("organizational", "unassessed"),
        # The checking pass of 6 November 2026 found no population-wide measure of lives
        # saved in the sources, so society keeps no depth.
        ("societal", "unassessed"),
    ]
    assert [leaf.get("data-benefit-id") for leaf in leaves[:2]] == [
        benefit.id for benefit in benefits
    ]
    assert all(leaf.get("data-benefit-id") is None for leaf in leaves[2:])
    for leaf in leaves:
        group = leaf.get("data-group")
        # An outlined leaf keeps the whole shape in its line.
        shape = (with_class(leaf, "evidence-line") or with_class(leaf, "full"))[0]
        assert shape.get("d") == SHAPES[group][1]


def test_personal_fork_and_all_stems_join_the_shared_top_rail(baricitinib):
    record, benefits = baricitinib
    svg = ET.fromstring(str(mobile(record, benefits=benefits)))
    rails = with_class(svg, "mobile-top")
    assert len(rails) == 1
    rail = rails[0]
    assert point(rail, 1)[1] == point(rail, 2)[1]
    groups = with_class(svg, "mobile-beneficiary")
    personal = groups[0]
    forks = with_class(personal, "mobile-fork")
    assert len(forks) == 2
    assert list(personal.iter("line")) == forks
    assert not with_class(personal, "mobile-branch")
    shared_origin = point(forks[0], 1)
    assert point(forks[1], 1) == shared_origin
    assert on_segment(shared_origin, point(rail, 1), point(rail, 2))
    endpoints = [point(fork, 2) for fork in forks]
    assert endpoints[0][0] < shared_origin[0] < endpoints[1][0]
    assert all(endpoint[1] > shared_origin[1] for endpoint in endpoints)
    for fork in forks:
        assert point(fork, 1)[0] != point(fork, 2)[0]
        assert point(fork, 1)[1] != point(fork, 2)[1]
    for group in groups:
        stems = with_class(group, "mobile-stem")
        leaves = with_class(group, "mobile-leaf")
        assert len(stems) == len(leaves)
        for index, stem in enumerate(stems):
            if group is personal:
                assert stem is forks[index]
                assert point(stem, 1) == shared_origin
            else:
                assert on_segment(point(stem, 1), point(rail, 1), point(rail, 2))
                assert point(stem, 1)[0] == point(stem, 2)[0]
            assert point(stem, 2)[1] > point(stem, 1)[1]
    assert len(with_class(svg, "mobile-stem")) == 4


def test_every_stem_reaches_its_shape_without_crossing_the_fill(baricitinib):
    record, benefits = baricitinib
    svg = ET.fromstring(str(mobile(record, benefits=benefits)))
    offsets = {"personal": 6.5, "organizational": 5.7, "societal": 6.2}
    for group in with_class(svg, "mobile-beneficiary"):
        for stem, leaf in zip(
            with_class(group, "mobile-stem"), with_class(group, "mobile-leaf")
        ):
            translate = (
                leaf.get("transform").removeprefix("translate(").removesuffix(")")
            )
            x, y = (float(value) for value in translate.replace(",", " ").split())
            center = x + 8, y + 8
            if leaf.get("data-group") == "personal":
                start, end = point(stem, 1), point(stem, 2)
                assert hypot(center[0] - end[0], center[1] - end[1]) == pytest.approx(
                    offsets["personal"], abs=1e-3
                )
                direction = (center[0] - start[0], center[1] - start[1])
                ray = (end[0] - start[0], end[1] - start[1])
                assert direction[0] * ray[1] - direction[1] * ray[0] == pytest.approx(
                    0, abs=1e-2
                )
                assert hypot(*ray) < hypot(*direction)
            else:
                assert point(stem, 2) == pytest.approx(
                    (center[0], center[1] - offsets[leaf.get("data-group")])
                )
    first_leaf = with_class(svg, "mobile-leaf")[0]
    assert first_leaf.get("data-depth") == "5"
    assert len(with_class(first_leaf, "halo")) == 2


def test_child_fills_follow_their_own_evidence(baricitinib):
    record, benefits = baricitinib
    benefits[1] = benefits[1].model_copy(update={"evidence_word": "reported"})
    svg = ET.fromstring(str(mobile(record, benefits=benefits)))
    first, second, organization, society = with_class(svg, "mobile-leaf")
    # Studied is lined inside a plain outline. Reported draws the plain outline alone.
    assert "conf-medium" in first.get("class").split()
    assert "conf-medium" in second.get("class").split()
    assert "line-solid" in with_class(first, "evidence-line")[0].get("class").split()
    assert "line-solid" in with_class(second, "evidence-line")[0].get("class").split()
    assert len(with_class(first, "evidence-hatch")) == 1
    assert not with_class(second, "evidence-hatch")
    for leaf in (first, second):
        assert len(with_class(leaf, "mk-ground")) == 1
    for leaf in (organization, society):
        assert f"conf-{record.confidence}" in leaf.get("class").split()


def test_accessible_labels_name_each_benefit_and_preserve_qualifications(baricitinib):
    record, benefits = baricitinib
    benefits[0] = benefits[0].model_copy(
        update={"title": 'Fewer deaths & "lives saved"'}
    )
    svg = ET.fromstring(str(mobile(record, benefits=benefits)))
    for leaf, benefit in zip(with_class(svg, "mobile-leaf")[:2], benefits):
        title = "".join(leaf.find("title").itertext())
        assert benefit.title in title
        assert benefit.ratings[0].reason in title
        assert benefit.title in svg.get("aria-label")
    for leaf, rating in zip(with_class(svg, "mobile-leaf")[2:], record.ratings[1:]):
        assert rating.reason in "".join(leaf.find("title").itertext())


def test_explicit_rating_filter_remains_authoritative(baricitinib):
    record, benefits = baricitinib
    selected = [record.ratings[1]]
    assert mobile(record, ratings=selected, benefits=benefits) == mobile(
        record, ratings=selected
    )
    assert mobile(record, ratings=[], benefits=benefits) == mobile(record, ratings=[])


def test_empty_bundle_and_single_benefit_keep_existing_rendering(baricitinib):
    record, benefits = baricitinib
    assert mobile(record, benefits=[]) == mobile(record)
    child_svg = ET.fromstring(str(mobile(benefits[0])))
    assert not with_class(child_svg, "mobile-bundled")
    assert "Depth 5 for a person" in child_svg.get("aria-label")
