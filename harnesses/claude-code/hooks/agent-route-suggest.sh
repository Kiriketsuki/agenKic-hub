#!/usr/bin/env bash
# PreToolUse hook: Agent
# Adds a soft note about agent choice when a subagent starts.
# Suggestion hook: fails open and silent when jq is missing.
# A cooldown stops the note from firing on every call in a parallel batch.

command -v jq >/dev/null 2>&1 || exit 0

INPUT=$(cat)
SESSION_ID=$(jq -r '.session_id // empty' <<<"$INPUT" 2>/dev/null)
SESSION_KEY=$(printf '%s' "$SESSION_ID" | tr -cd 'A-Za-z0-9_.-')
COOLDOWN_FILE="${XDG_RUNTIME_DIR:-/tmp}/agent-route-suggest-${SESSION_KEY:-$UID}"
COOLDOWN_SECS=60

if [ -f "$COOLDOWN_FILE" ]; then
  LAST=$(cat "$COOLDOWN_FILE" 2>/dev/null || echo 0)
  NOW=$(date +%s)
  [[ "$LAST" =~ ^[0-9]+$ ]] || LAST=0
  [ $((NOW - LAST)) -lt "$COOLDOWN_SECS" ] && exit 0
fi

SUBAGENT_TYPE=$(jq -r '.tool_input.subagent_type // empty' <<<"$INPUT" 2>/dev/null)

# The caller already chose a subagent type, so stay quiet.
[ -n "$SUBAGENT_TYPE" ] && exit 0

NUDGE="[Agent Route] The call sets no subagent_type, so it uses general-purpose. Consider a specialist: Explore (search), Plan (architecture), diagnosis (bugs), Senior Developer (implementation) or Code Reviewer (review). See /agent-route."

jq -n --arg ctx "$NUDGE" \
  '{hookSpecificOutput: {hookEventName: "PreToolUse", additionalContext: $ctx}}'
date +%s > "$COOLDOWN_FILE" 2>/dev/null

exit 0
