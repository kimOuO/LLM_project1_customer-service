"""CancelOrderTool — cancel an active order, or revert a pending refund request."""
from __future__ import annotations

from typing import Any

from langchain_core.tools import tool

from app.db.connection import execute, fetch_one

CANCEL_STATUS = "cancelled"
ACTIVE_STATUSES = {"shipped", "in_transit"}
REFUND_REQUESTED = "refund_requested"
REVERT_TARGET = "delivered"     # state to revert to when cancelling a refund


def cancel_order(order_id: int) -> dict[str, Any]:
    """Cancel an order or undo a refund request.

    Status transitions:
      - shipped / in_transit  → cancelled
      - refund_requested      → delivered (refund undone)
      - delivered / cancelled → rejected (terminal state)
    """
    order = fetch_one(
        "SELECT order_id, status FROM orders WHERE order_id = :oid",
        {"oid": order_id},
    )
    if not order:
        return {"ok": False, "error": f"Order {order_id} not found"}

    current = order["status"]

    if current == REFUND_REQUESTED:
        affected = execute(
            "UPDATE orders SET status = :s WHERE order_id = :oid",
            {"s": REVERT_TARGET, "oid": order_id},
        )
        return {
            "ok": affected == 1,
            "order_id": order_id,
            "status": REVERT_TARGET,
            "action": "refund_cancelled",
            "note": "Refund request undone; order restored to delivered.",
        }

    if current in ACTIVE_STATUSES:
        affected = execute(
            "UPDATE orders SET status = :s WHERE order_id = :oid",
            {"s": CANCEL_STATUS, "oid": order_id},
        )
        return {
            "ok": affected == 1,
            "order_id": order_id,
            "status": CANCEL_STATUS,
            "action": "order_cancelled",
        }

    return {
        "ok": False,
        "error": f"Order {order_id} is in status '{current}' and cannot be cancelled",
    }


@tool("CancelOrderTool")
def cancel_order_tool(order_id: int) -> dict[str, Any]:
    """Cancel an order, or undo a previously requested refund.

    USE THIS WHEN the user says: "cancel it", "cancel order N",
    "cancel my order", "cancel the refund", "undo the refund".

    Pronoun resolution: when the user says "it" or "that order",
    use the order_id stored in `tracked.last_order_id` from the system
    prompt — DO NOT ask "which order?".

    The tool figures out the right transition automatically:
      - status 'shipped' / 'in_transit'  → status becomes 'cancelled'
      - status 'refund_requested'        → reverts to 'delivered'
      - status 'delivered' / 'cancelled' → returns an error

    Args:
        order_id: the order number to act on (integer).
    """
    return cancel_order(order_id)
