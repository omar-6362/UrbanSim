from decimal import Decimal
from typing import cast

import pytest

from urbansim.finance import (
    RoundingMethod,
    allocate_paise,
    format_inr,
    round_rupees_to_paise,
)


def test_rounding_uses_half_even_and_records_difference() -> None:
    rounded_down = round_rupees_to_paise(Decimal("1.005"))
    rounded_up = round_rupees_to_paise(Decimal("1.015"))

    assert rounded_down.rounded_paise == 100
    assert rounded_down.difference_paise == Decimal("-0.5")
    assert rounded_up.rounded_paise == 102
    assert rounded_up.difference_paise == Decimal("0.5")
    assert rounded_down.method is RoundingMethod.HALF_EVEN


def test_rounding_preserves_more_than_28_significant_digits() -> None:
    below_tie = round_rupees_to_paise(
        Decimal("1.000000000000000000000000000005")
    )
    above_tie = round_rupees_to_paise(
        Decimal("1.005000000000000000000000000001")
    )

    assert below_tie.unrounded_paise == Decimal(
        "100.0000000000000000000000000005"
    )
    assert below_tie.rounded_paise == 100
    assert below_tie.difference_paise == Decimal("-5E-28")
    assert above_tie.unrounded_paise == Decimal(
        "100.5000000000000000000000000001"
    )
    assert above_tie.rounded_paise == 101
    assert above_tie.difference_paise == Decimal("0.4999999999999999999999999999")


def test_rounding_rejects_float_and_non_finite_values() -> None:
    with pytest.raises(TypeError):
        round_rupees_to_paise(cast(Decimal, 1.005))
    with pytest.raises(ValueError):
        round_rupees_to_paise(Decimal("Infinity"))


@pytest.mark.parametrize(
    ("amount_paise", "expected"),
    [(1005, "₹10.05"), (125050, "₹1,250.50"), (-5, "-₹0.05"), (0, "₹0.00")],
)
def test_format_inr_normalises_signed_paise(amount_paise: int, expected: str) -> None:
    assert format_inr(amount_paise) == expected


def test_largest_remainder_allocation_is_exact_and_id_stable() -> None:
    first = allocate_paise(5, {"c": 1, "b": 1, "a": 1})
    second = allocate_paise(5, {"a": 1, "b": 1, "c": 1})

    assert first == second == {"a": 2, "b": 2, "c": 1}
    assert sum(first.values()) == 5
    assert allocate_paise(-5, {"a": 1, "b": 1, "c": 1}) == {
        "a": -2,
        "b": -2,
        "c": -1,
    }


def test_allocation_uses_exact_decimal_weights() -> None:
    assert allocate_paise(10, {"small": Decimal("0.1"), "large": Decimal("0.2")}) == {
        "large": 7,
        "small": 3,
    }


def test_allocation_rejects_float_and_unallocatable_total() -> None:
    with pytest.raises(TypeError):
        allocate_paise(10, cast(dict[str, int], {"a": 0.5}))
    with pytest.raises(ValueError):
        allocate_paise(1, {"a": 0, "b": 0})
