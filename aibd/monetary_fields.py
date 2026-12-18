"""Map reviewed Fructus observations to unanswered case questions.

The mapping preserves each statement and denomination. It does not add amounts,
convert currencies, infer costs, or turn a reviewed source into a new review.
"""

from copy import deepcopy
from decimal import Decimal
import re

from .currency import normalize_amount_display, qualify_original_display
from .monetary import FINANCIAL_TYPE_LABELS, REALIZATION_LABELS


def _sentences(parts):
    return " ".join(
        text if text.endswith((".", "!", "?")) else text + "."
        for part in parts
        if (text := str(part).strip())
    )


def _amount(amount):
    return qualify_original_display(
        normalize_amount_display(amount.source_text), amount.qualifier
    )


def _observations(claim):
    return [("primary", claim)] + [
        (item.id, item) for item in claim.additional_amounts if item.reviewed
    ]


def _observation_groups(claim):
    observations = _observations(claim)
    return [
        (
            identifier,
            observation,
            [
                item
                for _, item in observations
                if item is not claim
                and item.relationship == "source_equivalent"
                and item.equivalent_to == identifier
            ],
        )
        for identifier, observation in observations
        if observation is claim or observation.relationship != "source_equivalent"
    ]


def _currency(amount):
    if not amount.currency:
        return "Currency not established"
    if amount.currency_basis == "context":
        return f"{amount.currency}, identified from the source context"
    return f"{amount.currency}, stated in the source"


def _same_primary_amount(original, claim):
    """Attach equivalents only to a matching, simple exact legacy amount.

    An audit link establishes lineage, but the reviewed amount may have been
    corrected. Complex or qualified legacy amounts need an explicit answer.
    """
    amount = claim.amount
    if amount.qualifier != "exact" or original.get("estimate"):
        return False
    audited_currency = claim.legacy_audit.get("currency")
    if audited_currency and audited_currency != amount.currency:
        return False
    aliases = {
        "USD": ("USD", "US$", "$"),
        "EUR": ("EUR", "€"),
        "GBP": ("GBP", "£"),
        "INR": ("INR", "₹"),
        "NGN": ("NGN", "₦"),
    }.get(amount.currency, (amount.currency,))
    prefixes = "|".join(re.escape(alias) for alias in aliases if alias)
    match = re.fullmatch(
        rf"\s*(?:{prefixes})\s*(-?(?:\d+|\d{{1,3}}(?:,\d{{3}})+)(?:\.\d+)?)\s*",
        original["amount"],
    )
    return bool(match) and Decimal(match.group(1).replace(",", "")) == amount.value


def _claim_answers(claim):
    groups = _observation_groups(claim)
    amounts = []
    currencies = []
    periods = []
    realizations = []
    boundaries = []
    for _, observation, equivalents in groups:
        amount = _amount(observation.amount)
        equivalent_amounts = ", ".join(_amount(item.amount) for item in equivalents)
        amount_text = amount
        if equivalents:
            amount_text += f" (source equivalent: {equivalent_amounts})"
        amounts.append(amount_text)
        amounts.extend(item.equivalence_note for item in equivalents)
        denomination = _sentences(
            [_currency(observation.amount)]
            + [_currency(item.amount) for item in equivalents]
            + [observation.amount.price_basis]
        )
        period = _sentences([observation.period, observation.unit])
        realization = REALIZATION_LABELS[observation.realization]
        boundary = observation.accounting_boundary
        # Separate observations can have different periods and boundaries. The
        # denomination identifies each answer without producing a total.
        if len(groups) > 1:
            denomination = f"{amount}: {denomination}"
            period = f"{amount}: {period}"
            realization = f"{amount}: {realization}"
            boundary = f"{amount}: {boundary}"
        currencies.append(denomination)
        periods.append(period)
        realizations.append(realization)
        boundaries.append(boundary)
    return {
        "economics[].measure_type": FINANCIAL_TYPE_LABELS[claim.financial_type],
        "economics[].amount": _sentences(amounts),
        "economics[].currency_price_basis": _sentences(currencies),
        "economics[].period_unit": _sentences(periods),
        "economics[].realization": _sentences(realizations),
        "economics[].recipient_payer": _sentences(
            [f"Recipient: {claim.beneficiary}", f"Payer: {claim.payer}"]
        ),
        "economics[].gross_net": _sentences(boundaries),
        "economics[].counterfactual": claim.comparator,
    }


def monetary_field_answers(claims):
    """Return partial resolutions from eligible, matched Fructus statements."""
    eligible = sorted(
        (claim for claim in claims if getattr(claim, "eligible", False)),
        key=lambda claim: claim.id,
    )
    if not eligible:
        return {}
    statements = []
    by_field = {}
    sources = set()
    for claim in eligible:
        answers = _claim_answers(claim)
        for key, answer in answers.items():
            if len(eligible) > 1:
                answer = f"{claim.title}: {answer}"
            by_field.setdefault(key, []).append(answer)
        observations = []
        for identifier, observation in _observations(claim):
            source_data = [s.model_dump(mode="json") for s in observation.sources]
            sources.update(str(s.url) for s in observation.sources)
            observations.append(
                {
                    "id": identifier,
                    "relationship": (
                        "primary" if observation is claim else observation.relationship
                    ),
                    "equivalent_to": (
                        None if observation is claim else observation.equivalent_to
                    ),
                    "amount": observation.amount.model_dump(mode="json"),
                    "period": observation.period,
                    "unit": observation.unit,
                    "realization": observation.realization,
                    "accounting_boundary": observation.accounting_boundary,
                    "source_review_status": observation.source_review_status,
                    "sources": source_data,
                }
            )
        statements.append(
            {
                "id": claim.id,
                "title": claim.title,
                "monetary_role": claim.monetary_role,
                "financial_type": claim.financial_type,
                "amount_basis": claim.amount_basis,
                "net_benefit_established": claim.net_benefit_established,
                "source_review_status": claim.source_review_status,
                "curation_status": claim.curation_status,
                "observations": observations,
            }
        )
    return {
        key: {
            "state": "value_present",
            "value": {
                "kind": "structured",
                "data": {
                    "answer": _sentences(answers),
                    "monetary_statements": statements,
                },
            },
            "provenance": {
                "kind": "curatorial",
                "basis": (
                    "Mapped from eligible Fructus statements "
                    + ", ".join(claim.id for claim in eligible)
                    + ". Each statement retains its source review status. "
                    "The mapping performs no new source review or currency conversion "
                    "and does not establish additional value from AI."
                ),
                "source_refs": sorted(sources),
            },
            "review_state": "record_mapped",
            "coverage": "partial",
        }
        for key, answers in by_field.items()
    }


def enrich_legacy_monetary_field(key, resolution, claims):
    """Add reviewed Fructus detail to the exact legacy observation it audited.

    Dedicated answers are preserved. Matching the complete available original
    value prevents a new statement for the same case from silently replacing
    another monetary observation.
    """
    if (
        key not in {"economics[].recipient_payer", "economics[].amount"}
        or resolution.get("state") != "value_present"
        or resolution.get("review_state") != "record_mapped"
        or resolution.get("display")
    ):
        return None
    value = resolution.get("value") or {}
    if value.get("kind") != "record_fields":
        return None
    original = value.get("fields", {}).get("value") or {}
    if not original.get("amount") or not original.get("quote"):
        return None
    matching = [
        claim
        for claim in claims
        if getattr(claim, "eligible", False)
        and (audited := claim.legacy_audit.get("value"))
        and all(audited.get(name) == content for name, content in original.items())
    ]
    if not matching:
        return None
    mapped = monetary_field_answers(matching)[key]
    if key == "economics[].amount":
        # Preserve the original amount. A case match alone is insufficient to
        # attach another denomination to it, and ambiguous links stay unchanged.
        if len(matching) != 1 or not matching[0].additional_amounts:
            return None
        claim = matching[0]
        if not _same_primary_amount(original, claim):
            return None
        groups = _observation_groups(claim)
        amount = original["amount"]
        if original.get("estimate"):
            amount = f"Estimate: {amount}"
        equivalents = groups[0][2]
        if equivalents:
            amount += (
                " (source equivalent: "
                + ", ".join(_amount(item.amount) for item in equivalents)
                + ")"
            )
        parts = [amount]
        parts.extend(item.equivalence_note for item in equivalents)
        for _, observation, equivalents in groups[1:]:
            additional = f"Separate amount: {_amount(observation.amount)}"
            if equivalents:
                additional += (
                    " (source equivalent: "
                    + ", ".join(_amount(item.amount) for item in equivalents)
                    + ")"
                )
            parts.extend([additional, observation.period, observation.unit])
            parts.extend(item.equivalence_note for item in equivalents)
        mapped["value"]["data"]["answer"] = _sentences(parts)
    mapped["value"]["data"]["original_resolution"] = deepcopy(resolution)
    mapped["provenance"]["basis"] += (
        " The Fructus audit matches the original monetary value. "
        "The original field and its provenance are retained with this answer."
    )
    mapped["provenance"]["source_refs"] = sorted(
        set(mapped["provenance"]["source_refs"])
        | set((resolution.get("provenance") or {}).get("source_refs", []))
    )
    return mapped
