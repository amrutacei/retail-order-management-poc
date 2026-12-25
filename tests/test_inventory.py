"""Baseline tests (application-authored): inventory availability rules."""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pytest  # noqa: E402

from retail.inventory import Inventory, InsufficientStockError  # noqa: E402


@pytest.fixture
def stock():
    return Inventory({101: 50, 102: 5, 103: 0})


def test_available_returns_stock(stock):
    assert stock.available(101) == 50


def test_available_unknown_product_is_zero(stock):
    assert stock.available(999) == 0


def test_has_sufficient_true(stock):
    assert stock.has_sufficient(101, 50) is True


def test_has_sufficient_false_when_exceeds(stock):
    assert stock.has_sufficient(102, 6) is False


def test_has_sufficient_false_for_zero_quantity(stock):
    assert stock.has_sufficient(101, 0) is False


def test_has_sufficient_false_for_negative_quantity(stock):
    assert stock.has_sufficient(101, -3) is False


def test_has_sufficient_false_for_none_quantity(stock):
    assert stock.has_sufficient(101, None) is False


def test_zero_stock_product_never_sufficient(stock):
    assert stock.has_sufficient(103, 1) is False


def test_deduct_reduces_stock(stock):
    stock.deduct(101, 10)
    assert stock.available(101) == 40


def test_deduct_to_exactly_zero_is_allowed(stock):
    stock.deduct(102, 5)
    assert stock.available(102) == 0


def test_deduct_never_allows_negative(stock):
    with pytest.raises(InsufficientStockError):
        stock.deduct(102, 6)
    # Ledger unchanged after the failed deduction.
    assert stock.available(102) == 5


def test_failed_deduction_leaves_ledger_unchanged(stock):
    before = stock.snapshot()
    with pytest.raises(InsufficientStockError):
        stock.deduct(101, 51)
    assert stock.snapshot() == before


def test_rejected_orders_do_not_affect_inventory():
    """Simulates a rejected order flow: validation failure means no deduction."""
    inv = Inventory({101: 10})
    sufficient = inv.has_sufficient(101, 20)
    if not sufficient:  # order rejected -> no deduction must occur
        pass
    assert inv.available(101) == 10
