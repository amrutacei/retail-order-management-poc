"""Order processing pipeline for the Retail Order Management POC.

Processes orders deterministically:
    1. Validate each order (see retail.data_validation).
    2. Valid orders  -> priced (discount + GST) and inventory deducted.
    3. Invalid orders -> recorded in rejected_orders, inventory untouched.
    4. Duplicate order_ids: the FIRST occurrence is processed, later ones
       are rejected with DUPLICATE_ORDER.

Processing order is deterministic (sorted by order_id), so rerunning
with the same input always produces the same result.
"""

from decimal import Decimal

from retail.inventory import Inventory
from retail.pricing import calculate_discount, calculate_gst, _money
from retail.data_validation import validate_order


class OrderProcessor:
    """Stateful processor; create a fresh instance per batch run."""

    def __init__(self, products, initial_stock):
        """products: list[dict] with at least product_id, unit_price.
        initial_stock: dict product_id -> on-hand quantity.
        """
        self.products = {p["product_id"]: p for p in products}
        self.inventory = Inventory(initial_stock)
        self.processed_order_ids = set()

    def _order_items(self, order_id, order_items):
        return [i for i in order_items if i.get("order_id") == order_id]

    def _price_order(self, items):
        """Compute subtotal, discount, gst, final_amount for valid items."""
        subtotal = Decimal("0.00")
        for item in items:
            product = self.products[item["product_id"]]
            line = Decimal(str(product["unit_price"])) * item["quantity"]
            subtotal += line
        subtotal = _money(subtotal)
        discount = calculate_discount(subtotal)
        discounted = subtotal - discount
        gst = calculate_gst(discounted)
        final_amount = _money(discounted + gst)
        return subtotal, discount, gst, final_amount

    def process(self, orders, order_items):
        """Run the full batch; returns a result dict:

        {
          "valid_orders":    [priced order dicts],
          "rejected_orders": [order dicts with 'issues' list],
          "inventory":       {product_id: remaining stock},
          "summary":         {counts and totals}
        }
        """
        valid_orders = []
        rejected_orders = []

        for order in sorted(orders, key=lambda o: str(o.get("order_id"))):
            order_id = order.get("order_id")
            issues = validate_order(
                order,
                order_items,
                set(self.products.keys()),
                self.inventory,
                self.processed_order_ids,
            )
            if issues:
                rejected = dict(order)
                rejected["issues"] = issues
                rejected_orders.append(rejected)
                continue

            items = self._order_items(order_id, order_items)
            subtotal, discount, gst, final_amount = self._price_order(items)

            # Deduct stock only now that the order is confirmed valid.
            for item in items:
                self.inventory.deduct(item["product_id"], item["quantity"])

            self.processed_order_ids.add(order_id)
            valid_orders.append({
                "order_id": order_id,
                "customer_id": order.get("customer_id"),
                "order_date": order.get("order_date"),
                "item_count": len(items),
                "subtotal": subtotal,
                "discount": discount,
                "gst": gst,
                "final_amount": final_amount,
            })

        total_valid = len(valid_orders)
        total_rejected = len(rejected_orders)
        summary = {
            "total_orders": len(orders),
            "valid_orders": total_valid,
            "rejected_orders": total_rejected,
            "total_final_amount": _money(sum(
                (v["final_amount"] for v in valid_orders), Decimal("0.00")
            )),
        }
        return {
            "valid_orders": valid_orders,
            "rejected_orders": rejected_orders,
            "inventory": self.inventory.snapshot(),
            "summary": summary,
        }
