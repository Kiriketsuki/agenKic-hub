#!/usr/bin/env bash
# PreToolUse hook: Bash
# Verifies offline that GH_TOKEN or the active gh account matches the remote owner before git push.
# Useful when one machine holds both a personal and a work GitHub account.
# Safety hook: fails closed when jq is missing, so a push never runs under the wrong account.
# Settings should add `"if": "Bash(git push *)"`. The case check below is a backstop.
#
# Configure the owner-to-account mapping in the case block below. Each case
# pattern matches a substring of the origin remote URL. The target is the gh
# account login required for the push. Unknown remotes pass through untouched.

if ! command -v jq >/dev/null 2>&1; then
  echo "[pre-push-auth] jq is missing. Install jq so this safety hook can run." >&2
  exit 2
fi

input=$(cat)
cmd=$(jq -r '.tool_input.command // ""' <<<"$input")
cwd=$(jq -r '.cwd // ""' <<<"$input")
[ -n "$cwd" ] && [ -d "$cwd" ] || cwd="."

# Read the active github.com account from local `gh auth status` output without network calls.
active_github_account() {
  gh auth status 2>&1 | awk '
    /^[^[:space:]]/ {
      in_gh = ($1 == "github.com")
      if (!in_gh) cand = ""
    }
    /to github\.com (account|as) / {
      if (in_gh || index($0, "github.com") > 0) {
        for (i = 1; i < NF; i++) {
          if (($i == "account" || $i == "as") && $(i-1) == "github.com") {
            cand = $(i+1)
            if (fallback == "") fallback = cand
            break
          }
        }
      }
      next
    }
    cand != "" && /Active account:[[:space:]]*true/ {
      print cand
      found = 1
      exit
    }
    cand != "" && /Active account:[[:space:]]*false/ {
      saw_false = 1
      cand = ""
    }
    END {
      if (!found && !saw_false && fallback != "") {
        print fallback
      }
    }
  '
}

case "$cmd" in
  *"git push"*)
    # Follow each plain `cd DIR` before the first push, because the push runs there.
    # A folder that is a variable or does not exist yet stays unknown, so the last known one counts.
    nl=$'\n'
    cd_re="(^|[;&|($nl])[[:space:]]*cd[[:space:]]+(\"([^\"\$\`]+)\"|'([^'\$\`]+)'|([^[:space:];&|\"'\$\`]+))[[:space:]]*(&&|;|$nl)"
    dir="$cwd"
    before="${cmd%%git push*}"
    while [[ "$before" =~ $cd_re ]]; do
      to="${BASH_REMATCH[3]}${BASH_REMATCH[4]}${BASH_REMATCH[5]}"
      before="${before#*"${BASH_REMATCH[0]}"}"
      case "$to" in
        [~] | [~]/*) to="$HOME${to#[~]}" ;;
        /* | [A-Za-z]:*) ;;
        *) to="$dir/$to" ;;
      esac
      [ -d "$to" ] && dir="$to"
    done
    remote=$(git -C "$dir" remote get-url origin 2>/dev/null)
    # A push cannot work in a folder without an origin, so a `cd` to one was only text. Check cwd then.
    if [ -z "$remote" ]; then
      dir="$cwd"
      remote=$(git -C "$dir" remote get-url origin 2>/dev/null)
    fi
    case "$remote" in
      # EDIT ME: map remote owner substrings to gh account logins.
      *my-work-org*)      target="my-work-account" ;;
      *my-personal-name*) target="my-personal-account" ;;
      *)                  exit 0 ;;  # unknown remote, do not interfere
    esac

    # An inline token decides the account of its own push, so check it before the session token.
    # Remove each checked push. A push that is left has no inline token and needs the session check.
    inline_re='(^|[[:space:];&|(])GH_TOKEN=["'"'"']?\$\(gh[[:space:]]+auth[[:space:]]+token[[:space:]]+--user[[:space:]=]+["'"'"']?([^"'"'"');&|[:space:]]+)["'"'"']?\)["'"'"']?([[:space:]]+[A-Za-z_][A-Za-z0-9_]*=[^[:space:]]*)*[[:space:]]+git[[:space:]]+push'
    push_re='git([[:space:]]+-[^[:space:]]+([[:space:]]+[^-[:space:]][^[:space:]]*)?)*[[:space:]]+push'
    target_token=$(env -u GH_TOKEN gh auth token --user "$target" 2>/dev/null)
    fix="Run: GH_TOKEN=\"\$(gh auth token --user \"$target\")\" git push ... (checked the origin of $dir)"
    rest="$cmd"
    each=""
    while [[ "$rest" =~ $inline_re ]]; do
      inline_push="${BASH_REMATCH[0]}"
      inline_user="${BASH_REMATCH[2]}"
      if [ "$inline_user" != "$target" ]; then
        echo "[pre-push-auth] Inline GH_TOKEN user ($inline_user) does not match $target. $fix" >&2
        exit 2
      fi
      if [ -z "$target_token" ]; then
        echo "[pre-push-auth] gh has no token for $target. Sign in with: gh auth login" >&2
        exit 2
      fi
      rest="${rest/"$inline_push"/ }"
      each=". Put the token before each git push. If the other git push is only text, run the push as its own command."
    done
    [[ "$rest" =~ $push_re ]] || exit 0

    if [ -n "${GH_TOKEN:-}" ]; then
      if [ -n "$target_token" ] && [ "$GH_TOKEN" = "$target_token" ]; then
        exit 0
      fi
      echo "[pre-push-auth] GH_TOKEN does not match $target. $fix$each" >&2
      exit 2
    fi

    active=$(active_github_account)
    if [ "$active" != "$target" ]; then
      echo "[pre-push-auth] Active gh account (${active:-none}) does not match $target. $fix$each" >&2
      exit 2
    fi
    ;;
esac

exit 0
