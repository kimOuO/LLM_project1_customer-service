"""ComplaintLoggerTool — insert a complaint record."""
from __future__ import annotations

from typing import Any

from langchain_core.tools import tool

from app.db.connection import execute_returning_id, fetch_one


def log_complaint(
    customer_id: int,
    order_id: int | None,
    issue: str,
    status: str = "open",
) -> dict[str, Any]:
    if not issue or not issue.strip():
        return {"ok": False, "error": "issue text is required"}

    customer = fetch_one(
        "SELECT customer_id FROM customers WHERE customer_id = :cid",
        {"cid": customer_id},
    )
    if not customer:
        return {"ok": False, "error": f"Customer {customer_id} not found"}

    if order_id is not None:
        order = fetch_one(
            "SELECT order_id FROM orders WHERE order_id = :oid",
            {"oid": order_id},
        )
        if not order:
            return {"ok": False, "error": f"Order {order_id} not found"}

    new_id = execute_returning_id(
        "INSERT INTO complaints (customer_id, order_id, issue, status) "
        "VALUES (:customer_id, :order_id, :issue, :status)",
        {
            "customer_id": customer_id,
            "order_id": order_id,
            "issue": issue.strip(),
            "status": status,
        },
    )
    return {"ok": True, "complaint_id": new_id, "status": status}


@tool("ComplaintLoggerTool")
def complaint_logger_tool(
    customer_id: int,
    issue: str,
    order_id: int | None = None,
) -> dict[str, Any]:
    """Record a customer complaint in the database.

    USE THIS WHEN the user says any of: "I want to complain", "I have a complaint",
    "I want to report an issue", "this is broken", "I'm unhappy with order N",
    "complaint about order N". Call it immediately — do NOT ask the user for more
    details first. Use the user's full message text as `issue`.

    Args:
        customer_id: required, take from the system prompt.
        issue:       the user's full complaint text (their original message is fine).
        order_id:    the order number the complaint is about, if mentioned.
    """
    return log_complaint(customer_id=customer_id, order_id=order_id, issue=issue)
