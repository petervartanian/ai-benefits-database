"""Currency presentation preserves source evidence and economic observations."""

import copy
import json
from decimal import Decimal, localcontext
from pathlib import Path

import pytest
from pydantic import ValidationError

from aibd.currency import (
    FxSnapshot,
    convert_amount,
    load_fx,
    load_jurisdictions,
    normalize_amount_display,
    qualify_original_display,
)
from aibd.data import DatasetError
from aibd.monetary import (
    MonetaryAmount,
    MonetaryClaim,
    load_monetary,
    monetary_view,
    write_monetary_exports,
)

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def corpus():
    records = json.loads((ROOT / "data/records.json").read_text())
    return (
        {c.id: c for c in load_monetary(ROOT / "data/dividend.json", records)},
        {r["id"]: r for r in records},
        load_fx(ROOT / "data/currency-rates.json"),
        load_jurisdictions(ROOT / "data/fructus-jurisdictions.json"),
    )


def amount(value="100", currency="AUD", qualifier="exact", **kwargs):
    return MonetaryAmount(
        source_text=kwargs.pop("source_text", f"{currency} {value}"),
        value=value,
        currency=currency,
        currency_basis="explicit" if currency else "unresolved",
        qualifier=qualifier,
        **kwargs,
    )


def view(corpus, claim_id):
    claims, records, fx, mappings = corpus
    return monetary_view(
        claims[claim_id], records, fx=fx, jurisdiction=mappings[claim_id]
    )


def headline(row, mode="local"):
    return [item for item in row["amounts"] if item[f"{mode}_primary"]]


def test_snapshot_direction_and_official_cross_rate(corpus):
    _, _, fx, _ = corpus
    assert fx.label == "October 2026"
    assert fx.units_per_eur["USD"] == Decimal("1.1355")
    assert fx.units_per_eur["NGN"] == Decimal("1528.15")
    result = convert_amount(amount("37000000"), "USD", fx)
    with localcontext() as context:
        context.prec = 50
        expected = Decimal("37000000") * (Decimal("1.1355") / Decimal("1.6211"))
    assert Decimal(result["value"]) == expected
    assert result["display"] == "~USD 25.9 million"
    assert result["status"] == "converted"


@pytest.mark.parametrize(
    "qualifier,prefix", [("at_least", "≥ "), ("more_than", "> "), ("up_to", "≤ ")]
)
def test_inequality_and_zero_are_not_replaced_with_exact_estimates(
    corpus, qualifier, prefix
):
    fx = corpus[2]
    result = convert_amount(amount("0", qualifier=qualifier), "USD", fx)
    assert result["value"] == "0" or Decimal(result["value"]) == 0
    assert result["display"] == f"{prefix}~USD 0"
    assert result["lower"] is None and result["upper"] is None


def test_ranges_keep_both_bounds(corpus):
    raw = amount(
        None, qualifier="range", source_text="AUD 100–200", lower="100", upper="200"
    )
    result = convert_amount(raw, "USD", corpus[2])
    assert result["value"] is None
    assert Decimal(result["lower"]) > 0
    with localcontext() as context:
        context.prec = 50
        assert abs(Decimal(result["upper"]) - Decimal(result["lower"]) * 2) < Decimal(
            "1e-45"
        )
    assert "–" in result["display"]
    assert result["display"].startswith("~USD ")


def test_unavailable_currency_rate_and_numeric_evidence_are_distinct(corpus):
    fx = corpus[2]
    for source, rates, expected in (
        (amount(currency=None), fx, "unavailable_currency"),
        (
            amount(None, qualifier="unparsed", source_text="several million"),
            fx,
            "unavailable_unparsed",
        ),
        (amount(currency="ZZZ"), fx, "unavailable_rate"),
        (amount(), None, "unavailable_snapshot"),
    ):
        result = convert_amount(source, "USD", rates)
        assert result["status"] == expected
        assert result["display"] is None
        assert result["value"] is None
        assert result["note"]
    unknown = convert_amount(amount(currency=None), None, fx)
    assert unknown["status"] == "unavailable_currency"


def test_identity_needs_no_fx_or_numeric_guess():
    raw = amount(
        None, currency="USD", qualifier="unparsed", source_text="About $1 million"
    )
    result = convert_amount(raw, "USD", None)
    assert result["display"] == "~$1 million"
    assert result["status"] == "original"
    assert result["value"] is None
    assert not result["derived"]
    assert raw.source_text == "About $1 million"
    assert normalize_amount_display("roughly $1 million") == "roughly $1 million"
    assert normalize_amount_display("Approximately £40") == "~£40"


@pytest.mark.parametrize("rate", ["0", "-1", "NaN", "Infinity"])
def test_snapshot_rejects_invalid_rates(rate):
    with pytest.raises(ValueError):
        FxSnapshot(
            "2026-10", "https://example.org", {"EUR": Decimal(1), "USD": Decimal(rate)}
        )


def test_source_equivalents_anchor_one_local_and_one_common_rate_usd_value(corpus):
    kenya = view(corpus, "DIV-0009")
    assert kenya["source_display"] == "USD 500,000"
    assert kenya["currency"] == "USD"
    assert kenya["local_currencies"] == ["KES"]
    (local,) = headline(kenya)
    (usd,) = headline(kenya, "usd")
    assert local["id"] == usd["id"] == "kes-equivalent"
    assert local["local_display"] == "KSh 58 million"
    assert not local["local_derived"]
    assert usd["usd_display"] == "~USD 446,000"
    assert Decimal(usd["usd_value"]) != Decimal("500000")
    assert len({row["economic_group_id"] for row in kenya["amounts"]}) == 1
    assert [row["currency"] for row in kenya["amounts"]] == ["USD", "KES"]

    denmark = view(corpus, "DIV-0020")
    assert headline(denmark)[0]["id"] == "primary"
    assert headline(denmark, "usd")[0]["id"] == "primary"
    assert denmark["local_currencies"] == ["DKK"]
    assert denmark["amounts"][1]["source_display"] == "approximately 70 million euros"
    assert denmark["amounts"][1]["amount_display"] == "~70 million euros"


def test_nigeria_uses_verified_local_transfer_without_promoting_secondary_source(
    corpus,
):
    nigeria = view(corpus, "DIV-0017")
    (local,) = headline(nigeria)
    (usd,) = headline(nigeria, "usd")
    assert nigeria["local_currencies"] == ["NGN"]
    assert local["id"] == usd["id"] == "ngn-equivalent"
    assert local["local_display"] == "NGN177,866 per recipient"
    assert not local["local_derived"]
    assert usd["usd_display"] == "~USD 132 per recipient"
    assert local["source_review_status"] == "source_checked"
    assert all(not source["primary"] for source in local["sources"])
    assert nigeria["amounts"][0]["source_display"] == "US$105 per recipient"
    assert nigeria["eligible"]


def test_guarded_numeric_audit_does_not_mutate_kiribati_source_or_round_trip(corpus):
    claims, records, fx, mappings = corpus
    before = claims["DIV-0003"].model_dump(mode="json")
    row = view(corpus, "DIV-0003")
    (local,) = headline(row)
    (usd,) = headline(row, "usd")
    assert row["local_currencies"] == ["AUD"]
    assert local["local_display"] == "~AUD 1.43 million"
    assert local["local_derived"] and not local["presentation_parsed"]
    assert usd["usd_display"] == "$1 million"
    assert usd["usd_status"] == "original_usd"
    assert row["amount_value"] == "1000000" and row["amount_qualifier"] == "exact"
    assert claims["DIV-0003"].model_dump(mode="json") == before
    # The amount is parsed in the data, so a display override left in the mapping
    # is stale even when it repeats the source wording exactly.
    changed = copy.deepcopy(mappings["DIV-0003"])
    changed["amount_parsing_overrides"] = {
        "primary": {
            "source_text": "$1 million",
            "currency": "USD",
            "value": "1000000",
            "qualifier": "exact",
            "basis": "$1 million is one million US dollars.",
        }
    }
    with pytest.raises(DatasetError, match="stale or unsupported"):
        monetary_view(claims["DIV-0003"], records, fx=fx, jurisdiction=changed)


@pytest.mark.parametrize(
    "claim_id,value,qualifier",
    [
        ("DIV-0004", "39000000", "exact"),
        ("DIV-0011", "91723011.31", "exact"),
        ("DIV-0016", "990", "approximately"),
        ("DIV-0025", "3600", "up_to"),
        ("DIV-0027", "100000", "up_to"),
    ],
)
def test_audited_locale_and_scale_values_convert_without_changing_raw_claim(
    corpus, claim_id, value, qualifier
):
    claims, _, _, mappings = corpus
    claim = claims[claim_id]
    before = claim.model_dump(mode="json")
    row = view(corpus, claim_id)
    (local,) = headline(row)
    (usd,) = headline(row, "usd")
    assert local["local_value"] == value
    assert usd["usd_status"] == "converted"
    assert usd["presentation_parsed"]
    assert (
        mappings[claim_id]["amount_parsing_overrides"]["primary"]["qualifier"]
        == qualifier
    )
    assert row["amount_value"] is None and row["amount_qualifier"] == "unparsed"
    assert row["source_display"] == claim.amount.source_text
    assert row["eligible"] == claim.eligible
    assert claim.model_dump(mode="json") == before


@pytest.mark.parametrize(
    "claim_id,value,qualifier",
    [
        ("DIV-0008", "8330000", "at_least"),
        ("DIV-0012", "60", "exact"),
        ("DIV-0015", "40000000", "exact"),
        ("DIV-0021", "100000000", "approximately"),
        ("DIV-0022", "3063774.84", "exact"),
        ("DIV-0023", "7950000", "exact"),
        ("DIV-0029", "470", "approximately"),
        ("DIV-0033", "15000000", "exact"),
    ],
)
def test_settled_locale_and_scale_values_convert_without_override(
    corpus, claim_id, value, qualifier
):
    claims, _, fx, mappings = corpus
    claim = claims[claim_id]
    before = claim.model_dump(mode="json")
    assert claim.amount.value == Decimal(value)
    assert claim.amount.qualifier == qualifier
    assert not mappings[claim_id].get("amount_parsing_overrides")
    row = view(corpus, claim_id)
    (local,) = headline(row)
    (usd,) = headline(row, "usd")
    assert local["local_value"] == value
    assert usd["usd_status"] == "converted"
    assert not usd["presentation_parsed"]
    assert usd["usd_value"] == convert_amount(claim.amount, "USD", fx)["value"]
    assert row["amount_value"] == value and row["amount_qualifier"] == qualifier
    assert row["source_display"] == claim.amount.source_text
    assert row["eligible"] == claim.eligible
    assert claim.model_dump(mode="json") == before


def test_taiwan_ceiling_stays_a_ceiling_and_stale_locale_guard_fails(corpus):
    claims, records, fx, mappings = corpus
    row = view(corpus, "DIV-0027")
    (usd,) = headline(row, "usd")
    assert usd["usd_display"].startswith("≤ ~USD ")
    assert row["source_display"] == "新臺幣10萬元以下 (up to NT$100,000)"
    assert row["curation_status"] == "context_only"
    changed = copy.deepcopy(mappings["DIV-0011"])
    changed["amount_parsing_overrides"]["primary"]["source_text"] = "R$ 91.723,01131"
    with pytest.raises(DatasetError, match="stale or unsupported"):
        monetary_view(claims["DIV-0011"], records, fx=fx, jurisdiction=changed)
    raw = claims["DIV-0027"].model_dump(mode="json")
    raw["sources"][0]["quote"] += " The ceiling qualifier requires a fresh review."
    changed_claim = MonetaryClaim.model_validate(raw)
    with pytest.raises(DatasetError, match="stale source quotation"):
        monetary_view(
            changed_claim, records, fx=fx, jurisdiction=mappings[changed_claim.id]
        )


def test_local_display_retains_quotation_qualifiers_without_rewriting_source(corpus):
    for claim_id, expected in (
        ("DIV-0008", "≥ R$ 8,33 milhões"),
        ("DIV-0016", "~£990"),
        ("DIV-0025", "≤ 3,600元 (New Taiwan dollars)"),
    ):
        row = view(corpus, claim_id)
        (local,) = headline(row)
        assert local["local_display"] == expected
        assert local["source_display"] == corpus[0][claim_id].amount.source_text
        assert local["amount_display"] == normalize_amount_display(
            local["source_display"]
        )
    for text, qualifier in (
        ("~S$470", "approximately"),
        ("cerca de R$ 100 milhões", "approximately"),
        ("At least £30 million per year", "at_least"),
        ("新臺幣10萬元以下 (up to NT$100,000)", "up_to"),
        ("≤ TWD 100,000", "up_to"),
        ("Over £1 million", "more_than"),
    ):
        assert qualify_original_display(text, qualifier) == text


def test_unreviewed_numeric_prose_is_not_fuzzily_parsed(corpus):
    claims, records, fx, mappings = corpus
    raw = claims["DIV-0004"].model_dump(mode="json")
    raw["amount"]["source_text"] = "R$ 39 or 93 million; amount unresolved"
    claim = MonetaryClaim.model_validate(raw)
    mapping = copy.deepcopy(mappings[claim.id])
    mapping.pop("amount_parsing_overrides", None)
    row = monetary_view(claim, records, fx=fx, jurisdiction=mapping)
    (usd,) = headline(row, "usd")
    assert usd["usd_display"] is None
    assert usd["usd_status"] == "unavailable_unparsed"
    assert headline(row)[0]["local_display"] == claim.amount.source_text


def test_every_claim_has_audited_context_without_arbitrary_regional_conversion(corpus):
    claims, _, _, mappings = corpus
    assert mappings.keys() == claims.keys()
    assert len(mappings) == 35
    for claim_id, mapping in mappings.items():
        assert mapping["public_context"]
        row = view(corpus, claim_id)
        groups = {item["economic_group_id"] for item in row["amounts"]}
        assert len(headline(row)) == len(groups)
        assert len(headline(row, "usd")) == len(groups)
        assert all(item["local_display"] for item in headline(row))
        if claim_id in {"DIV-0005", "DIV-0006", "DIV-0014"}:
            assert mapping["local_currency"] is None
            assert row["local_currencies"] == ["USD"]
            assert not headline(row)[0]["local_derived"]
    assert view(corpus, "DIV-0014")["local_currencies"] == ["USD"]


def test_converted_headlines_keep_explicit_denominators(corpus):
    for claim_id, phrase in (
        ("DIV-0010", "per household"),
        ("DIV-0017", "per recipient"),
        ("DIV-0032", "per year"),
        ("DIV-0034", "per pig"),
    ):
        row = headline(view(corpus, claim_id), "usd")[0]
        assert phrase in row["usd_display"]
        assert row["unit"] and row["period"]


def test_checked_secondary_equivalent_does_not_license_separate_monetary_claim(corpus):
    nigeria = corpus[0]["DIV-0017"].model_dump(mode="json")
    observation = nigeria["additional_amounts"][0]
    observation.update(
        relationship="separate", equivalent_to=None, equivalence_note=None
    )
    with pytest.raises(ValidationError, match="own primary review"):
        MonetaryClaim.model_validate(nigeria)
    observation.update(
        relationship="source_equivalent",
        equivalent_to="primary",
        equivalence_note="Same payment, as reported.",
    )
    observation["sources"][0].update(reviewed_at=None, review_method="unreviewed")
    with pytest.raises(ValidationError, match="own dated source review"):
        MonetaryClaim.model_validate(nigeria)


def test_view_rendering_leaves_lossless_source_exports_unchanged(corpus, tmp_path):
    claims = list(corpus[0].values())
    original = [claim.model_dump(mode="json") for claim in claims]
    write_monetary_exports(claims, tmp_path / "before")
    for claim in claims:
        json.dumps(view(corpus, claim.id))
    write_monetary_exports(claims, tmp_path / "after")
    assert [claim.model_dump(mode="json") for claim in claims] == original
    for path in (tmp_path / "before/data").iterdir():
        assert path.read_bytes() == (tmp_path / "after/data" / path.name).read_bytes()
    exported = json.loads((tmp_path / "after/data/fructus-candidates.json").read_text())
    assert not any(
        "local_display" in str(row) or "usd_display" in str(row) for row in exported
    )


def test_additional_economic_amount_keeps_own_group_and_separate_currency_basis(corpus):
    claims, records, fx, mappings = corpus
    data = claims["DIV-0009"].model_dump(mode="json")
    separate = copy.deepcopy(data["additional_amounts"][0])
    separate.update(
        id="separate-cost",
        relationship="separate",
        equivalent_to=None,
        equivalence_note=None,
    )
    separate["amount"].update(source_text="KES 100", value="100")
    data["additional_amounts"].append(separate)
    claim = MonetaryClaim.model_validate(data)
    row = monetary_view(claim, records, fx=fx, jurisdiction=mappings[claim.id])
    assert len(row["amounts"]) == 3
    assert len(headline(row)) == len(headline(row, "usd")) == 2
    assert {item["id"] for item in headline(row)} == {"kes-equivalent", "separate-cost"}
