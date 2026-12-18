"""Fructus: sourced monetary claims, kept distinct from causal findings.

A case may have several claims. A reviewed monetary statement is neither a
net-benefit estimate nor proof of AI's incremental contribution. Amounts retain
their currencies, units, accounting boundaries, and realization states. This
module deliberately provides no aggregate monetary total.
"""

from __future__ import annotations

import csv
import datetime as dt
import hashlib
import json
import re
from collections.abc import Mapping, Sequence
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, JsonValue, model_validator

from .data import DatasetError
from .currency import (
    FxSnapshot,
    convert_amount,
    normalize_amount_display,
    qualify_original_display,
)

DATASET_NAME = "Fructus"
DATASET_SUBTITLE = "AI outcomes, in money."
EXPORT_STEM = "fructus"

FinancialType = Literal[
    "cash_saving",
    "avoided_loss",
    "recovered_funds",
    "revenue",
    "recipient_transfer",
    "commercial_receipt",
    "monetized_social_benefit",
    "reference_amount",
    "other",
]
FINANCIAL_TYPE_LABELS = {
    "cash_saving": "Cost savings",
    "avoided_loss": "Avoided losses",
    "recovered_funds": "Recovered funds",
    "revenue": "Revenue",
    "recipient_transfer": "Transfers and awards",
    "commercial_receipt": "Commercial payments",
    "monetized_social_benefit": "Monetized social value",
    "reference_amount": "Contextual amount",
    "other": "Other monetary claim",
}
MONETARY_GROUP_LABELS = {
    "value": "Value created or saved",
    "payments": "Money paid or awarded",
    "other": "Other amounts",
    "context": "Context",
}
Realization = Literal[
    "reported_recovery",
    "retrospective_estimate",
    "annualized_estimate",
    "projected",
    "awarded",
    "paid",
    "withheld_in_escrow",
    "modeled_valuation",
    "mixed",
    "unverified",
    "context",
]
REALIZATION_LABELS = {
    "reported_recovery": "Reported recovery",
    "retrospective_estimate": "Retrospective estimate",
    "annualized_estimate": "Annualized estimate",
    "projected": "Projected",
    "awarded": "Awarded",
    "paid": "Paid",
    "withheld_in_escrow": "Withheld in escrow",
    "modeled_valuation": "Modeled valuation",
    "mixed": "Mixed accounting states",
    "unverified": "Awaiting source review",
    "context": "Context only",
}
CURATION_LABELS = {
    "curated": "Source reviewed",
    "awaiting_review": "Awaiting review",
    "context_only": "Context only",
}


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class MonetaryAmount(Strict):
    """An original-currency amount or interval; null never means zero."""

    source_text: str = Field(min_length=1)
    value: Decimal | None = Field(default=None, allow_inf_nan=False)
    lower: Decimal | None = Field(default=None, allow_inf_nan=False)
    upper: Decimal | None = Field(default=None, allow_inf_nan=False)
    qualifier: Literal[
        "exact",
        "approximately",
        "at_least",
        "more_than",
        "up_to",
        "range",
        "unparsed",
    ] = "unparsed"
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    currency_basis: Literal["explicit", "context", "unresolved"] = "unresolved"
    price_basis: str = "Nominal source amount; price year not stated."

    @model_validator(mode="after")
    def validate_amount(self):
        if (self.lower is None) != (self.upper is None):
            raise ValueError("a range needs both lower and upper bounds")
        if self.lower is not None:
            if self.value is not None or self.qualifier != "range":
                raise ValueError("a range cannot also be a point amount")
            if self.lower > self.upper:
                raise ValueError("amount range is reversed")
        elif self.qualifier == "range":
            raise ValueError("range qualifier needs two bounds")
        elif self.value is None and self.qualifier != "unparsed":
            raise ValueError("a parsed qualifier needs an amount")
        elif self.value is not None and self.qualifier == "unparsed":
            raise ValueError("a parsed amount needs its qualifier")
        if self.currency is None and self.currency_basis != "unresolved":
            raise ValueError("resolved currency requires an ISO currency code")
        if self.currency is not None and self.currency_basis == "unresolved":
            raise ValueError("currency code requires its evidential basis")
        return self


class MonetarySource(Strict):
    url: HttpUrl
    title: str = Field(min_length=1)
    quote: str = Field(min_length=1)
    date: dt.date | None = None
    primary: bool = False
    written_by: Literal[
        "makers", "deployer", "beneficiary", "independent", "unknown"
    ] = "unknown"
    reviewed_at: dt.date | None = None
    review_method: Literal["full_text", "indexed_excerpt", "unreviewed"] = "unreviewed"
    locator: str | None = None

    @model_validator(mode="after")
    def validate_review(self):
        if (self.reviewed_at is None) != (self.review_method == "unreviewed"):
            raise ValueError("review date and review method must agree")
        return self


class MonetaryObservation(Strict):
    """Another reported amount, with its own scope and source assessment.

    A source-stated equivalent names the same economic observation in another
    currency. It is never a second gain. Separate amounts must still concern
    this claim's beneficiary, financial type, and AI-attribution statement;
    otherwise they belong in a separate claim.
    """

    id: str = Field(pattern=r"^[a-z][a-z0-9_-]*$")
    amount: MonetaryAmount
    relationship: Literal["separate", "source_equivalent"]
    equivalent_to: str | None = Field(default=None, pattern=r"^[a-z][a-z0-9_-]*$")
    equivalence_note: str | None = Field(default=None, min_length=1)
    period: str = Field(min_length=1)
    unit: str = Field(min_length=1)
    realization: Realization
    accounting_boundary: str = Field(min_length=1)
    sources: list[MonetarySource] = Field(min_length=1)
    source_review_status: Literal[
        "primary_source_checked",
        "primary_excerpt_checked",
        "source_checked",
        "awaiting_review",
    ]
    review_note: str = Field(min_length=1)

    @property
    def reviewed(self) -> bool:
        return self.source_review_status != "awaiting_review"

    @model_validator(mode="after")
    def validate_observation(self):
        if self.id == "primary":
            raise ValueError("primary is reserved for the existing claim amount")
        if self.relationship == "source_equivalent":
            if not self.equivalent_to or not self.equivalence_note:
                raise ValueError(
                    "source equivalent needs an original amount reference and "
                    "an explanation supported by its source"
                )
        elif self.equivalent_to is not None or self.equivalence_note is not None:
            raise ValueError("a separate amount cannot also be an equivalent")
        if self.reviewed:
            checked = [s for s in self.sources if s.reviewed_at]
            primary = [s for s in self.sources if s.primary and s.reviewed_at]
            needs_primary = self.source_review_status in {
                "primary_source_checked",
                "primary_excerpt_checked",
            }
            if not checked:
                raise ValueError(
                    "reviewed additional amount needs its own dated source review"
                )
            if needs_primary and not primary:
                raise ValueError(
                    "reviewed additional amount needs its own dated primary source"
                )
            if self.source_review_status in {
                "primary_source_checked",
                "source_checked",
            } and not any(
                source.review_method == "full_text"
                for source in (primary if needs_primary else checked)
            ):
                raise ValueError(
                    "full additional-amount review needs a full-text source"
                )
            if self.amount.value is None and self.amount.lower is None:
                raise ValueError("reviewed additional amount needs a parsed amount")
            if self.amount.currency is None:
                raise ValueError("reviewed additional amount needs its currency")
        return self


class MonetaryClaim(Strict):
    id: str = Field(pattern=r"^DIV-\d{4}$")
    case_id: str = Field(pattern=r"^AIBD-\d{4}$")
    title: str = Field(min_length=1)
    summary: str = Field(min_length=1)
    monetary_role: Literal[
        "outcome_amount_claim",
        "recipient_transfer",
        "commercial_transaction",
        "reference_or_input_amount",
    ]
    amount: MonetaryAmount
    additional_amounts: list[MonetaryObservation] = Field(default_factory=list)
    financial_type: FinancialType
    amount_basis: Literal[
        "incremental_change",
        "outcome_level",
        "transfer",
        "transaction",
        "avoided_expenditure",
        "valuation",
        "reference",
        "unresolved",
    ]
    period: str = Field(min_length=1)
    unit: str = Field(min_length=1)
    beneficiary: str = Field(min_length=1)
    payer: str = Field(min_length=1)
    realization: Realization
    accounting_boundary: str = Field(min_length=1)
    comparator: str = Field(min_length=1)
    ai_attribution: str = Field(min_length=1)
    ai_attribution_status: Literal[
        "ai_component_supported",
        "ai_component_unresolved",
        "claim_link_mismatch",
    ]
    net_benefit_established: bool = False
    sources: list[MonetarySource] = Field(min_length=1)
    limitations: list[str] = Field(min_length=1)
    overlap_flags: list[str]
    curation_status: Literal["curated", "awaiting_review", "context_only"]
    source_review_status: Literal[
        "primary_source_checked",
        "primary_excerpt_checked",
        "awaiting_review",
        "source_checked_link_unresolved",
        "context_only",
    ]
    case_link_status: Literal["matched", "unresolved", "mismatch"]
    review_note: str = Field(min_length=1)
    reviewed_on: dt.date | None = None
    legacy_audit: dict[str, JsonValue] = Field(default_factory=dict)

    @property
    def eligible(self) -> bool:
        return (
            self.curation_status == "curated"
            and self.monetary_role != "reference_or_input_amount"
            and self.source_review_status
            in {"primary_source_checked", "primary_excerpt_checked"}
            and self.case_link_status == "matched"
            and self.ai_attribution_status == "ai_component_supported"
        )

    @model_validator(mode="after")
    def validate_publication(self):
        contextual = self.monetary_role == "reference_or_input_amount"
        if contextual != (self.curation_status == "context_only"):
            raise ValueError("contextual amounts must remain context only")
        if contextual and (
            self.amount_basis != "reference"
            or self.financial_type != "reference_amount"
        ):
            raise ValueError(
                "contextual amount cannot be classified as a monetary benefit"
            )
        if self.curation_status == "curated":
            if not self.eligible:
                raise ValueError(
                    "curated claim requires a reviewed, supported case link"
                )
            if self.realization in {"unverified", "mixed", "context"}:
                raise ValueError("curated claim needs a specific realization state")
            if self.amount.value is None and self.amount.lower is None:
                raise ValueError("curated claim needs a parsed amount or interval")
            if self.amount.currency is None:
                raise ValueError("curated claim needs its original currency")
            primary = [s for s in self.sources if s.primary and s.reviewed_at]
            if not primary or self.reviewed_on is None:
                raise ValueError("curated claim needs a dated primary source review")
            if self.source_review_status == "primary_source_checked" and not any(
                s.review_method == "full_text" for s in primary
            ):
                raise ValueError("full source review needs a full-text primary source")
        if self.case_link_status == "mismatch" and self.curation_status == "curated":
            raise ValueError("a mismatched case cannot be curated")
        observations = {item.id: item for item in self.additional_amounts}
        if len(observations) != len(self.additional_amounts):
            raise ValueError("duplicate additional amount identifier")
        for observation in self.additional_amounts:
            allowed_review = {"primary_source_checked", "primary_excerpt_checked"}
            if observation.relationship == "source_equivalent":
                allowed_review.add("source_checked")
            if self.eligible and observation.source_review_status not in allowed_review:
                raise ValueError(
                    "curated additional amount needs its own primary review; "
                    "a source equivalent may use its own dated checked source; "
                    "it cannot inherit the claim review"
                )
            if self.eligible and observation.realization in {
                "unverified",
                "mixed",
                "context",
            }:
                raise ValueError(
                    "curated additional amount needs a specific realization state"
                )
            if observation.relationship != "source_equivalent":
                continue
            target = (
                self
                if observation.equivalent_to == "primary"
                else observations.get(observation.equivalent_to)
            )
            if target is None:
                raise ValueError("source equivalent refers to an unknown amount")
            if isinstance(target, MonetaryObservation) and (
                target.relationship == "source_equivalent"
            ):
                raise ValueError("source equivalents cannot form chains or cycles")
            if not observation.amount.currency or not target.amount.currency:
                raise ValueError("source equivalents need identified currencies")
            if observation.amount.currency == target.amount.currency:
                raise ValueError(
                    "a currency equivalent must use a different denomination"
                )
            for field in ("period", "unit", "realization", "accounting_boundary"):
                if getattr(observation, field) != getattr(target, field):
                    raise ValueError(
                        f"source equivalent must preserve the original {field}"
                    )
            if observation.amount.price_basis != target.amount.price_basis:
                raise ValueError(
                    "source equivalent must preserve the original price basis"
                )
        return self


class MonetaryDataset(Strict):
    schema_version: Literal["1.0"] = "1.0"
    name: str = DATASET_NAME
    subtitle: str = DATASET_SUBTITLE
    reviewed_on: dt.date
    description: str = Field(min_length=1)
    source_audit: dict[str, JsonValue] = Field(default_factory=dict)
    claims: list[MonetaryClaim]

    @model_validator(mode="after")
    def unique_ids(self):
        ids = [claim.id for claim in self.claims]
        if len(set(ids)) != len(ids):
            raise ValueError("duplicate monetary claim identifier")
        return self


def _record_index(records: Sequence[Any] | Mapping[str, Any]) -> dict[str, Any]:
    if isinstance(records, Mapping):
        return dict(records)
    return {
        record["id"] if isinstance(record, Mapping) else record.id: record
        for record in records
    }


def load_monetary(
    path: Path, records: Sequence[Any] | Mapping[str, Any]
) -> list[MonetaryClaim]:
    """Validate claims and foreign keys; repeated case IDs are intentional."""
    try:
        dataset = MonetaryDataset.model_validate_json(
            Path(path).read_text(encoding="utf-8")
        )
    except (ValueError, OSError) as err:
        raise DatasetError(f"{path}: {err}") from err
    known = _record_index(records)
    missing = sorted({claim.case_id for claim in dataset.claims} - known.keys())
    if missing:
        raise DatasetError(f"{path}: monetary claims refer to unknown cases {missing}")
    return dataset.claims


def _decimal_text(value: Decimal | None) -> str | None:
    return format(value, "f") if value is not None else None


def _source_views(sources: Sequence[MonetarySource]) -> list[dict]:
    views = [source.model_dump(mode="json") for source in sources]
    for source in views:
        source["citation"] = source["title"]
    return views


def _amount_views(claim: MonetaryClaim) -> list[dict]:
    """Keep every source observation, even when the headline uses one equivalent."""
    views = []
    for observation in (claim, *claim.additional_amounts):
        primary = observation is claim
        local_id = "primary" if primary else observation.id
        relationship = "primary" if primary else observation.relationship
        equivalent_to = None if primary else observation.equivalent_to
        group = equivalent_to if relationship == "source_equivalent" else local_id
        amount = observation.amount
        views.append(
            {
                "id": local_id,
                "source_display": amount.source_text,
                "amount_display": normalize_amount_display(amount.source_text),
                "amount_value": _decimal_text(amount.value),
                "amount_lower": _decimal_text(amount.lower),
                "amount_upper": _decimal_text(amount.upper),
                "amount_qualifier": amount.qualifier,
                "currency": amount.currency,
                "relationship": relationship,
                "relationship_label": {
                    "primary": "Reported amount",
                    "separate": "Separate amount",
                    "source_equivalent": "Source-stated equivalent",
                }[relationship],
                "equivalent_to": equivalent_to,
                "economic_group_id": f"{claim.id}/{group}",
                "period": observation.period,
                "unit": observation.unit,
                "realization": observation.realization,
                "realization_label": REALIZATION_LABELS[observation.realization],
                "accounting_boundary": observation.accounting_boundary,
                "price_basis": amount.price_basis,
                "sources": _source_views(observation.sources),
                "source_review_status": observation.source_review_status,
                "source_checked": observation.source_review_status
                in {
                    "primary_source_checked",
                    "primary_excerpt_checked",
                    "source_checked",
                    "source_checked_link_unresolved",
                },
                "review_note": observation.review_note,
                "equivalence_note": None if primary else observation.equivalence_note,
            }
        )
    return views


def _conversion_amounts(
    claim: MonetaryClaim, jurisdiction: Mapping[str, Any]
) -> tuple[dict, set[str]]:
    """Apply explicit, source-guarded parsing audits only to derived displays."""
    observations = {"primary": claim} | {
        item.id: item for item in claim.additional_amounts
    }
    amounts = {key: item.amount for key, item in observations.items()}
    parsed = set()
    for amount_id, override in jurisdiction.get("amount_parsing_overrides", {}).items():
        original = amounts.get(amount_id)
        if (
            original is None
            or original.qualifier != "unparsed"
            or original.source_text != override.get("source_text")
            or original.currency != override.get("currency")
            or not override.get("basis")
        ):
            raise DatasetError(
                f"{claim.id}/{amount_id}: stale or unsupported presentation parsing audit"
            )
        if expected_quote_hash := override.get("source_quote_sha256"):
            quotes = [source.quote for source in observations[amount_id].sources]
            quote_hash = hashlib.sha256(
                json.dumps(quotes, ensure_ascii=False, separators=(",", ":")).encode(
                    "utf-8"
                )
            ).hexdigest()
            if quote_hash != expected_quote_hash:
                raise DatasetError(
                    f"{claim.id}/{amount_id}: stale source quotation in presentation parsing audit"
                )
        values = {
            key: override[key]
            for key in ("value", "lower", "upper", "qualifier")
            if key in override
        }
        candidate = MonetaryAmount.model_validate(original.model_dump() | values)
        if candidate.qualifier == "unparsed":
            raise DatasetError(
                f"{claim.id}/{amount_id}: presentation parsing audit has no numeric value"
            )
        amounts[amount_id] = candidate
        parsed.add(amount_id)
    return amounts, parsed


def _currency_views(
    claim: MonetaryClaim,
    rows: list[dict],
    fx: FxSnapshot | None,
    jurisdiction: Mapping[str, Any],
) -> None:
    if jurisdiction and (
        jurisdiction.get("claim_id") != claim.id
        or jurisdiction.get("case_id") != claim.case_id
    ):
        raise DatasetError(
            f"{claim.id}: jurisdiction mapping refers to another claim or case"
        )
    target = jurisdiction.get("local_currency")
    amounts, parsed = _conversion_amounts(claim, jurisdiction)
    for row in rows:
        amount = amounts[row["id"]]
        local = convert_amount(amount, target or amount.currency, fx)
        usd = convert_amount(amount, "USD", fx)
        if local["status"] == "original":
            local["display"] = qualify_original_display(
                local["display"], amount.qualifier
            )
        unit_match = re.search(
            r"\bper (?:household|recipient|year|pig|competition task|elk collision|crash)\b",
            f"{row['source_display']} {row['unit']}",
            re.IGNORECASE,
        )
        display_unit = unit_match.group(0).lower() if unit_match else None
        if display_unit is None and re.search(
            r"\bannual\b", row["unit"], re.IGNORECASE
        ):
            display_unit = "per year"
        if display_unit:
            for result in (local, usd):
                if result["derived"]:
                    result["display"] += f" {display_unit}"
        row.update(
            {
                "display_unit": display_unit,
                "source_preferred": bool(target and row["currency"] == target),
                "local_display": local["display"] or row["amount_display"],
                "local_currency": (
                    local["currency"]
                    if local["display"] is not None
                    else row["currency"]
                ),
                "local_status": local["status"],
                "local_derived": local["derived"],
                "local_note": local["note"],
                "local_primary": False,
                "usd_display": usd["display"],
                "usd_status": (
                    "original_usd" if usd["status"] == "original" else usd["status"]
                ),
                "usd_note": usd["note"],
                "usd_primary": False,
                "presentation_parsed": row["id"] in parsed,
                **{f"local_{key}": local[key] for key in ("value", "lower", "upper")},
                **{f"usd_{key}": usd[key] for key in ("value", "lower", "upper")},
            }
        )
        if row["id"] in parsed:
            row["parsing_note"] = (
                "The numeric value is parsed from the quoted source wording for currency display."
            )
        else:
            row["parsing_note"] = None
    groups = {}
    for row in rows:
        groups.setdefault(row["economic_group_id"], []).append(row)
    for group in groups.values():
        canonical = next(
            row for row in group if row["relationship"] != "source_equivalent"
        )
        preferred = sorted(
            (row for row in group if row["source_preferred"]),
            key=lambda row: row["id"] != jurisdiction.get("preferred_amount_id"),
        )
        candidates = preferred + [canonical] + group
        local = next(
            (
                row
                for row in candidates
                if row["local_status"] in {"original", "converted"}
            ),
            canonical,
        )
        local["local_primary"] = True
        # Anchor USD to a sourced local denomination. A calculated local display
        # never becomes a conversion input and cannot create a rounded round trip.
        usd_candidates = preferred + [canonical] + group
        usd = next(
            (row for row in usd_candidates if row["usd_display"] is not None), canonical
        )
        usd["usd_primary"] = True


def monetary_group(claim: MonetaryClaim) -> str:
    """Group claims by financial meaning without changing their review status.

    Recipient transfers and commercial transactions are payments, even when
    their recipients benefit. An outcome level alone does not establish a gain.
    """
    if (
        claim.monetary_role == "reference_or_input_amount"
        or claim.financial_type == "reference_amount"
        or claim.curation_status == "context_only"
    ):
        return "context"
    if claim.monetary_role in {"recipient_transfer", "commercial_transaction"} or (
        claim.financial_type in {"recipient_transfer", "commercial_receipt"}
    ):
        return "payments"
    if claim.financial_type == "other" or claim.amount_basis == "outcome_level":
        return "other"
    return (
        "value"
        if claim.financial_type
        in {
            "cash_saving",
            "avoided_loss",
            "recovered_funds",
            "revenue",
            "monetized_social_benefit",
        }
        else "other"
    )


def monetary_view(
    claim: MonetaryClaim,
    records_by_id: Mapping[str, Any],
    *,
    fx: FxSnapshot | None = None,
    jurisdiction: Mapping[str, Any] | None = None,
) -> dict:
    """Return plain template values without reclassifying unreviewed candidates."""
    record = records_by_id[claim.case_id]
    case_title = record["title"] if isinstance(record, Mapping) else record.title
    sources = _source_views(claim.sources)
    amounts = _amount_views(claim)
    group = monetary_group(claim)
    jurisdiction = jurisdiction or {}
    _currency_views(claim, amounts, fx, jurisdiction)
    return {
        "id": claim.id,
        "case_id": claim.case_id,
        "case_title": case_title,
        "case_url": f"benefit/{claim.case_id}.html",
        "title": claim.title,
        "summary": claim.summary,
        "source_display": claim.amount.source_text,
        "amount_display": normalize_amount_display(claim.amount.source_text),
        "amount_value": _decimal_text(claim.amount.value),
        "amount_lower": _decimal_text(claim.amount.lower),
        "amount_upper": _decimal_text(claim.amount.upper),
        "amount_qualifier": claim.amount.qualifier,
        "currency": claim.amount.currency,
        "currencies": sorted({row["currency"] for row in amounts if row["currency"]}),
        "has_unstated_currency": any(row["currency"] is None for row in amounts),
        "jurisdictions": jurisdiction.get("jurisdictions", []),
        "jurisdiction_label": jurisdiction.get("jurisdiction_label", "Not established"),
        "jurisdiction_currencies": jurisdiction.get("jurisdiction_currencies", []),
        "currency_context": jurisdiction.get(
            "public_context",
            "Source denomination retained; the monetary jurisdiction is not established.",
        ),
        "local_currencies": sorted(
            {
                row["local_currency"]
                for row in amounts
                if row["local_primary"] and row["local_currency"]
            }
        ),
        "has_unstated_local_currency": any(
            row["local_primary"] and row["local_currency"] is None for row in amounts
        ),
        "amounts": amounts,
        "financial_type": claim.financial_type,
        "financial_type_label": FINANCIAL_TYPE_LABELS[claim.financial_type],
        "monetary_group": group,
        "monetary_group_label": MONETARY_GROUP_LABELS[group],
        "amount_basis": claim.amount_basis,
        "period": claim.period,
        "unit": claim.unit,
        "beneficiary": claim.beneficiary,
        "payer": claim.payer,
        "realization": claim.realization,
        "realization_label": REALIZATION_LABELS[claim.realization],
        "accounting_boundary": claim.accounting_boundary,
        "comparator": claim.comparator,
        "ai_attribution": claim.ai_attribution,
        "ai_attribution_status": claim.ai_attribution_status,
        "net_benefit_established": claim.net_benefit_established,
        "sources": sources,
        "source_url": sources[0]["url"],
        "source_quote": sources[0]["quote"],
        "limitations": claim.limitations,
        "overlap_flags": claim.overlap_flags,
        "curation_status": claim.curation_status,
        "curation_label": CURATION_LABELS[claim.curation_status],
        "source_review_status": claim.source_review_status,
        "reviewed_on": claim.reviewed_on.isoformat() if claim.reviewed_on else None,
        "source_checked": any(s.reviewed_at is not None for s in claim.sources),
        "review_note": claim.review_note,
        "eligible": claim.eligible,
    }


def _csv_cell(value):
    if isinstance(value, (list, dict)):
        value = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def _export_row(claim: MonetaryClaim) -> dict:
    row = claim.model_dump(mode="json")
    row["eligible"] = claim.eligible
    return row


def write_monetary_exports(claims: Sequence[MonetaryClaim], out: Path) -> None:
    """Write curated and complete review exports into the site's data directory.

    JSON retains repeated amounts, sources, and full audit findings. CSV
    serializes these nested values as JSON cells. Decimal values remain exact
    strings. Source-stated equivalents point to their original amount rather
    than becoming extra claims. No conversions, sums, or inferred zeroes are
    produced.
    """
    data = Path(out) / "data"
    data.mkdir(parents=True, exist_ok=True)
    # Validate the collection again for callers that did not use load_monetary.
    checked = MonetaryDataset(
        reviewed_on=max(
            (c.reviewed_on for c in claims if c.reviewed_on), default=dt.date.today()
        ),
        description="Sourced monetary claims with explicit accounting and evidence boundaries.",
        claims=list(claims),
    )
    for suffix, selected in (
        ("", [c for c in checked.claims if c.eligible]),
        ("-candidates", checked.claims),
    ):
        rows = [_export_row(claim) for claim in selected]
        (data / f"{EXPORT_STEM}{suffix}.json").write_text(
            json.dumps(rows, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        fields = list(MonetaryClaim.model_fields) + ["eligible"]
        with (data / f"{EXPORT_STEM}{suffix}.csv").open(
            "w", newline="", encoding="utf-8"
        ) as fh:
            writer = csv.DictWriter(fh, fieldnames=fields)
            writer.writeheader()
            writer.writerows(
                {key: _csv_cell(value) for key, value in row.items()} for row in rows
            )
    claim_schema = MonetaryClaim.model_json_schema()
    claim_schema["properties"]["eligible"] = {
        "type": "boolean",
        "readOnly": True,
        "description": "Derived publication eligibility, not a causal-benefit certification.",
    }
    claim_schema["required"].append("eligible")
    schema = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": f"{DATASET_NAME} monetary claim export",
        "description": "An array of claims. The candidates export also includes awaiting-review and context-only rows.",
        "type": "array",
        "items": claim_schema,
    }
    # Nested model references resolve from the document root.
    if "$defs" in claim_schema:
        schema["$defs"] = claim_schema.pop("$defs")
    (data / f"{EXPORT_STEM}-schema.json").write_text(
        json.dumps(schema, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
