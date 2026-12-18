#!/bin/bash
# One-shot repair for vault skill symlinks after the skills/ regroup.
#
# The Obsidian vault stores each skill as a symlink at
# Skills/<name>, pointing (relative path) at
# agenKic-hub/skills/<name>. The regroup moves every skill under
# agenKic-hub/skills/<group>/<name>, so each old symlink now points at a
# path that no longer exists. This script finds every symlink under the
# vault Skills directory that still targets the old flat path for a skill
# this repo owns, and repoints it at the new group path.
#
# ~/.claude/skills is itself a single symlink to the vault Skills
# directory, so repairing the vault symlinks repairs both sides at once.
#
# Pass --sweep to run a second repair instead. The sweep looks for links
# under the harness config directories ($HOME/.claude, $HOME/.claude-*,
# $HOME/.codex, $HOME/.agents, $HOME/.gemini/config and $HOME/.config/opencode).
# It repoints a link when its target holds the old repo name agenKic-sKills,
# or when the link is dangling and points into agenKic-hub. The new target must exist.
# Pass --providers to sync Antigravity provider symlinks (`GEMINI.md`,
# `config/hooks.json`, `config/mcp_config.json`, `config/skills`) for every
# instance under `$HOME/.t3/userdata/providers/antigravity/*` and
# `$HOME/.deva-code/userdata/providers/antigravity/*`.
set -u

DRY_RUN=0
SWEEP=0
PROVIDERS=0
for arg in "$@"; do
    case "$arg" in
        --dry-run) DRY_RUN=1 ;;
        --sweep) SWEEP=1 ;;
        --providers) PROVIDERS=1 ;;
        -h|--help)
            echo "usage: relink.sh [--sweep | --providers] [--dry-run]"
            exit 0
            ;;
        *)
            echo "unknown flag: $arg" >&2
            exit 1
            ;;
    esac
done

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
REPO_NAME="$(basename "$REPO_DIR")"
log() { printf '%s\n' "$*"; }

# Find where a repo-owned entry lives now. Skills sit under skills/<group>/<name>
# and workflows sit directly under workflows/. Prints the path, or nothing.
locate_in_repo() {
    local base="$1" cand
    for cand in "$REPO_DIR"/skills/*/"$base" "$REPO_DIR/workflows/$base"; do
        if [ -e "$cand" ]; then printf '%s' "$cand"; return 0; fi
    done
    return 1
}

# Repoint stale links under the harness config directories.
sweep_links() {
    local root link cur new base fixed=0 skipped=0 check link_dir
    for root in "$HOME/.claude" "$HOME"/.claude-* "$HOME/.codex" "$HOME/.agents" "$HOME/.gemini/config" "$HOME/.config/opencode"; do
        [ -d "$root" ] || continue
        # -H follows a symlinked root, such as ~/.claude. Depth 3 keeps the walk small.
        while IFS= read -r link; do
            [ -n "$link" ] || continue
            cur="$(readlink "$link")"
            case "$cur" in
                *agenKic-sKills*) ;;
                *agenKic-hub*) [ -e "$link" ] && continue ;;   # ours and healthy
                *)
                    if [ ! -e "$link" ]; then
                        log "skip: dangling link not owned by this repo: $link -> $cur"
                        skipped=$((skipped + 1))
                    fi
                    continue
                    ;;
            esac
            new="${cur//agenKic-sKills/agenKic-hub}"
            link_dir="$(cd -P "$(dirname "$link")" 2>/dev/null && pwd -P)" || link_dir="$(dirname "$link")"
            case "$new" in /*) check="$new" ;; *) check="$link_dir/$new" ;; esac
            if [ ! -e "$check" ]; then
                base="$(basename "$cur")"
                new="$(locate_in_repo "$base")" || new=""
                check="$new"
            fi
            if [ -z "$new" ] || [ ! -e "$check" ]; then
                log "skip: no target found in $REPO_DIR for $link -> $cur"
                skipped=$((skipped + 1))
                continue
            fi
            if [ "$new" = "$cur" ]; then continue; fi
            log "sweep: $link"
            log "  from: $cur"
            log "  to:   $new"
            if [ "$DRY_RUN" = 1 ]; then
                log "  [dry] would run: ln -sfn $new $link"
                fixed=$((fixed + 1))
            elif ln -sfn "$new" "$link"; then
                fixed=$((fixed + 1))
            else
                log "  warning: could not repoint $link"
                skipped=$((skipped + 1))
            fi
        done <<EOF
$(find -H "$root" -maxdepth 3 -type l 2>/dev/null)
EOF
    done
    if [ "$DRY_RUN" = 1 ]; then
        log "sweep finished (dry run): $fixed would be repointed, $skipped skipped"
    else
        log "sweep finished: $fixed repointed, $skipped skipped"
    fi
}

if [ "$SWEEP" = 1 ]; then
    sweep_links
    exit 0
fi

# Link one canonical Antigravity item into a provider instance without touching non-symlinks.
sync_provider_link() {
    local src="$1" dst="$2" cur
    if [ ! -e "$src" ] && [ ! -L "$src" ]; then
        log "skip: missing canonical source $src"
        return 0
    fi
    if [ -e "$dst" ] && [ ! -L "$dst" ]; then
        log "skip: $dst exists and is not a symlink, leaving it alone"
        PROVIDER_SKIPPED=$((PROVIDER_SKIPPED + 1))
        return 0
    fi
    if [ -L "$dst" ]; then
        cur="$(readlink "$dst")"
        if [ "$cur" = "$src" ]; then
            return 0
        fi
        log "provider link: $dst"
        log "  from: $cur"
    else
        log "provider create: $dst"
    fi
    log "  to:   $src"
    if [ "$DRY_RUN" = 1 ]; then
        log "  [dry] would run: ln -sfn $src $dst"
        PROVIDER_FIXED=$((PROVIDER_FIXED + 1))
    elif ln -sfn "$src" "$dst"; then
        PROVIDER_FIXED=$((PROVIDER_FIXED + 1))
    else
        log "  warning: could not link $dst"
        PROVIDER_SKIPPED=$((PROVIDER_SKIPPED + 1))
    fi
}

sync_providers() {
    local root inst
    PROVIDER_FIXED=0
    PROVIDER_SKIPPED=0
    for root in \
        "$HOME/.t3/userdata/providers/antigravity" \
        "$HOME/.deva-code/userdata/providers/antigravity"; do
        [ -d "$root" ] || continue
        for inst in "$root"/*; do
            [ -d "$inst" ] || continue
            sync_provider_link "$HOME/.gemini/GEMINI.md" "$inst/GEMINI.md"
            if [ -d "$inst/config" ] || [ "$DRY_RUN" = 0 ]; then
                [ -d "$inst/config" ] || mkdir -p "$inst/config"
                sync_provider_link "$HOME/.gemini/config/hooks.json" "$inst/config/hooks.json"
                sync_provider_link "$HOME/.gemini/config/mcp_config.json" "$inst/config/mcp_config.json"
                sync_provider_link "$HOME/.gemini/config/skills" "$inst/config/skills"
            fi
        done
    done
    if [ "$DRY_RUN" = 1 ]; then
        log "providers finished (dry run): $PROVIDER_FIXED would be updated, $PROVIDER_SKIPPED skipped"
    else
        log "providers finished: $PROVIDER_FIXED updated, $PROVIDER_SKIPPED skipped"
    fi
}

if [ "$PROVIDERS" = 1 ]; then
    sync_providers
    exit 0
fi

# The vault root is not hardcoded. The VAULT_SKILLS env var overrides.
# Without an override, the script uses the repo parent when the repo sits
# inside a vault Skills directory, and exits with guidance otherwise.
if [ -z "${VAULT_SKILLS:-}" ]; then
    parent="$(dirname "$REPO_DIR")"
    case "$(basename "$parent")" in
      Skills|skills) VAULT_SKILLS="$parent" ;;
      *)
        log "cannot locate the vault Skills directory from $REPO_DIR"
        log "set VAULT_SKILLS=/path/to/vault/Skills and rerun"
        exit 1
        ;;
    esac
fi

# A relative target only resolves when the repo is a direct child of
# VAULT_SKILLS. Fall back to the absolute repo path otherwise.
if [ "$(dirname "$REPO_DIR")" = "$VAULT_SKILLS" ]; then
    TARGET_BASE="$REPO_NAME"
else
    TARGET_BASE="$REPO_DIR"
fi

if [ ! -d "$VAULT_SKILLS" ]; then
    log "vault Skills directory not found, nothing to do: $VAULT_SKILLS"
    exit 0
fi

if [ ! -d "$REPO_DIR/skills" ]; then
    log "repo skills directory not found: $REPO_DIR/skills"
    exit 1
fi

any=0
for group_dir in "$REPO_DIR"/skills/*/; do
    [ -d "$group_dir" ] || continue
    group="$(basename "$group_dir")"
    for skill_dir in "$group_dir"*/; do
        [ -d "$skill_dir" ] || continue
        name="$(basename "$skill_dir")"
        new_target="$TARGET_BASE/skills/$group/$name"
        link_path="$VAULT_SKILLS/$name"

        if [ -L "$link_path" ]; then
            current_target="$(readlink "$link_path")"
            if [ "$current_target" = "$new_target" ]; then
                continue
            fi
            any=1
            log "relink: $name"
            log "  from: $current_target"
            log "  to:   $new_target"
            if [ "$DRY_RUN" = 1 ]; then
                log "  [dry] would run: ln -sfn $new_target $link_path"
            else
                ln -sfn "$new_target" "$link_path"
                [ -e "$link_path" ] || log "  warning: $name still does not resolve"
            fi
        elif [ -e "$link_path" ]; then
            log "skip: $name exists and is not a symlink, leaving it alone"
        else
            any=1
            log "create: $name -> $new_target"
            if [ "$DRY_RUN" = 1 ]; then
                log "  [dry] would run: ln -sn $new_target $link_path"
            else
                ln -sn "$new_target" "$link_path"
                [ -e "$link_path" ] || log "  warning: $name still does not resolve"
            fi
        fi
    done
done

if [ "$any" = 0 ]; then
    log "nothing to relink, every skill symlink already resolves"
fi

log ""
log "done."
