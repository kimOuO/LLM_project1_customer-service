"""LangGraph workflow assembly.

Topology (per the PDF figure, with a ReAct loop on the tool edge):

    START → planner ─┬─ (tool_calls?) ──→ tools ──→ planner   (ReAct loop)
                     └─ (no tool_calls) ──→ memory_update ──→ verifier ──→ response → END
"""
from __future__ import annotations

from typing import Literal

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

from app.graph.nodes.memory_update import memory_update_node
from app.graph.nodes.planner import planner_node
from app.graph.nodes.response import response_node
from app.graph.nodes.tool_executor import tool_executor_node
from app.graph.nodes.verifier import verifier_node
from app.graph.state import AgentState

MAX_ITERATIONS = 8


def _route_after_planner(state: AgentState) -> Literal["tools", "memory_update"]:
    msgs = state.get("messages") or []
    last = msgs[-1] if msgs else None
    tool_calls = getattr(last, "tool_calls", None) or []
    if tool_calls and (state.get("iterations") or 0) < MAX_ITERATIONS:
        return "tools"
    return "memory_update"


def build_graph(checkpointer=None):
    graph = StateGraph(AgentState)
    graph.add_node("planner", planner_node)
    graph.add_node("tools", tool_executor_node)
    graph.add_node("memory_update", memory_update_node)
    graph.add_node("verifier", verifier_node)
    graph.add_node("response", response_node)

    graph.add_edge(START, "planner")
    graph.add_conditional_edges(
        "planner",
        _route_after_planner,
        {"tools": "tools", "memory_update": "memory_update"},
    )
    graph.add_edge("tools", "planner")
    graph.add_edge("memory_update", "verifier")
    graph.add_edge("verifier", "response")
    graph.add_edge("response", END)

    return graph.compile(checkpointer=checkpointer or MemorySaver())
