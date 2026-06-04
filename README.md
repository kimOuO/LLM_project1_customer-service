# LLM Project 1 — Intelligent Customer Service Agent

An e-commerce **customer service agent** built on **LangGraph** that understands
natural language, calls tools against a **real MySQL database**, maintains
**short-term + long-term memory**, and refuses to hallucinate success when a tool
fails. Ships fully containerised with **Docker Compose** and runs a **local LLM**
through **Ollama** (default `qwen3:8b`).

---

## ✨ What it does (11 capabilities)

| # | Capability | Example |
|:-:|---|---|
| 1 | Intent parsing + entity extraction | `Where is my order 12345?` → intent=`tracking`, order_id=12345 |
| 2 | Order lookup (MySQL) | status / product / dates of one order |
| 3 | Customer profile lookup | name / email / account date |
| 4 | Refund (writes DB) | `orders.status → refund_requested` |
| 5 | Complaint logging (writes DB) | inserts into `complaints` |
| 6 | Multi-step reasoning (ReAct) | `Refund order 7890 if delivered` → look up → then refund |
| 7 | Short-term memory | `Cancel it` resolves "it" → last order |
| 8 | Long-term memory (read) | `What issues have I had before?` |
| 9 | Long-term memory (write) | `Remember I prefer refunds` |
| 10 | Personalization | `My order is late again` → references prior history |
| 11 | Verifier safety | `Refund order 0000` → rejected, no fake success |

---

## 🏗️ Architecture

```
Next.js Frontend (53000)
        │  POST /chat
        ▼
FastAPI App (8000)  ──►  LangGraph Workflow
        │                  planner → tools (ReAct loop) → memory_update → verifier → response
        ▼
   MySQL 8.0 (3306)  ◄── source of truth (4 tables)
   data/memory/*.md  ◄── human-readable LTM mirror
   Ollama (11435)    ◄── local LLM on GPU
```

**5 LangGraph nodes**: `planner` (parse intent + bind tools) → `tools` (execute MySQL
actions, loops back via ReAct, max 8 iterations) → `memory_update` (STM + LTM) →
`verifier` (reject failed tool outcomes) → `response`.

**Two-layer memory**
- **STM** — LangGraph `MemorySaver` checkpointer + `tracked` state, bound to `thread_id`,
  cleared on restart. Powers pronoun resolution ("Cancel it").
- **LTM** — MySQL `customer_memory` + `complaints` (source of truth), mirrored to
  `data/memory/customer_<id>.md`, bound to `customer_id`, persistent across sessions.

**Pluggable LLM factory** — switch between `ollama` / `openai` / `anthropic` with one
env var; every node calls `get_llm()`.

---

## 🗄️ Database (4 tables)

| Table | Stores |
|---|---|
| `customers` | customer profile (id / name / email) |
| `orders` | orders + **status** (shipped / in_transit / delivered / refund_requested / cancelled) |
| `complaints` | complaint history (issue / status) |
| `customer_memory` | long-term key/value memory (preference / issue_pattern / note) |

---

## 🛠️ Tools (7 — all operate on MySQL)

**Required (4):** `OrderLookupTool` · `CustomerProfileTool` · `RefundTool` · `ComplaintLoggerTool`
**Added (3):** `MyOrdersTool` · `CancelOrderTool` (cancel order *or* revoke a refund) · `MemoryRecallTool`

4 read-only, 3 write/side-effect. Tools that access private customer data
(`MyOrdersTool`, `MemoryRecallTool`) receive `customer_id` via **system injection**
(`InjectedToolArg`), so the model cannot forge another user's ID.

---

## 🚀 Quick start

Requires Docker + an NVIDIA GPU (for the bundled Ollama).

```bash
# 1. Start the full stack (app + frontend + mysql + ollama + adminer)
docker compose --profile bundled-ollama up -d --build

# 2. Pull the model into the Ollama container (first run only)
docker exec cs-agent-ollama ollama pull qwen3:8b

# 3. (optional) reset DB to a clean demo state
python3 Demo/demo_reset.py
```

| Service | URL |
|---|---|
| Frontend (chat UI) | http://localhost:53000 |
| API (`/health`, `/chat`) | http://localhost:8000 |
| Adminer (DB browser) | http://localhost:8088 — Server: `mysql`, user `csagent` / `csagentpass`, db `cs_agent` |

Configuration lives in `.env` (copy from `.env.example`). The default model is
`qwen3:8b`; the API will run thinking-aware reasoning that the UI surfaces as a
per-node trace panel.

---

## 🧪 Demo scenario (10 turns, one conversation, customer 1)

```
Where is my order 12345?
Cancel it
Show my profile
Refund order 5678
I want to complain about order 2222
Refund order 7890 if delivered
What issues have I had before?
Remember I prefer refunds
My order is late again
Refund order 0000
```

These 10 lines exercise all 11 capabilities. See `Demo/DEMO_CASES.md` for expected
results and `Demo/DEMO_SCRIPT.md` for a presenter script. After running, verify the
real DB side-effects in Adminer (5678 / 7890 → `refund_requested`) or
`data/memory/customer_1.md`.

---

## 📁 Project layout

```
app/
  api/server.py        FastAPI: /health, /chat (streams per-node trace)
  graph/               LangGraph: state.py, workflow.py, nodes/*
  tools/               7 MySQL tools
  memory/              long_term.py, markdown_store.py
  llm/factory.py       pluggable LLM provider
  db/connection.py     SQLAlchemy engine + helpers
frontend/              Next.js 14 chat UI (with reasoning/trace panel)
sql/                   01_schema.sql, 02_seed.sql (auto-loaded by MySQL)
Demo/                  demo_reset.py, DEMO_CASES.md, DEMO_SCRIPT.md
reports/               project report + self-evaluation + run logs
docker-compose.yml     mysql / app / frontend / ollama / adminer
```

---

## 🧠 Model notes

The agent relies on tool-calling, so the LLM must support it. `qwen3:8b` passes all
11 capabilities at ~9–20 s/turn; `qwen3:30b-a3b` is the most robust but slower
(~12–49 s/turn). Latency comes from multiple LLM calls per turn (planner → tools →
verifier), not the GPU.
