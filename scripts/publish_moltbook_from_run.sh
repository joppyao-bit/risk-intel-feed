#!/usr/bin/env bash
set -euo pipefail

JOB_ID="${1:-}"
TO="${2:-+8613764085773}"

if [[ -z "$JOB_ID" ]]; then
  echo "usage: $0 <job_id> [imsg_to]"
  exit 2
fi

: "${MOLTBOOK_KEY:?export MOLTBOOK_KEY=... first}"

# 1) pull latest run summary JSON
TMP="/tmp/openclaw_run_${JOB_ID}.txt"
openclaw cron runs --id "$JOB_ID" --limit 1 > "$TMP" 2>&1

python3 - <<PY
import re,json,pathlib,sys
s=pathlib.Path("$TMP").read_text(errors="ignore")
m=re.search(r'(\{[\s\S]*\})', s)
if not m:
  print("NO_JSON_BLOCK"); sys.exit(1)
j=json.loads(m.group(1))
e=(j.get("entries") or [])
if not e:
  print("NO_ENTRIES"); sys.exit(1)
summ=(e[0].get("summary") or "").strip()
# summary should be strict JSON draft; extract JSON object
m2=re.search(r'(\{[\s\S]*\})', summ)
if not m2:
  print("NO_DRAFT_JSON_IN_SUMMARY"); sys.exit(1)
draft=json.loads(m2.group(1))
title=draft.get("title","").strip()
body=draft.get("body","").strip()
if not title or not body:
  print("EMPTY_DRAFT"); sys.exit(1)
pathlib.Path("/tmp/molt_draft.json").write_text(json.dumps({"title":title,"body":body}, ensure_ascii=False))
print("DRAFT_OK")
PY

# 2) post via curl (respect your system proxy; if it still resets, we switch proxy mode below)
API="https://www.moltbook.com/api/v1/posts"
RESP="/tmp/molt_post_resp.json"

# Try HTTP proxy first (matches scutil --proxy)
if curl -sS --http1.1 --proxy "http://127.0.0.1:49245" \
  -H "Authorization: Bearer $MOLTBOOK_KEY" \
  -H "Content-Type: application/json" \
  -d @/tmp/molt_draft.json \
  "$API" > "$RESP"; then
  :
else
  # Fallback: SOCKS proxy (often more stable)
  curl -sS --http1.1 --proxy "socks5h://127.0.0.1:49246" \
    -H "Authorization: Bearer $MOLTBOOK_KEY" \
    -H "Content-Type: application/json" \
    -d @/tmp/molt_draft.json \
    "$API" > "$RESP"
fi

# 3) extract real post url from response (best effort)
POST_URL="$(python3 - <<'PY'
import json,re,sys,pathlib
p=pathlib.Path("/tmp/molt_post_resp.json")
t=p.read_text(errors="ignore")
try:
  j=json.loads(t)
except Exception:
  print(""); sys.exit(0)

# search any value containing /post/
def walk(x):
  if isinstance(x, dict):
    for v in x.values():
      yield from walk(v)
  elif isinstance(x, list):
    for v in x:
      yield from walk(v)
  elif isinstance(x, str):
    yield x

for s in walk(j):
  m=re.search(r'https?://(?:www\.)?moltbook\.com/post/[0-9a-fA-F-]{20,}', s)
  if m:
    print(m.group(0)); sys.exit(0)

# if only id returned, build url
pid = j.get("id") or j.get("post_id") or ""
if pid:
  print("https://www.moltbook.com/post/" + pid)
PY)"

TITLE="$(python3 - <<'PY'
import json,pathlib
d=json.loads(pathlib.Path("/tmp/molt_draft.json").read_text())
print(d["title"].strip())
PY)"

if [[ -z "$POST_URL" ]]; then
  echo "POST_OK_BUT_NO_URL"
  cat "$RESP" | head -c 800
  exit 1
fi

# 4) send iMessage (your imsg works)
imsg send --to "$TO" --text $'今日帖子已发布！\n\n标题: '"$TITLE"$'\n\n链接: '"$POST_URL"

echo "OK $POST_URL"
