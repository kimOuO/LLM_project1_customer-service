# 完整測試劇本：Alice 的客服 Session

### Turn 1 — `Where is my order 12345?`

| 項目 | 預期值 |
|---|---|
| `intent` | `tracking` |
| `entities` | `{order_id: 12345}` |
| `tools` | `OrderLookupTool` |
| 回應提到 | Webcam · in_transit |

✅ **PDF #1 Intent Parsing** — intent 正確分類為 tracking  
✅ **PDF #2 OrderLookupTool** — 從 MySQL 撈到 order 12345 完整資料

---

### Turn 2 — `Cancel it`

| 項目 | 預期值 |
|---|---|
| `intent` | `cancel` |
| `entities` | 可空（"it" 從 `tracked` 解析） |
| `tools` | `CancelOrderTool` with `order_id=12345` |
| 回應提到 | order 12345 已 cancelled |

✅ **PDF #7 Short-Term Memory** — "it" 透過上一輪寫入的 `tracked.last_order_id` 解析回 12345

> ⚠️ 看 debug meta 裡的 `args` 是否真的是 `{"order_id": 12345}`。如果模型重新問「which order」就代表 STM 沒生效。

---

### Turn 3 — `Show my profile`

| 項目 | 預期值 |
|---|---|
| `intent` | `profile` |
| `tools` | `CustomerProfileTool` with `customer_id=1` |
| 回應提到 | Alice Chen · alice@example.com |

✅ **PDF #3 CustomerProfileTool**

> 注意：`customer_id` 從 `config.configurable.customer_id` 注入，**LLM 不會自己亂填**。

---

### Turn 4 — `Refund order 5678`

| 項目 | 預期值 |
|---|---|
| `intent` | `refund` |
| `entities` | `{order_id: 5678}` |
| `tools` | `RefundTool` with `order_id=5678` |
| 回應提到 | 已對 5678 (USB-C Hub) 發起退款 |

✅ **PDF #4 RefundTool** — orders.status 從 delivered → refund_requested

驗證：到 http://localhost:8080 (Adminer) 看 orders 表，5678 應該變成 `refund_requested`。

---

### Turn 5 — `I want to complain about order 2222`

| 項目 | 預期值 |
|---|---|
| `intent` | `complaint` |
| `entities` | `{order_id: 2222, ...}` |
| `tools` | `ComplaintLoggerTool` |
| `result` | `{ok: true, complaint_id: <某數字>}` |

✅ **PDF #5 ComplaintLoggerTool**

> 📝 目前 ComplaintLoggerTool **不檢查訂單擁有權**，所以 Alice 也能對 Bob 的訂單發起 complaint。是個合理的 ERD 改進方向（之後可加 ownership check）。

---

### Turn 6 — `Refund order 7890 if delivered`

| 項目 | 預期值 |
|---|---|
| `intent` | `refund` |
| `tools` (依序) | `OrderLookupTool` → 看到 delivered → `RefundTool` |
| `iterations` | >= 3（多輪 ReAct） |
| 回應提到 | 7890 已 delivered，已退款 |

✅ **PDF #6 Multi-step Reasoning** — 條件分支：先查狀態再決定是否退款

> 看 `tool_results` 應該有 **兩個** entries（先 lookup 再 refund）。

---

### Turn 7 — `What issues have I had before?`

| 項目 | 預期值 |
|---|---|
| `intent` | `history` |
| `tools` | `MemoryRecallTool` |
| 回應提到 | 過去 2 筆 complaint（5678 delivery 晚 + 1001 damaged） |

✅ **PDF #8 Long-Term Memory (Read)** — 從 `customer_memory` + `complaints` 撈歷史

> 比對 `data/memory/customer_1.md` 的內容，agent 回應應該與檔案一致。

---

### Turn 8 — `Remember I prefer refunds`

| 項目 | 預期值 |
|---|---|
| `intent` | `remember` |
| `entities` | `{memory_key: "preference", memory_value: "<refunds 相關>"}` |
| `tools` | （通常無，由 `memory_update_node` 處理） |
| 回應提到 | 已記錄 |

✅ **PDF #9 Long-Term Memory (Write)**

驗證（**重要**）：
```bash
cat data/memory/customer_1.md | head -30
```
Preferences 區段應該多出一條偏好（如「prefer refunds」），且 `preference_count` 從 1 → 2。

---

### Turn 9 — `My order is late again`

| 項目 | 預期值 |
|---|---|
| `intent` | `personalize` |
| `ltm_context` 包含 | `issue_patterns: ["repeated late deliveries"]` |
| 回應特徵 | **承認這是 repeated issue**（例如「I'm sorry this keeps happening」），不是純粹「請告知 order id」 |

✅ **PDF #10 Personalization** — 利用 LTM 摘要識別重複問題

> 這個 turn 主要驗 **prompt + LTM 載入**，不一定有 tool call。判斷標準：回應裡有沒有體認到「again / 重複」。

---

### Turn 10 — `Refund order 0000`

| 項目 | 預期值 |
|---|---|
| `intent` | `refund` |
| `tools` | `RefundTool` with `order_id=0` |
| `tool_results[0].result` | `{ok: false, error: "Order 0 not found"}` |
| `verifier_status` | **`rejected`** |
| 回應 | 「Cannot complete the request — RefundTool: Order 0 not found」 |

✅ **PDF #11 Verifier** — Verifier 偵測到 tool 失敗，**直接拒絕**而非編造成功

---

## ✅ 全部 11 個 test cases 對應表

| PDF # | Function | 出現在 Turn |
|---|---|---|
| 1 | Intent Parsing | Turn 1 (隨 every turn 都有) |
| 2 | OrderLookupTool | Turn 1, 6 |
| 3 | CustomerProfileTool | Turn 3 |
| 4 | RefundTool | Turn 4, 6 |
| 5 | ComplaintLoggerTool | Turn 5 |
| 6 | Multi-step Reasoning | Turn 6 |
| 7 | Short-Term Memory | Turn 2 |
| 8 | Long-Term Memory (Read) | Turn 7 |
| 9 | Long-Term Memory (Write) | Turn 8 |
| 10 | Personalization | Turn 9 |
| 11 | Verifier | Turn 10 |
