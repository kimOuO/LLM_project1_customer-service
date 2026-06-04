#!/usr/bin/env python3
"""
demo_reset.py — Demo 當天「一鍵把環境清成乾淨起始狀態」。

執行內容:
  1. 確認 docker compose 服務都在跑（必要時拉起）
  2. 等 MySQL 變 healthy
  3. 清空 4 張表並重新灌入 sql/02_seed.sql 種子資料
  4. 刪除 data/memory/customer_*.md（長期記憶鏡像）
  5. 重啟 app 容器 → 清空 LangGraph 短期記憶（checkpointer）
  6. 預熱 LLM 模型 → 避免 demo 第一句卡在模型載入
  7. 印出最終乾淨狀態供確認

用法（在專案根目錄或任何位置都可）:
    python3 Demo/demo_reset.py

特性：可重複執行。任何時候想重來，再跑一次即可。
只用到 Python 標準函式庫 + 系統的 docker / curl，不需 pip 安裝任何套件。
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

# ── 設定（與 docker-compose / .env 對齊）──────────────────────────────
ROOT = Path(__file__).resolve().parent.parent          # 專案根目錄
MYSQL_ROOT_PASSWORD = "rootpass"
DB = "cs_agent"
APP_HEALTH_URL = "http://localhost:8000/health"
OLLAMA_URL = "http://localhost:11435/api/generate"      # host 對 bundled ollama 的埠


def run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    """在專案根目錄執行指令。"""
    return subprocess.run(cmd, cwd=ROOT, **kw)


def dc(*args: str, **kw) -> subprocess.CompletedProcess:
    """docker compose <args>"""
    return run(["docker", "compose", *args], **kw)


def mysql_root(*, sql: str | None = None, sql_file: Path | None = None) -> subprocess.CompletedProcess:
    """以 root 在 mysql 容器內執行 SQL（字串或檔案）。"""
    base = ["docker", "compose", "exec", "-T", "mysql",
            "mysql", "-uroot", f"-p{MYSQL_ROOT_PASSWORD}", DB]
    if sql is not None:
        return run(base, input=sql.encode(), capture_output=True)
    if sql_file is not None:
        with open(sql_file, "rb") as f:
            return run(base, stdin=f, capture_output=True)
    raise ValueError("need sql or sql_file")


def step(msg: str) -> None:
    print(f"→ {msg}", flush=True)


def read_model_from_env() -> str:
    """讀 .env 的 LLM_MODEL，用來預熱正確的模型。"""
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text().splitlines():
            line = line.strip()
            if line.startswith("LLM_MODEL="):
                return line.split("=", 1)[1].strip()
    return "qwen3:8b"


def main() -> int:
    print("=" * 60)
    print("  Demo 環境清理 — 回到乾淨起始狀態")
    print("=" * 60)

    # 0. 確認服務在跑
    step("確認容器狀態（必要時拉起）...")
    dc("up", "-d", stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    # 1. 等 MySQL healthy
    step("等待 MySQL 可連線...")
    for i in range(30):
        if mysql_root(sql="SELECT 1;").returncode == 0:
            break
        time.sleep(2)
    else:
        print("✗ MySQL 一直連不上，請先檢查：docker compose ps")
        return 1

    # 2. 清表
    step("清空 4 張資料表...")
    mysql_root(sql=(
        "SET FOREIGN_KEY_CHECKS = 0;"
        "TRUNCATE complaints;"
        "TRUNCATE customer_memory;"
        "TRUNCATE orders;"
        "TRUNCATE customers;"
        "SET FOREIGN_KEY_CHECKS = 1;"
    ))

    # 3. 重新灌種子
    step("重新灌入種子 sql/02_seed.sql ...")
    seed = ROOT / "sql" / "02_seed.sql"
    res = mysql_root(sql_file=seed)
    if res.returncode != 0:
        print("✗ 灌種子失敗：", res.stderr.decode(errors="ignore"))
        return 1

    # 4. 刪除 markdown 記憶鏡像
    step("清除 data/memory/customer_*.md ...")
    mem_dir = ROOT / "data" / "memory"
    if mem_dir.exists():
        for f in mem_dir.glob("customer_*.md"):
            f.unlink()

    # 5. 重啟 app → 清空短期記憶
    step("重啟 app 容器（清空 LangGraph 短期記憶）...")
    dc("restart", "app", stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    step("等待 app /health 就緒...")
    for i in range(60):
        try:
            with urllib.request.urlopen(APP_HEALTH_URL, timeout=3) as r:
                if r.status == 200:
                    break
        except Exception:
            pass
        time.sleep(2)

    # 6. 預熱模型
    model = read_model_from_env()
    step(f"預熱 LLM 模型（{model}）以避免 demo 第一句卡載入...")
    try:
        payload = json.dumps(
            {"model": model, "prompt": "hi", "stream": False, "keep_alive": -1}
        ).encode()
        req = urllib.request.Request(OLLAMA_URL, data=payload,
                                     headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=180).read()
        print("   ✓ 模型已常駐 GPU")
    except Exception as e:
        print(f"   (預熱略過：{e})")

    # 7. 印出最終狀態
    print("\n" + "-" * 60)
    print("✓ Demo 狀態已就緒，目前資料：")
    print("-" * 60)
    show = mysql_root(sql=(
        "SELECT order_id, customer_id, product_name, status FROM orders ORDER BY order_id;"
    ))
    print(show.stdout.decode(errors="ignore"))
    counts = mysql_root(sql=(
        "SELECT 'customers' AS tbl, COUNT(*) AS n FROM customers "
        "UNION ALL SELECT 'orders', COUNT(*) FROM orders "
        "UNION ALL SELECT 'complaints', COUNT(*) FROM complaints "
        "UNION ALL SELECT 'customer_memory', COUNT(*) FROM customer_memory;"
    ))
    print(counts.stdout.decode(errors="ignore"))
    print("-" * 60)
    print(f"模型：{model}   前端：http://localhost:53000   Adminer：http://localhost:8088")
    print("✓ 可以開始 Demo 了。驗證劇本見 Demo/DEMO_CASES.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
