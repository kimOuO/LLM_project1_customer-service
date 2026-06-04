# Demo 逐字口頭稿（10 句，照順序念）

> 用法：每打一句、等回覆出現後，**點開「🧠 思維鏈 & Node 軌跡」面板**，照著對應段落念。
> 每段 ~15–25 秒。每句都會明確點出 **① Planner 的計畫(plan) ② 用了哪個工具**。
> 粗體是建議用滑鼠指給評審看的地方。

---

## 開場（送出第一句前）

「接下來我實際操作這個客服 Agent。我會用 Alice（customer 1）依序問 10 個問題,涵蓋作業要求的 11 項功能。每一句我都會打開**思維鏈與節點軌跡**,讓大家看到 **Planner 怎麼規劃(plan)、決定呼叫哪個工具(tool)、再操作資料庫**,而不是一個黑盒子。」

---

## 1️⃣ `Where is my order 12345?` — 意圖解析 + 查訂單

「第一句是查訂單。
**計畫(plan)**:Planner 把意圖判成 `tracking`、抽出 `order_id=12345`,思維鏈裡規劃『查訂單狀態 → 應該用 OrderLookupTool』。
**使用工具**:**OrderLookupTool({order_id:12345})**,去 MySQL 撈回真實資料 —— Webcam、in transit。
最後 Verifier 通過、產生回覆。這證明它**聽得懂自然語言,而且查的是真實資料庫**。」



---

## 3️⃣ `Show my profile` — 查客戶資料

「查個人資料。
**計畫(plan)**:Planner 判成 `profile`,規劃用客戶資料工具,並注意 `customer_id=1` 是**系統注入、不是模型亂填**(思維鏈有說『customer_id 來自 system prompt』)。
**使用工具**:**CustomerProfileTool({customer_id:1})**,回傳 Alice Chen 的真實資料。」

---

## 4️⃣ `Refund order 5678` — 退款工具

「退款。
**計畫(plan)**:Planner 抽出 `order_id=5678`、意圖 `refund`,規劃直接發起退款(工具內部會驗狀態)。
**使用工具**:**RefundTool({order_id:5678})**,把訂單狀態從 delivered 改成 **refund_requested**。
等一下到資料庫看,5678 真的被改了 —— **真實寫入,不是嘴上說說**。」

---

## 2️⃣ `Cancel it` — 短期記憶

「我故意只說『Cancel it』,沒講訂單號。
**計畫(plan)**:思維鏈說『it 指的是 tracked 裡的 **,"order_id":5678*』,規劃要取消上一次的操作,而且**不反問**。
**使用工具**:**取消上一次的操作(,"order_id":5678)**。
這就是**短期記憶** —— 它記得上一句的上下文,Memory 節點也更新了 last_intent。」

## 5️⃣ `I want to complain about order 2222` — 客訴工具

「客訴。
**計畫(plan)**:意圖 `complaint`、抽出 `order_id=2222`,規劃把**使用者原話**當作 issue 立案,不多問。
**使用工具**:**ComplaintLoggerTool({customer_id:1, order_id:2222, issue:'...'})**,在 complaints 表新增一筆,回傳 **complaint ID 3**、狀態 open。」

---

## 6️⃣ `Refund order 7890 if delivered` — 多步推理

「這句有**條件**:『如果已送達才退款』。看軌跡有 **8 步、iter=3**:
**計畫(plan)**:Planner 規劃成兩步 ——『先查狀態,確認 delivered 才退款』。
**使用工具(依序兩個)**:先 **OrderLookupTool({order_id:7890})** → 確認 status=delivered → 第二輪 Planner 再呼叫 **RefundTool({order_id:7890})**。
這就是 **ReAct 多步推理**:先查、再判斷、最後動作,不是一步到位。」

---

## 7️⃣ `What issues have I had before?` — 長期記憶（讀）

「查歷史。
**計畫(plan)**:意圖 `history`,規劃從長期記憶撈出過去的客訴與偏好。
**使用工具**:**MemoryRecallTool({})**,回傳重複晚到的模式、偏好退款、以及三筆客訴(2222 open、5678 resolved、1001 open)。
這些是持久存在 MySQL 的,證明它**記得住長期客戶歷史**。」

---

## 8️⃣ `Remember I prefer refunds` — 長期記憶（寫）

「請它記住偏好。注意這句 **iter=1、沒有呼叫任何工具**。
**計畫(plan)**:思維鏈規劃『使用者說 Remember → **不需要呼叫工具**,系統會自動持久化』。
**使用工具**:無 —— 寫入由 **Memory 節點**直接完成,把偏好寫進 customer_memory 表並同步到 markdown。
各位可到資料庫驗證,確實多了一筆 preference。這示範了**不是每件事都要靠工具,該不該呼叫也是規劃的一部分**。」

---

## 9️⃣ `My order is late again` — 個人化

「這句沒有明確指令,只是抱怨。
**計畫(plan)**:意圖 `personalize`,Planner 規劃**結合長期記憶**來回應 —— 它認出這對應到『重複晚到』的模式。
**使用工具**:這次主要靠 Planner 載入的長期記憶摘要來回應。看最終回覆 —— 它主動說『這跟你過去重複晚到一致,既然你偏好退款,要不要我幫你退款?』。
這就是**個人化**:結合歷史與偏好,給出貼合這位客戶的回應。」

---

## 🔟 `Refund order 0000` — Verifier 安全機制

「最後我故意退一筆不存在的訂單 0000。
**計畫(plan)**:Planner 規劃發起退款,把 '0000' 解析成 0。
**使用工具**:**RefundTool({order_id:0})** → 工具回傳**失敗**『Order 0 not found』,軌跡上是**紅色 ✗**。
**Verifier** 偵測到工具失敗 → 直接 **rejected**,最終回覆『Cannot complete the request — Order 0 not found』。
重點:它**沒有幻覺出假的成功**,失敗就誠實拒絕 —— 這是系統的安全底線。」

---

## 結尾

「以上 10 句涵蓋全部 11 項功能。各位可以看到每一句 Agent 都先**規劃(plan)**、再決定**呼叫哪個工具(或不呼叫)**、最後操作資料庫。而且我用資料庫副作用驗證過 —— Agent 說做了什麼,資料庫裡就真的發生了什麼,完全沒有幻覺。謝謝,有沒有問題?」

---

## ⚠️ 臨場小抄

- 每句講重點公式:**意圖 → plan → 工具 → 結果**。
- **Turn 8** 是唯一「沒用工具」的 —— 強調『該不該呼叫工具,本身就是 Planner 的規劃決策』。
- **Turn 6** 是唯一「用兩個工具」的(OrderLookup→Refund),強調 ReAct 多步。
- **Turn 10** 萬一吐「couldn't generate a response」→ 淡定**重送一次**(qwen3 偶發)。
- **Turn 9** 的思維鏈可能很長 —— **只指最終回覆**有沒有引用「重複晚到 / 偏好退款」即可。
- 驗 DB:`docker exec cs-agent-mysql mysql -ucsagent -pcsagentpass cs_agent -e "SELECT order_id,status FROM orders;"`
