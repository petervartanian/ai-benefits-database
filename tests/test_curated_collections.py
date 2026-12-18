import json
import re
from collections import Counter
from pathlib import Path

import pytest

from aibd.curated_collections import build_curated_collections, case_jurisdictions
from aibd.data import load_records, load_taxonomy

DATA = Path(__file__).resolve().parents[1] / "data"


@pytest.fixture(scope="module")
def records():
    return load_records(DATA / "records.json", load_taxonomy(DATA / "taxonomy.json"))


def views(records):
    return {view["slug"]: view for view in build_curated_collections(records)}


def test_membership_preserves_cases_and_their_assessments(records) -> None:
    original = {record.id: record.model_dump(mode="json") for record in records}
    for view in build_curated_collections(records):
        assert len({record.id for record in view["records"]}) == view["count"]
        assert set(view["entries"]) == {record.id for record in view["records"]}
        for record in view["records"]:
            assert record.model_dump(mode="json") == original[record.id]
            assert view["entries"][record.id]["reason"]
            assert view["entries"][record.id]["details"]


def test_querist_keeps_adverse_findings_and_excludes_context_only_documents(
    records,
) -> None:
    querist = views(records)["querist"]
    entries = querist["entries"]
    # Delhi's court recorded a failure; it still belongs in scrutiny.
    assert entries["AIBD-0314"]["filters"]["kind"] == "Challenges"
    assert any(
        "cracking any case" in detail["value"]
        or "not helped crack any" in detail["value"]
        for detail in entries["AIBD-0314"]["details"]
    )
    assert entries["AIBD-0177"]["filters"]["kind"] == "Withdrawals"
    assert entries["AIBD-0175"]["filters"]["kind"] == "Challenges"
    assert any(
        detail["label"] == "Follow-up" and "approval disparities" in detail["value"]
        for detail in entries["AIBD-0175"]["details"]
    )
    assert (
        "AIBD-0789" in entries
    )  # Official material about the system keeps a benefit in the collection.
    for record_id in ("AIBD-0006", "AIBD-0118", "AIBD-0123", "AIBD-0146", "AIBD-0324"):
        assert record_id not in entries
    assert any(detail.get("url") for detail in entries["AIBD-0314"]["details"])


def test_querist_does_not_turn_a_maker_filing_into_independent_evidence(
    records,
) -> None:
    record = next(record for record in records if record.id == "AIBD-0296")
    before = (record.evidence_word, record.claim_status, record.confidence)
    selected = views([record])["querist"]["records"]
    assert selected == [record]
    assert (record.evidence_word, record.claim_status, record.confidence) == before
    assert record.evidence_word != "found"


def test_querist_shows_a_later_challenge_beside_regulatory_findings(
    records,
):
    record = next(record for record in records if record.id == "AIBD-0042")
    entry = views([record])["querist"]["entries"][record.id]
    # The European withdrawal challenges the benefit. The FDA's documents do not
    # mention the AI, so the grade rests on the trials that credit its prediction.
    assert entry["presentation"]["summary_label"] == "Challenge"
    assert entry["presentation"]["documents"][0]["kind"] == "press release"
    assert record.later.status == "challenged"
    assert record.evidence_word == "studied"


@pytest.mark.parametrize(
    ("location", "expected"),
    [
        ("Busia County, Kenya; Mkuranga, Tanzania", ["Kenya", "Tanzania"]),
        ("Sea of Marmara, Türkiye (alerts also in Greece)", ["Turkey", "Greece"]),
        ("New South Wales, Australia", ["Australia"]),
        ("Benin City, Nigeria", ["Nigeria"]),
        ("Atlanta, Georgia, United States", ["United States"]),
        ("Democratic Republic of the Congo", ["Democratic Republic of the Congo"]),
        ("Gulf of Mexico, Bay of Bengal, and Arabian Sea (planned pilots)", []),
        ("Gulf of Mexico; Veracruz, Mexico", ["Mexico"]),
        ("Global", []),
        (
            "United States, Italy (authors' institutions; case locations not readable)",
            [],
        ),
        ("Gothenburg, Sweden (inferred from author affiliations)", []),
        ("Basra, Iraq (location reported as apparent, not confirmed)", []),
        (None, []),
    ],
)
def test_viator_reads_jurisdictions_without_inventing_them(location, expected) -> None:
    assert case_jurisdictions(location) == expected


def test_viator_requires_known_case_geography_and_does_not_use_deployer_seat(
    records,
) -> None:
    by_id = {record.id: record for record in records}
    selected = views(records)["viator"]
    assert "AIBD-0191" in selected["entries"]
    assert selected["entries"]["AIBD-0191"]["filters"]["destination"] == [
        "Kenya",
        "Tanzania",
    ]
    assert "AIBD-0360" not in selected["entries"]  # New South Wales is in Australia.
    assert (
        "AIBD-0281" not in selected["entries"]
    )  # Author affiliations are not case locations.
    assert "AIBD-0344" not in selected["entries"]  # Apparent, unconfirmed location.
    only_seat = by_id["AIBD-0191"].model_copy(
        update={"location": None, "deployer_country": "France"}
    )
    missing_origin = by_id["AIBD-0191"].model_copy(update={"developer_country": None})
    assert views([only_seat, missing_origin])["viator"]["count"] == 0


def test_adyt_preserves_the_counterfactual_distinction(records) -> None:
    adyt = views(records)["adyt"]
    assert adyt["count"] == 171
    assert {
        option["value"]: option["count"] for option in adyt["filters"][0]["options"]
    } == {
        "Specific harm prevented": 41,
        "Protective response, prevention unproven": 130,
    }
    assert all(
        record.category in {"harm prevented", "protective response"}
        for record in adyt["records"]
    )
    # A protective step that was taken, with its effect unproven, stays a protective response.
    birdcast = next(record for record in adyt["records"] if record.id == "AIBD-0103")
    assert birdcast.category == "protective response"
    assert birdcast.benefit_status == "reported"
    # A protective response without a comparator keeps the gap open.
    decoy = next(record for record in adyt["records"] if record.id == "AIBD-0326")
    assert decoy.category == "protective response"
    assert decoy.comparator is None
    assert any(
        detail["label"] == "Basis of the comparison"
        for entry in adyt["entries"].values()
        for detail in entry["details"]
    )


def test_chanticleer_covers_security_and_infrastructure_without_incidental_matches(
    records,
) -> None:
    entries = views(records)["chanticleer"]["entries"]
    for record_id in (
        "AIBD-0236",
        "AIBD-0166",
        "AIBD-0171",
        "AIBD-0313",
        "AIBD-0448",
    ):
        assert record_id in entries
    assert entries["AIBD-0166"]["filters"]["topic"] == "Utilities"
    assert entries["AIBD-0413"]["filters"]["topic"] == "Utilities"
    assert (
        "AIBD-0146" not in entries
    )  # Planetary defense is not automatically military defense.
    assert "AIBD-0116" not in entries  # A parking appeal is not a security deployment.
    assert (
        "AIBD-0334" not in entries
    )  # Constitutional case selection is not threat detection.
    assert (
        "AIBD-0455" not in entries
    )  # Ordinary registration productivity is not infrastructure.
    assert (
        "AIBD-0439" not in entries
    )  # Content-policy compliance is not a safety threat.
    assert (
        "AIBD-0423" not in entries
    )  # General weather modeling is not a hazard warning.


def test_collections_sort_by_evidence_then_depth_and_handle_empty_input(
    records,
) -> None:
    for collection in build_curated_collections(records):
        ranks = {"found": 0, "studied": 1, "reported": 2, "claimed": 3}
        keys = [
            (
                ranks[r.evidence_word],
                -(r.deepest or 0),
                -r.date_observed.toordinal(),
                r.id,
            )
            for r in collection["records"]
        ]
        assert keys == sorted(keys)
    assert [collection["count"] for collection in build_curated_collections([])] == [
        0,
        0,
        0,
        0,
    ]


def test_distinct_presentations_partition_each_collection_once(records) -> None:
    collections = views(records)
    assert set(collections) == {"querist", "viator", "adyt", "chanticleer"}
    reversed_collections = views(list(reversed(records)))
    for slug, collection in collections.items():
        groups = collection["presentation"]["groups"]
        grouped_ids = [
            record_id for group in groups for record_id in group["record_ids"]
        ]
        selected_ids = [record.id for record in collection["records"]]
        assert collection["count"] == len(selected_ids) == len(set(selected_ids))
        assert collection["count"] == sum(group["count"] for group in groups)
        assert Counter(grouped_ids) == Counter(selected_ids)
        assert Counter(grouped_ids) == Counter(collection["entries"].keys())
        assert len({group["key"] for group in groups}) == len(groups)
        assert all(
            re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", group["key"]) for group in groups
        )
        for group in groups:
            assert group["count"] == len(group["record_ids"])
            assert group["record_ids"] == [
                record.id
                for record in collection["records"]
                if record.id in group["record_ids"]
            ]
            assert all(
                collection["entries"][record_id]["presentation"]["group_key"]
                == group["key"]
                for record_id in group["record_ids"]
            )
        assert collection["presentation"] == reversed_collections[slug]["presentation"]
        json.dumps(collection["presentation"])
    for collection in build_curated_collections([]):
        assert collection["presentation"]["groups"] == []


def test_querist_separates_documents_from_substantive_follow_up(records) -> None:
    querist = views(records)["querist"]
    assert [group["label"] for group in querist["presentation"]["groups"]] == [
        "Challenges",
        "Withdrawals",
        "Legal proceedings",
        "Official documents",
    ]
    entries = querist["entries"]
    filing = entries["AIBD-0300"]["presentation"]
    assert filing["document_count"] == 1  # Two excerpts cite the same maker filing.
    assert filing["documents"][0]["written_by"] == "makers"
    assert filing["summary_label"] == "Official document"
    assert filing["follow_up_status"] is None
    assert filing["summary"] == filing["documents"][0]["title"]
    challenged = entries["AIBD-0141"]["presentation"]
    record = next(record for record in records if record.id == "AIBD-0141")
    assert challenged["summary"] == record.later.note
    assert "no source shows that the recovery was reversed" in challenged["summary"]
    assert challenged["summary_label"] == "Challenge"
    assert challenged["documents"] == []
    assert challenged["summary_url"] == record.later.url
    ghost_murmur = entries["AIBD-0328"]["presentation"]
    assert ghost_murmur["follow_up_status"] == "challenged"
    assert ghost_murmur["summary_label"] == "Challenge"
    assert ghost_murmur["kind"] == "Challenges"


def test_viator_pairs_only_named_foreign_jurisdictions(records) -> None:
    viator = views(records)["viator"]
    entries = viator["entries"]
    pairs = viator["presentation"]["pairs"]
    assert all(pair["origin"] != pair["jurisdiction"] for pair in pairs)
    for pair in pairs:
        assert pair["count"] == len(set(pair["record_ids"]))
        for record_id in pair["record_ids"]:
            entry = entries[record_id]["presentation"]
            assert pair["origin"] == entry["origin"]
            assert pair["jurisdiction"] in entry["foreign_jurisdictions"]
    case_pairs = [pair for pair in pairs if "AIBD-0191" in pair["record_ids"]]
    assert {pair["jurisdiction"] for pair in case_pairs} == {"Kenya", "Tanzania"}
    assert viator["presentation"]["pair_count"] == len(pairs)
    assert sum(group["count"] for group in viator["presentation"]["groups"]) == 387
    # A Chinese region that carries another country's name is not that country.
    assert case_jurisdictions("Yimin, Inner Mongolia, China") == ["China"]
    # The country's own name for itself resolves to the name on the map.
    assert case_jurisdictions("Abidjan, Côte d'Ivoire") == ["Ivory Coast"]
    mingomba = entries["AIBD-0587"]["presentation"]
    assert mingomba["origin"] == "United States"
    assert mingomba["foreign_jurisdictions"] == ["Zambia"]


def test_adyt_comparisons_preserve_assumed_and_missing_baselines(records) -> None:
    adyt = views(records)["adyt"]
    assert [item["key"] for item in adyt["filters"]] == ["category", "comparison"]
    assert sum(adyt["presentation"]["comparison_counts"].values()) == adyt["count"]
    assert adyt["presentation"]["comparison_count"] == 103
    assert adyt["presentation"]["comparison_counts"]["undocumented"] == 68
    for record in adyt["records"]:
        entry = adyt["entries"][record.id]
        comparison = entry["presentation"]["comparison"]
        if record.comparator:
            assert comparison["available"] is True
            assert comparison["basis"] == record.comparator.basis
            assert comparison["before"] == record.comparator.before
            assert comparison["after"] == record.comparator.after
            assert entry["filters"]["comparison"] == record.comparator.basis
        else:
            assert comparison["available"] is False
            assert comparison["basis"] is None
            assert comparison["against"] is None
            assert entry["filters"]["comparison"] == "undocumented"


def test_chanticleer_labels_dates_and_does_not_infer_case_jurisdictions(
    records,
) -> None:
    chanticleer = views(records)["chanticleer"]
    assert [item["key"] for item in chanticleer["filters"]] == [
        "topic",
        "benefit",
        "jurisdiction",
    ]
    for record in chanticleer["records"]:
        view = chanticleer["entries"][record.id]["presentation"]
        assert view["date_label"] == record.date_label
        assert view["date_display"] == record.date_display
        assert view["date_basis"] == record.date_basis
        assert view["date_iso"] == record.date_observed.isoformat()
    date_bases = Counter(record.date_basis for record in chanticleer["records"])
    assert chanticleer["presentation"]["event_date_count"] == date_bases["event"]
    assert chanticleer["presentation"]["source_date_count"] == sum(
        count for basis, count in date_bases.items() if basis.startswith("source ")
    )
    assert (
        chanticleer["presentation"]["unassessed_date_count"] == date_bases["unassessed"]
    )
    assert chanticleer["entries"]["AIBD-0209"]["presentation"]["date_basis"] == "event"
    assert (
        chanticleer["entries"]["AIBD-0427"]["presentation"]["date_basis"]
        == "source information"
    )
    assert chanticleer["entries"]["AIBD-0174"]["presentation"]["date_basis"] == "event"
    assert (
        chanticleer["entries"]["AIBD-0148"]["presentation"]["date_basis"]
        == "unassessed"
    )
    maritime = chanticleer["entries"]["AIBD-0427"]
    assert maritime["presentation"]["jurisdictions"] == []
    assert maritime["filters"]["jurisdiction"] == ["Unstated"]
    record = chanticleer["records"][0].model_copy(
        update={
            "location": "Global",
            "deployer_country": "France",
            "benefit_status": None,
        }
    )
    entry = views([record])["chanticleer"]["entries"][record.id]
    assert entry["filters"]["jurisdiction"] == ["Unstated"]
    assert entry["presentation"]["jurisdictions"] == []
    assert entry["filters"]["benefit"] == "not_assessed"
    assert entry["presentation"]["benefit_label"] == "Benefit not assessed"


def test_chanticleer_distinguishes_missing_benefit_assessment_from_uncertainty(
    records,
) -> None:
    selected = views(records)["chanticleer"]["records"]
    missing = selected[0].model_copy(update={"benefit_status": None})
    uncertain = selected[1].model_copy(update={"benefit_status": "unclear"})
    chanticleer = views([missing, uncertain])["chanticleer"]

    assert chanticleer["count"] == 2
    assert set(chanticleer["entries"]) == {missing.id, uncertain.id}
    assert chanticleer["entries"][missing.id]["filters"]["benefit"] == "not_assessed"
    assert chanticleer["entries"][uncertain.id]["filters"]["benefit"] == "unclear"
    assert (
        chanticleer["entries"][missing.id]["presentation"]["benefit_label"]
        == "Benefit not assessed"
    )
    assert (
        chanticleer["entries"][uncertain.id]["presentation"]["benefit_label"]
        == "Unclear"
    )
    benefit_filter = next(
        field for field in chanticleer["filters"] if field["key"] == "benefit"
    )
    assert {
        option["value"]: (option["label"], option["count"])
        for option in benefit_filter["options"]
    } == {
        "not_assessed": ("Benefit not assessed", 1),
        "unclear": ("Unclear", 1),
    }
    assert chanticleer["presentation"]["benefit_counts"]["not_assessed"] == 1
    assert chanticleer["presentation"]["benefit_counts"]["unclear"] == 1
    assert missing.benefit_status is None
    assert uncertain.benefit_status == "unclear"
