"""Pricing rules for the Retail Order Management POC.

Business rules:
    Discount tiers (on order subtotal):
        below 1,000        -> 0%
        1,000 to 4,999     -> 5%
        5,000 to 9,999     -> 10%
        10,000 and above   -> 15%
    GST = 18% of the amount AFTER discount.
    Final amount = Subtotal - Discount + GST.

All monetary arithmetic uses ``decimal.Decimal`` with fixed 2-place
precision and ROUND_HALF_UP, so results are deterministic across
CPython, PySpark workers and any external test runner.
"""

from decimal import Decimal, ROUND_HALF_UP

TWO_PLACES = Decimal("0.01")
GST_RATE = Decimal("0.18")

# (threshold, rate) checked from the highest tier downwards.
DISCOUNT_TIERS = [
    (Decimal("10000"), Decimal("0.15")),
    (Decimal("5000"), Decimal("0.10")),
    (Decimal("1000"), Decimal("0.05")),
]


def _money(value) -> Decimal:
    """Coerce a numeric value to a 2-place Decimal (ROUND_HALF_UP)."""
    return Decimal(str(value)).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def discount_rate(subtotal) -> Decimal:
    """Return the discount RATE that applies to a subtotal (e.g. Decimal('0.05'))."""
    subtotal = _money(subtotal)
    if subtotal < 0:
        raise ValueError("Subtotal cannot be negative")
    for threshold, rate in DISCOUNT_TIERS:
        if subtotal >= threshold:
            return rate
    return Decimal("0")


def calculate_discount(subtotal) -> Decimal:
    """Return the discount AMOUNT for an order subtotal."""
    subtotal = _money(subtotal)
    return _money(subtotal * discount_rate(subtotal))


def calculate_gst(amount_after_discount) -> Decimal:
    """GST = 18% of the amount after discount."""
    amount = _money(amount_after_discount)
    if amount < 0:
        raise ValueError("Amount cannot be negative")
    return _money(amount * GST_RATE)


def compute_final_amount(subtotal) -> Decimal:
    """Final amount = Subtotal - Discount + GST (GST applied post-discount)."""
    subtotal = _money(subtotal)
    discounted = subtotal - calculate_discount(subtotal)
    return _money(discounted + calculate_gst(discounted))
