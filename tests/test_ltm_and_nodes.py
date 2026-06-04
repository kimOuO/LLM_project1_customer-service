"""Tests for LTM module + non-LLM nodes (memory_update, verifier, response, graph build)."""
from __future__ import annotations

import pytest
from langchain_core.messages import AIMessage, HumanMessage
from sqlalchemy.exc import OperationalError

from app.db.connection import execute, get_engine
from app.graph.nodes.memory_update import memory_update_node
from app.graph.nodes.response import response_node
from app.graph.nodes.verifier import verifier_node
from app.graph.state import initial_state
from app.graph.workflow import build_graph
from app.memory.long_term import load_summary, recall, write
from app.memory.markdown_store import (
    rebuild_customer_memory,
    render_customer_memory,
)
from app.tools import memory_recall_tool


@pytest.fixture(scope="session", autouse=True)
def _require_db():
    try:
        get_engine().connect().close()
    except OperationalError as e:
        pytest.skip(f"MySQL not reachable: {e}")


@pytest.fixture
def _cleanup_memory():
    yield
    execute(
        "DELETE FROM customer_memory WHERE customer_id = :cid AND `key` LIKE 'test_%'",
        {"cid": 1},
    )


# ---------- LTM ----------

def test_load_summary_returns_seeded_data():
    summary = load_summary(1)
    assert summary["customer_id"] == 1
    assert "prefers refunds over replacements" in summary["preferences"]
    assert "repeated late deliveries" in summary["issue_patterns"]
    assert summary["total_complaints"] >= 2


def test_load_summary_no_customer():
    assert load_summary(None) == {}


def test_recall_returns_memory_and_complaints():
    items = recall(1)
    assert any(it["type"] == "memory" for it in items)
    assert any(it["type"] == "complaint" for it in items)


def test_recall_filters_by_query():
    items = recall(1, "refund")
    assert items, "expected at least one item matching 'refund'"
    assert all("refund" in str(it).lower() for it in items)


def test_write_inserts_memory(_cleanup_memory):
    new_id = write(1, "test_key", "test_value")
    assert new_id > 0
    items = recall(1, "test_value")
    assert any(it["key"] == "test_key" for it in items if it["type"] == "memory")


# ---------- MemoryRecallTool ----------

def test_memory_recall_tool_with_config():
    result = memory_recall_tool.invoke(
        {"query": "refund"},
        config={"configurable": {"customer_id": 1}},
    )
    assert "items" in result
    assert result["items"]


def test_memory_recall_tool_missing_customer():
    result = memory_recall_tool.invoke({"query": ""}, config={"configurable": {}})
    assert "error" in result


# ---------- Verifier Node (test #11 behavior) ----------

def test_verifier_passes_when_no_errors():
    state = initial_state()
    state["tool_results"] = [{"tool": "OrderLookupTool", "args": {}, "result": {"order_id": 1001, "status": "shipped"}}]
    out = verifier_node(state, config={"configurable": {}})
    assert out["verifier_status"] == "ok"


def test_verifier_rejects_on_tool_error():
    """Test #11 — Refund order 0000 should be rejected."""
    state = initial_state()
    state["tool_results"] = [
        {"tool": "RefundTool", "args": {"order_id": 0}, "result": {"ok": False, "error": "Order 0 not found"}},
    ]
    out = verifier_node(state, config={"configurable": {}})
    assert out["verifier_status"] == "rejected"
    assert "Order 0 not found" in out["verifier_reason"]


def test_verifier_rejects_on_error_key():
    state = initial_state()
    state["tool_results"] = [
        {"tool": "OrderLookupTool", "args": {}, "result": {"error": "Order 9999 not found"}},
    ]
    out = verifier_node(state, config={"configurable": {}})
    assert out["verifier_status"] == "rejected"


# ---------- Memory Update Node (test #7 tracked + #9 remember) ----------

def test_memory_update_tracks_last_order_id():
    state = initial_state()
    state["intent"] = "tracking"
    state["entities"] = {"order_id": 12345}
    out = memory_update_node(state, config={"configurable": {"customer_id": 1}})
    assert out["tracked"]["last_order_id"] == 12345
    assert out["tracked"]["last_intent"] == "tracking"


def test_memory_update_persists_remember_intent(_cleanup_memory):
    """Test #9 — 'Remember I prefer refunds' should write customer_memory."""
    state = initial_state()
    state["intent"] = "remember"
    state["entities"] = {"memory_key": "test_preference", "memory_value": "always refund first"}
    memory_update_node(state, config={"configurable": {"customer_id": 1}})

    items = recall(1, "always refund first")
    assert any(it["key"] == "test_preference" for it in items if it["type"] == "memory")


# ---------- Markdown mirror (test #8/#9 file representation) ----------

def test_render_customer_memory_includes_all_sections():
    md = render_customer_memory(1)
    assert "customer_id: 1" in md
    assert "Alice Chen" in md
    assert "## Preferences" in md
    assert "## Issue Patterns" in md
    assert "## Complaints" in md
    assert "## Notes" in md
    assert "prefers refunds over replacements" in md
    assert "repeated late deliveries" in md


def test_render_customer_memory_isolates_by_customer():
    """Each customer should have their own memory; #1 must not show #2's data."""
    md1 = render_customer_memory(1)
    md2 = render_customer_memory(2)
    assert "Alice Chen" in md1 and "Bob Wang" not in md1
    assert "Bob Wang" in md2 and "prefers refunds over replacements" not in md2


def test_rebuild_writes_file(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "app.memory.markdown_store.MEMORY_DIR", tmp_path
    )
    path = rebuild_customer_memory(1)
    assert path.exists()
    assert path.name == "customer_1.md"
    body = path.read_text(encoding="utf-8")
    assert "Alice Chen" in body


def test_intent_alias_normalization():
    """LLMs invent labels like 'preference_update'. They must collapse to canonical 'remember'."""
    from app.graph.nodes.planner import _normalize_intent
    assert _normalize_intent("preference_update") == "remember"
    assert _normalize_intent("save_preference") == "remember"
    assert _normalize_intent("track_order") == "tracking"
    assert _normalize_intent("view_profile") == "profile"
    assert _normalize_intent("cancel_refund") == "cancel"
    assert _normalize_intent("remember") == "remember"
    assert _normalize_intent("complain") == "complaint"
    assert _normalize_intent("totally_made_up") == "unknown"
    assert _normalize_intent("default") == "unknown"  # qwen2.5:3b sentinel


def test_intent_keyword_fallback():
    """When LLM returns garbage, keyword inference rescues the intent."""
    from app.graph.nodes.planner import _infer_intent_from_text
    assert _infer_intent_from_text("I want to complain about order 2222") == "complaint"
    assert _infer_intent_from_text("Refund order 5678") == "refund"
    assert _infer_intent_from_text("Cancel it") == "cancel"
    assert _infer_intent_from_text("Where is my order 12345?") == "tracking"
    assert _infer_intent_from_text("Show my profile") == "profile"
    assert _infer_intent_from_text("Remember I prefer refunds") == "remember"
    assert _infer_intent_from_text("My order is late again") == "personalize"
    assert _infer_intent_from_text("What issues have I had before?") == "history"
    assert _infer_intent_from_text("hello there") == "unknown"


def test_memory_update_node_syncs_markdown(tmp_path, monkeypatch, _cleanup_memory):
    monkeypatch.setattr(
        "app.memory.markdown_store.MEMORY_DIR", tmp_path
    )
    state = initial_state()
    state["intent"] = "remember"
    state["entities"] = {"memory_key": "test_pref_md", "memory_value": "loves fast shipping"}
    memory_update_node(state, config={"configurable": {"customer_id": 1}})

    path = tmp_path / "customer_1.md"
    assert path.exists(), "memory_update_node should rebuild the markdown mirror"
    content = path.read_text(encoding="utf-8")
    assert "loves fast shipping" in content


# ---------- Response Node ----------

def test_response_propagates_last_ai_message():
    state = initial_state()
    state["messages"] = [
        HumanMessage(content="hi"),
        AIMessage(content="Hello! How can I help?"),
    ]
    state["verifier_status"] = "ok"
    out = response_node(state, config={"configurable": {}})
    assert out["final_response"] == "Hello! How can I help?"


def test_response_uses_verifier_reason_on_rejection():
    state = initial_state()
    state["verifier_status"] = "rejected"
    state["verifier_reason"] = "Order 0000 not found"
    out = response_node(state, config={"configurable": {}})
    assert out["final_response"] == "Order 0000 not found"
    assert out["messages"]


def test_response_does_not_leak_prior_turn_reply():
    """Regression: when the current turn produces no clean AIMessage, do NOT
    echo back a previous turn's reply. Reproduces the continuous-conversation bug."""
    state = initial_state()
    state["messages"] = [
        HumanMessage(content="check order 1001"),
        AIMessage(content="Order #1001 has been delivered."),  # previous turn
        HumanMessage(content="show my profile"),               # current turn
        # no AIMessage yet for the current turn
    ]
    state["verifier_status"] = "ok"
    out = response_node(state, config={"configurable": {}})
    assert "1001" not in out["final_response"]
    assert "rephrase" in out["final_response"].lower() or "Sorry" in out["final_response"]


def test_response_picks_current_turn_ai_message():
    state = initial_state()
    state["messages"] = [
        HumanMessage(content="check order 1001"),
        AIMessage(content="Order #1001 has been delivered."),
        HumanMessage(content="show my profile"),
        AIMessage(content="Your profile is: Alice Chen, alice@example.com."),
    ]
    state["verifier_status"] = "ok"
    out = response_node(state, config={"configurable": {}})
    assert "Alice" in out["final_response"]
    assert "1001" not in out["final_response"]


# ---------- Graph build smoke ----------

def test_graph_builds_and_has_expected_nodes():
    graph = build_graph()
    node_ids = set(graph.get_graph().nodes.keys())
    for n in ("planner", "tools", "memory_update", "verifier", "response"):
        assert n in node_ids
