"""RefundTool — mark an order as refund_requested."""
from __future__ import annotations

from typing import Any

from langchain_core.tools import tool

from app.db.connection import execute, fetch_one

REFUND_STATUS = "refund_requested"
REFUNDABLE_STATUSES = {"shipped", "delivered", "in_transit"}


def request_refund(order_id: int) -> dict[str, Any]:
    """Set order status to refund_requested. Validates existence and current status."""
    order = fetch_one(
        "SELECT order_id, status FROM orders WHERE order_id = :order_id",
        {"order_id": order_id},
    )
    if not order:
        return {"ok": False, "error": f"Order {order_id} not found"}

    current = order["status"]
    if current == REFUND_STATUS:
        return {"ok": True, "order_id": order_id, "status": current, "note": "already refund_requested"}
    if current not in REFUNDABLE_STATUSES:
        return {
            "ok": False,
            "error": f"Order {order_id} is in status '{current}' and cannot be refunded",
        }

    affected = execute(
        "UPDATE orders SET status = :new_status WHERE order_id = :order_id",
        {"new_status": REFUND_STATUS, "order_id": order_id},
    )
    return {"ok": affected == 1, "order_id": order_id, "status": REFUND_STATUS}


@tool("RefundTool")
def refund_tool(order_id: int) -> dict[str, Any]:
    """Start a refund for an order — sets order.status to 'refund_requested'.

    USE THIS WHEN the user says: "refund order N", "I want a refund for N",
    "please refund". For conditional phrasing like "refund N if delivered",
    call OrderLookupTool first, then call this tool only if the status check
    passes.

    Args:
        order_id: the order number to refund (integer).
    """
    return request_refund(order_id)
