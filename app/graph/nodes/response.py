"""Response Node — finalizes the user-facing message.

If Verifier rejected, we overwrite with the rejection reason (per design choice #2:
no retry, fail fast with a clear explanation). Otherwise the last AIMessage from
Planner is already the natural-language reply and we just surface its content.
"""
from __future__ import annotations

from typing import Any

from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.runnables import RunnableConfig

from app.graph.state import AgentState


def _messages_for_current_turn(msgs: list) -> list:
    """Return only messages produced after the most recent HumanMessage.

    Without this scoping, response_node would echo a prior turn's final
    AIMessage when the current turn fails to produce a fresh one.
    """
    for i in range(len(msgs) - 1, -1, -1):
        if isinstance(msgs[i], HumanMessage):
            return msgs[i + 1:]
    return list(msgs)


def response_node(state: AgentState, config: RunnableConfig) -> dict[str, Any]:
    if state.get("verifier_status") == "rejected":
        reason = state.get("verifier_reason") or "Request could not be completed."
        return {
            "final_response": reason,
            "messages": [AIMessage(content=reason)],
        }

    current = _messages_for_current_turn(state.get("messages") or [])
    last_ai = next(
        (m for m in reversed(current)
         if isinstance(m, AIMessage) and not getattr(m, "tool_calls", None)),
        None,
    )
    text = (last_ai.content if last_ai else "") or ""
    if isinstance(text, list):  # some providers return content blocks
        text = " ".join(
            block.get("text", "") if isinstance(block, dict) else str(block)
            for block in text
        ).strip()
    if not text:
        text = "Sorry, I couldn't generate a response for that. Could you rephrase?"
    return {"final_response": text}
