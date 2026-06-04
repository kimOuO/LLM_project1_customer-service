"""Memory Update Node — persists LTM writes + refreshes cross-turn tracked entities."""
from __future__ import annotations

import logging
from typing import Any

from langchain_core.runnables import RunnableConfig

from app.graph.state import AgentState
from app.memory.long_term import write as ltm_write
from app.memory.markdown_store import rebuild_customer_memory

log = logging.getLogger("cs-agent.memory_update")


def memory_update_node(state: AgentState, config: RunnableConfig) -> dict[str, Any]:
    customer_id = (config.get("configurable") or {}).get("customer_id")
    entities = state.get("entities") or {}
    intent = state.get("intent")

    tracked = dict(state.get("tracked") or {})
    order_id = entities.get("order_id")
    if order_id is not None:
        tracked["last_order_id"] = order_id
    if intent:
        tracked["last_intent"] = intent

    # tool_results often hold complaint_ids — surface for next turn
    for tr in state.get("tool_results") or []:
        if tr.get("tool") == "ComplaintLoggerTool":
            cid = (tr.get("result") or {}).get("complaint_id")
            if cid:
                tracked["last_complaint_id"] = cid

    updates: dict[str, Any] = {"tracked": tracked}

    if intent == "remember" and customer_id:
        key = entities.get("memory_key") or "note"
        value = entities.get("memory_value")
        if value:
            try:
                ltm_write(int(customer_id), str(key), str(value))
            except Exception as e:
                updates["verifier_reason"] = f"Memory write failed: {e}"

    # Sync this customer's memory.md mirror at the end of every turn.
    # MySQL is the source of truth; the markdown file is a human-readable
    # snapshot so #8/#9 can be graded by inspecting `data/memory/`.
    if customer_id:
        try:
            rebuild_customer_memory(int(customer_id))
        except Exception as e:
            log.warning("markdown memory sync failed for customer %s: %s", customer_id, e)

    return updates
