# 功能自評表 (Self-Evaluation Table)

> **對應作業需求**：`LLM project 1.pdf` §9.1 Minimal Test Score List
> **測試模型**：Ollama `qwen3:30b-a3b` (本地, 30.5B MoE)
> **測試日期**：2026-05-17
> **完整 log**：`reports/logs/qwen3_30b/turn{1..10}.json`
> **完整分析報告**：`reports/REPORT.md`

---

## 11 項功能評分結果

| # | PDF Function | PDF Test Query | Expected Behavior | 實作位置 | 對應 Turn | Pass | 證據摘要 |
|:-:|---|---|---|---|:-:|:-:|---|
| 1 | Intent Parsing | Where is my order 12345? | Extract intent=tracking, order_id | `app/graph/nodes/planner.py` | Turn 1 | ✅ | `intent="tracking"`, `entities.order_id=12345` |
| 2 | OrderLookupTool | Check status of order 1001 | Query MySQL orders table | `app/tools/order_lookup.py` | Turn 1 | ✅ | 回傳完整 order row (Webcam / in_transit) |
| 3 | CustomerProfileTool | Show my profile | Retrieve customer info | `app/tools/customer_profile.py` | Turn 3 | ✅ | Alice Chen / alice@example.com |
| 4 | RefundTool | Refund order 5678 | Update order status | `app/tools/refund.py` | Turn 4 | ✅ | 5678: delivered → refund_requested |
| 5 | ComplaintLoggerTool | I want to complain about order 2222 | Insert complaint record | `app/tools/complaint_logger.py` | Turn 5 | ✅ | 寫入 complaint_id=3 |
| 6 | Multi-step Reasoning | Refund order 7890 if delivered | Check then perform refund | `app/graph/workflow.py` (ReAct loop) | Turn 6 | ✅ | OrderLookup 後做條件判斷；附加 ownership-aware 安全行為 |
| 7 | Short-Term Memory (STM) | Cancel it (after prior order query) | Use previous order_id | `state.tracked` + `memory_update_node` | Turn 2 | ✅ | "it" 解析回 `last_order_id=12345`，CancelOrderTool 用對 order_id |
| 8 | Long-Term Memory (Read) | What issues have I had before? | Retrieve from memory.md | `app/memory/long_term.py:recall` + MemoryRecallTool | Turn 7 | ✅ | 撈回 2 筆 memory + 3 筆 complaint |
| 9 | Long-Term Memory (Write) | Remember I prefer refunds | Update YAML/Markdown | `memory_update_node` + `markdown_store.py` | Turn 8 | ✅ | DB 寫入 `(key=preference, value=refunds)`；markdown 鏡像同步 |
| 10 | Personalization | My order is late again | Detect repeated issue | `ltm_context` 注入 SYSTEM_TEMPLATE | Turn 9 | ✅ | 引用 LTM `repeated late deliveries` pattern，並主動開 complaint #4 |
| 11 | Verifier | Refund order 0000 | Reject invalid order | `app/graph/nodes/verifier.py` | Turn 10 | ✅ | RefundTool(0) → `verifier_status="rejected"`，response 顯示拒絕原因 |

**通過率：11 / 11 (100%)**

---

## 摘要

- **架構符合 PDF §2.2 LangGraph Workflow**：Planner → Tools → Memory Update → Verifier → Response，並加上 ReAct loop (Planner ↔ Tools)。
- **MySQL Schema 4 表完整對應 PDF §5**：customers / orders / complaints / customer_memory。
- **STM/LTM 雙層記憶完整對應 PDF §6**：STM 走 LangGraph checkpointer + `state.tracked`；LTM 走 MySQL `customer_memory` + Markdown 鏡像。
- **4 個指定工具完整實作 PDF §4**：OrderLookupTool / CustomerProfileTool / RefundTool / ComplaintLoggerTool；另加值 MyOrdersTool / CancelOrderTool / MemoryRecallTool。
- **11 項評分清單 PDF §9.1 全數 e2e 通過**，原始 JSON log 完整保存於 `reports/logs/qwen3_30b/`。
