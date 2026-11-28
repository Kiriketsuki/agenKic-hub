#!/usr/bin/env bash
# Shared helpers for the Codex wrappers. Source this file, do not run it.
#
# Codex 0.164 parses any non-empty hook stdout as JSON. Claude hooks print
# plain text on stdout, and Codex then reports "hook returned invalid
# pre-tool-use JSON output" and runs the tool anyway. The helpers below
# capture the target hook output and turn it into output Codex accepts.

# run_target <script> <payload>
# Runs the Claude hook with the payload on stdin. Sets T_OUT, T_ERR and T_RC.
# A failing target never aborts the caller, because set -e does not see it.
run_target() {
  local errfile
  errfile="$(mktemp)"
  T_RC=0
  T_OUT="$(printf '%s\n' "$2" | bash "$1" 2>"$errfile")" || T_RC=$?
  T_ERR="$(cat "$errfile")"
  rm -f "$errfile"
}

# is_json_object <text>
# True when the text is one valid JSON object.
is_json_object() {
  [ -n "$1" ] && printf '%s' "$1" | jq -s -e 'length == 1 and (.[0] | type == "object")' >/dev/null 2>&1
}

# emit_pre_tool_use
# Prints the Codex PreToolUse result for the last run_target call.
# Exit 2 becomes a deny with the hook message as the reason. Valid JSON
# passes through. Plain text goes to stderr. An allow prints nothing,
# because Codex 0.164 rejects permissionDecision "allow" without updatedInput.
# Returns the exit code the wrapper must use.
emit_pre_tool_use() {
  local reason
  if [ "$T_RC" -eq 2 ]; then
    reason="${T_ERR:-$T_OUT}"
    [ -n "$reason" ] || reason="Blocked by a guard hook with no message."
    jq -n --arg r "$reason" '{
      hookSpecificOutput: {
        hookEventName: "PreToolUse",
        permissionDecision: "deny",
        permissionDecisionReason: $r
      }
    }'
    return 0
  fi
  [ -z "$T_ERR" ] || printf '%s\n' "$T_ERR" >&2
  if [ "$T_RC" -ne 0 ]; then
    [ -z "$T_OUT" ] || printf '%s\n' "$T_OUT" >&2
    return "$T_RC"
  fi
  if is_json_object "$T_OUT"; then
    printf '%s\n' "$T_OUT"
  elif [ -n "$T_OUT" ]; then
    printf '%s\n' "$T_OUT" >&2
  fi
  return 0
}

# emit_post_tool_use
# Prints the Codex PostToolUse result for the last run_target call.
# Exit 2 keeps exit 2 and moves the hook message to stderr, which Codex
# shows to the model as feedback. Plain text on stdout goes to stderr.
# Returns the exit code the wrapper must use.
emit_post_tool_use() {
  if [ "$T_RC" -eq 2 ]; then
    { [ -z "$T_OUT" ] || printf '%s\n' "$T_OUT"; [ -z "$T_ERR" ] || printf '%s\n' "$T_ERR"; } >&2
    return 2
  fi
  [ -z "$T_ERR" ] || printf '%s\n' "$T_ERR" >&2
  if [ "$T_RC" -ne 0 ]; then
    [ -z "$T_OUT" ] || printf '%s\n' "$T_OUT" >&2
    return "$T_RC"
  fi
  if is_json_object "$T_OUT"; then
    printf '%s\n' "$T_OUT"
  elif [ -n "$T_OUT" ]; then
    printf '%s\n' "$T_OUT" >&2
  fi
  return 0
}
