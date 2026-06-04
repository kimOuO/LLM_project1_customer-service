"""MemoryRecallTool — deep query of customer's long-term memory + complaint history."""
from __future__ import annotations

from typing import Annotated, Any

from langchain_core.runnables import RunnableConfig
from langchain_core.tools import InjectedToolArg, tool

from app.memory.long_term import recall


@tool("MemoryRecallTool")
def memory_recall_tool(
    query: str = "",
    config: Annotated[RunnableConfig, InjectedToolArg] = None,  # type: ignore[assignment]
) -> dict[str, Any]:
    """Recall the current customer's saved preferences + complaint history.

    USE THIS WHEN the user asks about their own past: "what issues have I had",
    "what are my preferences", "did I complain about X before", "show my history".

    Args:
        query: optional substring to filter results (case-insensitive).
               Leave empty to return everything.
    """
    cfg = (config or {}).get("configurable", {})
    customer_id = cfg.get("customer_id")
    if not customer_id:
        return {"error": "no customer_id in config"}
    return {"items": recall(int(customer_id), query)}
