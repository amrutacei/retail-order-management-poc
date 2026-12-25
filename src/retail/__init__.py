"""Retail Order Management POC - core business logic package.

Pure-Python, deterministic modules shared by the Databricks pipeline,
the baseline pytest suite and DARTS-generated tests.
"""

from retail.pricing import calculate_discount, calculate_gst, compute_final_amount, discount_rate
from retail.inventory import Inventory, InsufficientStockError
from retail.data_validation import validate_order

__all__ = [
    "calculate_discount",
    "calculate_gst",
    "compute_final_amount",
    "discount_rate",
    "Inventory",
    "InsufficientStockError",
    "validate_order",
]
