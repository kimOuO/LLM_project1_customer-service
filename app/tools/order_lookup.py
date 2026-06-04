"""OrderLookupTool — retrieve order details by order_id."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from langchain_core.tools import tool

from app.db.connection import fetch_one


def _serialize(row: dict[str, Any]) -> dict[str, Any]:
    return {k: (v.isoformat() if isinstance(v, datetime) else v) for k, v in row.items()}


def lookup_order(order_id: int) -> dict[str, Any]:
    """Return the order row as a dict, or {'error': ...} if not found."""
    row = fetch_one(
        "SELECT order_id, customer_id, product_name, status, order_date, delivery_date "
        "FROM orders WHERE order_id = :order_id",
        {"order_id": order_id},
    )
    if not row:
        return {"error": f"Order {order_id} not found"}
    return _serialize(row)


@tool("OrderLookupTool")
def order_lookup_tool(order_id: int) -> dict[str, Any]:
    """Look up an order's details (status, product, order/delivery dates) by id.

    USE THIS WHEN the user asks about an order: "where is order N",
    "status of order N", "check order N", or as a pre-check before refund/cancel
    on a conditional like "Refund order N if delivered".

    Args:
        order_id: the order number, as an integer (parse "order 1001" → 1001).
    """
    return lookup_order(order_id)
