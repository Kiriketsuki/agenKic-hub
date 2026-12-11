#!/usr/bin/env bash
# agentic-hub installer. Linux, macOS, and Git Bash on Windows.
# Usage: ./setup.sh [--profile answers.yml] [--dry-run] [--force]
# Exits non-zero when any step fails.
# Bash 3.2 compatible. No associative arrays, no readlink -f.
set -u

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
COMPONENTS_DIR="$SCRIPT_DIR/components"
EXAMPLE_ANSWERS="$SCRIPT_DIR/answers.example.yml"
ANSWERS_TMP="$(mktemp)"
REPO_REAL="$(cd "$REPO_DIR" && pwd -P)"
DRY_RUN=0
FORCE=0
FAILURES=0
# Names of the components that the link guard skipped, comma separated.
SKIPPED=""
PROFILE=""
# PROBE_TMP names the probe link while it exists. The EXIT trap removes it, so
# a run stopped by Ctrl-C or TERM leaves no probe in a synced vault.
PROBE_TMP=""
cleanup() {
    rm -f "$ANSWERS_TMP"
    if [ -n "$PROBE_TMP" ] && [ -L "$PROBE_TMP" ]; then rm -f "$PROBE_TMP"; fi
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

log() { printf '%s\n' "$*"; }
die() { printf 'error: %s\n' "$*" >&2; exit 1; }

is_windows() {
    case "$(uname -s)" in MINGW*|MSYS*|CYGWIN*) return 0 ;; *) return 1 ;; esac
}

# Expand a leading ~ to $HOME. Targets in manifests use ~ for portability.
expand_home() {
    # shellcheck disable=SC2088  # The tilde is a case pattern, not a path.
    case "$1" in
        "~") printf '%s' "$HOME" ;;
        "~/"*) printf '%s' "$HOME/${1#\~/}" ;;
        *) printf '%s' "$1" ;;
    esac
}

# Parse a flat "key: value" file into "key=value" lines in ANSWERS_TMP.
load_answers() {
    [ -f "$1" ] || die "profile not found: $1"
    sed -n 's/^[[:space:]]*\([A-Za-z_][A-Za-z0-9_]*\)[[:space:]]*:[[:space:]]*\(.*\)$/\1=\2/p' "$1" \
        | sed 's/[[:space:]]*$//; s/^\([^=]*\)="\(.*\)"$/\1=\2/' > "$ANSWERS_TMP"
}

get_answer() {
    sed -n "s/^$1=//p" "$ANSWERS_TMP" | head -n 1
}

# Count a failure and keep going. main() exits non-zero at the end when any failed.
fail() {
    log "  FAILED: $*"
    FAILURES=$((FAILURES + 1))
}

# Print an unused backup name. The first backup is <path>.bak. When that name is
# taken, use <path>.bak.<YYYYmmddHHMMSS>. An older backup is never overwritten.
backup_name() {
    local path="$1" cand ts n
    cand="$path.bak"
    if [ ! -e "$cand" ] && [ ! -L "$cand" ]; then printf '%s' "$cand"; return; fi
    ts="$(date +%Y%m%d%H%M%S)"
    cand="$path.bak.$ts"
    n=0
    while [ -e "$cand" ] || [ -L "$cand" ]; do
        n=$((n + 1))
        cand="$path.bak.$ts.$n"
    done
    printf '%s' "$cand"
}

# Move a real file or directory aside. Returns 1 when the move fails.
do_backup() {
    local path="$1" to
    to="$(backup_name "$path")"
    if [ "$DRY_RUN" = 1 ]; then log "  [dry] backup $path -> $to"; return 0; fi
    if mv "$path" "$to"; then
        log "  backed up $path -> $to"
    else
        fail "cannot back up $path"
        return 1
    fi
}

# True when two files, or two directory trees, hold the same bytes.
same_content() {
    if [ -d "$1" ] && [ -d "$2" ]; then
        diff -rq "$1" "$2" >/dev/null 2>&1
    elif [ -f "$1" ] && [ -f "$2" ]; then
        cmp -s "$1" "$2"
    else
        return 1
    fi
}

# Print the absolute, physical path that a symlink points at. A dangling link
# prints its target as written, made absolute. The link text resolves from the
# physical directory of the link, because a ".." climbs the physical tree.
link_dest_abs() {
    local link="$1" t base d
    t="$(readlink "$link")"
    t="${t%/}"
    if ! is_abs_path "$t"; then
        base="$(phys_dir "$(dirname "$link")")" || base="$(dirname "$link")"
        t="$base/$t"
    fi
    if d="$(phys_dir "$(dirname "$t")")"; then
        printf '%s/%s' "$d" "$(basename "$t")"
    else
        printf '%s' "$t"
    fi
}

# True when $1 is an absolute path. Git Bash can print a C:/ form.
is_abs_path() {
    case "$1" in /*|[A-Za-z]:/*) return 0 ;; *) return 1 ;; esac
}

# Print the physical path of an existing directory. Fails when it is missing.
# cd -P passes the path to chdir, so a ".." after a link climbs the physical
# tree and not the text of the path.
phys_dir() {
    (cd -P "$1" 2>/dev/null && pwd -P)
}

# Print the physical path of an existing file or directory.
phys_path() {
    local d
    d="$(phys_dir "$(dirname "$1")")" || return 1
    printf '%s/%s' "$d" "$(basename "$1")"
}

# Print the physical form of a directory that may not exist yet. The nearest
# existing parent resolves, and the missing part follows as written.
phys_dir_any() {
    local p="$1" rest="" base
    while [ ! -d "$p" ]; do
        case "$p" in /|.) return 1 ;; esac
        rest="/$(basename "$p")$rest"
        p="$(dirname "$p")"
    done
    base="$(phys_dir "$p")" || return 1
    printf '%s%s' "${base%/}" "$rest"
}

# Print the relative path from directory $1 to path $2. Both are absolute and
# physical. Bash 3.2 has no realpath --relative-to, so the loop climbs from $1
# until it reaches a common parent.
rel_path() {
    local from="$1" to="$2" up="" rest
    while [ "$from" != "/" ]; do
        case "$to/" in "$from/"*) break ;; esac
        from="$(dirname "$from")"
        up="../$up"
    done
    if [ "$from" = "/" ]; then rest="${to#/}"; else rest="${to#"$from"}"; rest="${rest#/}"; fi
    printf '%s%s' "$up" "${rest:-.}"
}

# Print the text of a link in directory $2 that points at $1.
# When $2 is inside a git work tree and $1 is inside the same tree, the text is
# relative. A synced tree, such as a vault that ~/.claude/skills resolves to,
# then stays valid on another machine. In every other case the text is $1.
# $2 may not exist yet. Its nearest existing parent then decides the tree.
# A note goes to stderr when an error forces an absolute link, because the
# caller captures stdout. No work tree, or a source outside the tree, gives an
# absolute link by design and logs no note.
link_text() {
    local src="$1" dir="$2" dir_real base src_real top err
    if ! command -v git >/dev/null 2>&1; then
        log "  note: git not found, so the link to $src is absolute" >&2
        printf '%s' "$src"; return
    fi
    if ! dir_real="$(phys_dir_any "$dir")" || ! src_real="$(phys_path "$src")"; then
        log "  note: cannot resolve $dir or $src, so the link to $src is absolute" >&2
        printf '%s' "$src"; return
    fi
    base="$dir_real"
    while [ ! -d "$base" ]; do base="$(dirname "$base")"; done
    # stdout and stderr stay apart. A warning on stderr from a call that
    # succeeds must not become part of the path.
    if ! top="$(git -C "$base" rev-parse --show-toplevel 2>/dev/null)"; then
        err="$(git -C "$base" rev-parse --show-toplevel 2>&1 >/dev/null)"
        case "$err" in
            *"not a git repository"*) ;;
            *) log "  note: git failed in $base, so the link to $src is absolute: $err" >&2 ;;
        esac
        printf '%s' "$src"; return
    fi
    if ! top="$(phys_dir "$top")"; then
        log "  note: cannot resolve the work tree of $base, so the link to $src is absolute" >&2
        printf '%s' "$src"; return
    fi
    case "$src_real" in
        "$top"/*) rel_path "$dir_real" "$src_real"; return ;;
    esac
    printf '%s' "$src"
}

# Check that a relative link can be made next to $2, before the installer
# removes anything at $2. A relative link has no fallback, so a failed create
# after the removal would leave no link at all.
# A killed run with the same PID can leave a link at the probe name. The probe
# removes that link first, because ln fails on a name that exists.
probe_link() {
    local want="$1" dst="$2" rc=0
    PROBE_TMP="$(dirname "$dst")/.$(basename "$dst").probe.$$"
    if [ -L "$PROBE_TMP" ]; then rm -f "$PROBE_TMP" || rc=1; fi
    if [ "$rc" = 0 ]; then
        if is_windows; then
            MSYS=winsymlinks:nativestrict ln -s "$want" "$PROBE_TMP" 2>/dev/null || rc=1
        else
            ln -s "$want" "$PROBE_TMP" 2>/dev/null || rc=1
        fi
    fi
    if [ -L "$PROBE_TMP" ]; then rm -f "$PROBE_TMP"; fi
    PROBE_TMP=""
    return "$rc"
}

# True when a Windows path holds a %...% pair. cmd /c expands %NAME% inside a
# quoted path when NAME is set, so mklink would make a link to the wrong place.
has_cmd_var() {
    case "$1" in *%*%*) return 0 ;; esac
    return 1
}

# True when make_link cannot use the junction fallback for directory $1 at $2.
# The fallback runs cmd /c mklink /J, which a %...% pair in a path breaks.
junction_blocked() {
    is_windows && [ -d "$1" ] || return 1
    has_cmd_var "$(cygpath -w "$1")" || has_cmd_var "$(cygpath -w "$2")"
}

# True when the link at $1 already gives the wanted result for source $2.
# $3 is the wanted link text. A link counts as correct when its text is $3, or
# when it resolves to $2 and has the same form, relative or absolute, as $3.
# A relative link that works is then kept, and an absolute link inside a tree
# is rewritten as relative.
link_is_correct() {
    local dst="$1" src="$2" want="$3" cur src_real
    cur="$(readlink "$dst")"
    cur="${cur%/}"
    [ "$cur" = "$want" ] && return 0
    if is_abs_path "$cur"; then is_abs_path "$want" || return 1
    else ! is_abs_path "$want" || return 1
    fi
    src_real="$(phys_path "$src")" || return 1
    [ "$(link_dest_abs "$dst")" = "$src_real" ]
}

# Decide what to do with whatever sits at dst before we write src there.
# Returns 0 when the caller may write. Returns 1 when the caller must skip,
# because the target is already right, is a foreign link, or is a real
# directory that differs from src. $3 is the wanted link text. It defaults to src.
clear_target() {
    local src="$1" dst="$2" want="${3:-$1}" cur abs
    if [ -L "$dst" ]; then
        cur="$(readlink "$dst")"
        if [ ! -e "$dst" ]; then
            log "  dangling link $dst -> $cur, replacing"
        elif link_is_correct "$dst" "$src" "$want"; then
            log "  link already correct: $dst"
            return 1
        else
            abs="$(link_dest_abs "$dst")"
            case "$abs" in
                "$REPO_REAL"/*) ;;
                *)
                    if [ "$FORCE" = 1 ]; then
                        log "  --force: replacing link $dst (old target: $cur)"
                    else
                        log "  skip: $dst is a link to $cur, outside this repo. Use --force to replace it"
                        return 1
                    fi
                    ;;
            esac
        fi
        if [ "$DRY_RUN" = 1 ]; then log "  [dry] remove link $dst"; return 0; fi
        rm -f "$dst" || { fail "cannot remove link $dst"; return 1; }
        return 0
    fi
    if [ -d "$dst" ]; then
        # A parent symlink can make dst the source directory itself. Then the
        # contents match and a removal would delete the repo copy.
        if [ -d "$src" ] && [ "$(cd "$dst" && pwd -P)" = "$(cd "$src" && pwd -P)" ]; then
            log "  skip: $dst resolves to the source directory itself"
            return 1
        fi
        if same_content "$src" "$dst"; then
            if [ "$DRY_RUN" = 1 ]; then log "  [dry] remove identical directory $dst"; return 0; fi
            rm -rf "$dst" || { fail "cannot remove $dst"; return 1; }
            log "  removed directory $dst (identical to the repo copy)"
            return 0
        fi
        if [ "$FORCE" = 1 ]; then
            do_backup "$dst" || return 1
            return 0
        fi
        log "  differs, merge by hand: $dst is a real directory that differs from $src. Use --force to back it up and replace it"
        return 1
    fi
    if [ -e "$dst" ]; then
        local dst_real src_real
        dst_real="$(phys_path "$dst" 2>/dev/null || true)"
        src_real="$(phys_path "$src" 2>/dev/null || true)"
        if [ -n "$dst_real" ] && [ "$dst_real" = "$src_real" ]; then
            log "  skip: $dst resolves to the source file itself"
            return 1
        fi
        if same_content "$src" "$dst"; then
            if [ "$DRY_RUN" = 1 ]; then log "  [dry] replace identical file $dst"; return 0; fi
            rm -f "$dst" || { fail "cannot remove $dst"; return 1; }
            return 0
        fi
        do_backup "$dst" || return 1
    fi
    return 0
}

# Create a symlink. On Windows, fall back to a junction for a directory or a
# copy for a file when symlink creation fails (needs Developer Mode or admin).
# A relative link has no fallback, because a junction is always absolute and a
# copy adds a real file to the tree.
make_link() {
    local src="$1" dst="$2" want
    want="$(link_text "$src" "$(dirname "$dst")")"
    if [ "$DRY_RUN" != 1 ] && [ "$want" != "$src" ] \
        && ! { [ -L "$dst" ] && [ -e "$dst" ] && link_is_correct "$dst" "$src" "$want"; }; then
        mkdir -p "$(dirname "$dst")" || { fail "cannot create directory $(dirname "$dst")"; return 0; }
        if ! probe_link "$want" "$dst"; then
            fail "cannot create the relative link $dst -> $want. Turn on Developer Mode or use an admin shell"
            return 0
        fi
    fi
    # When the junction fallback cannot run, a probe shows first that a symlink
    # works. Otherwise clear_target would remove the old link, and the run
    # would end with no link at all.
    if [ "$DRY_RUN" != 1 ] && [ "$want" = "$src" ] && junction_blocked "$src" "$dst"         && ! { [ -L "$dst" ] && [ -e "$dst" ] && link_is_correct "$dst" "$src" "$want"; }; then
        mkdir -p "$(dirname "$dst")" || { fail "cannot create directory $(dirname "$dst")"; return 0; }
        if ! probe_link "$want" "$dst"; then
            fail "cannot link $dst. A symlink needs Developer Mode, and cmd expands the %...% in the path"
            return 0
        fi
    fi
    clear_target "$src" "$dst" "$want" || return 0
    [ "$DRY_RUN" = 1 ] && { log "  [dry] link $dst -> $want"; return 0; }
    mkdir -p "$(dirname "$dst")" || { fail "cannot create directory $(dirname "$dst")"; return 0; }
    if is_windows; then
        # nativestrict makes ln -s create a real Windows symlink or fail.
        if MSYS=winsymlinks:nativestrict ln -s "$want" "$dst" 2>/dev/null; then
            log "  link $dst -> $want"
        elif [ "$want" != "$src" ]; then
            fail "cannot create the relative link $dst -> $want. Turn on Developer Mode or use an admin shell"
        elif [ -d "$src" ]; then
            local wsrc wdst
            wsrc="$(cygpath -w "$src")"; wdst="$(cygpath -w "$dst")"
            if has_cmd_var "$wsrc" || has_cmd_var "$wdst"; then
                fail "cannot make a junction for $dst, because cmd expands the %...% in the path"
            elif cmd //c mklink //J "$wdst" "$wsrc" >/dev/null 2>&1; then
                log "  junction (fallback) $dst -> $src"
            else
                fail "junction failed for $dst"
            fi
        else
            if cp "$src" "$dst"; then log "  copy (fallback) $dst"; else fail "copy failed for $dst"; fi
        fi
    else
        if ln -s "$want" "$dst"; then
            log "  link $dst -> $want"
        else
            fail "ln -s failed: $dst -> $want"
        fi
    fi
}

# Escape a value for the replacement side of a sed s||| command.
# Backslash and ampersand are special in a replacement. The pipe is our delimiter.
sed_escape() {
    printf '%s' "$1" | sed -e 's/[\\&|]/\\&/g'
}

# Substitute {{key}} placeholders from the answers file into dst.
# Fails, and writes nothing, when a placeholder has no answer.
render_template() {
    local src="$1" dst="$2" sedfile tmp k v left
    sedfile="$(mktemp)"; tmp="$(mktemp)"
    while IFS='=' read -r k v; do
        [ -n "$k" ] || continue
        printf 's|{{%s}}|%s|g\n' "$k" "$(sed_escape "$v")" >> "$sedfile"
    done < "$ANSWERS_TMP"
    if ! sed -f "$sedfile" "$src" > "$tmp"; then
        fail "sed failed while rendering $src"
        rm -f "$sedfile" "$tmp"
        return 0
    fi
    left="$(grep -o '{{[^}]*}}' "$tmp" | sort -u | tr '\n' ' ')"
    if [ -n "$left" ]; then
        fail "unresolved placeholder(s) in $src: $left"
        rm -f "$sedfile" "$tmp"
        return 0
    fi
    write_file "$tmp" "$dst" render
    rm -f "$sedfile" "$tmp" 2>/dev/null
    return 0
}

# Write the file at $1 to $2. Skips an identical file, keeps older backups,
# and counts a failure. $3 names the action in the log.
write_file() {
    local from="$1" dst="$2" verb="$3"
    if [ -f "$dst" ] && [ ! -L "$dst" ] && cmp -s "$from" "$dst"; then
        log "  unchanged $dst"
        return 0
    fi
    clear_target "$from" "$dst" || return 0
    if [ "$DRY_RUN" = 1 ]; then log "  [dry] $verb $dst"; return 0; fi
    mkdir -p "$(dirname "$dst")" || { fail "cannot create directory $(dirname "$dst")"; return 0; }
    if [ "$verb" = render ]; then
        if mv "$from" "$dst"; then log "  rendered $dst"; else fail "cannot write $dst"; fi
    else
        if cp "$from" "$dst"; then log "  copy $dst"; else fail "cannot copy to $dst"; fi
    fi
}

install_file() {
    local src="$1" dst="$2"
    case "$src" in
        *.tmpl) render_template "$src" "${dst%.tmpl}" ;;
        *) write_file "$src" "$dst" copy ;;
    esac
}

read_manifest_key() {
    sed -n "s/^$2=//p" "$1" | head -n 1
}

# Print the short HEAD sha of a git checkout. Prints "unknown" on failure.
repo_head_sha() {
    git -C "$1" rev-parse --short HEAD 2>/dev/null || printf 'unknown'
}

# Clone a repo, or pull it when the clone directory is already a git checkout.
# gh is the preferred client. git over https is the fallback.
clone_or_pull() {
    local repo="$1" dest="$2"
    if [ -d "$dest/.git" ]; then
        [ "$DRY_RUN" = 1 ] && { log "  [dry] pull $dest"; return 0; }
        if git -C "$dest" pull --ff-only >/dev/null 2>&1; then
            log "  pulled $dest"
        else
            log "  pull failed, kept the existing checkout: $dest"
            EXT_STALE=1
        fi
        return 0
    fi
    if [ -e "$dest" ]; then
        log "  target exists and is not a git checkout, skipped: $dest"
        return 1
    fi
    if [ "$DRY_RUN" = 1 ]; then
        log "  [dry] clone $repo -> $dest"
        log "  [dry]   gh repo clone $repo $dest"
        log "  [dry]   fallback: git clone https://github.com/$repo $dest"
        return 0
    fi
    mkdir -p "$(dirname "$dest")" || { fail "cannot create directory $(dirname "$dest")"; return 1; }
    if command -v gh >/dev/null 2>&1 && gh repo clone "$repo" "$dest" >/dev/null 2>&1; then
        log "  cloned $repo -> $dest"
    elif git clone "https://github.com/$repo" "$dest" >/dev/null 2>&1; then
        log "  cloned $repo -> $dest (git fallback)"
    else
        fail "clone failed: $repo"
        return 1
    fi
    return 0
}

# Install one type=external component. Clones the sibling repo, then hands the
# install to that repo's own installer or to stow.
run_external() {
    local conf="$1" name repo clone_to method run dest
    EXT_STALE=0
    name="$(read_manifest_key "$conf" name)"
    repo="$(read_manifest_key "$conf" repo)"
    clone_to="$(read_manifest_key "$conf" clone_to)"
    method="$(read_manifest_key "$conf" method)"
    run="$(read_manifest_key "$conf" run)"
    [ -n "$repo" ] || { log "  manifest has no repo=, skipped"; return; }
    [ -n "$clone_to" ] || { log "  manifest has no clone_to=, skipped"; return; }
    dest="$(expand_home "$clone_to")"
    log "  plan: clone $repo into $dest, then method=$method"
    clone_or_pull "$repo" "$dest" || return
    case "$method" in
        script)
            [ -n "$run" ] || { log "  method=script needs run=, skipped"; return; }
            if [ "$DRY_RUN" = 1 ]; then
                log "  [dry] run $dest/$run from $dest"
            elif [ -f "$dest/$run" ]; then
                ( cd "$dest" && bash "$run" ) \
                    && log "  ran $run" \
                    || fail "delegate installer failed: $run"
            else
                log "  delegate installer not found: $dest/$run"
            fi
            ;;
        stow)
            if ! command -v stow >/dev/null 2>&1; then
                log "  stow not found, skipped. Install it: apt install stow, or brew install stow"
                return
            fi
            if [ "$DRY_RUN" = 1 ]; then
                log "  [dry] stow . from $dest, target $HOME"
            else
                ( cd "$dest" && stow --target "$HOME" . ) \
                    && log "  stowed $dest into $HOME" \
                    || fail "stow failed in $dest"
            fi
            ;;
        clone)
            log "  clone only, no delegate step"
            ;;
        *)
            log "  unknown method: $method"
            ;;
    esac
    if [ "$DRY_RUN" = 1 ]; then
        log "  [dry] summary: $name at $dest"
    else
        if [ "$EXT_STALE" = 1 ]; then
            log "  summary: $name at $dest, HEAD $(repo_head_sha "$dest") (stale, pull failed)"
        else
            log "  summary: $name at $dest, HEAD $(repo_head_sha "$dest")"
        fi
    fi
}

# Install one component from its manifest file.
run_component() {
    local conf="$1" name type source target src_dir tgt_dir
    name="$(read_manifest_key "$conf" name)"
    type="$(read_manifest_key "$conf" type)"
    source="$(read_manifest_key "$conf" source)"
    target="$(read_manifest_key "$conf" target)"
    src_dir="$REPO_DIR/$source"
    tgt_dir="$(expand_home "$target")"
    log "== $name"
    if [ "$type" = "external" ]; then
        run_external "$conf"
        return
    fi
    [ -d "$src_dir" ] || { log "  source missing, skipped: $source"; return; }
    if [ "$type" = "link_children" ]; then
        local child found=0
        for child in "$src_dir"/*; do
            [ -e "$child" ] || continue
            found=1
            make_link "$child" "$tgt_dir/$(basename "$child")"
        done
        [ "$found" = 1 ] || log "  nothing to link in $source"
    else
        # install type: copy or render every file except README.md, tests and caches.
        local f rel any=0 files link
        files="$(installable_files "$src_dir")"
        if link="$(first_link_under "$tgt_dir" "$src_dir" "$files")"; then
            if [ "$FORCE" = 1 ]; then
                log "  --force: writing through the link $link"
            else
                log "  target resolves elsewhere, skipped. Use --force: $link -> $(readlink "$link")"
                SKIPPED="${SKIPPED:+$SKIPPED, }$name"
                return
            fi
        fi
        while IFS= read -r f; do
            [ -n "$f" ] || continue
            any=1
            rel="${f#"$src_dir"/}"
            install_file "$f" "$tgt_dir/$rel"
        done <<EOF
$files
EOF
        [ "$any" = 1 ] || log "  nothing installable yet (scaffold), skipped"
    fi
}

# Print the files an install component copies: all files except README.md,
# anything under a tests/ directory, and Python caches. The test reads the path
# relative to the source dir, so a hub that sits under a tests/ dir still installs.
installable_files() {
    local src="${1%/}" f rel
    find "$src" -type f 2>/dev/null | while IFS= read -r f; do
        rel="${f#"$src"/}"
        case "/$rel" in
            */README.md|*/tests/*|*/__pycache__/*|*.pyc) continue ;;
        esac
        printf '%s\n' "$f"
    done
}

# Print the first symbolic link among the target dir and the directories that
# the component writes under it. Return 1 when no such link exists.
# A write through a linked directory lands in another tree, such as a vault
# that ~/.codex/hooks links into, and its backups land there too.
first_link_under() {
    local base="$1" src="$2" files="$3" f rel dir part
    if [ -L "$base" ]; then printf '%s' "$base"; return 0; fi
    while IFS= read -r f; do
        [ -n "$f" ] || continue
        rel="$(dirname "${f#"$src"/}")"
        [ "$rel" = "." ] && continue
        dir="$base"
        while IFS= read -r part; do
            [ -n "$part" ] || continue
            dir="$dir/$part"
            if [ -L "$dir" ]; then printf '%s' "$dir"; return 0; fi
        done <<PARTS
$(printf '%s\n' "$rel" | tr '/' '\n')
PARTS
    done <<FILES
$files
FILES
    return 1
}

list_components() {
    local c
    for c in "$COMPONENTS_DIR"/*.conf; do
        [ -f "$c" ] || continue
        read_manifest_key "$c" name
    done
}

list_component_rows() {
    local c name desc
    for c in "$COMPONENTS_DIR"/*.conf; do
        [ -f "$c" ] || continue
        name="$(read_manifest_key "$c" name)"
        desc="$(read_manifest_key "$c" desc)"
        printf '%s\t%s\n' "$name" "$desc"
    done
}

# Simple checkbox picker: toggle by number, a = all, empty line = confirm.
pick_components() {
    local rows sel i n line mark name desc tab
    tab="$(printf '\t')"
    rows="$(list_component_rows)"
    n=$(printf '%s\n' "$rows" | grep -c .)
    sel=""
    while :; do
        i=0
        printf '\nComponents:\n' >&2
        while IFS="$tab" read -r name desc; do
            [ -n "$name" ] || continue
            i=$((i + 1))
            case " $sel " in
                *" $i "*) mark="x" ;;
                *)        mark=" " ;;
            esac
            if [ -n "$desc" ]; then
                printf '  [%s] %2d) %-20s  %s\n' "$mark" "$i" "$name" "$desc" >&2
            else
                printf '  [%s] %2d) %s\n' "$mark" "$i" "$name" >&2
            fi
        done <<EOF
$rows
EOF
        printf 'Toggle number, a = all, enter = confirm: ' >&2
        read -r line || break
        [ -z "$line" ] && break
        if [ "$line" = "a" ]; then
            sel=""; i=0
            while [ "$i" -lt "$n" ]; do i=$((i + 1)); sel="$sel $i"; done
        else
            case " $sel " in
                *" $line "*) sel="$(printf '%s' " $sel " | sed "s/ $line / /")" ;;
                *) sel="$sel $line" ;;
            esac
        fi
    done
    i=0
    while IFS="$tab" read -r name _; do
        [ -n "$name" ] || continue
        i=$((i + 1))
        case " $sel " in *" $i "*) printf '%s\n' "$name" ;; esac
    done <<EOF
$rows
EOF
}

# Prompt for every variable documented in the example answers file.
prompt_variables() {
    local k v ans
    load_answers "$EXAMPLE_ANSWERS"
    grep -v '^components=' "$ANSWERS_TMP" > "$ANSWERS_TMP.vars" || true
    : > "$ANSWERS_TMP"
    while IFS='=' read -r k v; do
        [ -n "$k" ] || continue
        printf '%s [%s]: ' "$k" "$v" >&2
        read -r ans || ans=""
        [ -z "$ans" ] && ans="$v"
        printf '%s=%s\n' "$k" "$ans" >> "$ANSWERS_TMP"
    done < "$ANSWERS_TMP.vars"
    rm -f "$ANSWERS_TMP.vars"
}

main() {
    while [ $# -gt 0 ]; do
        case "$1" in
            --profile)
                [ $# -ge 2 ] && [ -n "${2:-}" ] || die "--profile requires a path"
                PROFILE="$2"
                shift 2
                ;;
            --dry-run) DRY_RUN=1; shift ;;
            --force) FORCE=1; shift ;;
            -h|--help) log "usage: setup.sh [--profile answers.yml] [--dry-run] [--force]"; exit 0 ;;
            *) die "unknown flag: $1" ;;
        esac
    done
    local selected known unknown="" c name
    if [ -n "$PROFILE" ]; then
        load_answers "$PROFILE"
        selected="$(get_answer components | tr ',' '\n' | sed 's/^[[:space:]]*//; s/[[:space:]]*$//' | grep -v '^$')"
        [ -n "$selected" ] || die "profile has no components: line"
    else
        selected="$(pick_components)"
        [ -n "$selected" ] || { log "nothing selected, exiting"; exit 0; }
        prompt_variables
    fi
    known="$(list_components)"
    while IFS= read -r name; do
        [ -n "$name" ] || continue
        if ! printf '%s\n' "$known" | grep -Fxq "$name"; then
            unknown="${unknown:+$unknown, }$name"
        fi
    done <<EOF
$selected
EOF
    [ -z "$unknown" ] || die "unknown component(s): $unknown"
    log ""
    for c in "$COMPONENTS_DIR"/*.conf; do
        [ -f "$c" ] || continue
        name="$(read_manifest_key "$c" name)"
        if printf '%s\n' "$selected" | grep -Fxq "$name"; then
            run_component "$c"
        fi
    done
    log ""
    if [ -n "$SKIPPED" ]; then
        local count
        count="$(printf '%s\n' "$SKIPPED" | tr ',' '\n' | grep -c .)"
        log "WARNING: $count components skipped, because the target resolves elsewhere: $SKIPPED"
        log "Rerun with --force to write through the link."
    fi
    if [ "$FAILURES" -gt 0 ]; then
        log "done with $FAILURES failure(s). Read the FAILED lines above."
        exit 1
    fi
    log "done."
}

main "$@"
