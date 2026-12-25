"""Baseline tests (application-authored): order validation and processing.

Covers: valid orders, unknown customer, unknown product, insufficient
stock, zero quantity, negative quantity, duplicate orders, and end-to-end
pricing through OrderProcessor.
"""

import os
import sys
from decimal import Decimal

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from retail.data_validation import validate_order  # noqa: E402
from retail.inventory import Inventory  # noqa: E402
from retail.order_processor import OrderProcessor  # noqa: E402


PRODUCTS = [
    {"product_id": 1, "product_name": "Keyboard", "unit_price": 1500},
    {"product_id": 2, "product_name": "Mouse", "unit_price": 500},
]


def _inventory():
    return Inventory({1: 100, 2: 100})


def _codes(issues):
    return {i["code"] for i in issues}


# ---- Single-rule validation ---------------------------------------------

def test_null_order_id_rejected():
    issues = validate_order({"order_id": None, "customer_id": 1}, [], {1, 2},
                            _inventory(), set())
    assert _codes(issues) == {"NULL_ORDER_ID"}


def test_null_customer_id_rejected():
    order = {"order_id": 1, "customer_id": None}
    items = [{"order_id": 1, "product_id": 1, "quantity": 1}]
    issues = validate_order(order, items, {1, 2}, _inventory(), set())
    assert "NULL_CUSTOMER_ID" in _codes(issues)


def test_unknown_product_rejected():
    order = {"order_id": 1, "customer_id": 1}
    items = [{"order_id": 1, "product_id": 77, "quantity": 1}]
    issues = validate_order(order, items, {1, 2}, _inventory(), set())
    assert "UNKNOWN_PRODUCT" in _codes(issues)


def test_zero_quantity_rejected():
    order = {"order_id": 1, "customer_id": 1}
    items = [{"order_id": 1, "product_id": 1, "quantity": 0}]
    issues = validate_order(order, items, {1, 2}, _inventory(), set())
    assert "ZERO_QUANTITY" in _codes(issues)


def test_negative_quantity_rejected():
    order = {"order_id": 1, "customer_id": 1}
    items = [{"order_id": 1, "product_id": 1, "quantity": -5}]
    issues = validate_order(order, items, {1, 2}, _inventory(), set())
    assert "NEGATIVE_QUANTITY" in _codes(issues)


def test_insufficient_stock_rejected():
    order = {"order_id": 1, "customer_id": 1}
    items = [{"order_id": 1, "product_id": 1, "quantity": 101}]
    issues = validate_order(order, items, {1, 2}, _inventory(), set())
    assert "INSUFFICIENT_STOCK" in _codes(issues)


def test_duplicate_order_rejected():
    order = {"order_id": 1, "customer_id": 1}
    items = [{"order_id": 1, "product_id": 1, "quantity": 1}]
    issues = validate_order(order, items, {1, 2}, _inventory(), {1})
    assert "DUPLICATE_ORDER" in _codes(issues)


def test_valid_order_has_no_issues():
    order = {"order_id": 1, "customer_id": 1}
    items = [{"order_id": 1, "product_id": 1, "quantity": 2}]
    issues = validate_order(order, items, {1, 2}, _inventory(), set())
    assert issues == []


# ---- End-to-end processing ----------------------------------------------

def _processor():
    return OrderProcessor(PRODUCTS, {1: 100, 2: 100})


def test_valid_order_is_priced_and_stock_deducted():
    orders = [{"order_id": 1, "customer_id": 10, "order_date": "2026-12-24"}]
    items = [{"order_id": 1, "product_id": 1, "quantity": 5}]  # 5*1500 = 7500
    result = _processor().process(orders, items)

    assert len(result["valid_orders"]) == 1
    assert len(result["rejected_orders"]) == 0
    priced = result["valid_orders"][0]
    assert priced["subtotal"] == Decimal("7500.00")
    assert priced["discount"] == Decimal("750.00")     # 10%
    assert priced["gst"] == Decimal("1215.00")          # 18% of 6750
    assert priced["final_amount"] == Decimal("7965.00")
    assert result["inventory"][1] == 95


def test_duplicate_order_second_occurrence_rejected():
    orders = [
        {"order_id": 1, "customer_id": 10},
        {"order_id": 1, "customer_id": 10},
    ]
    items = [{"order_id": 1, "product_id": 2, "quantity": 1}]
    result = _processor().process(orders, items)
    assert len(result["valid_orders"]) == 1
    assert len(result["rejected_orders"]) == 1
    assert result["rejected_orders"][0]["issues"][0]["code"] == "DUPLICATE_ORDER"


def test_rejected_order_does_not_touch_inventory():
    orders = [
        {"order_id": 1, "customer_id": 10},
        {"order_id": 2, "customer_id": None},
    ]
    items = [{"order_id": 1, "product_id": 1, "quantity": 3}]
    result = _processor().process(orders, items)
    assert len(result["rejected_orders"]) == 1
    assert result["inventory"][1] == 97  # only order 1 deducted


def test_multi_product_order():
    orders = [{"order_id": 1, "customer_id": 10}]
    items = [
        {"order_id": 1, "product_id": 1, "quantity": 1},   # 1500
        {"order_id": 1, "product_id": 2, "quantity": 2},   # 1000
    ]
    result = _processor().process(orders, items)
    priced = result["valid_orders"][0]
    assert priced["subtotal"] == Decimal("2500.00")
    assert priced["discount"] == Decimal("125.00")     # 5%
    assert priced["item_count"] == 2
    assert result["inventory"] == {1: 99, 2: 98}


def test_processing_is_deterministic():
    orders = [{"order_id": 1, "customer_id": 10}]
    items = [{"order_id": 1, "product_id": 1, "quantity": 1}]
    r1 = _processor().process(orders, items)
    r2 = _processor().process(orders, items)
    assert r1 == r2


def test_summary_counts():
    orders = [
        {"order_id": 1, "customer_id": 10},
        {"order_id": 2, "customer_id": None},
    ]
    items = [{"order_id": 1, "product_id": 2, "quantity": 1}]
    result = _processor().process(orders, items)
    assert result["summary"]["total_orders"] == 2
    assert result["summary"]["valid_orders"] == 1
    assert result["summary"]["rejected_orders"] == 1
