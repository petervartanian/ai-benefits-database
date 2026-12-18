"""Derived currency displays; source amounts and exports remain unchanged."""

from __future__ import annotations

import datetime as dt
import json
import re
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP, localcontext
from pathlib import Path
from typing import Any, Mapping

from .data import DatasetError


@dataclass(frozen=True)
class FxSnapshot:
    month: str
    source_url: str
    units_per_eur: Mapping[str, Decimal]
    provider: str = "European Commission, InforEuro"

    def __post_init__(self):
        dt.datetime.strptime(self.month, "%Y-%m")
        for code, rate in self.units_per_eur.items():
            if not re.fullmatch(r"[A-Z]{3}", code) or not rate.is_finite() or rate <= 0:
                raise ValueError(
                    "currency rates must have ISO codes and positive finite values"
                )
        if self.units_per_eur.get("EUR") != Decimal(1):
            raise ValueError("EUR must equal one in a units-per-EUR snapshot")

    @property
    def label(self) -> str:
        return dt.datetime.strptime(self.month, "%Y-%m").strftime("%B %Y")

    def view(self) -> dict:
        return {
            "month": self.month,
            "label": self.label,
            "source_url": self.source_url,
            "provider": self.provider,
            "basis": (
                "InforEuro monthly accounting rates, quoted as currency units per EUR. "
                "Indicative nominal equivalents, rounded to three significant figures; "
                "not historical exchange rates, inflation-adjusted values, or purchasing-power estimates."
            ),
            "units_per_eur": {
                code: format(rate, "f") for code, rate in self.units_per_eur.items()
            },
            "usd_per_eur": (
                format(self.units_per_eur["USD"], "f")
                if "USD" in self.units_per_eur
                else None
            ),
        }


def load_fx(path: Path) -> FxSnapshot:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if (
            data.get("base_currency") != "EUR"
            or data.get("quotation_direction") != "currency units per 1 EUR"
        ):
            raise ValueError("unsupported exchange-rate quotation direction")
        return FxSnapshot(
            month=data["effective_month"],
            source_url=data["source_url"],
            provider=data["provider"],
            units_per_eur={
                code: Decimal(value) for code, value in data["units_per_eur"].items()
            },
        )
    except (OSError, ValueError, KeyError, TypeError, ArithmeticError) as err:
        raise DatasetError(f"{path}: {err}") from err


def unavailable_fx_view() -> dict:
    return {
        "month": None,
        "label": "Exchange rates unavailable",
        "source_url": None,
        "basis": "Original source currencies are retained.",
        "units_per_eur": {},
        "usd_per_eur": None,
    }


def load_jurisdictions(path: Path) -> dict[str, dict]:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        entries = (
            data.get("entries", data.get("claims", data))
            if isinstance(data, dict)
            else data
        )
        if isinstance(entries, dict):
            entries = [dict(entry, claim_id=key) for key, entry in entries.items()]
        result = {}
        for entry in entries:
            claim_id = entry["claim_id"]
            if claim_id in result:
                raise ValueError(f"duplicate jurisdiction mapping: {claim_id}")
            if not re.fullmatch(r"DIV-\d{4}", claim_id):
                raise ValueError("invalid monetary claim identifier")
            currencies = entry["jurisdiction_currencies"]
            if any(not re.fullmatch(r"[A-Z]{3}", code) for code in currencies):
                raise ValueError("jurisdiction currency must be an ISO code")
            if (
                entry.get("local_currency")
                and entry["local_currency"] not in currencies
            ):
                raise ValueError(
                    "local currency must belong to the audited jurisdiction context"
                )
            if (
                not isinstance(entry["jurisdictions"], list)
                or not entry["currency_context"]
            ):
                raise ValueError(
                    "jurisdiction mapping needs names and currency context"
                )
            result[claim_id] = entry
        return result
    except (OSError, ValueError, KeyError, TypeError) as err:
        raise DatasetError(f"{path}: {err}") from err


def normalize_amount_display(text: str) -> str:
    """Normalize only the leading approximation word, never its source field."""
    return re.sub(
        r"^(?:about|approximately)\s+", "~", text, count=1, flags=re.IGNORECASE
    )


def qualify_original_display(text: str, qualifier: str) -> str:
    """Show an audited qualifier when a shortened source amount omits it."""
    qualifiers = {
        "approximately": (
            "~",
            r"^[~≈]|\b(?:about|approximately|approx\.?|roughly|around|estimated|cerca de|environ|aproximadamente)\b",
        ),
        "at_least": ("≥ ", r"≥|>=|\b(?:at least|no less than|pelo menos|au moins)\b"),
        "more_than": ("> ", r">|\b(?:more than|over|mais de|plus de)\b"),
        "up_to": ("≤ ", r"≤|<=|\b(?:up to|at most|no more than|até)\b|以下|最高"),
    }
    prefix, pattern = qualifiers.get(qualifier, ("", ""))
    return (
        prefix + text
        if prefix and not re.search(pattern, text, re.IGNORECASE)
        else text
    )


def _rounded(value: Decimal) -> str:
    if not value:
        return "0"
    exponent = value.copy_abs().adjusted() - 2
    with localcontext() as context:
        context.prec = max(50, len(value.as_tuple().digits) + abs(exponent) + 5)
        rounded = value.quantize(Decimal(1).scaleb(exponent), rounding=ROUND_HALF_UP)
    text = format(rounded, ",f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def _converted_display(
    currency: str,
    qualifier: str,
    value: Decimal | None,
    lower: Decimal | None,
    upper: Decimal | None,
) -> str:
    numbers = [value] if value is not None else [lower, upper]
    magnitude = min(abs(number) for number in numbers)
    scale, suffix = (
        (Decimal("1e9"), " billion")
        if magnitude >= Decimal("1e9")
        else (
            (Decimal("1e6"), " million")
            if magnitude >= Decimal("1e6")
            else (Decimal(1), "")
        )
    )
    values = [_rounded(number / scale) for number in numbers]
    prefix = {"at_least": "≥ ", "more_than": "> ", "up_to": "≤ "}.get(qualifier, "")
    return f"{prefix}~{currency} {'–'.join(values)}{suffix}"


def convert_amount(amount: Any, target: str | None, fx: FxSnapshot | None) -> dict:
    """Convert only parsed Decimal points/ranges, preserving their qualifiers."""
    result = {
        "display": None,
        "currency": target,
        "status": None,
        "note": None,
        "value": None,
        "lower": None,
        "upper": None,
        "derived": False,
    }
    if amount.currency is not None and amount.currency == target:
        return result | {
            "display": normalize_amount_display(amount.source_text),
            "status": "original",
            "note": "Original source denomination; no exchange-rate conversion.",
            **{
                key: (
                    format(getattr(amount, key), "f")
                    if getattr(amount, key) is not None
                    else None
                )
                for key in ("value", "lower", "upper")
            },
        }
    if not amount.currency:
        reason = ("unavailable_currency", "The source currency is not established.")
    elif amount.qualifier == "unparsed":
        reason = (
            "unavailable_unparsed",
            "This amount needs numeric verification before conversion.",
        )
    elif fx is None:
        reason = ("unavailable_snapshot", "The exchange-rate snapshot is unavailable.")
    elif amount.currency not in fx.units_per_eur or target not in fx.units_per_eur:
        reason = (
            "unavailable_rate",
            f"No snapshot rate is available for {amount.currency} and {target}.",
        )
    else:
        with localcontext() as context:
            context.prec = max(
                50,
                *(
                    len(number.as_tuple().digits) + 20
                    for number in (amount.value, amount.lower, amount.upper)
                    if number is not None
                ),
            )
            ratio = fx.units_per_eur[target] / fx.units_per_eur[amount.currency]
            values = {
                key: (
                    getattr(amount, key) * ratio
                    if getattr(amount, key) is not None
                    else None
                )
                for key in ("value", "lower", "upper")
            }
            display = _converted_display(target, amount.qualifier, **values)
        return result | {
            "display": display,
            "status": "converted",
            "derived": True,
            "note": f"Converted from {amount.currency} at {fx.label} rates (InforEuro monthly accounting rates). Original unit, period, and qualifier retained.",
            **{
                key: format(value, "f") if value is not None else None
                for key, value in values.items()
            },
        }
    return result | {"status": reason[0], "note": reason[1]}
