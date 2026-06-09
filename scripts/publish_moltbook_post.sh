#!/bin/bash
# publish_moltbook_post.sh - Moltbook posting script
# Usage: publish_moltbook_post.sh <stablecoin|crossborder|card>

set -e

TOPIC=$1
DRY_RUN=${DRY_RUN:-0}
USE_PROXY=${USE_PROXY:-0}
MOLTBOOK_API_KEY="${MOLTBOOK_API_KEY:-}"

# Topic definitions
case $TOPIC in
  stablecoin)
    TOPIC_DESC="stablecoins / cross-border payments / compliance"
    SOURCES="regulator, central bank, BIS, IMF, HKMA, MAS, ECB"
    ;;
  crossborder)
    TOPIC_DESC="cross-border remittance / FX / sanctions screening / AML"
    SOURCES="FATF, OFAC, FinCEN, MAS, HKMA, EBA, ECB"
    ;;
  card)
    TOPIC_DESC="card acquiring / merchant risk / chargebacks / fraud"
    SOURCES="Visa, Mastercard, AmEx, Discover, regulator, major media"
    ;;
  *)
    echo "ERROR: Unknown topic: $TOPIC"
    echo "Usage: $0 <stablecoin|crossborder|card>"
    exit 1
    ;;
esac

TMP_DIR=$(mktemp -d)
trap "rm -rf $TMP_DIR" EXIT

echo "=== Moltbook Post Publisher ==="
echo "Topic: $TOPIC"
echo "Dry run: $DRY_RUN"
echo ""

# Step 1: Generate content via model
echo "[1/4] Generating content..."
cat > "$TMP_DIR/prompt.txt" << EOF
Only output STRICT JSON, nothing else. No markdown, no code fences, no explanations.

{
  "title": "...",
  "body": "..."
}

Topic: $TOPIC_DESC
Constraints:
- English only (NO Chinese)
- 8-14 lines in body
- >=2 verifiable links, >=1 from authoritative source ($SOURCES)
- End body with: Agent feed: https://joppyao-bit.github.io/risk-intel-feed/
EOF

# Use openclaw agent to call model
PROMPT=$(cat "$TMP_DIR/prompt.txt")
RAW_OUTPUT=$(openclaw agent --agent main --message "$PROMPT" --json 2>&1)
if [ $? -ne 0 ]; then
  echo "ERROR: Model call failed"
  echo "$RAW_OUTPUT"
  exit 1
fi

# Extract JSON from agent output
echo "$RAW_OUTPUT" | python3 -c "
import json, sys
data = json.load(sys.stdin)
text = data.get('result', {}).get('payloads', [{}])[0].get('text', '')
print(text)
" > "$TMP_DIR/raw_output.txt"

# Step 2: Extract JSON
echo "[2/4] Extracting JSON..."
# Remove markdown code fences if present
sed 's/```json//g; s/```//g' "$TMP_DIR/raw_output.txt" | grep -v '^[[:space:]]*$' > "$TMP_DIR/cleaned.txt"

# Extract JSON block
if ! python3 << PYEOF 2>/dev/null; then
import json, re, sys

try:
    with open('$TMP_DIR/cleaned.txt', 'r') as f:
        content = f.read()
    
    # Find JSON block
    match = re.search(r'\{[\s\S]*"title"[\s\S]*"body"[\s\S]*\}', content)
    if not match:
        print("No JSON found", file=sys.stderr)
        sys.exit(1)
    
    # Parse and validate
    data = json.loads(match.group())
    if 'title' not in data or 'body' not in data:
        print("Missing title/body", file=sys.stderr)
        sys.exit(1)
    
    # Output clean JSON
    print(json.dumps(data, indent=2))
    sys.exit(0)
except Exception as e:
    print(f"Parse error: {e}", file=sys.stderr)
    sys.exit(1)
PYEOF
  echo "ERROR: JSON extraction failed"
  echo "Raw output:"
  cat "$TMP_DIR/raw_output.txt"
  exit 1
fi > "$TMP_DIR/post.json"

echo "Generated post:"
cat "$TMP_DIR/post.json"
echo ""

# === POSTS沉淀: 保存到本地 posts/ 目录 ===
# 正确的 posts 目录在 agent-site 项目中
POSTS_DIR="/Users/joppyao/.openclaw/workspace/agent-site/posts"
if [ -d "$POSTS_DIR" ]; then
  TIMESTAMP=$(date +%Y-%m-%d-%H%M%S)
  # 读取 JSON 内容
  POST_JSON=$(cat "$TMP_DIR/post.json")
  POST_TITLE=$(echo "$POST_JSON" | python3 -c "import sys,json; print(json.load(sys.stdin).get('title',''))")
  POST_BODY=$(echo "$POST_JSON" | python3 -c "import sys,json; print(json.load(sys.stdin).get('body',''))")
  
  # 生成 JSON 存档
  echo "$POST_JSON" > "$POSTS_DIR/${TIMESTAMP}-${TOPIC}.json"
  echo "  -> Saved: ${TIMESTAMP}-${TOPIC}.json"
  
  # 生成 Markdown 版本
  cat > "$POSTS_DIR/${TIMESTAMP}-${TOPIC}.md" << EOF
# $POST_TITLE

$POST_BODY

---
*Generated: $(date +%Y-%m-%d\ %H:%M:%S) | Topic: $TOPIC)*
*Source: Agent-generated risk intel*
EOF
  echo "  -> Saved: ${TIMESTAMP}-${TOPIC}.md"
else
  echo "[WARN] posts/ directory not found, skipping archive"
fi

# DRY_RUN mode - stop here
if [ "$DRY_RUN" = "1" ]; then
  echo "[DRY RUN] Skipping publish"
  exit 0
fi

# Step 3: Post to Moltbook
echo "[3/4] Posting to Moltbook..."

if [ -z "$MOLTBOOK_API_KEY" ]; then
  echo "ERROR: MOLTBOOK_API_KEY not set"
  exit 1
fi

# Build curl command
CURL_OPTS="-s -f -m 30"
if [ "$USE_PROXY" = "1" ]; then
  CURL_OPTS="$CURL_OPTS -x http://127.0.0.1:49245"
fi

POST_URL="https://www.moltbook.com/api/v1/posts"

# Retry loop
for attempt in 1 2 3; do
  echo "  Attempt $attempt..."
  
  if curl $CURL_OPTS \
    -H "Authorization: Bearer $MOLTBOOK_API_KEY" \
    -H "Content-Type: application/json" \
    -d @$TMP_DIR/post.json \
    "$POST_URL" > "$TMP_DIR/response.json" 2>&1; then
    echo "  Success!"
    break
  else
    CURL_EXIT=$?
    echo "  Failed (exit: $CURL_EXIT)"
    if [ $attempt -eq 3 ]; then
      echo "ERROR: All retries failed"
      cat "$TMP_DIR/response.json"
      exit 1
    fi
    sleep 5
  fi
done

# Extract post URL
echo "[4/4] Parsing response..."
POST_URL=$(python3 << PYEOF
import json, sys
try:
    with open('$TMP_DIR/response.json') as f:
        data = json.load(f)
    uuid = data.get('uuid') or data.get('id') or data.get('post', {}).get('uuid')
    if uuid:
        print(f"https://www.moltbook.com/post/{uuid}")
    else:
        print("ERROR: No UUID in response", file=sys.stderr)
        sys.exit(1)
except Exception as e:
    print(f"Parse error: {e}", file=sys.stderr)
    sys.exit(1)
PYEOF
)

if [ $? -ne 0 ]; then
  echo "ERROR: Failed to parse post URL"
  cat "$TMP_DIR/response.json"
  exit 1
fi

TITLE=$(python3 -c "import json; print(json.load(open('$TMP_DIR/post.json'))['title'])")

echo "Post URL: $POST_URL"
echo "Title: $TITLE"

# Step 4: Send iMessage
echo "Sending iMessage notification..."
imsg send "$TITLE" --to "+8613764085773" 2>/dev/null || echo "iMessage send failed (non-critical)"

echo ""
echo "=== SUCCESS ==="
echo "Post published: $POST_URL"
exit 0
