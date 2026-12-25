"""Inventory management for the Retail Order Management POC.

Rules:
    - Stock is checked before an order is accepted.
    - Stock is deducted ONLY for valid orders.
    - Inventory is never allowed to go negative.
    - Rejected orders must not affect inventory.
"""


class InsufficientStockError(Exception):
    """Raised when a deduction would drive stock below zero."""


class Inventory:
    """In-memory stock ledger keyed by product_id (int)."""

    def __init__(self, stock_by_product=None):
        self._stock = dict(stock_by_product or {})

    def available(self, product_id) -> int:
        """Current stock for a product (0 for unknown products)."""
        return int(self._stock.get(product_id, 0))

    def has_sufficient(self, product_id, quantity) -> bool:
        """True when quantity is a positive integer within available stock."""
        if quantity is None:
            return False
        if not isinstance(quantity, int) or isinstance(quantity, bool):
            return False
        if quantity <= 0:
            return False
        return self.available(product_id) >= quantity

    def deduct(self, product_id, quantity) -> int:
        """Deduct stock for a VALID order line; never allows negative stock.

        Raises InsufficientStockError when stock would go negative; in that
        case the ledger is left unchanged (rejected orders have no effect).
        """
        if not self.has_sufficient(product_id, quantity):
            raise InsufficientStockError(
                "Insufficient stock for product {}: requested {}, available {}".format(
                    product_id, quantity, self.available(product_id)
                )
            )
        self._stock[product_id] = self.available(product_id) - quantity
        return self._stock[product_id]

    def snapshot(self):
        """Return a copy of the current stock map."""
        return dict(self._stock)
