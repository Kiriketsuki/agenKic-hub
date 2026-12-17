#!/usr/bin/env bash
# Stop hook: run the project's verify script before Claude ends its turn.
# If the project has an executable .claude/verify.sh, this hook runs it from the project root
# with stdin closed (< /dev/null) and failure output bounded to 40 lines / 8000 bytes.
# STOP_VERIFY_MAX_TRIES (default 1) bounds how many failed stops block before allowing stop.
# Fails open and silent when jq is missing.

command -v jq >/dev/null 2>&1 || exit 0

INPUT=$(cat)
CWD=$(jq -r '.cwd // empty' <<<"$INPUT" 2>/dev/null)
[ -n "$CWD" ] && [ -d "$CWD" ] || CWD="."
ACTIVE=$(jq -r '.stop_hook_active // false' <<<"$INPUT" 2>/dev/null)
SESSION_ID=$(jq -r '.session_id // empty' <<<"$INPUT" 2>/dev/null)
SAFE_SESSION=$(printf '%s' "$SESSION_ID" | tr -cd 'A-Za-z0-9._-')

STATE_DIR="${XDG_RUNTIME_DIR:-/tmp}"
[ -d "$STATE_DIR" ] && [ -w "$STATE_DIR" ] || STATE_DIR="/tmp"
STATE_FILE=""
if [ -n "$SAFE_SESSION" ]; then
  STATE_FILE="$STATE_DIR/stop-verify-gate-$SAFE_SESSION"
fi

MAX_TRIES="${STOP_VERIFY_MAX_TRIES:-1}"
case "$MAX_TRIES" in
  ''|*[!0-9]*) MAX_TRIES=1 ;;
esac
[ "$MAX_TRIES" -ge 1 ] || MAX_TRIES=1

ROOT=$(git -C "$CWD" rev-parse --show-toplevel 2>/dev/null || true)
[ -n "$ROOT" ] || ROOT="$CWD"
[ -n "${CLAUDE_PROJECT_DIR:-}" ] && [ -d "$CLAUDE_PROJECT_DIR" ] && ROOT="$CLAUDE_PROJECT_DIR"

VERIFY="$ROOT/.claude/verify.sh"
[ -f "$VERIFY" ] && [ -x "$VERIFY" ] || exit 0

if OUTPUT=$(cd "$ROOT" && "$VERIFY" < /dev/null 2>&1); then
  [ -n "$STATE_FILE" ] && rm -f "$STATE_FILE"
  exit 0
fi

TAIL=$(printf '%s\n' "$OUTPUT" | tail -n 40 | tail -c 8000)
[ -n "$TAIL" ] || TAIL="verify.sh failed with no output."

ALLOW_STOP=0
if [ "$MAX_TRIES" -le 1 ] || [ -z "$STATE_FILE" ]; then
  [ "$ACTIVE" = "true" ] && ALLOW_STOP=1
else
  COUNT=0
  if [ "$ACTIVE" = "true" ] && [ -f "$STATE_FILE" ]; then
    RAW_COUNT=$(cat "$STATE_FILE" 2>/dev/null || echo 0)
    case "$RAW_COUNT" in
      ''|*[!0-9]*) COUNT=0 ;;
      *) COUNT="$RAW_COUNT" ;;
    esac
  fi
  COUNT=$((COUNT + 1))
  printf '%s\n' "$COUNT" > "$STATE_FILE" 2>/dev/null || true
  if [ "$COUNT" -gt "$MAX_TRIES" ]; then
    ALLOW_STOP=1
  fi
fi

if [ "$ALLOW_STOP" -eq 1 ]; then
  jq -n --arg tail "$TAIL" \
    '{systemMessage: ("verify.sh still fails. The stop is allowed to avoid a loop. Last output:\n" + $tail)}'
  exit 0
fi

jq -n --arg tail "$TAIL" \
  '{decision: "block", reason: ("verify.sh failed. Fix the failures and try again. Last output:\n" + $tail)}'
exit 0
