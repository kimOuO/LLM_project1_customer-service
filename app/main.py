"""CLI entry point — interactive customer service chat."""
from __future__ import annotations

import argparse

from langchain_core.messages import HumanMessage

from app.graph.workflow import build_graph


def run_chat(customer_id: int, thread_id: str) -> None:
    graph = build_graph()
    config = {"configurable": {"thread_id": thread_id, "customer_id": customer_id}}

    print(f"Customer Service Agent  [customer_id={customer_id}  thread_id={thread_id}]")
    print("Type your question. Ctrl+D / Ctrl+C to exit.\n")
    while True:
        try:
            text = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not text:
            continue

        result = graph.invoke({"messages": [HumanMessage(content=text)]}, config=config)
        intent = result.get("intent")
        entities = result.get("entities") or {}
        print(f"[intent={intent}  entities={entities}]")
        print(f"Agent: {result.get('final_response')}\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the customer service agent CLI")
    parser.add_argument("--customer-id", type=int, default=1)
    parser.add_argument("--thread-id", default="session-001")
    args = parser.parse_args()
    run_chat(customer_id=args.customer_id, thread_id=args.thread_id)


if __name__ == "__main__":
    main()
