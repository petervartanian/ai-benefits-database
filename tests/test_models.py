import pytest
from pydantic import ValidationError

from aibd.models import Evidence, Record, StakeholderGroup


def base(**overrides) -> dict:
    record = {
        "id": "AIBD-0001",
        "title": "t",
        "summary": "s",
        "category": "benefit created",
        "date_observed": "2024-01-01",
        "account": "a",
        "unexpected": True,
        "purpose": "p",
        "system": "s",
        "domain": "d",
        "benefit_type": "Improved Learning",
        "ratings": [{"group": "personal", "depth": 2, "reason": "r"}],
        "ai_role": {"status": "assessed", "statement": "s"},
        "evidence": [{"kind": "dataset", "citation": "c", "written_by": "independent"}],
        "replication": {"produced_by": ["x"], "must_hold": ["x"]},
        "revisions": [{"date": "2024-01-02", "change": "c", "editor": "e"}],
    }
    record.update(overrides)
    return record


def test_valid_record() -> None:
    record = Record.model_validate(base())
    assert record.deepest == 2
    assert record.updated.isoformat() == "2024-01-02"


def test_makers_press_release_alone_is_low_confidence() -> None:
    record = Record.model_validate(
        base(
            evidence=[
                {"kind": "press release", "citation": "c", "written_by": "makers"}
            ]
        )
    )
    assert record.confidence == "low"


def test_deployer_report_alone_is_claimed() -> None:
    record = Record.model_validate(
        base(evidence=[{"kind": "report", "citation": "c", "written_by": "deployer"}])
    )
    assert record.evidence_word == "claimed"
    assert record.confidence == "low"


def test_interested_evaluator_does_not_count_as_independent() -> None:
    record = Record.model_validate(
        base(
            evidence=[
                {
                    "kind": "peer-reviewed study",
                    "citation": "A study with sponsor involvement",
                    "written_by": "evaluator",
                }
            ]
        )
    )
    assert not record.evidence[0].independent
    assert record.evidence_word == "claimed"
    assert record.claim_status == "The evaluator's account"
    assert "the evaluators' peer-reviewed study" in record.claim_basis


def test_independent_report_is_studied_at_the_independent_level() -> None:
    record = Record.model_validate(
        base(
            evidence=[
                {"kind": "press release", "citation": "own", "written_by": "makers"},
                {"kind": "report", "citation": "audit", "written_by": "independent"},
            ]
        )
    )
    assert record.evidence_word == "studied"
    assert record.confidence == "medium"


@pytest.mark.parametrize(
    ("author", "level", "confidence", "status"),
    [
        ("independent", "reported", "medium", "Independently reported"),
        ("deployer", "claimed", "low", "The deployer's account"),
        ("makers", "claimed", "low", "The makers' claim"),
    ],
)
def test_descriptive_reports_preserve_format_and_authorship_without_implying_a_study(
    author, level, confidence, status
):
    record = Record.model_validate(
        base(
            evidence=[
                {
                    "kind": "descriptive report",
                    "citation": "An account of the deployment based on interviews",
                    "written_by": author,
                }
            ]
        )
    )
    restored = Record.model_validate_json(record.model_dump_json())
    assert restored.evidence[0].kind == "descriptive report"
    assert restored.evidence[0].written_by == author
    assert restored.evidence[0].independent == (author == "independent")
    assert restored.evidence_word == level
    assert restored.confidence == confidence
    assert restored.claim_status == status
    assert "descriptive report" in restored.claim_basis
    if author == "independent":
        assert "no independent study of the benefit" in restored.claim_basis
        assert "no independent study or research report" not in restored.claim_basis
    assert "supports_benefit" not in restored.model_dump()["evidence"][0]


def test_descriptive_reports_remain_available_in_source_groups_and_filters():
    from aibd.build import evidence_of, source_groups
    from scripts.load_candidates import KIND_MAP

    record = Record.model_validate(
        base(
            evidence=[
                {
                    "kind": "descriptive report",
                    "citation": citation,
                    "written_by": "independent",
                }
                for citation in ("An interview report", "A second interview report")
            ]
        )
    )
    assert evidence_of(record) == "descriptive report"
    assert len(source_groups(record)) == 2
    assert all(g["kind"] == "descriptive report" for g in source_groups(record))
    assert "two independent descriptive reports" in record.claim_basis
    assert KIND_MAP["descriptive report"] == "descriptive report"


@pytest.mark.parametrize(
    "kind",
    [
        "court document",
        "regulatory document",
        "audit report",
        "assessment report",
        "peer-reviewed study",
        "descriptive report",
    ],
)
def test_contextual_sources_do_not_raise_benefit_confidence(kind):
    record = Record.model_validate(
        base(
            evidence=[
                {
                    "kind": kind,
                    "citation": "Procedural or background material",
                    "written_by": "independent",
                    "supports_benefit": False,
                },
                {
                    "kind": "news report",
                    "citation": "Independent account of the benefit",
                    "written_by": "independent",
                },
            ]
        )
    )
    assert record.evidence[0].independent
    assert record.evidence_word == "reported"
    assert record.confidence == "medium"
    assert record.claim_status == "Independently reported"
    assert record.source_count == 2
    assert f"one independent {kind}" in record.claim_basis
    assert "For the benefit itself" in record.claim_basis
    assert "no independent study or research report" in record.claim_basis
    assert "no finding by an external body" in record.claim_basis
    assert record.model_dump(mode="json")["evidence"][0]["supports_benefit"] is False


def test_procedural_order_does_not_upgrade_a_deployers_account():
    record = Record.model_validate(
        base(
            evidence=[
                {
                    "kind": "court document",
                    "citation": "An order to undertake a process",
                    "written_by": "independent",
                    "supports_benefit": False,
                },
                {
                    "kind": "report",
                    "citation": "The deployer's assessment",
                    "written_by": "deployer",
                },
            ]
        )
    )
    assert record.evidence_word == "claimed"
    assert record.confidence == "low"
    assert record.claim_status == "The deployer's account"
    assert "no independent source" in record.claim_basis
    assert "no finding by an external body" in record.claim_basis


def test_contextual_personal_account_does_not_supply_benefit_authorship():
    record = Record.model_validate(
        base(
            evidence=[
                {
                    "kind": "report",
                    "citation": "Personal background",
                    "written_by": "beneficiary",
                    "supports_benefit": False,
                },
                {
                    "kind": "report",
                    "citation": "Product result",
                    "written_by": "makers",
                },
            ]
        )
    )
    assert record.claim_status == "The makers' claim"
    record.evidence[1].supports_benefit = False
    assert record.claim_status == "Listed, not verified"


def test_benefit_findings_keep_their_existing_confidence():
    record = Record.model_validate(
        base(
            evidence=[
                {
                    "kind": "court document",
                    "citation": "A finding about the benefit",
                    "written_by": "independent",
                    "supports_benefit": True,
                }
            ]
        )
    )
    assert record.evidence_word == "found"
    assert record.confidence == "high"
    assert record.claim_status == "Found by a court"
    assert "no finding" not in record.claim_basis


def test_benefit_support_defaults_preserve_serialization_and_existing_fingerprint():
    from aibd.requirements import canonical_fingerprint

    record = Record.model_validate(base())
    assert record.evidence[0].supports_benefit
    assert "supports_benefit" not in record.evidence[0].model_dump()
    assert "supports_benefit" not in record.model_dump(mode="json")["evidence"][0]
    assert canonical_fingerprint(record) == (
        "52350893c3ba24ce45fe7c9a925cfab909b2d01bdb38b3b6774612b3741e6d87"
    )
    record.evidence[0].supports_benefit = False
    exported = record.model_dump_json()
    restored = Record.model_validate_json(exported)
    assert restored.evidence[0].supports_benefit is False
    assert canonical_fingerprint(restored) != (
        "52350893c3ba24ce45fe7c9a925cfab909b2d01bdb38b3b6774612b3741e6d87"
    )
    assert (
        Evidence.model_json_schema()["properties"]["supports_benefit"]["default"]
        is True
    )


@pytest.mark.parametrize(
    ("second_url", "source_phrase"),
    [
        ("https://example.org/interview", "one independent news report"),
        ("http://www.example.org/interview/", "one independent news report"),
        ("https://example.org/follow-up", "two independent news reports"),
    ],
)
def test_claim_basis_counts_documents_instead_of_quotations(
    second_url: str, source_phrase: str
) -> None:
    evidence = [
        {
            "kind": "news report",
            "citation": "Interview, on the alert",
            "url": "https://example.org/interview",
            "written_by": "independent",
            "quote": "The watch alerted me.",
        },
        {
            "kind": "news report",
            "citation": "Reporting on the diagnosis",
            "url": second_url,
            "written_by": "independent",
            "quote": "The doctor confirmed the diagnosis.",
        },
    ]
    record = Record.model_validate(base(evidence=evidence))

    assert record.claim_basis.startswith(f"Sources: {source_phrase}.")
    assert record.source_count == (2 if "two" in source_phrase else 1)
    # Document counts must not remove quotations or alter serialized records.
    assert record.model_dump(mode="json")["evidence"] == [
        {"title": None, "date": None, **source} for source in evidence
    ]


def test_legacy_vendor_flag_maps_to_written_by() -> None:
    record = Record.model_validate(
        base(evidence=[{"kind": "report", "citation": "c", "vendor_authored": True}])
    )
    assert record.evidence[0].written_by == "makers"


@pytest.mark.parametrize("depth", [0, -6, 6, 9])
def test_depth_must_be_one_to_five(depth: int) -> None:
    with pytest.raises(ValidationError):
        Record.model_validate(
            base(ratings=[{"group": "personal", "depth": depth, "reason": "r"}])
        )


def test_unassessed_rating() -> None:
    record = Record.model_validate(
        base(ratings=[{"group": "societal", "depth": None, "reason": "r"}])
    )
    assert record.deepest is None
    assert record.depth_for(StakeholderGroup.SOCIETAL) is None


def test_each_group_rated_once() -> None:
    with pytest.raises(ValidationError, match="rated once"):
        Record.model_validate(
            base(
                ratings=[
                    {"group": "personal", "depth": 1, "reason": "r"},
                    {"group": "personal", "depth": 3, "reason": "r"},
                ]
            )
        )


def test_deepest_is_the_maximum() -> None:
    record = Record.model_validate(
        base(
            ratings=[
                {"group": "personal", "depth": 1, "reason": "r"},
                {"group": "societal", "depth": 4, "reason": "r"},
            ]
        )
    )
    assert record.deepest == 4


def test_revisions_must_be_in_order() -> None:
    with pytest.raises(ValidationError, match="date order"):
        Record.model_validate(
            base(
                revisions=[
                    {"date": "2024-02-01", "change": "c", "editor": "e"},
                    {"date": "2024-01-01", "change": "c", "editor": "e"},
                ]
            )
        )


def test_unknown_field_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Record.model_validate(base(severity=3))


def test_general_benefit_depth_is_independent_of_category_and_confidence() -> None:
    rated = Record.model_validate(
        base(
            category="program",
            evidence=[{"kind": "report", "citation": "c", "written_by": "deployer"}],
        )
    )
    assert rated.deepest == 2
    assert rated.on_scale is True
    assert rated.evidence_word == "claimed"
    record = Record.model_validate(
        base(
            category="program",
            ratings=[{"group": "personal", "depth": None, "reason": "r"}],
        )
    )
    assert record.on_scale is False


def test_source_month_is_not_presented_as_an_event_day() -> None:
    record = Record.model_validate(
        base(
            date_observed="2025-06-01",
            date_basis="source information",
            date_precision="month",
            benefit_status="intended",
        )
    )
    assert record.date_label == "Source information as of"
    assert record.date_display == "June 2025"


def test_unknown_source_relationship_is_never_independent() -> None:
    record = Record.model_validate(
        base(evidence=[{"kind": "report", "citation": "c", "written_by": "unknown"}])
    )
    assert record.evidence[0].independent is False
    assert record.confidence == "low"
    assert "relationship unassessed" in record.claim_basis
    with pytest.raises(ValidationError, match="written_by"):
        Record.model_validate(base(evidence=[{"kind": "report", "citation": "c"}]))


def test_legacy_not_vendor_does_not_imply_independence() -> None:
    record = Record.model_validate(
        base(evidence=[{"kind": "report", "citation": "c", "vendor_authored": False}])
    )
    assert record.evidence[0].written_by == "unknown"
    assert record.confidence == "low"


def test_missing_date_qualifiers_and_unknown_intention_remain_explicit() -> None:
    record = Record.model_validate(base(unexpected=None))
    assert record.date_basis == "unassessed"
    assert record.date_precision == "unassessed"
    assert record.date_display == "2024 (precision unassessed)"
    assert record.unexpected is None


@pytest.mark.parametrize(
    ("kind", "status"),
    [
        ("audit report", "Found by an auditor"),
        ("inquiry report", "Found by an inquiry"),
        ("assessment report", "Found by an assessment body"),
        ("evaluation report", "Found by an evaluation office"),
    ],
)
def test_findings_by_external_bodies_give_the_grade_found(kind, status):
    record = Record.model_validate(
        base(
            evidence=[
                {
                    "kind": kind,
                    "citation": "An external body's own finding about the benefit",
                    "written_by": "independent",
                }
            ]
        )
    )
    assert record.evidence_word == "found"
    assert record.confidence == "high"
    assert record.claim_status == status
