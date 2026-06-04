"""AgentState — the single TypedDict that flows through the LangGraph workflow."""
from __future__ import annotations

from typing import Annotated, Any, TypedDict

from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages


class AgentState(TypedDict, total=False):
    # Conversation (STM, persisted by the checkpointer)
    messages: Annotated[list[BaseMessage], add_messages]

    # Planner output (overwritten each turn)
    intent: str | None
    entities: dict[str, Any]

    # Cross-turn entity tracking (for "Cancel it" reference resolution)
    tracked: dict[str, Any]

    # LTM summary auto-loaded at Planner entry
    ltm_context: dict[str, Any]

    # ReAct loop accumulation (reset each new user turn)
    tool_results: list[dict[str, Any]]
    iterations: int

    # Verifier
    verifier_status: str | None       # "ok" | "rejected"
    verifier_reason: str | None

    # Final user-facing output
    final_response: str | None


def initial_state() -> AgentState:
    return {
        "messages": [],
        "intent": None,
        "entities": {},
        "tracked": {},
        "ltm_context": {},
        "tool_results": [],
        "iterations": 0,
        "verifier_status": None,
        "verifier_reason": None,
        "final_response": None,
    }
