"""Guard monetary meaning, review boundaries, and lossless exports."""

import copy
import csv
import json
from collections import Counter
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from aibd.data import DatasetError
from aibd.currency import normalize_amount_display
from aibd.monetary import (
    MonetaryAmount,
    MonetaryClaim,
    MonetaryDataset,
    MonetaryObservation,
    load_monetary,
    monetary_group,
    monetary_view,
    write_monetary_exports,
)

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def records():
    return json.loads((ROOT / "data/records.json").read_text())


@pytest.fixture(scope="module")
def claims(records):
    return load_monetary(ROOT / "data/dividend.json", records)


@pytest.fixture
def curated(claims):
    return next(c for c in claims if c.case_id == "AIBD-0173").model_dump(mode="json")


def test_complete_candidate_inventory_and_publication_boundary(claims):
    assert len(claims) == 35
    assert Counter(c.curation_status for c in claims) == {
        "curated": 19,
        "context_only": 16,
    }
    assert len({c.id for c in claims}) == 35
    assert all(c.legacy_audit["id"] == c.case_id for c in claims)
    assert all(c.legacy_audit["value"]["quote"] for c in claims)
    assert sum(c.eligible for c in claims) == 19
    contexts = {c.case_id for c in claims if c.curation_status == "context_only"}
    assert contexts == {
        "AIBD-0331",
        "AIBD-0332",
        "AIBD-0232",
        "AIBD-0129",
        "AIBD-0147",
        "AIBD-0238",
        "AIBD-0359",
        "AIBD-0150",
        "AIBD-0186",
        "AIBD-0187",
        "AIBD-0202",
        "AIBD-0210",
        "AIBD-0317",
        "AIBD-0335",
        "AIBD-0336",
        "AIBD-0338",
    }
    assert not any(c.net_benefit_established for c in claims)


def test_context_cannot_be_promoted_to_monetary_benefit(claims):
    row = next(c for c in claims if c.curation_status == "context_only").model_dump(
        mode="json"
    )
    row["curation_status"] = "curated"
    with pytest.raises(ValidationError, match="contextual amounts"):
        MonetaryClaim.model_validate(row)
    row["curation_status"] = "context_only"
    row["financial_type"] = "cash_saving"
    with pytest.raises(ValidationError, match="contextual amount"):
        MonetaryClaim.model_validate(row)


@pytest.mark.parametrize(
    "field,value",
    [
        ("case_link_status", "mismatch"),
        ("ai_attribution_status", "ai_component_unresolved"),
        ("source_review_status", "awaiting_review"),
        ("realization", "mixed"),
        ("realization", "unverified"),
    ],
)
def test_curated_needs_resolved_evidence_and_accounting(curated, field, value):
    curated[field] = value
    with pytest.raises(ValidationError):
        MonetaryClaim.model_validate(curated)


def test_curated_needs_actual_dated_primary_review(curated):
    curated["sources"][0]["primary"] = False
    with pytest.raises(ValidationError, match="dated primary source"):
        MonetaryClaim.model_validate(curated)
    curated["sources"][0]["primary"] = True
    curated["sources"][0]["review_method"] = "indexed_excerpt"
    with pytest.raises(ValidationError, match="full-text primary source"):
        MonetaryClaim.model_validate(curated)
    curated["source_review_status"] = "primary_excerpt_checked"
    claim = MonetaryClaim.model_validate(curated)
    assert claim.eligible
    assert claim.sources[0].review_method == "indexed_excerpt"


def test_amount_interval_and_missingness_are_not_fabricated():
    amount = MonetaryAmount(source_text="Not stated")
    assert amount.value is None
    zero = MonetaryAmount(
        source_text="$0",
        value="0",
        qualifier="exact",
        currency="USD",
        currency_basis="explicit",
    )
    assert zero.value == Decimal("0")
    valid = {
        "source_text": "$1–2",
        "lower": "1",
        "upper": "2",
        "qualifier": "range",
        "currency": "USD",
        "currency_basis": "explicit",
    }
    assert MonetaryAmount(**valid).lower == Decimal("1")
    for change in (
        {"upper": None},
        {"value": "1"},
        {"lower": "3"},
        {"qualifier": "exact"},
    ):
        with pytest.raises(ValidationError):
            MonetaryAmount(**(valid | change))
    for value in ("NaN", "Infinity", "-Infinity"):
        with pytest.raises(ValidationError):
            MonetaryAmount(source_text=value, value=value, qualifier="exact")


def test_foreign_keys_and_unique_claim_ids_but_repeated_cases(
    tmp_path, records, curated
):
    original = json.loads((ROOT / "data/dividend.json").read_text())
    original["claims"] = [curated, copy.deepcopy(curated)]
    with pytest.raises(ValidationError, match="duplicate monetary"):
        MonetaryDataset.model_validate(original)
    original["claims"][1]["id"] = "DIV-9999"
    file = tmp_path / "claims.json"
    file.write_text(json.dumps(original))
    assert len(load_monetary(file, records)) == 2
    original["claims"][1]["case_id"] = "AIBD-9999"
    file.write_text(json.dumps(original))
    with pytest.raises(DatasetError, match="unknown cases"):
        load_monetary(file, records)


def test_known_semantic_traps_stay_explicit(claims):
    by = {c.case_id: c for c in claims}
    assert by["AIBD-0338"].case_link_status == "mismatch"
    assert by["AIBD-0336"].case_link_status == "mismatch"
    # Mixed actual and projected rows, an income level and money held in escrow
    # are settled as context, never as realized gains.
    for case_id in ("AIBD-0186", "AIBD-0202", "AIBD-0187"):
        assert by[case_id].curation_status == "context_only"
        assert by[case_id].realization == "context"
        assert not by[case_id].eligible
    assert by["AIBD-0202"].amount_basis == "reference"
    assert by["AIBD-0202"].amount.value == Decimal("118000")
    assert by["AIBD-0187"].amount.source_text == "US$4.41 billion in escrow"
    assert by["AIBD-0187"].ai_attribution_status == "ai_component_unresolved"
    assert by["AIBD-0013"].realization == "awarded"
    assert by["AIBD-0163"].realization == "annualized_estimate"
    assert by["AIBD-0105"].amount.value is None
    assert by["AIBD-0105"].amount.lower == Decimal("149000000")
    assert by["AIBD-0144"].amount.qualifier == "more_than"


def test_views_are_plain_and_do_not_hide_evidence_boundaries(claims, records):
    index = {r["id"]: r for r in records}
    for claim in claims:
        row = monetary_view(claim, index)
        json.dumps(row)
        assert row["case_url"] == f"benefit/{claim.case_id}.html"
        assert row["eligible"] == claim.eligible
        assert row["source_display"] == claim.amount.source_text
        assert row["amount_display"] == normalize_amount_display(
            claim.amount.source_text
        )
        assert row["limitations"]
        assert "review_method" in row["sources"][0]
        assert "total" not in row
    ato = next(c for c in claims if c.case_id == "AIBD-0337")
    assert (
        monetary_view(ato, index)["source_review_status"] == "primary_excerpt_checked"
    )


def test_reviewed_value_claims_exclude_awards_transfers_and_acquisitions(claims):
    grouped = {
        group: {
            claim.id
            for claim in claims
            if claim.eligible and monetary_group(claim) == group
        }
        for group in ("value", "payments", "other", "context")
    }
    assert grouped == {
        "value": {
            "DIV-0001",
            "DIV-0005",
            "DIV-0006",
            "DIV-0007",
            "DIV-0008",
            "DIV-0010",
            "DIV-0012",
            "DIV-0018",
            "DIV-0019",
            "DIV-0021",
            "DIV-0022",
            "DIV-0023",
            "DIV-0029",
            "DIV-0031",
            "DIV-0032",
            "DIV-0033",
        },
        "payments": {"DIV-0003", "DIV-0014", "DIV-0017"},
        "other": set(),
        "context": set(),
    }
    prize = next(claim for claim in claims if claim.id == "DIV-0014")
    assert prize.realization == "awarded"
    assert not prize.net_benefit_established


def test_grouping_keeps_review_states_and_outcome_levels_separate(claims, records):
    index = {record["id"]: record for record in records}
    original = [claim.model_dump(mode="json") for claim in claims]
    views = [monetary_view(claim, index) for claim in claims]
    assert Counter(
        (view["curation_status"], view["monetary_group"]) for view in views
    ) == {
        ("curated", "value"): 16,
        ("curated", "payments"): 3,
        ("context_only", "context"): 16,
    }
    income_level = next(view for view in views if view["id"] == "DIV-0034")
    assert income_level["amount_basis"] == "reference"
    assert income_level["monetary_group"] == "context"
    assert not income_level["eligible"]
    # No settled claim is pending or an outcome level, so build one: the income
    # level as revenue awaiting review stays out of value and unpublished.
    pending = next(claim for claim in claims if claim.id == "DIV-0034").model_dump(
        mode="json"
    )
    pending.update(
        curation_status="awaiting_review",
        source_review_status="awaiting_review",
        monetary_role="outcome_amount_claim",
        financial_type="revenue",
        amount_basis="outcome_level",
        realization="unverified",
    )
    level = monetary_view(MonetaryClaim.model_validate(pending), index)
    assert level["curation_status"] == "awaiting_review"
    assert level["monetary_group"] == "other"
    assert not level["eligible"]
    for claim, view in zip(claims, views):
        assert view["title"] == claim.title
        assert view["case_title"] == index[claim.case_id]["title"]
        assert view["eligible"] == claim.eligible
        assert view["realization"] == claim.realization
    assert [claim.model_dump(mode="json") for claim in claims] == original


def test_either_payment_classification_prevents_value_grouping(claims):
    payment = next(claim for claim in claims if claim.id == "DIV-0014")
    # A partial reclassification must not turn a transaction into created value.
    assert (
        monetary_group(payment.model_copy(update={"financial_type": "revenue"}))
        == "payments"
    )
    assert (
        monetary_group(
            payment.model_copy(update={"monetary_role": "outcome_amount_claim"})
        )
        == "payments"
    )


def test_exports_separate_curated_candidates_and_preserve_amounts(tmp_path, claims):
    write_monetary_exports(claims, tmp_path)
    data = tmp_path / "data"
    published = json.loads((data / "fructus.json").read_text())
    candidates = json.loads((data / "fructus-candidates.json").read_text())
    assert len(published) == 19
    assert len(candidates) == 35
    assert all(c["eligible"] for c in published)
    assert all(c["legacy_audit"] for c in candidates)
    assert {p["id"] for p in published} < {c["id"] for c in candidates}
    glad = next(c for c in published if c["case_id"] == "AIBD-0105")
    assert glad["amount"]["lower"] == "149000000"
    assert glad["amount"]["upper"] == "696000000"
    assert glad["amount"]["value"] is None
    with (data / "fructus-candidates.csv").open(newline="") as fh:
        csv_rows = list(csv.DictReader(fh))
    assert len(csv_rows) == 35
    assert json.loads(csv_rows[0]["legacy_audit"])["id"] == candidates[0]["case_id"]
    schema = json.loads((data / "fructus-schema.json").read_text())
    assert schema["type"] == "array"
    assert "eligible" in schema["items"]["required"]
    assert schema["$defs"]["MonetaryAmount"]
    assert not any("total" in p.name for p in data.iterdir())


def test_csv_quotes_formula_like_text_and_keeps_decimal_precision(tmp_path, curated):
    curated["title"] = '=HYPERLINK("https://example.com")'
    curated["amount"].update(
        value="12345678901234567890.12", source_text="US$12345678901234567890.12"
    )
    claim = MonetaryClaim.model_validate(curated)
    write_monetary_exports([claim], tmp_path)
    with (tmp_path / "data/fructus.csv").open(newline="") as fh:
        row = next(csv.DictReader(fh))
    assert row["title"].startswith("'=")
    assert json.loads(row["amount"])["value"] == "12345678901234567890.12"


def extra_amount(
    curated, *, local_id="eur-equivalent", relationship="source_equivalent"
):
    """Synthetic fixture, never a new observation in the production dataset."""
    return {
        "id": local_id,
        "amount": {
            "source_text": "Approximately EUR900 million",
            "value": "900000000",
            "qualifier": "approximately",
            "currency": "EUR",
            "currency_basis": "explicit",
            "price_basis": curated["amount"]["price_basis"],
        },
        "relationship": relationship,
        "equivalent_to": "primary" if relationship == "source_equivalent" else None,
        "equivalence_note": (
            "The synthetic source gives a rounded equivalent of the same amount."
            if relationship == "source_equivalent"
            else None
        ),
        "period": curated["period"],
        "unit": curated["unit"],
        "realization": curated["realization"],
        "accounting_boundary": curated["accounting_boundary"],
        "sources": [
            {
                "url": "https://example.com/multicurrency-test",
                "title": "Synthetic multi-currency test source",
                "quote": "One billion U.S. dollars, approximately EUR900 million.",
                "primary": True,
                "written_by": "deployer",
                "reviewed_at": "2026-10-23",
                "review_method": "full_text",
            }
        ],
        "source_review_status": "primary_source_checked",
        "review_note": "Test-only source assessment of the additional amount.",
    }


def test_existing_primary_api_is_preserved_with_no_additions(curated, records):
    curated.pop("additional_amounts", None)
    claim = MonetaryClaim.model_validate(curated)
    assert claim.additional_amounts == []
    view = monetary_view(claim, {r["id"]: r for r in records})
    assert view["currency"] == "USD"
    assert view["amount_display"] == curated["amount"]["source_text"]
    assert view["currencies"] == ["USD"]
    assert not view["has_unstated_currency"]
    assert len(view["amounts"]) == 1
    assert view["amounts"][0]["id"] == "primary"


def test_source_equivalent_shares_one_observation_and_preserves_rounding(
    curated, records
):
    curated["additional_amounts"] = [extra_amount(curated)]
    claim = MonetaryClaim.model_validate(curated)
    view = monetary_view(claim, {r["id"]: r for r in records})
    assert view["currencies"] == ["EUR", "USD"]
    assert len(view["amounts"]) == 2
    primary, equivalent = view["amounts"]
    assert primary["economic_group_id"] == equivalent["economic_group_id"]
    assert equivalent["equivalent_to"] == "primary"
    assert equivalent["relationship_label"] == "Source-stated equivalent"
    assert equivalent["amount_qualifier"] == "approximately"
    assert equivalent["amount_value"] == "900000000"
    assert view["currency"] == "USD"
    assert not any("exchange_rate" in row or "total" in row for row in view["amounts"])


def test_separate_amount_has_own_period_and_can_have_source_equivalent(
    curated, records
):
    separate = extra_amount(curated, local_id="later-eur", relationship="separate")
    separate["period"] = "A later, explicitly separate measurement period."
    equivalent = extra_amount(curated, local_id="later-gbp")
    equivalent["equivalent_to"] = "later-eur"
    equivalent["period"] = separate["period"]
    equivalent["amount"].update(
        currency="GBP", value="700000000", source_text="GBP700 million"
    )
    curated["additional_amounts"] = [separate, equivalent]
    view = monetary_view(
        MonetaryClaim.model_validate(curated), {r["id"]: r for r in records}
    )
    assert view["currencies"] == ["EUR", "GBP", "USD"]
    assert len({row["economic_group_id"] for row in view["amounts"]}) == 2
    assert (
        view["amounts"][1]["economic_group_id"]
        == view["amounts"][2]["economic_group_id"]
    )
    assert view["amounts"][1]["period"] != view["amounts"][0]["period"]


def test_unreviewed_extra_does_not_inherit_primary_review(curated, records):
    additional = extra_amount(curated)
    additional["source_review_status"] = "awaiting_review"
    curated["additional_amounts"] = [additional]
    with pytest.raises(ValidationError, match="cannot inherit"):
        MonetaryClaim.model_validate(curated)
    curated["curation_status"] = "awaiting_review"
    claim = MonetaryClaim.model_validate(curated)
    assert not claim.eligible
    view = monetary_view(claim, {r["id"]: r for r in records})
    assert view["amounts"][0]["source_checked"]
    assert not view["amounts"][1]["source_checked"]


def test_checked_secondary_equivalent_is_explicit_and_does_not_promote_pending_claim(
    curated, records
):
    additional = extra_amount(curated)
    additional["sources"][0]["primary"] = False
    additional["source_review_status"] = "source_checked"
    curated["additional_amounts"] = [additional]
    assert MonetaryClaim.model_validate(curated).eligible
    curated["curation_status"] = "awaiting_review"
    claim = MonetaryClaim.model_validate(curated)
    view = monetary_view(claim, {r["id"]: r for r in records})
    assert not view["eligible"]
    assert view["amounts"][1]["source_checked"]
    assert view["amounts"][1]["source_review_status"] == "source_checked"
    assert not view["amounts"][1]["sources"][0]["primary"]
    additional["sources"][0].update(reviewed_at=None, review_method="unreviewed")
    with pytest.raises(ValidationError, match="own dated source review"):
        MonetaryObservation.model_validate(additional)


@pytest.mark.parametrize(
    "field,value",
    [
        ("id", "primary"),
        ("id", "EUR equivalent"),
        ("equivalent_to", None),
        ("equivalence_note", None),
        ("sources", []),
    ],
)
def test_additional_amount_requires_stable_identity_and_own_evidence(
    curated, field, value
):
    additional = extra_amount(curated)
    additional[field] = value
    with pytest.raises(ValidationError):
        MonetaryObservation.model_validate(additional)


@pytest.mark.parametrize(
    "change", ["missing", "duplicate", "self", "chain", "separate-reference"]
)
def test_equivalence_references_cannot_duplicate_or_cycle(curated, change):
    first = extra_amount(curated)
    curated["additional_amounts"] = [first]
    if change == "missing":
        first["equivalent_to"] = "nonexistent"
    elif change == "duplicate":
        curated["additional_amounts"].append(copy.deepcopy(first))
    elif change == "self":
        first["equivalent_to"] = first["id"]
    elif change == "chain":
        second = extra_amount(curated, local_id="gbp-equivalent")
        second["equivalent_to"] = first["id"]
        second["amount"]["currency"] = "GBP"
        curated["additional_amounts"].append(second)
    else:
        first["relationship"] = "separate"
    with pytest.raises(ValidationError):
        MonetaryClaim.model_validate(curated)


@pytest.mark.parametrize(
    "field,value",
    [
        ("period", "A different period"),
        ("unit", "A different unit"),
        ("realization", "projected"),
        ("accounting_boundary", "Net instead of gross"),
        ("price_basis", "Inflation-adjusted instead of nominal"),
        ("currency", "USD"),
    ],
)
def test_equivalent_preserves_original_economic_scope(curated, field, value):
    additional = extra_amount(curated)
    if field in {"price_basis", "currency"}:
        additional["amount"][field] = value
    else:
        additional[field] = value
    curated["additional_amounts"] = [additional]
    with pytest.raises(ValidationError):
        MonetaryClaim.model_validate(curated)


def test_multiple_amounts_export_without_becoming_extra_claims(tmp_path, curated):
    additional = extra_amount(curated)
    additional["amount"].update(
        value="900000000.123456789", source_text="Reported EUR equivalent"
    )
    curated["additional_amounts"] = [additional]
    claim = MonetaryClaim.model_validate(curated)
    write_monetary_exports([claim], tmp_path)
    data = tmp_path / "data"
    rows = json.loads((data / "fructus.json").read_text())
    assert len(rows) == 1
    assert rows[0]["id"] == claim.id
    assert rows[0]["additional_amounts"][0]["amount"]["value"] == "900000000.123456789"
    assert rows[0]["additional_amounts"][0]["equivalent_to"] == "primary"
    with (data / "fructus.csv").open(newline="") as fh:
        csv_rows = list(csv.DictReader(fh))
    assert len(csv_rows) == 1
    assert (
        json.loads(csv_rows[0]["additional_amounts"])[0]["amount"]["value"]
        == "900000000.123456789"
    )
    schema = json.loads((data / "fructus-schema.json").read_text())
    assert "MonetaryObservation" in schema["$defs"]
    assert "additional_amounts" in schema["items"]["properties"]
    assert (
        MonetaryClaim.model_validate(
            {k: v for k, v in rows[0].items() if k != "eligible"}
        ).additional_amounts
        == claim.additional_amounts
    )
