"""Smoke tests for tests #2–#5 of the scoring checklist.

Requires the MySQL container to be running and seeded
(see sql/01_schema.sql and sql/02_seed.sql).

Run from inside the app container:
    docker compose exec app pytest -v tests/test_smoke.py
"""
from __future__ import annotations

import pytest
from sqlalchemy.exc import OperationalError

from app.db.connection import execute, fetch_one, get_engine
from app.tools import (
    cancel_order_tool,
    complaint_logger_tool,
    customer_profile_tool,
    my_orders_tool,
    order_lookup_tool,
    refund_tool,
)


@pytest.fixture(scope="session", autouse=True)
def _require_db():
    try:
        get_engine().connect().close()
    except OperationalError as e:
        pytest.skip(f"MySQL not reachable: {e}")


@pytest.fixture(autouse=True)
def _reset_refundable_order():
    """Reset order 1001 to 'shipped' before AND after each test.

    Before: makes tests robust against dirty state left by prior live /chat
    sessions (e.g. a refund on 1001 from a scenario run).
    After: protects the next test in the run.
    """
    execute(
        "UPDATE orders SET status = 'shipped' WHERE order_id = :oid",
        {"oid": 1001},
    )
    yield
    execute(
        "UPDATE orders SET status = 'shipped' WHERE order_id = :oid",
        {"oid": 1001},
    )


@pytest.fixture
def _cleanup_complaints():
    """Delete any complaint rows inserted during the test (by id > pre-test max)."""
    pre = fetch_one("SELECT COALESCE(MAX(complaint_id), 0) AS m FROM complaints")
    pre_max = (pre or {}).get("m") or 0
    yield
    execute(
        "DELETE FROM complaints WHERE complaint_id > :pmax",
        {"pmax": pre_max},
    )


def test_order_lookup_returns_seeded_order():
    """Test #2 — OrderLookupTool: Check status of order 1001."""
    result = order_lookup_tool.invoke({"order_id": 1001})
    assert "error" not in result
    assert result["order_id"] == 1001
    assert result["product_name"] == "Wireless Mouse"
    assert result["status"] == "shipped"


def test_order_lookup_missing_order():
    result = order_lookup_tool.invoke({"order_id": 99999})
    assert result == {"error": "Order 99999 not found"}


def test_customer_profile_returns_seeded_customer():
    """Test #3 — CustomerProfileTool: Show my profile."""
    result = customer_profile_tool.invoke({"customer_id": 1})
    assert "error" not in result
    assert result["customer_id"] == 1
    assert result["name"] == "Alice Chen"
    assert result["email"] == "alice@example.com"


def test_customer_profile_missing_customer():
    result = customer_profile_tool.invoke({"customer_id": 99999})
    assert result == {"error": "Customer 99999 not found"}


def test_refund_updates_status():
    """Test #4 — RefundTool: Refund order 5678."""
    result = refund_tool.invoke({"order_id": 1001})
    assert result["ok"] is True
    assert result["status"] == "refund_requested"

    follow_up = order_lookup_tool.invoke({"order_id": 1001})
    assert follow_up["status"] == "refund_requested"


def test_refund_rejects_missing_order():
    result = refund_tool.invoke({"order_id": 99999})
    assert result["ok"] is False
    assert "not found" in result["error"]


def test_complaint_logger_inserts_record(_cleanup_complaints):
    """Test #5 — ComplaintLoggerTool: Complain about order 2222."""
    result = complaint_logger_tool.invoke(
        {
            "customer_id": 2,
            "order_id": 2222,
            "issue": "Keyboard keys are sticking",
        }
    )
    assert result["ok"] is True
    assert result["status"] == "open"
    assert isinstance(result["complaint_id"], int)
    assert result["complaint_id"] > 0


def test_complaint_logger_rejects_blank_issue(_cleanup_complaints):
    result = complaint_logger_tool.invoke(
        {"customer_id": 2, "order_id": 2222, "issue": "   "}
    )
    assert result["ok"] is False


def test_complaint_logger_rejects_unknown_customer(_cleanup_complaints):
    result = complaint_logger_tool.invoke(
        {"customer_id": 99999, "issue": "ghost user"}
    )
    assert result["ok"] is False


# ---------- CancelOrderTool ----------

@pytest.fixture
def _restore_order_7890():
    yield
    execute(
        "UPDATE orders SET status = 'delivered' WHERE order_id = :oid",
        {"oid": 7890},
    )


def test_cancel_active_order_sets_status_cancelled(_restore_order_7890):
    """Cancel an in_transit / shipped order."""
    execute("UPDATE orders SET status = 'shipped' WHERE order_id = :oid", {"oid": 7890})
    result = cancel_order_tool.invoke({"order_id": 7890})
    assert result["ok"] is True
    assert result["status"] == "cancelled"
    assert result["action"] == "order_cancelled"


def test_cancel_reverts_refund_request(_restore_order_7890):
    """If status is refund_requested, 'cancel it' undoes the refund."""
    execute(
        "UPDATE orders SET status = 'refund_requested' WHERE order_id = :oid",
        {"oid": 7890},
    )
    result = cancel_order_tool.invoke({"order_id": 7890})
    assert result["ok"] is True
    assert result["status"] == "delivered"
    assert result["action"] == "refund_cancelled"


def test_cancel_rejects_delivered_order(_restore_order_7890):
    execute("UPDATE orders SET status = 'delivered' WHERE order_id = :oid", {"oid": 7890})
    result = cancel_order_tool.invoke({"order_id": 7890})
    assert result["ok"] is False
    assert "cannot be cancelled" in result["error"]


def test_cancel_rejects_unknown_order():
    result = cancel_order_tool.invoke({"order_id": 99999})
    assert result["ok"] is False
    assert "not found" in result["error"]


# ---------- MyOrdersTool ----------

def test_my_orders_returns_all_for_alice():
    """Customer 1 (Alice) has 3 seeded orders: 1001, 5678, 12345."""
    result = my_orders_tool.invoke(
        {"status": ""},
        config={"configurable": {"customer_id": 1}},
    )
    assert "orders" in result
    ids = {o["order_id"] for o in result["orders"]}
    assert ids == {1001, 5678, 12345}


def test_my_orders_isolated_by_customer():
    """Bob (customer 2) must not see Alice's orders."""
    result = my_orders_tool.invoke(
        {"status": ""},
        config={"configurable": {"customer_id": 2}},
    )
    ids = {o["order_id"] for o in result["orders"]}
    assert ids == {2222}
    assert 1001 not in ids and 12345 not in ids


def test_my_orders_filters_by_status():
    result = my_orders_tool.invoke(
        {"status": "in_transit"},
        config={"configurable": {"customer_id": 1}},
    )
    ids = {o["order_id"] for o in result["orders"]}
    assert ids == {12345}


def test_my_orders_requires_customer_id():
    result = my_orders_tool.invoke({"status": ""}, config={"configurable": {}})
    assert "error" in result


def test_my_orders_empty_for_unknown_customer():
    result = my_orders_tool.invoke(
        {"status": ""},
        config={"configurable": {"customer_id": 99999}},
    )
    assert result == {"orders": []}
