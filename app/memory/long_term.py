"""Long-term memory: load summary at Planner entry + deep recall via tool."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from app.db.connection import execute_returning_id, fetch_all, fetch_one


def _iso(value: Any) -> Any:
    return value.isoformat() if isinstance(value, datetime) else value


def load_summary(customer_id: int | None) -> dict[str, Any]:
    """Compact LTM summary auto-loaded into AgentState.ltm_context at Planner entry."""
    if not customer_id:
        return {}

    rows = fetch_all(
        "SELECT `key`, value FROM customer_memory "
        "WHERE customer_id = :cid ORDER BY created_at DESC",
        {"cid": customer_id},
    )
    preferences = [r["value"] for r in rows if r["key"] == "preference"]
    issue_patterns = [r["value"] for r in rows if r["key"] == "issue_pattern"]
    other = [{"key": r["key"], "value": r["value"]} for r in rows
             if r["key"] not in {"preference", "issue_pattern"}]

    count = fetch_one(
        "SELECT COUNT(*) AS n FROM complaints WHERE customer_id = :cid",
        {"cid": customer_id},
    )

    return {
        "customer_id": customer_id,
        "preferences": preferences,
        "issue_patterns": issue_patterns,
        "other_memory": other,
        "total_complaints": int(count["n"]) if count else 0,
    }


def recall(customer_id: int | None, query: str = "") -> list[dict[str, Any]]:
    """Deep query of the customer's memory + complaint history (for MemoryRecallTool)."""
    if not customer_id:
        return []

    items: list[dict[str, Any]] = []

    for r in fetch_all(
        "SELECT `key`, value, created_at FROM customer_memory "
        "WHERE customer_id = :cid ORDER BY created_at DESC",
        {"cid": customer_id},
    ):
        items.append({
            "type": "memory",
            "key": r["key"],
            "value": r["value"],
            "created_at": _iso(r["created_at"]),
        })

    for r in fetch_all(
        "SELECT complaint_id, order_id, issue, status, created_at FROM complaints "
        "WHERE customer_id = :cid ORDER BY created_at DESC",
        {"cid": customer_id},
    ):
        items.append({
            "type": "complaint",
            "complaint_id": r["complaint_id"],
            "order_id": r["order_id"],
            "issue": r["issue"],
            "status": r["status"],
            "created_at": _iso(r["created_at"]),
        })

    if query:
        q = query.lower()
        items = [
            it for it in items
            if any(q in str(v).lower() for v in it.values() if v is not None)
        ]
    return items


def write(customer_id: int, key: str, value: str) -> int:
    """Insert a key/value into customer_memory; returns new row id."""
    return execute_returning_id(
        "INSERT INTO customer_memory (customer_id, `key`, value) "
        "VALUES (:cid, :k, :v)",
        {"cid": customer_id, "k": key, "v": value},
    )
