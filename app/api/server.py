"""HTTP API wrapping the LangGraph agent — consumed by the Next.js frontend."""
from __future__ import annotations

import logging
import uuid
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from langchain_core.messages import HumanMessage
from pydantic import BaseModel, Field

from app.config import get_settings
from app.graph.workflow import build_graph
from app.llm.factory import available_providers

log = logging.getLogger("cs-agent.api")


class ChatRequest(BaseModel):
    message: str = Field(min_length=1)
    customer_id: int = 1
    thread_id: str | None = None


class ChatResponse(BaseModel):
    thread_id: str
    response: str
    intent: str | None
    entities: dict[str, Any]
    tool_results: list[dict[str, Any]]
    verifier_status: str | None
    iterations: int
    # Ordered per-node execution trace (planner reasoning, tool calls, verifier…)
    trace: list[dict[str, Any]] = Field(default_factory=list)


def _reasoning_of(msg: Any) -> str | None:
    """Pull qwen3 thinking text out of an AIMessage's additional_kwargs."""
    kwargs = getattr(msg, "additional_kwargs", {}) or {}
    text = kwargs.get("reasoning_content")
    return text.strip() if isinstance(text, str) and text.strip() else None


def create_app() -> FastAPI:
    app = FastAPI(title="Customer Service Agent API", version="0.1.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    graph = build_graph()

    @app.get("/health")
    def health() -> dict[str, Any]:
        s = get_settings()
        return {
            "status": "ok",
            "llm_provider": s.llm.provider,
            "llm_model": s.llm.model,
            "available_providers": available_providers(),
        }

    @app.post("/chat", response_model=ChatResponse)
    def chat(req: ChatRequest) -> ChatResponse:
        thread_id = req.thread_id or f"session-{uuid.uuid4().hex[:8]}"
        config = {
            "configurable": {"thread_id": thread_id, "customer_id": req.customer_id}
        }

        # Accumulated final-state fields + an ordered per-node trace built by
        # streaming the graph one node at a time (stream_mode="updates").
        acc: dict[str, Any] = {
            "intent": None, "entities": {}, "tool_results": [],
            "verifier_status": None, "final_response": "", "iterations": 0,
        }
        trace: list[dict[str, Any]] = []
        seen_results = 0  # how many tool_results we've already attributed to a step

        try:
            for chunk in graph.stream(
                {"messages": [HumanMessage(content=req.message)]},
                config=config,
                stream_mode="updates",
            ):
                for node, update in chunk.items():
                    update = update or {}
                    for k in acc:
                        if update.get(k) is not None:
                            acc[k] = update[k]

                    step: dict[str, Any] = {"step": len(trace) + 1, "node": node}

                    if node == "planner":
                        if update.get("intent") is not None:
                            step["intent"] = update.get("intent")
                        if update.get("entities"):
                            step["entities"] = update.get("entities")
                        for m in update.get("messages") or []:
                            r = _reasoning_of(m)
                            if r:
                                step["reasoning"] = r
                            calls = getattr(m, "tool_calls", None) or []
                            if calls:
                                step["tool_calls"] = [
                                    {"name": c.get("name"), "args": c.get("args") or {}}
                                    for c in calls
                                ]
                    elif node == "tools":
                        full = update.get("tool_results") or []
                        step["tool_results"] = full[seen_results:]
                        seen_results = len(full)
                    elif node == "memory_update":
                        step["tracked"] = update.get("tracked") or {}
                    elif node == "verifier":
                        step["verifier_status"] = update.get("verifier_status")
                        step["verifier_reason"] = update.get("verifier_reason")

                    trace.append(step)
        except Exception as e:
            log.exception("graph invocation failed")
            raise HTTPException(status_code=500, detail=f"{type(e).__name__}: {e}") from e

        return ChatResponse(
            thread_id=thread_id,
            response=acc.get("final_response") or "",
            intent=acc.get("intent"),
            entities=acc.get("entities") or {},
            tool_results=acc.get("tool_results") or [],
            verifier_status=acc.get("verifier_status"),
            iterations=acc.get("iterations") or 0,
            trace=trace,
        )

    return app


app = create_app()
