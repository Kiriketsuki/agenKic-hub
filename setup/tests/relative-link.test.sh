#!/usr/bin/env bash
# Checks the link text that setup.sh writes for a link_children component.
# Inside a git work tree that also holds the source, the link is relative.
# Outside such a tree, the link is absolute.
# Run: bash setup/tests/relative-link.test.sh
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

# A vault repo holds a hub copy as a nested repo, like a submodule.
vault="$work/vault"
hub="$vault/hub"
mkdir -p "$hub/setup/components"
cp "$here/../setup.sh" "$hub/setup/setup.sh"
cp "$here/../components/skills-ops.conf" "$here/../components/skills-ops-codex.conf" \
    "$here/../components/skills-ops-agy.conf" \
    "$hub/setup/components/"
for s in alpha beta gamma; do
    mkdir -p "$hub/skills/ops/$s"
    echo "$s" > "$hub/skills/ops/$s/SKILL.md"
done
git init -q "$vault"
git init -q "$hub"

# The vault already holds a relative link for alpha and an absolute one for gamma.
ln -s hub/skills/ops/alpha "$vault/alpha"
ln -s "$hub/skills/ops/gamma" "$vault/gamma"

# ~/.claude/skills resolves into the vault. ~/.agents/skills is outside any tree.
home="$work/home"
mkdir -p "$home/.claude" "$home/.agents/skills"
ln -s "$vault" "$home/.claude/skills"
printf 'components: skills-ops, skills-ops-codex\n' > "$work/answers.yml"

# Case 1: a dry run prints the relative text and changes nothing.
out="$(HOME="$home" bash "$hub/setup/setup.sh" --profile "$work/answers.yml" --dry-run 2>&1)"
check "dry run prints the relative text" '[[ "$out" == *"[dry] link $home/.claude/skills/beta -> hub/skills/ops/beta"* ]]'
check "dry run writes nothing" '[ ! -e "$vault/beta" ]'

out="$(HOME="$home" bash "$hub/setup/setup.sh" --profile "$work/answers.yml" 2>&1)"

# Case 2: a correct relative link is kept.
check "relative link is kept" '[[ "$out" == *"link already correct: $home/.claude/skills/alpha"* ]]'
check "kept link is not removed" '[[ "$out" != *"remove link $home/.claude/skills/alpha"* ]]'
check "kept link text is unchanged" '[ "$(readlink "$vault/alpha")" = hub/skills/ops/alpha ]'

# Case 3: a new link inside the tree is relative.
check "new link is relative" '[ "$(readlink "$vault/beta")" = hub/skills/ops/beta ]'
check "new link resolves" '[ "$(cat "$vault/beta/SKILL.md")" = beta ]'

# Case 4: an absolute link inside the tree becomes relative.
check "absolute link becomes relative" '[ "$(readlink "$vault/gamma")" = hub/skills/ops/gamma ]'

# Case 5: a link outside any tree is absolute.
check "outside link is absolute" '[ "$(readlink "$home/.agents/skills/beta")" = "$hub/skills/ops/beta" ]'

# Case 6: a second run changes nothing.
out="$(HOME="$home" bash "$hub/setup/setup.sh" --profile "$work/answers.yml" 2>&1)"
check "second run keeps every link" '[ "$(grep -c "link already correct" <<<"$out")" -eq 6 ]'

# Case 7: the target dir is a link to a subdirectory of the vault. The ".." in
# the link text must resolve from the physical directory, not from the link.
# A decoy at the lexical path catches a check that resolves ".." by text.
mkdir -p "$vault/a/b" "$home/.gemini/config" \
    "$home/.gemini/hub/skills/ops/alpha" "$home/.gemini/hub/skills/ops/gamma"
ln -s "$vault/a/b" "$home/.gemini/config/skills"
# gamma has a working relative link with other text than setup.sh writes.
# Git Bash normalizes the text, so the check compares it before and after.
ln -s ./../../hub/skills/ops/gamma "$vault/a/b/gamma"
gamma_before="$(readlink "$vault/a/b/gamma")"
printf 'components: skills-ops-agy\n' > "$work/agy.yml"
out="$(HOME="$home" bash "$hub/setup/setup.sh" --profile "$work/agy.yml" 2>&1)" || true
check "subdirectory link climbs to the hub" '[ "$(readlink "$vault/a/b/alpha")" = ../../hub/skills/ops/alpha ]'
check "working relative link is kept" \
    '[[ "$out" == *"link already correct: $home/.gemini/config/skills/gamma"* ]] && [ "$(readlink "$vault/a/b/gamma")" = "$gamma_before" ]'
out="$(HOME="$home" bash "$hub/setup/setup.sh" --profile "$work/agy.yml" 2>&1)"
check "subdirectory links are kept" '[ "$(grep -c "link already correct" <<<"$out")" -eq 3 ]'

# The walkthrough check also resolves the links from the physical directory.
sed '$d' "$here/../walkthrough.sh" > "$hub/setup/walkthrough-lib.sh"
out="$(HOME="$home" bash -c 'source "$0"; component_report skills-ops-agy' \
    "$hub/setup/walkthrough-lib.sh" 2>&1)" && rc=0 || rc=$?
check "walkthrough finds the subdirectory links" '[ "$rc" -eq 0 ] && [[ "$out" != *"wrong target"* ]]'

# Case 8: the target dir does not exist yet, but its parent is in the tree.
HOME="$vault/home2" bash "$hub/setup/setup.sh" --profile "$work/answers.yml" >/dev/null 2>&1 || true
check "new target dir gets a relative link" \
    '[ "$(readlink "$vault/home2/.claude/skills/alpha")" = ../../../hub/skills/ops/alpha ]'

# Case 9: when the relative link cannot be made, the old link stays.
# A stub ln refuses relative link text, like Windows without Developer Mode.
real_ln="$(command -v ln)"
mkdir -p "$work/bin"
cat > "$work/bin/ln" <<EOF
#!/bin/sh
case "\$2" in /*) exec "$real_ln" "\$@" ;; esac
exit 1
EOF
chmod +x "$work/bin/ln"
rm -f "$vault/beta"
ln -s "$hub/skills/ops/beta" "$vault/beta"
rc=0
out="$(PATH="$work/bin:$PATH" HOME="$home" bash "$hub/setup/setup.sh" --profile "$work/answers.yml" 2>&1)" || rc=$?
check "failed relative link is reported" '[[ "$out" == *"FAILED: cannot create the relative link"* ]] && [ "$rc" -ne 0 ]'
check "old link stays after a failed create" '[ "$(readlink "$vault/beta")" = "$hub/skills/ops/beta" ]'

exit "$fail"
