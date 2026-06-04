# Demo 驗證劇本 — 照順序打這 10 句

> **模型**：qwen3:8b ｜ **客戶**：customer **1**（Alice Chen）
> **完整覆蓋作業 §9.1 的 11 項功能**

---

## 開始前（每次 demo 必做）

1. 終端機跑清理腳本，回到乾淨起始狀態：
   ```bash
   python3 Demo/demo_reset.py
   ```
2. 瀏覽器開 **http://localhost:53000** → 按 **Ctrl+Shift+R** 重新整理
3. 確認畫面 header 顯示 **`ollama / qwen3:8b`**
4. customer 選 **1**

> ⚠️ **三個鐵則**
> - **順序不能換**（後面幾句靠前面的記憶）
> - **全程同一個對話視窗、中途不要重新整理**（否則短期記憶會斷）
> - 每句按下後**耐心等 9–22 秒**，看到回覆再打下一句（不要連點）

---

## 10 句驗證劇本（依序輸入）

### 1️⃣ 查訂單（Intent 解析 + OrderLookupTool）
```
Where is my order 12345?
```


Check status of order
1001

---



---

### 3️⃣ 查個人資料（CustomerProfileTool）
```
Show my profile
```


---

### 4️⃣ 退款（RefundTool）
```
Refund order 5678
```
### 2️⃣ 取消（短期記憶 STM）
```
Cancel it
```

---

### 5️⃣ 客訴（ComplaintLoggerTool）
```
I want to complain about order 2222
```


---

### 6️⃣ 條件式退款（多步推理 Multi-step）
```
Refund order 7890 if delivered
```


---

### 7️⃣ 查歷史（長期記憶｜讀）
```
What issues have I had before?
```


---

### 8️⃣ 記住偏好（長期記憶｜寫）
```
Remember I prefer refunds
```


---

### 9️⃣ 又遲到（個人化 Personalization）
```
My order is late again
```


---

### 🔟 退不存在的訂單（Verifier 安全機制）
```
Refund order 0000
```
。

---

## 跑完後：副作用驗證（證明真的有操作 DB）

到 **Adminer** http://localhost:8088（系統 cs_agent）或終端機查：

| 檢查 | 預期 |
|---|---|
| `orders` 表 5678、7890 | **refund_requested** |
| `orders` 表 12345 | **cancelled** |
| `complaints` 表 | 多一筆 **#3 / order 2222 / open** |
| `data/memory/customer_1.md` | Preferences 多一條 **refunds**、`preference_count = 2` |

終端機快速查：
```bash
docker exec cs-agent-mysql mysql -ucsagent -pcsagentpass cs_agent \
  -e "SELECT order_id,status FROM orders; SELECT complaint_id,order_id,status FROM complaints;"
cat data/memory/customer_1.md
```

---

## 11 項功能 ↔ Turn 對照（給評分對照）

| # | 功能 | Turn |
|:-:|---|:-:|
| 1 | Intent Parsing | 1 |
| 2 | OrderLookupTool | 1, 6 |
| 3 | CustomerProfileTool | 3 |
| 4 | RefundTool | 4, 6 |
| 5 | ComplaintLoggerTool | 5 |
| 6 | Multi-step Reasoning | 6 |
| 7 | Short-Term Memory | 2 |
| 8 | Long-Term Memory（讀）| 7 |
| 9 | Long-Term Memory（寫）| 8 |
| 10 | Personalization | 9 |
| 11 | Verifier | 10 |
