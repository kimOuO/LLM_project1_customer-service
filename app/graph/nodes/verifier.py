"""Verifier Node — flags tool failures so Response can surface them as a rejection."""
from __future__ import annotations

from typing import Any

from langchain_core.runnables import RunnableConfig

from app.graph.state import AgentState


def verifier_node(state: AgentState, config: RunnableConfig) -> dict[str, Any]:
    errors: list[str] = []

    for tr in state.get("tool_results") or []:
        result = tr.get("result")
        if not isinstance(result, dict):
            continue
        if "error" in result:
            errors.append(f"{tr['tool']}: {result['error']}")
        elif result.get("ok") is False:
            errors.append(f"{tr['tool']}: {result.get('error', 'failed')}")

    if errors:
        return {
            "verifier_status": "rejected",
            "verifier_reason": "Cannot complete the request — " + "; ".join(errors),
        }

    return {"verifier_status": "ok", "verifier_reason": None}
