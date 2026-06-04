"""Planner Node — extracts intent/entities, loads LTM summary, plans tool calls."""
from __future__ import annotations

import json
import logging
from typing import Any, Literal

log = logging.getLogger("cs-agent.planner")

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.runnables import RunnableConfig
from pydantic import BaseModel, Field

from app.graph.state import AgentState
from app.llm.factory import get_llm
from app.memory.long_term import load_summary
from app.tools import ALL_TOOLS

# Canonical intent labels. Any new value MUST go here AND in the prompt below.
Intent = Literal[
    "refund",
    "cancel",
    "tracking",
    "complaint",
    "profile",
    "history",
    "remember",
    "personalize",
    "unknown",
]

_CANONICAL_INTENTS: set[str] = {
    "refund", "cancel", "tracking", "complaint",
    "profile", "history", "remember", "personalize", "unknown",
}

# Heuristic aliases the LLM tends to invent → mapped back to canonical labels.
# Falls back to "unknown" if no alias matches.
_INTENT_ALIASES = {
    # tracking
    "track_order": "tracking",
    "check_order_status": "tracking",
    "order_status": "tracking",
    "track": "tracking",
    "where_is_order": "tracking",
    # profile
    "view_profile": "profile",
    "show_profile": "profile",
    "my_profile": "profile",
    "get_profile": "profile",
    # refund
    "refund_order": "refund",
    "request_refund": "refund",
    "refund_request": "refund",
    # cancel
    "cancel_order": "cancel",
    "cancel_refund": "cancel",
    "order_cancel": "cancel",
    # remember
    "save_preference": "remember",
    "preference_update": "remember",
    "set_preference": "remember",
    "update_preference": "remember",
    "store_memory": "remember",
    "save_memory": "remember",
    "note_preference": "remember",
    # complaint
    "complain": "complaint",
    "report_issue": "complaint",
    "log_complaint": "complaint",
    "file_complaint": "complaint",
    "submit_complaint": "complaint",
    "issue_report": "complaint",
    # history
    "show_history": "history",
    "view_history": "history",
    "past_issues": "history",
    "issue_history": "history",
}


def _normalize_intent(raw: Any) -> Intent:
    if not raw:
        return "unknown"
    raw = str(raw).strip().lower().replace(" ", "_").replace("-", "_")
    if raw in _CANONICAL_INTENTS:
        return raw  # type: ignore[return-value]
    return _INTENT_ALIASES.get(raw, "unknown")  # type: ignore[return-value]


# Keyword-based fallback for when the LLM returns garbage like "default"
# (qwen2.5:3b sometimes does this with `with_structured_output`).
# Order matters — more specific patterns first.
_INTENT_KEYWORDS: list[tuple[Intent, tuple[str, ...]]] = [
    # Order matters: more specific phrasings first so "I prefer refunds"
    # is caught as 'remember' before the bare-keyword 'refund' rule fires.
    ("remember",    ("remember", "i prefer", "please note", "save my",
                     "note that", "save this", "from now on")),
    ("history",     ("issues have i had", "past issues", "previous order",
                     "complained before", "what have i", "issue history")),
    ("complaint",   ("complain", "complaint", "report issue", "report an issue",
                     "unhappy", "issue with order", "problem with order", "broken")),
    ("personalize", ("again", "as usual", "still happening", "same problem")),
    ("cancel",      ("cancel",)),
    ("refund",      ("refund",)),
    ("tracking",    ("where is", "status of", "track", "shipping", "delivery status",
                     "where's my", "where's order")),
    ("profile",     ("my profile", "my account", "my email", "my info", "who am i")),
]


def _infer_intent_from_text(text: str) -> Intent:
    """Last-resort keyword classifier when the LLM gives an unrecognised intent."""
    t = (text or "").lower()
    for intent, keywords in _INTENT_KEYWORDS:
        if any(k in t for k in keywords):
            return intent
    return "unknown"


class PlannerExtraction(BaseModel):
    """Structured extraction of the user's latest request."""

    intent: str = Field(
        description=(
            "MUST be exactly one of: refund, cancel, tracking, complaint, "
            "profile, history, remember, personalize, unknown. "
            "Do NOT invent new labels."
        )
    )
    entities: dict[str, Any] = Field(
        default_factory=dict,
        description=(
            "Extracted entities. Possible keys: order_id (int), product (str), "
            "date (str), memory_key (str), memory_value (str). "
            "For intent='remember', you MUST set memory_key (e.g. 'preference', "
            "'issue_pattern', 'address_note', or 'note') and memory_value "
            "(the actual content to remember)."
        ),
    )


SYSTEM_TEMPLATE = """You are an intelligent customer service agent for an e-commerce platform.

The current customer's id (for tools that need it) is: {customer_id}.
You MUST pass this customer_id explicitly when a tool requires it.

Long-term memory snapshot for this customer:
{ltm_context}

Entities carried from prior turns (use for pronoun resolution like "it" or "that order"):
{tracked}

# Tool playbook (match user phrasing to the right tool call)

| User says                                        | Tool to call                                                       |
|--------------------------------------------------|--------------------------------------------------------------------|
| "Where is order N" / "status of order N"         | OrderLookupTool(order_id=N)                                        |
| "Show my orders" / "list my orders" / "what have I ordered" | MyOrdersTool() — for browsing ALL of the user's orders   |
| "Show my profile" / "who am I"                   | CustomerProfileTool(customer_id={customer_id})                      |
| "Refund order N"                                 | RefundTool(order_id=N)  (optional OrderLookupTool first if "if delivered" / conditional) |
| "Cancel it" / "Cancel order N" / "Cancel refund" | CancelOrderTool(order_id=N or tracked.last_order_id)               |
| "I want to complain about order N" / "complaint" | ComplaintLoggerTool(customer_id={customer_id}, order_id=N, issue=<user's full message>) |
| "What issues have I had" / "my history"          | MemoryRecallTool()                                                 |
| "Remember X" / "I prefer X"                      | DO NOT call a tool. Reply with a short confirmation. The system persists it. |
| "<x> happened again" / "as usual"                | Reference ltm_context.issue_patterns in your reply (no tool needed unless lookup required) |

# Hard rules

1. **Always extract `order_id` as an integer** from any "order N", "#N", or "order number N" phrasing.
2. **Do NOT ask for clarification** if you already have enough info — call the tool. For ComplaintLoggerTool, use the user's full message as the `issue` text rather than asking what's wrong.
3. **Pronouns ("it", "that order", "this")** must resolve from `tracked.last_order_id`. Never ask "which order?" when tracked has one.
4. After tools run, respond directly to the user — do NOT call extra tools unless required.
5. NEVER invent fields like delivery dates or statuses not present in tool results.
"""


def _is_new_turn(state: AgentState) -> bool:
    msgs = state.get("messages") or []
    if not msgs:
        return False
    return isinstance(msgs[-1], HumanMessage)


def planner_node(state: AgentState, config: RunnableConfig) -> dict[str, Any]:
    customer_id = (config.get("configurable") or {}).get("customer_id")
    llm = get_llm()
    updates: dict[str, Any] = {}

    new_turn = _is_new_turn(state)

    if new_turn:
        ltm = load_summary(customer_id) if customer_id else {}
        updates["ltm_context"] = ltm
        updates["tool_results"] = []
        updates["verifier_status"] = None
        updates["verifier_reason"] = None
        updates["final_response"] = None

        try:
            extractor = llm.with_structured_output(PlannerExtraction)
            user_text = state["messages"][-1].content
            tracked_hint = state.get("tracked") or {}
            extraction = extractor.invoke([
                SystemMessage(content=(
                    "Classify the user's latest message into EXACTLY ONE of these intents "
                    "(do NOT invent new labels):\n"
                    "  - refund      : wants to start a refund\n"
                    "  - cancel      : wants to cancel an order or cancel a pending refund\n"
                    "  - tracking    : asking about an order's status/location\n"
                    "  - complaint   : reporting an issue with an order\n"
                    "  - profile     : asking about their own profile\n"
                    "  - history     : asking what issues/orders they've had before\n"
                    "  - remember    : telling the agent to save a preference "
                    "(any phrasing like 'remember', 'note that', 'save', 'I prefer X')\n"
                    "  - personalize : a comment that should reference prior memory "
                    "('again', 'as usual', 'still')\n"
                    "  - unknown     : none of the above\n\n"
                    "Entity extraction rules (CRITICAL — fill the ONLY these keys, "
                    "use integers for numeric ids):\n"
                    "  - order_id (int): from 'order N', '#N', 'order number N'. "
                    "Example: 'complain about order 2222' → order_id: 2222\n"
                    "  - product (str): product name if mentioned\n"
                    "  - date (str): if mentioned\n"
                    "  - memory_key + memory_value (str): ONLY for intent='remember'. "
                    "Pick memory_key from {'preference', 'issue_pattern', 'note'}.\n"
                    "DO NOT invent new entity keys. Never store an order id under "
                    "'preference' or any non-canonical key.\n\n"
                    f"Tracked entities from prior turns: "
                    f"{json.dumps(tracked_hint, ensure_ascii=False)}"
                )),
                HumanMessage(content=str(user_text)),
            ])
            raw_intent = extraction.intent
            normalized = _normalize_intent(raw_intent)
            if normalized == "unknown":
                # Small models (e.g. qwen2.5:3b) sometimes return literal
                # "default" or other placeholders instead of picking from the
                # enum. Fall back to keyword inference from the raw text so
                # the LTM/memory paths still get the right signal.
                fallback = _infer_intent_from_text(str(state["messages"][-1].content))
                if fallback != "unknown":
                    log.info(
                        "intent fallback: LLM='%s' → keyword='%s'", raw_intent, fallback
                    )
                    normalized = fallback
                elif raw_intent:
                    log.warning(
                        "intent unrecognised: raw='%s', text='%s'",
                        raw_intent, state["messages"][-1].content,
                    )
            updates["intent"] = normalized
            updates["entities"] = extraction.entities or {}
        except Exception as e:
            updates["intent"] = "unknown"
            updates["entities"] = {"extraction_error": str(e)}
    else:
        ltm = state.get("ltm_context") or {}

    sys_msg = SystemMessage(content=SYSTEM_TEMPLATE.format(
        customer_id=customer_id,
        ltm_context=json.dumps(ltm, ensure_ascii=False, default=str),
        tracked=json.dumps(state.get("tracked") or {}, ensure_ascii=False),
    ))

    tool_llm = llm.bind_tools(ALL_TOOLS)
    ai_msg = tool_llm.invoke([sys_msg] + list(state.get("messages") or []))

    updates["messages"] = [ai_msg]
    # iterations is per-turn; reset to 1 on a new user message, otherwise increment.
    # (Bug fix: prior code carried iterations across turns and tripped MAX_ITERATIONS on turn 2.)
    prev_iter = 0 if new_turn else (state.get("iterations") or 0)
    updates["iterations"] = prev_iter + 1
    return updates
