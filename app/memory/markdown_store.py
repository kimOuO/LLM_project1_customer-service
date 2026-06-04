"""Markdown export for per-customer long-term memory.

The MySQL `customer_memory` + `complaints` tables remain the source of truth.
After every turn the agent rebuilds `data/memory/customer_<id>.md` from MySQL,
so each customer has their own human-readable LTM file on disk. This satisfies
the spec test cases #8 ("Retrieve from memory.md") and #9 ("Update Markdown").
"""
from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.db.connection import fetch_all, fetch_one

MEMORY_DIR = Path(os.getenv("MEMORY_DIR", "/app/data/memory"))


def _yaml_frontmatter(data: dict[str, Any]) -> str:
    lines = ["---"]
    for k, v in data.items():
        lines.append(f"{k}: {v}")
    lines.append("---")
    return "\n".join(lines)


def _fmt_date(value: Any) -> str:
    if isinstance(value, datetime):
        return value.date().isoformat()
    return str(value) if value else ""


def render_customer_memory(customer_id: int) -> str:
    """Build the markdown content for one customer's memory file."""
    customer = fetch_one(
        "SELECT customer_id, name, email FROM customers WHERE customer_id = :cid",
        {"cid": customer_id},
    ) or {"customer_id": customer_id, "name": "Unknown", "email": ""}

    memory_rows = fetch_all(
        "SELECT `key`, value, created_at FROM customer_memory "
        "WHERE customer_id = :cid ORDER BY created_at DESC",
        {"cid": customer_id},
    )
    complaints = fetch_all(
        "SELECT complaint_id, order_id, issue, status, created_at FROM complaints "
        "WHERE customer_id = :cid ORDER BY created_at DESC",
        {"cid": customer_id},
    )

    preferences = [r for r in memory_rows if r["key"] == "preference"]
    issue_patterns = [r for r in memory_rows if r["key"] == "issue_pattern"]
    notes = [r for r in memory_rows if r["key"] not in {"preference", "issue_pattern"}]

    fm = _yaml_frontmatter({
        "customer_id": customer["customer_id"],
        "name": customer.get("name") or "Unknown",
        "email": customer.get("email") or "",
        "preference_count": len(preferences),
        "complaint_count": len(complaints),
        "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    })

    lines: list[str] = [fm, "", f"# Memory for {customer.get('name')} (#{customer_id})", ""]

    lines.append("## Preferences")
    if preferences:
        for r in preferences:
            lines.append(f"- {r['value']}  *(recorded {_fmt_date(r['created_at'])})*")
    else:
        lines.append("- _(none recorded)_")
    lines.append("")

    lines.append("## Issue Patterns")
    if issue_patterns:
        for r in issue_patterns:
            lines.append(f"- {r['value']}")
    else:
        lines.append("- _(none recorded)_")
    lines.append("")

    lines.append(f"## Complaints ({len(complaints)})")
    if complaints:
        for r in complaints:
            target = f"order {r['order_id']}" if r["order_id"] else "general"
            lines.append(
                f"- {_fmt_date(r['created_at'])} — {r['issue']} ({target}) "
                f"[{r['status']}]"
            )
    else:
        lines.append("- _(none recorded)_")
    lines.append("")

    lines.append("## Notes")
    if notes:
        for r in notes:
            lines.append(f"- **{r['key']}**: {r['value']}  *(at {_fmt_date(r['created_at'])})*")
    else:
        lines.append("- _(no freeform notes yet)_")
    lines.append("")

    return "\n".join(lines)


def rebuild_customer_memory(customer_id: int) -> Path:
    """Re-render this customer's memory.md. Returns the path written."""
    MEMORY_DIR.mkdir(parents=True, exist_ok=True)
    path = MEMORY_DIR / f"customer_{customer_id}.md"
    path.write_text(render_customer_memory(customer_id), encoding="utf-8")
    return path
