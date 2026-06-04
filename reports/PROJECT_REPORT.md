# 智慧客服 Agent — 專案報告

| 項目 | 內容 |
|---|---|
| 專案 | Intelligent Customer Service Agent（LangGraph + MySQL + Ollama）|
| LLM | Ollama `qwen3:30b-a3b`（本地、30B MoE、常駐 NVIDIA A40）|
| 部署 | Docker Compose 五服務（frontend / app / mysql / ollama / adminer）|
| 驗證日期 | 2026-05-31 |
| 原始紀錄 | 本報告「4. 驗證結果」之數據由乾淨 reset 後一次跑完 10 turn 擷取 |

---

## 1. 問題與目標

### 1.1 問題

電商客服需要處理大量重複性詢問（查件、退款、取消、客訴、查歷史），人工處理成本高且不一致。目標是打造一個**會理解自然語言、會自己呼叫工具操作資料庫、且具備記憶與個人化能力**的客服 Agent，而非只會閒聊的聊天機器人。

### 1.2 目標（對應作業 `LLM project 1.pdf` §9.1 評分清單）

要在 LangGraph 之上實作並通過以下 **11 項功能**：

| # | 功能 | 要求 |
|:-:|---|---|
| 1 | Intent Parsing | 從訊息抽出意圖與實體（order_id 等）|
| 2 | OrderLookupTool | 查 MySQL `orders` |
| 3 | CustomerProfileTool | 查客戶資料 |
| 4 | RefundTool | 更新訂單狀態 |
| 5 | ComplaintLoggerTool | 寫入客訴 |
| 6 | Multi-step Reasoning | 條件式多步（先查再決定）|
| 7 | Short-Term Memory | 用上一輪的 order_id 解析「it」|
| 8 | Long-Term Memory（讀）| 從記憶撈歷史 |
| 9 | Long-Term Memory（寫）| 儲存偏好 |
| 10 | Personalization | 利用歷史識別重複問題 |
| 11 | Verifier | 偵測工具失敗並拒絕，不可幻覺成功 |

### 1.3 範圍與限制

- LLM 採**本地 Ollama**，可透過設定切換 OpenAI / Anthropic（pluggable）。
- 全系統容器化，一鍵啟動，MySQL 首次啟動自動建表灌種子。
- 不做帳號權限/付款等正式生產功能，聚焦上述 11 項。

---

## 2. 架構

### 2.1 部署拓撲（容器層）

```
┌──────────────────────────────┐
│ Next.js 14 Frontend  :53000  │  瀏覽器 UI，可切換 customer 1/2/3
│  app/api/chat/route.ts       │  ← 自寫 proxy（逾時 300s，解決多步推理 >30s 問題）
└───────────────┬──────────────┘
                │ POST /chat
                ▼
┌──────────────────────────────┐
│ FastAPI app          :8000   │  app/api/server.py
│  GET /health  POST /chat     │  POST → graph.invoke(state, config)
└───────────────┬──────────────┘
                │ LangGraph
                ▼
┌─────────────────────────────────────────────┐
│ LangGraph Workflow  app/graph/workflow.py    │
│ planner → tools(ReAct) → memory_update        │
│        → verifier → response                  │
└───────┬───────────────────────────┬──────────┘
        ▼                           ▼
┌──────────────────┐      ┌────────────────────────┐
│ MySQL 8.0 :3306  │      │ data/memory/           │
│ 4 tables（真相源）│      │ customer_<id>.md（鏡像）│
└──────────────────┘      └────────────────────────┘
        ▲
        │ LLM 推理
┌──────────────────────────────┐
│ Ollama  :11435（A40 GPU）     │  qwen3:30b-a3b，KEEP_ALIVE=-1 常駐
└──────────────────────────────┘
   Adminer :8088  → MySQL 視覺化檢視
```

### 2.2 資料層：MySQL 4 張表（`sql/01_schema.sql`）

| 表 | 用途 | 關鍵欄位 |
|---|---|---|
| `customers` | 客戶 | customer_id, name, email |
| `orders` | 訂單（狀態真相源）| order_id, customer_id, product_name, **status**, order_date, delivery_date |
| `complaints` | 客訴 | complaint_id, customer_id, order_id, issue, status |
| `customer_memory` | 長期記憶 KV | customer_id, `key`(preference/issue_pattern/…), value |

### 2.3 LLM 工廠（`app/llm/factory.py`）

可插拔介面：`ollama | openai | anthropic`，由 `.env` 的 `LLM_PROVIDER` 決定，每個節點只呼叫 `get_llm()`，不直接綁定任何 SDK。本次驗證使用 `ollama / qwen3:30b-a3b`。

### 2.4 工具集（`app/tools/`，共 7 個，皆操作 MySQL）

| 工具 | 作用 | 對應作業要求 |
|---|---|---|
| **OrderLookupTool** | 查單一訂單 | #2 |
| **CustomerProfileTool** | 查客戶資料 | #3 |
| **RefundTool** | 訂單 → `refund_requested`（驗存在性與可退狀態）| #4 |
| **ComplaintLoggerTool** | 寫入一筆客訴 | #5 |
| **MemoryRecallTool** | 撈記憶 + 客訴歷史 | #8 |
| MyOrdersTool | 列出客戶所有訂單 | 加值 |
| **CancelOrderTool** | 取消訂單；或**撤銷退款**（refund_requested → delivered）| 加值（支援 #7 的「Cancel it」）|

### 2.5 記憶體系（兩層）

- **短期記憶 STM**：LangGraph `MemorySaver` checkpointer 以 `thread_id` 維持對話；另用 `state.tracked` 記住 `last_order_id` / `last_intent` / `last_complaint_id`，供「Cancel it」這類代名詞解析。
- **長期記憶 LTM**：以 MySQL `customer_memory` 為真相源。
  - **讀**：每次進 planner 自動 `load_summary()` 注入 `ltm_context`（偏好、issue_patterns、總客訴數）；深度查詢走 `MemoryRecallTool`。
  - **寫**：`memory_update` 節點在 intent=remember 時寫入。
  - **鏡像**：每輪結束同步 `data/memory/customer_<id>.md`（人類可讀，供評分檢視）。

---

## 3. 流程

### 3.1 LangGraph 節點拓撲（`app/graph/workflow.py`）

```
        ┌─────────────── ReAct loop（最多 8 圈）───────────────┐
        │                                                      │
START → planner ──(有 tool_calls)──→ tools ──────────────────┘
            │
            └──(無 tool_calls)──→ memory_update → verifier → response → END
```

狀態物件 `AgentState`（`app/graph/state.py`）一路傳遞：`messages / intent / entities / tracked / ltm_context / tool_results / iterations / verifier_status / final_response`。

### 3.2 各節點職責

| 節點 | 做什麼 |
|---|---|
| **planner** | ① 載入 LTM 摘要 → ② 抽 intent/entities（含別名正規化）→ ③ `bind_tools` 讓 LLM 決定要不要呼叫工具 |
| **tools** | 執行 planner 指定的工具，結果寫回 `tool_results`，回到 planner（ReAct）|
| **memory_update** | 更新 `tracked`；intent=remember 時寫 LTM；每輪同步 markdown 鏡像 |
| **verifier** | 掃 `tool_results`，任一含 `error` 或 `ok=False` → `rejected` |
| **response** | verifier 拒絕 → 輸出拒絕原因；否則取本輪最後一則 AI 回覆當最終回應 |

### 3.3 路由判斷

`_route_after_planner`：planner 產出的最後一則訊息**有 tool_calls 且 iterations < 8** → 走 `tools`；否則 → `memory_update`。這形成 ReAct 迴圈，支援「先查狀態、再決定是否退款」這類條件式多步推理。

### 3.4 一次多步推理的實際軌跡（Turn 6：`Refund order 7890 if delivered`）

```
planner   抽 intent=refund, order_id=7890；判斷「if delivered」→ 先呼叫 OrderLookupTool
tools     OrderLookupTool(7890) → status=delivered
planner   看到 delivered，條件成立 → 呼叫 RefundTool(7890)
tools     RefundTool(7890) → {ok:true, status:refund_requested}
planner   無更多 tool_calls（iterations=3）→ 結束迴圈
memory_update → verifier(ok) → response：「refund 已處理，狀態 refund_requested」
```

---

## 4. 驗證結果

### 4.1 驗證方法

1. `bash scripts/demo_setup.sh` 將資料庫/記憶歸零至乾淨 seed。
2. 對 FastAPI `/chat` 以**同一個 `thread_id`、`customer_id=1`** 依序送出 10 句（順序固定，後輪依賴前輪記憶）。
3. 記錄每輪 `intent / entities / tools / iterations / verifier / 回應 / 延遲`，並比對前後資料庫副作用。

### 4.2 逐輪結果（乾淨跑、實測）

| Turn | 輸入 | intent | tools | iter | verifier | 延遲 |
|:-:|---|---|---|:-:|:-:|:-:|
| 1 | Where is my order 12345? | tracking | OrderLookupTool | 2 | ok | 19.4s |
| 2 | Cancel it | cancel | CancelOrderTool | 2 | ok | 22.1s |
| 3 | Show my profile | profile | CustomerProfileTool | 2 | ok | 19.3s |
| 4 | Refund order 5678 | refund | RefundTool | 2 | ok | 28.5s |
| 5 | I want to complain about order 2222 | complaint | ComplaintLoggerTool | 2 | ok | 16.7s |
| 6 | Refund order 7890 if delivered | refund | OrderLookupTool → RefundTool | 3 | ok | 33.1s |
| 7 | What issues have I had before? | history | MemoryRecallTool | 2 | ok | 26.1s |
| 8 | Remember I prefer refunds | remember | —（memory_update 處理）| 1 | ok | 12.3s |
| 9 | My order is late again | complaint | ComplaintLoggerTool | 2 | ok | 48.5s |
| 10 | Refund order 0000 | refund | RefundTool | 2 | **rejected** | 31.5s |

### 4.3 功能對應表（11 / 11 通過）

| # | 功能 | Turn | 證據 |
|:-:|---|:-:|---|
| 1 | Intent Parsing | 1 | `intent=tracking`, `entities.order_id=12345` |
| 2 | OrderLookupTool | 1,6 | 回 Webcam / in_transit |
| 3 | CustomerProfileTool | 3 | Alice Chen / alice@example.com |
| 4 | RefundTool | 4,6 | 5678、7890 → `refund_requested`（DB 已驗）|
| 5 | ComplaintLoggerTool | 5 | 寫入 `complaint_id=3` |
| 6 | Multi-step Reasoning | 6 | iter=3，OrderLookup→（判斷 delivered）→Refund |
| 7 | Short-Term Memory | 2 | entities 空，仍正確取消 **12345**（從 `tracked.last_order_id` 解析「it」）|
| 8 | Long-Term Memory（讀）| 7 | MemoryRecallTool 撈回 issue_pattern + preference + 3 筆客訴 |
| 9 | Long-Term Memory（寫）| 8 | 新增 `customer_memory` 一列；markdown 鏡像同步 |
| 10 | Personalization | 9 | 回應引用 LTM「repeated late deliveries」與「prefer refunds」並主動開 complaint #4 |
| 11 | Verifier | 10 | RefundTool(0) 失敗 → `verifier=rejected`，回應如實顯示拒絕原因，未幻覺成功 |

### 4.4 副作用驗證（資料庫前後對照）

**orders**（狀態被工具真實改寫）：

| order_id | 跑之前 | 跑之後 | 由哪輪 |
|:-:|---|---|---|
| 5678 | delivered | **refund_requested** | T4 |
| 7890 | delivered | **refund_requested** | T6 |
| 12345 | in_transit | **cancelled** | T2 |

**complaints**（由 2 筆 → 4 筆）：新增 `#3`（order 2222, open, T5）、`#4`（order 7890, open, T9）。

**customer_memory（customer 1）**：T8 新增 `preference = refunds`（原有 `prefers refunds over replacements`、`issue_pattern = repeated late deliveries`）。

**LTM 鏡像 `data/memory/customer_1.md`**（跑後）：
```
preference_count: 2      complaint_count: 4
## Preferences
- refunds
- prefers refunds over replacements
## Issue Patterns
- repeated late deliveries        ← Personalization(T9) 讀此
## Complaints (4)
- My order is late again (order 7890) [open]
- I want to complain about order 2222 (order 2222) [open]
- Delivery was 2 days late (order 5678) [resolved]
- Item arrived damaged (order 1001) [open]
```

### 4.5 說明與已知限制（誠實揭露）

1. **Turn 9 的 intent 標籤**：實測分類為 `complaint`（非字面上的 `personalize`）。但個人化**行為**確實達成 —— 因為 `ltm_context` 在**每一輪**都注入 planner 系統提示,回應明確引用了使用者的「重複晚到」歷史與退款偏好。即個人化在本架構是**全域常駐能力**,不是單一 intent。
2. **ComplaintLoggerTool 不檢查訂單擁有權**：customer 1 可對他人訂單（如 2222）開客訴。屬刻意保留、可作為未來 ERD 改進（加 ownership check）。
3. **延遲 12–49 秒**：源於每則訊息走多個 LangGraph 節點、每節點一次大 prompt 的 LLM 呼叫（非 GPU 瓶頸；單次推理實測 ~98 tok/s）。多步推理（T6/T9）最久。前端已將 `/api/chat` 改為逾時 300s 的 route handler，避免 >30s 請求被 dev proxy 中斷。
4. **絕對數字依資料狀態而定**：複現時請先 `demo_setup.sh` 歸零,否則 complaint 編號等會與本報告不同（功能仍正確）。

### 4.6 複現方式

```bash
cd llm-project1
docker compose --profile bundled-ollama up -d        # 啟動全棧（含 GPU 上的 Ollama）
docker exec cs-agent-ollama ollama pull qwen3:30b-a3b # 首次拉模型（~18GB）
bash scripts/demo_setup.sh                            # 歸零資料
bash scripts/run_scenario.sh                          # 自動跑 10 turn
# UI: http://localhost:53000 ｜ DB: http://localhost:8088
```

---

**結論**：系統符合作業 §9.1 全部 11 項功能要求,且每項皆有**資料庫層級的副作用佐證**(非僅靠模型自述)。架構為標準 LangGraph workflow（planner→tools(ReAct)→memory_update→verifier→response）,搭配 MySQL 4 表真相源與 markdown 記憶鏡像,LLM 後端可插拔。
