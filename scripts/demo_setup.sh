#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# demo_setup.sh — 把整個系統歸位成乾淨的 Demo 起始狀態。
#
# 跑這個腳本會:
#   1. 確認 docker compose 服務都起來 (mysql / app / frontend / adminer)
#   2. 清空 4 張表，重新灌入 sql/02_seed.sql 的種子資料
#   3. 刪掉每位客戶的 markdown 記憶鏡像 (data/memory/customer_*.md)
#   4. 重啟 app 容器，清掉 LangGraph 的 in-memory checkpointer (短期記憶)
#   5. 印出最終 Demo 狀態供確認
#
# Demo 起始狀態 = 報告 reports/REPORT.md 那 10 個 turn 的出發點。
# 可重複執行，任何時候想重來就再跑一次。
#
# 用法:
#   bash scripts/demo_setup.sh
# ---------------------------------------------------------------------------
set -euo pipefail

# 切到專案根目錄 (此腳本位於 <root>/scripts/)
cd "$(dirname "$0")/.."

MYSQL_ROOT_PASSWORD="${MYSQL_ROOT_PASSWORD:-rootpass}"
DB="${MYSQL_DATABASE:-cs_agent}"

# --- 自動選出可用的 docker compose 指令 (有無 sudo 都能跑) -------------------
if docker compose version >/dev/null 2>&1; then
  DC="docker compose"
elif sudo -n docker compose version >/dev/null 2>&1; then
  DC="sudo docker compose"
else
  DC="sudo docker compose"   # 最後手段，可能會提示輸入 sudo 密碼
fi

mysql_root() { $DC exec -T mysql mysql -uroot -p"${MYSQL_ROOT_PASSWORD}" "${DB}" "$@"; }

echo "▶ 使用 compose 指令: ${DC}"

# --- 0. 確認服務都在跑 -------------------------------------------------------
echo "→ 確認容器狀態 (必要時拉起)..."
$DC up -d >/dev/null 2>&1 || true

echo "→ 等待 MySQL healthy..."
for i in $(seq 1 30); do
  if mysql_root -e "SELECT 1" >/dev/null 2>&1; then break; fi
  sleep 2
  if [ "$i" -eq 30 ]; then echo "✗ MySQL 一直連不上，請先檢查 '$DC ps'"; exit 1; fi
done

# --- 1. 清表 -----------------------------------------------------------------
echo "→ 清空資料表..."
mysql_root <<'SQL'
SET FOREIGN_KEY_CHECKS = 0;
TRUNCATE complaints;
TRUNCATE customer_memory;
TRUNCATE orders;
TRUNCATE customers;
SET FOREIGN_KEY_CHECKS = 1;
SQL

# --- 2. 重新灌種子 -----------------------------------------------------------
echo "→ 重新灌入 seed (sql/02_seed.sql)..."
mysql_root < sql/02_seed.sql

# --- 3. 清掉 markdown 記憶鏡像 ----------------------------------------------
echo "→ 清除 data/memory/customer_*.md..."
find data/memory -maxdepth 1 -name 'customer_*.md' -delete 2>/dev/null || true

# --- 4. 重啟 app 清掉短期記憶 (in-memory checkpointer) -----------------------
echo "→ 重啟 app 容器 (清空 LangGraph 短期記憶)..."
$DC restart app >/dev/null

# --- 5. 印出最終 Demo 狀態 ---------------------------------------------------
echo
echo "✓ Demo 狀態已就緒。目前資料:"
echo "──────────────────────────────────────────────"
mysql_root -e "SELECT order_id, customer_id, product_name, status FROM orders ORDER BY order_id;" 2>/dev/null | grep -v '^mysql:'
echo "──────────────────────────────────────────────"
mysql_root -e "
  SELECT 'customers'       AS tbl, COUNT(*) AS n FROM customers
  UNION ALL SELECT 'orders',          COUNT(*) FROM orders
  UNION ALL SELECT 'complaints',      COUNT(*) FROM complaints
  UNION ALL SELECT 'customer_memory', COUNT(*) FROM customer_memory;
" 2>/dev/null | grep -v '^mysql:'
echo "──────────────────────────────────────────────"
echo "前端: http://localhost:53000   API: http://localhost:8000   Adminer: http://localhost:8080"
echo "✓ 可以開始 Demo 了。"
