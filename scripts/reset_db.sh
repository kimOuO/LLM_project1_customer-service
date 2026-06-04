#!/usr/bin/env bash
# Reset MySQL + per-customer markdown to the original seed state.
# Use this between scenario runs so refunds, complaints, LTM writes etc.
# don't leak across attempts.

set -euo pipefail
cd "$(dirname "$0")/.."

MYSQL_ROOT_PASSWORD="${MYSQL_ROOT_PASSWORD:-rootpass}"
DB="${MYSQL_DATABASE:-cs_agent}"

echo "→ Truncating tables..."
docker compose exec -T mysql mysql -uroot -p"${MYSQL_ROOT_PASSWORD}" "${DB}" <<'SQL'
SET FOREIGN_KEY_CHECKS = 0;
TRUNCATE complaints;
TRUNCATE customer_memory;
TRUNCATE orders;
TRUNCATE customers;
SET FOREIGN_KEY_CHECKS = 1;
SQL

echo "→ Reloading seed data..."
docker compose exec -T mysql mysql -uroot -p"${MYSQL_ROOT_PASSWORD}" "${DB}" < sql/02_seed.sql

echo "→ Wiping per-customer memory.md files..."
find data/memory -maxdepth 1 -name 'customer_*.md' -delete 2>/dev/null || true

echo "→ Restarting app so LangGraph in-memory checkpointer is cleared..."
docker compose restart app >/dev/null

echo "✓ DB reset. Verifying seed counts:"
docker compose exec -T mysql mysql -uroot -p"${MYSQL_ROOT_PASSWORD}" "${DB}" -e "
  SELECT 'customers'        AS tbl, COUNT(*) AS n FROM customers
  UNION ALL SELECT 'orders', COUNT(*) FROM orders
  UNION ALL SELECT 'complaints', COUNT(*) FROM complaints
  UNION ALL SELECT 'customer_memory', COUNT(*) FROM customer_memory;
" 2>&1 | grep -v '^mysql:'
