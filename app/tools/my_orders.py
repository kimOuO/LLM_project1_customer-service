"""MyOrdersTool — list all orders for the current customer."""
from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any

from langchain_core.runnables import RunnableConfig
from langchain_core.tools import InjectedToolArg, tool

from app.db.connection import fetch_all


def _serialize(row: dict[str, Any]) -> dict[str, Any]:
    return {k: (v.isoformat() if isinstance(v, datetime) else v) for k, v in row.items()}


def list_orders(customer_id: int, status: str | None = None) -> list[dict[str, Any]]:
    """Return all orders for a customer, optionally filtered by status."""
    if status:
        rows = fetch_all(
            "SELECT order_id, customer_id, product_name, status, "
            "order_date, delivery_date FROM orders "
            "WHERE customer_id = :cid AND status = :status "
            "ORDER BY order_date DESC",
            {"cid": customer_id, "status": status},
        )
    else:
        rows = fetch_all(
            "SELECT order_id, customer_id, product_name, status, "
            "order_date, delivery_date FROM orders "
            "WHERE customer_id = :cid ORDER BY order_date DESC",
            {"cid": customer_id},
        )
    return [_serialize(r) for r in rows]


@tool("MyOrdersTool")
def my_orders_tool(
    status: str = "",
    config: Annotated[RunnableConfig, InjectedToolArg] = None,  # type: ignore[assignment]
) -> dict[str, Any]:
    """List ALL orders that belong to the current customer.

    USE THIS WHEN the user asks: "show my orders", "what have I ordered",
    "list my orders", "do I have any in_transit orders", "all my orders",
    "what orders do I have". This is the right tool for any browse-my-orders
    request — do not call OrderLookupTool repeatedly.

    The customer_id is injected automatically from the system; never pass it.

    Args:
        status: optional filter — one of 'shipped', 'delivered', 'in_transit',
                'refund_requested', 'cancelled'. Leave empty (default) to
                return every order for the customer.
    """
    cfg = (config or {}).get("configurable", {})
    customer_id = cfg.get("customer_id")
    if not customer_id:
        return {"error": "no customer_id in config"}
    return {"orders": list_orders(int(customer_id), status or None)}
