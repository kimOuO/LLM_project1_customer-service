#!/usr/bin/env bash
# Runs the 10-turn acceptance conversation (scenarios/full_conversation.md)
# against the live FastAPI agent, in one thread, as customer_id=1.
# Prints intent / tools / verifier_status / response per turn.
set -euo pipefail

API="${API:-http://localhost:8000}"
THREAD="accept-$(date +%s)"
CUST=1

declare -a MSGS=(
  "Where is my order 12345?"
  "Cancel it"
  "Show my profile"
  "Refund order 5678"
  "I want to complain about order 2222"
  "Refund order 7890 if delivered"
  "What issues have I had before?"
  "Remember I prefer refunds"
  "My order is late again"
  "Refund order 0000"
)

i=1
for m in "${MSGS[@]}"; do
  echo "════════════════════════════════════════════════════════════"
  echo "Turn $i  ▶  $m"
  echo "────────────────────────────────────────────────────────────"
  curl -s --max-time 180 -X POST "$API/chat" \
    -H 'Content-Type: application/json' \
    -d "$(printf '{"message":%s,"customer_id":%d,"thread_id":"%s"}' "$(printf '%s' "$m" | python3 -c 'import json,sys;print(json.dumps(sys.stdin.read()))')" "$CUST" "$THREAD")" \
  | python3 -c '
import json,sys
d=json.load(sys.stdin)
print("  intent        :", d.get("intent"))
print("  entities      :", json.dumps(d.get("entities"),ensure_ascii=False))
tr=d.get("tool_results") or []
print("  tools         :", [t.get("tool") or t.get("name") for t in tr])
print("  verifier      :", d.get("verifier_status"))
print("  iterations    :", d.get("iterations"))
print("  response      :", (d.get("response") or "").strip()[:400])
'
  i=$((i+1))
done
echo "════════════════════════════════════════════════════════════"
echo "thread_id used: $THREAD"
