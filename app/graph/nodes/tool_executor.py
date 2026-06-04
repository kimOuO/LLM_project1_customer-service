"""Tool Executor Node — runs tool_calls and records results into state.tool_results."""
from __future__ import annotations

import json
from typing import Any

from langchain_core.messages import ToolMessage
from langchain_core.runnables import RunnableConfig

from app.graph.state import AgentState
from app.tools import ALL_TOOLS

_TOOLS_BY_NAME = {t.name: t for t in ALL_TOOLS}


def tool_executor_node(state: AgentState, config: RunnableConfig) -> dict[str, Any]:
    msgs = state.get("messages") or []
    if not msgs:
        return {}
    last_msg = msgs[-1]
    tool_calls = getattr(last_msg, "tool_calls", None) or []

    tool_msgs: list[ToolMessage] = []
    new_results: list[dict[str, Any]] = []

    for tc in tool_calls:
        name = tc.get("name")
        args = tc.get("args") or {}
        call_id = tc.get("id")
        tool = _TOOLS_BY_NAME.get(name)

        if tool is None:
            result: Any = {"error": f"Unknown tool: {name}"}
        else:
            try:
                result = tool.invoke(args, config=config)
            except Exception as e:
                result = {"error": f"{type(e).__name__}: {e}"}

        tool_msgs.append(ToolMessage(
            content=json.dumps(result, ensure_ascii=False, default=str),
            tool_call_id=call_id,
            name=name,
        ))
        new_results.append({"tool": name, "args": args, "result": result})

    return {
        "messages": tool_msgs,
        "tool_results": (state.get("tool_results") or []) + new_results,
    }
