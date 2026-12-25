"""Baseline tests (application-authored): discount and GST calculation.

Includes the required discount boundary values:
    999, 1000, 4999, 5000, 9999, 10000.
"""

import os
import sys
from decimal import Decimal

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from retail.pricing import (  # noqa: E402
    calculate_discount,
    calculate_gst,
    compute_final_amount,
    discount_rate,
)


# ---- Discount boundaries -------------------------------------------------

def test_discount_below_1000_is_zero():
    assert calculate_discount(999) == Decimal("0.00")


def test_discount_at_1000_is_5_percent():
    assert calculate_discount(1000) == Decimal("50.00")


def test_discount_at_4999_is_5_percent():
    assert calculate_discount(4999) == Decimal("249.95")


def test_discount_at_5000_is_10_percent():
    assert calculate_discount(5000) == Decimal("500.00")


def test_discount_at_9999_is_10_percent():
    assert calculate_discount(9999) == Decimal("999.90")


def test_discount_at_10000_is_15_percent():
    assert calculate_discount(10000) == Decimal("1500.00")


def test_discount_rates():
    assert discount_rate(999) == Decimal("0")
    assert discount_rate(1000) == Decimal("0.05")
    assert discount_rate(4999) == Decimal("0.05")
    assert discount_rate(5000) == Decimal("0.10")
    assert discount_rate(9999) == Decimal("0.10")
    assert discount_rate(10000) == Decimal("0.15")


# ---- GST ----------------------------------------------------------------

def test_gst_is_18_percent_of_amount():
    assert calculate_gst(1000) == Decimal("180.00")


def test_gst_applied_after_discount():
    # subtotal 5000 -> discount 500 -> discounted 4500 -> GST 810
    assert calculate_gst(5000 - calculate_discount(5000)) == Decimal("810.00")


# ---- Final amount -------------------------------------------------------

def test_final_amount_zero_discount_branch():
    # 999 - 0 + 18% * 999 = 1178.82
    assert compute_final_amount(999) == Decimal("1178.82")


def test_final_amount_5_percent_branch():
    # 1000 - 50 + 18% * 950 = 1121.00
    assert compute_final_amount(1000) == Decimal("1121.00")


def test_final_amount_15_percent_branch():
    # 10000 - 1500 + 18% * 8500 = 10030.00
    assert compute_final_amount(10000) == Decimal("10030.00")


def test_negative_subtotal_raises():
    import pytest
    with pytest.raises(ValueError):
        calculate_discount(-1)
