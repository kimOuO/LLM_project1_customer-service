"""CustomerProfileTool — retrieve customer profile by customer_id."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from langchain_core.tools import tool

from app.db.connection import fetch_one


def _serialize(row: dict[str, Any]) -> dict[str, Any]:
    return {k: (v.isoformat() if isinstance(v, datetime) else v) for k, v in row.items()}


def lookup_customer(customer_id: int) -> dict[str, Any]:
    row = fetch_one(
        "SELECT customer_id, name, email, created_at FROM customers "
        "WHERE customer_id = :customer_id",
        {"customer_id": customer_id},
    )
    if not row:
        return {"error": f"Customer {customer_id} not found"}
    return _serialize(row)


@tool("CustomerProfileTool")
def customer_profile_tool(customer_id: int) -> dict[str, Any]:
    """Retrieve the current customer's profile (name, email, account creation date).

    USE THIS WHEN the user asks about themselves: "show my profile",
    "what's my email", "who am I", "my account info". Always pass the
    customer_id from the system prompt — never ask the user for it.

    Args:
        customer_id: the current customer's id (taken from system prompt).
    """
    return lookup_customer(customer_id)
