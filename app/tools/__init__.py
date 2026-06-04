"""Tool registry for the customer service agent."""
from app.tools.cancel_order import cancel_order, cancel_order_tool
from app.tools.complaint_logger import complaint_logger_tool, log_complaint
from app.tools.customer_profile import customer_profile_tool, lookup_customer
from app.tools.memory_recall import memory_recall_tool
from app.tools.my_orders import list_orders, my_orders_tool
from app.tools.order_lookup import lookup_order, order_lookup_tool
from app.tools.refund import refund_tool, request_refund

ALL_TOOLS = [
    order_lookup_tool,
    my_orders_tool,
    customer_profile_tool,
    refund_tool,
    cancel_order_tool,
    complaint_logger_tool,
    memory_recall_tool,
]

__all__ = [
    "ALL_TOOLS",
    "order_lookup_tool",
    "my_orders_tool",
    "customer_profile_tool",
    "refund_tool",
    "cancel_order_tool",
    "complaint_logger_tool",
    "memory_recall_tool",
    "lookup_order",
    "list_orders",
    "lookup_customer",
    "request_refund",
    "cancel_order",
    "log_complaint",
]
