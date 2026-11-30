"""Exact INR paise conversion, display, and allocation helpers."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_EVEN, localcontext
from enum import Enum
from fractions import Fraction
from typing import Mapping


class RoundingMethod(Enum):
    HALF_EVEN = "ROUND_HALF_EVEN"


@dataclass(frozen=True, slots=True)
class RoundingRecord:
    unrounded_paise: Decimal
    rounded_paise: int
    method: RoundingMethod
    difference_paise: Decimal


def round_rupees_to_paise(rupees: Decimal) -> RoundingRecord:
    """Round an exact rupee amount to paise using half-to-even rounding."""
    if not isinstance(rupees, Decimal):
        raise TypeError("rupees must be a Decimal; binary floats are not accepted")
    if not rupees.is_finite():
        raise ValueError("rupees must be finite")

    sign, digits, exponent = rupees.as_tuple()
    unrounded_paise = Decimal((sign, digits, exponent + 2))
    unrounded_exponent = unrounded_paise.as_tuple().exponent
    integer_digits = max(1, unrounded_paise.adjusted() + 1)
    precision = max(
        len(digits) + 2,
        integer_digits + max(0, -unrounded_exponent) + 2,
    )
    with localcontext() as context:
        context.prec = precision
        rounded_paise = int(
            unrounded_paise.to_integral_value(rounding=ROUND_HALF_EVEN)
        )
        difference_paise = Decimal(rounded_paise) - unrounded_paise
    return RoundingRecord(
        unrounded_paise=unrounded_paise,
        rounded_paise=rounded_paise,
        method=RoundingMethod.HALF_EVEN,
        difference_paise=difference_paise,
    )


def format_inr(amount_paise: int) -> str:
    """Format signed paise as canonical rupees and paise."""
    if isinstance(amount_paise, bool) or not isinstance(amount_paise, int):
        raise TypeError("amount_paise must be an integer")

    sign = "-" if amount_paise < 0 else ""
    rupees, paise = divmod(abs(amount_paise), 100)
    return f"{sign}₹{rupees:,}.{paise:02d}"


def allocate_paise(
    total_paise: int,
    weights: Mapping[str, int | Decimal],
) -> dict[str, int]:
    """Split signed paise proportionally, breaking ties by stable string ID."""
    if isinstance(total_paise, bool) or not isinstance(total_paise, int):
        raise TypeError("total_paise must be an integer")

    exact_weights: dict[str, Fraction] = {}
    for identifier, weight in weights.items():
        if not isinstance(identifier, str) or not identifier:
            raise ValueError("allocation IDs must be non-empty strings")
        if isinstance(weight, bool) or isinstance(weight, float):
            raise TypeError("weights must be integers or Decimals, not floats")
        if not isinstance(weight, (int, Decimal)):
            raise TypeError("weights must be integers or Decimals")
        if isinstance(weight, Decimal) and not weight.is_finite():
            raise ValueError("weights must be finite")
        if weight < 0:
            raise ValueError("weights cannot be negative")
        exact_weights[identifier] = Fraction(weight)

    identifiers = sorted(exact_weights)
    if not identifiers:
        if total_paise == 0:
            return {}
        raise ValueError("at least one allocation ID is required")

    total_weight = sum(exact_weights.values(), Fraction())
    if total_weight == 0:
        if total_paise == 0:
            return {identifier: 0 for identifier in identifiers}
        raise ValueError("at least one allocation weight must be positive")

    absolute_total = abs(total_paise)
    shares: dict[str, int] = {}
    remainders: dict[str, Fraction] = {}
    for identifier in identifiers:
        exact_share = Fraction(absolute_total) * exact_weights[identifier] / total_weight
        shares[identifier] = exact_share.numerator // exact_share.denominator
        remainders[identifier] = exact_share - shares[identifier]

    remaining = absolute_total - sum(shares.values())
    priority = sorted(
        identifiers,
        key=lambda identifier: (-remainders[identifier], identifier),
    )
    for identifier in priority[:remaining]:
        shares[identifier] += 1

    if total_paise < 0:
        shares = {identifier: -share for identifier, share in shares.items()}
    return shares
