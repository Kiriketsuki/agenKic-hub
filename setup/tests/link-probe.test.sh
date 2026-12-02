#!/usr/bin/env bash
# Checks the edge cases of the probe link and the git call in setup.sh.
# A stale probe name does not block a relative link. An interrupted run leaves
# no probe behind. A git warning on stderr does not force an absolute link.
# Run: bash setup/tests/link-probe.test.sh
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
fail=0
check() {
    if eval "$2"; then echo "PASS $1"; else echo "FAIL $1"; fail=1; fi
}

# Git Bash makes a copy for ln -s unless MSYS asks for a native link.
export MSYS=winsymlinks:nativestrict

# Make a vault repo that holds a hub copy as a nested repo. $1 is the vault.
make_vault() {
    local vault="$1" hub="$1/hub" s
    mkdir -p "$hub/setup/components"
    cp "$here/../setup.sh" "$hub/setup/setup.sh"
    cp "$here/../components/skills-ops.conf" "$hub/setup/components/"
    for s in alpha beta; do
        mkdir -p "$hub/skills/ops/$s"
        echo "$s" > "$hub/skills/ops/$s/SKILL.md"
    done
    git init -q "$vault"
    git init -q "$hub"
}

# Make a home whose ~/.claude/skills resolves into vault $2. $1 is the home.
make_home() {
    mkdir -p "$1/.claude"
    ln -s "$2" "$1/.claude/skills"
}

printf 'components: skills-ops\n' > "$work/answers.yml"

# Case 1: a killed run with the same PID left a probe link. exec keeps the PID
# of the bash -c shell, so setup.sh computes the same probe name.
make_vault "$work/v1"
make_home "$work/h1" "$work/v1"
rc=0
out="$(HOME="$work/h1" bash -c 'ln -s stale "$1/.alpha.probe.$$"; exec bash "$2" --profile "$3"' \
    _ "$work/v1" "$work/v1/hub/setup/setup.sh" "$work/answers.yml" 2>&1)" || rc=$?
check "stale probe does not fail the run" '[ "$rc" -eq 0 ] && [[ "$out" != *FAILED* ]]'
check "link is made despite a stale probe" '[ "$(readlink "$work/v1/alpha")" = hub/skills/ops/alpha ]'
check "stale probe is removed" '[ -z "$(find "$work/v1" -maxdepth 1 -name ".*.probe.*")" ]'

# Case 2: a signal arrives after the probe exists. A stub ln makes the link,
# then sends TERM to setup.sh, its parent.
make_vault "$work/v2"
make_home "$work/h2" "$work/v2"
real_ln="$(command -v ln)"
mkdir -p "$work/killbin"
cat > "$work/killbin/ln" <<EOF
#!/bin/sh
"$real_ln" "\$@" || exit 1
case "\$3" in *.probe.*) kill -TERM \$PPID; sleep 5 ;; esac
EOF
chmod +x "$work/killbin/ln"
rc=0
PATH="$work/killbin:$PATH" HOME="$work/h2" bash "$work/v2/hub/setup/setup.sh" \
    --profile "$work/answers.yml" >/dev/null 2>&1 || rc=$?
check "interrupted run exits non-zero" '[ "$rc" -ne 0 ]'
check "interrupted run leaves no probe" '[ -z "$(find "$work/v2" -maxdepth 1 -name ".*.probe.*")" ]'

# Case 3: git writes a trace to stderr on a call that succeeds. The link stays
# relative, and no note claims that git failed.
make_vault "$work/v3"
make_home "$work/h3" "$work/v3"
out="$(GIT_TRACE=1 HOME="$work/h3" bash "$work/v3/hub/setup/setup.sh" \
    --profile "$work/answers.yml" 2>&1)"
check "git stderr does not force an absolute link" '[ "$(readlink "$work/v3/alpha")" = hub/skills/ops/alpha ]'
check "git stderr logs no failure note" '[[ "$out" != *"note: git failed"* ]]'

# Case 4: a target outside any work tree gets an absolute link by design, with no note.
make_vault "$work/v4"
mkdir -p "$work/h4/.claude/skills"
out="$(HOME="$work/h4" bash "$work/v4/hub/setup/setup.sh" --profile "$work/answers.yml" 2>&1)"
check "outside link is absolute" '[ "$(readlink "$work/h4/.claude/skills/alpha")" = "$work/v4/hub/skills/ops/alpha" ]'
check "outside link logs no failure note"     '[[ "$out" != *"note: git failed"* ]] && [[ "$out" != *"note: cannot resolve"* ]]'

# Case 5: on Windows, symlinks fail and the hub path holds %PATH%, so the
# junction fallback cannot run. The old link must stay. Stubs stand in for
# uname, cygpath and cmd, so the case also runs on Linux.
hub5="$work/hub %PATH%"
mkdir -p "$hub5/setup/components" "$hub5/skills/ops/alpha" "$hub5/skills/ops/beta" "$work/h5/.claude/skills"
cp "$here/../setup.sh" "$hub5/setup/setup.sh"
cp "$here/../components/skills-ops.conf" "$hub5/setup/components/"
ln -s "$hub5/skills/ops/beta" "$work/h5/.claude/skills/alpha"
mkdir -p "$work/winbin"
cat > "$work/winbin/uname" <<'EOF'
#!/bin/sh
echo MINGW64_NT-10.0
EOF
cat > "$work/winbin/cygpath" <<'EOF'
#!/bin/sh
printf '%s\n' "$2"
EOF
cat > "$work/winbin/cmd" <<EOF
#!/bin/sh
touch "$work/cmd-ran"
EOF
cat > "$work/winbin/ln" <<'EOF'
#!/bin/sh
exit 1
EOF
chmod +x "$work/winbin/"*
rc=0
out="$(PATH="$work/winbin:$PATH" HOME="$work/h5" bash "$hub5/setup/setup.sh" \
    --profile "$work/answers.yml" 2>&1)" || rc=$?
check "blocked junction is reported" '[[ "$out" == *"FAILED: cannot link $work/h5/.claude/skills/alpha"* ]] && [ "$rc" -ne 0 ]'
check "old link stays when the junction is blocked" \
    '[ "$(readlink "$work/h5/.claude/skills/alpha")" = "$hub5/skills/ops/beta" ]'
check "cmd does not run for a blocked junction" '[ ! -e "$work/cmd-ran" ]'

exit "$fail"
