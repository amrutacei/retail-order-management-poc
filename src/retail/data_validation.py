"""Order validation rules for the Retail Order Management POC.

Rules enforced (issue codes returned, never raised):
    NULL_ORDER_ID       - order_id is null/missing
    NULL_CUSTOMER_ID    - customer_id is null/missing
    UNKNOWN_PRODUCT     - item references a product_id that does not exist
    ZERO_QUANTITY       - item quantity is zero (or null)
    NEGATIVE_QUANTITY   - item quantity is below zero
    INSUFFICIENT_STOCK  - ordered quantity exceeds available inventory
    DUPLICATE_ORDER     - order_id was already processed
    NO_ITEMS            - order has no order_items rows

Validation is deterministic: the first occurrence of an order_id wins,
later duplicates are rejected.
"""


ISSUE_CODES = {
    "NULL_ORDER_ID",
    "NULL_CUSTOMER_ID",
    "UNKNOWN_PRODUCT",
    "ZERO_QUANTITY",
    "NEGATIVE_QUANTITY",
    "INSUFFICIENT_STOCK",
    "DUPLICATE_ORDER",
    "NO_ITEMS",
}


def _issue(code, **details):
    issue = {"code": code}
    issue.update(details)
    return issue


def validate_order(order, order_items, valid_product_ids, inventory,
                   processed_order_ids):
    """Validate one order against the business rules.

    Parameters
    ----------
    order : dict  - row from orders (keys: order_id, customer_id, ...)
    order_items : list[dict] - all order_items rows
    valid_product_ids : set - product_ids that exist in products
    inventory : Inventory - current stock ledger
    processed_order_ids : set - order_ids already accepted

    Returns a list of issue dicts; an empty list means the order is valid.
    """
    issues = []
    order_id = order.get("order_id")

    if order_id is None:
        return [_issue("NULL_ORDER_ID")]

    if order_id in processed_order_ids:
        issues.append(_issue("DUPLICATE_ORDER", order_id=order_id))

    if order.get("customer_id") is None:
        issues.append(_issue("NULL_CUSTOMER_ID", order_id=order_id))

    items = [i for i in order_items if i.get("order_id") == order_id]
    if not items:
        issues.append(_issue("NO_ITEMS", order_id=order_id))

    for item in items:
        product_id = item.get("product_id")
        quantity = item.get("quantity")

        if product_id not in valid_product_ids:
            issues.append(_issue("UNKNOWN_PRODUCT", order_id=order_id,
                                 product_id=product_id))
            continue

        if quantity is None or quantity == 0:
            issues.append(_issue("ZERO_QUANTITY", order_id=order_id,
                                 product_id=product_id))
        elif not isinstance(quantity, int) or isinstance(quantity, bool):
            issues.append(_issue("ZERO_QUANTITY", order_id=order_id,
                                 product_id=product_id))
        elif quantity < 0:
            issues.append(_issue("NEGATIVE_QUANTITY", order_id=order_id,
                                 product_id=product_id))
        elif not inventory.has_sufficient(product_id, quantity):
            issues.append(_issue("INSUFFICIENT_STOCK", order_id=order_id,
                                 product_id=product_id,
                                 requested=quantity,
                                 available=inventory.available(product_id)))

    return issues
