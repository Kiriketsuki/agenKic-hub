#!/usr/bin/env bash
# Regression tests for setup.sh CLI guards, clear_target parent-symlink skip,
# pick_components descriptions, walkthrough.sh Basics/exclusions, and relink.sh sweep.
# Run: bash setup/tests/setup-regression.test.sh
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
repo_root="$(cd "$here/../.." && pwd)"
setup="$here/../setup.sh"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
fail=0
pass() { echo "PASS $1"; }
bad() { echo "FAIL $1"; fail=1; }

export MSYS=winsymlinks:nativestrict

# 1. --profile missing or empty argument fails cleanly without looping.
rc=0
out="$(timeout 5 bash "$setup" --profile 2>&1)" || rc=$?
if [ "$rc" -ne 0 ] && [ "$rc" -ne 124 ]; then pass "--profile missing arg exits non-zero"; else bad "--profile missing arg exits non-zero"; fi
if [[ "$out" == *"--profile requires a path"* ]]; then pass "--profile missing arg prints error"; else bad "--profile missing arg prints error"; fi

rc=0
out="$(timeout 5 bash "$setup" --profile "" 2>&1)" || rc=$?
if [ "$rc" -ne 0 ] && [ "$rc" -ne 124 ]; then pass "--profile empty arg exits non-zero"; else bad "--profile empty arg exits non-zero"; fi
if [[ "$out" == *"--profile requires a path"* ]]; then pass "--profile empty arg prints error"; else bad "--profile empty arg prints error"; fi

# 2. Unknown component rejection (including regex metacharacters like '.').
printf 'components: skills-core, nonexistent-comp, skills.core\n' > "$work/bad.yml"
mkdir -p "$work/h_unknown"
rc=0
out="$(HOME="$work/h_unknown" bash "$setup" --profile "$work/bad.yml" 2>&1)" || rc=$?
if [ "$rc" -ne 0 ]; then pass "unknown component exits non-zero"; else bad "unknown component exits non-zero"; fi
if [[ "$out" == *"unknown component(s): nonexistent-comp, skills.core"* ]]; then pass "unknown component lists bad names"; else bad "unknown component lists bad names"; fi
if [ ! -e "$work/h_unknown/.claude" ]; then pass "unknown component installs nothing"; else bad "unknown component installs nothing"; fi

# 3. clear_target skips relink when dst resolves to src via a parent symlink.
hub="$work/hub"
mkdir -p "$hub/setup/components" "$hub/skills/ops/alpha" "$hub/workflows"
cp "$setup" "$hub/setup/setup.sh"
cp "$here/../components/skills-ops.conf" "$here/../components/workflows.conf" "$hub/setup/components/"
echo "keep-me" > "$hub/skills/ops/alpha/SKILL.md"
echo "export default 1;" > "$hub/workflows/demo.mjs"

home3="$work/h_parent"
mkdir -p "$home3/.claude"
ln -s "$hub/skills/ops" "$home3/.claude/skills"
ln -s "$hub/workflows" "$home3/.claude/workflows"
printf 'components: skills-ops, workflows\n' > "$work/parent.yml"

rc=0
out="$(HOME="$home3" bash "$hub/setup/setup.sh" --profile "$work/parent.yml" 2>&1)" || rc=$?
if [ "$rc" -eq 0 ] && [[ "$out" != *FAILED* ]]; then pass "parent-symlink relink exits zero"; else bad "parent-symlink relink exits zero"; fi
if [[ "$out" == *"skip: $home3/.claude/skills/alpha resolves to the source directory itself"* ]]; then pass "directory resolving to src is skipped"; else bad "directory resolving to src is skipped"; fi
if [ ! -e "$hub/skills/ops/alpha/alpha" ] && [ "$(cat "$hub/skills/ops/alpha/SKILL.md")" = "keep-me" ]; then pass "source dir has no stray nested link"; else bad "source dir has no stray nested link"; fi
if [[ "$out" == *"skip: $home3/.claude/workflows/demo.mjs resolves to the source file itself"* ]]; then pass "file resolving to src is skipped"; else bad "file resolving to src is skipped"; fi
if [ -f "$hub/workflows/demo.mjs" ] && [ ! -L "$hub/workflows/demo.mjs" ]; then pass "source file stays a regular file"; else bad "source file stays a regular file"; fi

# 4. pick_components displays component descriptions next to names.
out="$(printf '\n' | HOME="$work/h_pick" bash "$setup" 2>&1)" || true
if [[ "$out" == *"skills-core"*"Core skills:"* ]]; then pass "pick_components prints desc next to name"; else bad "pick_components prints desc next to name"; fi

# 5. walkthrough.sh: exclusions, Basics step1 pass, and live defaults in run_setup_for.
wt_hub="$work/wt_hub"
mkdir -p "$wt_hub/setup/components" "$wt_hub/skills/core/brainstorm" \
    "$wt_hub/skills/ops/extra" "$wt_hub/config/tmux/scripts" "$wt_hub/config/zsh" \
    "$wt_hub/harnesses/codex/hooks/tests/__pycache__"
cp "$setup" "$here/../answers.example.yml" "$wt_hub/setup/"
sed '$d' "$here/../walkthrough.sh" > "$wt_hub/setup/walkthrough-lib.sh"
cp "$here/../components/skills-core.conf" "$here/../components/skills-ops.conf" \
    "$here/../components/config-tmux.conf" "$here/../components/config-zsh.conf" \
    "$here/../components/harness-codex.conf" "$wt_hub/setup/components/"
cp "$repo_root/config/tmux/tmux.conf.tmpl" "$wt_hub/config/tmux/"
cp "$repo_root/config/tmux/scripts/palette.sh" "$wt_hub/config/tmux/scripts/"
cp "$repo_root/config/zsh/agentic-hub.zsh.tmpl" "$wt_hub/config/zsh/"
echo "ok" > "$wt_hub/skills/core/brainstorm/SKILL.md"
echo "ok" > "$wt_hub/skills/ops/extra/SKILL.md"
echo "adapter" > "$wt_hub/harnesses/codex/hooks/codex-hook-adapter.py"
echo "test" > "$wt_hub/harnesses/codex/hooks/tests/test_hook.py"
echo "cache" > "$wt_hub/harnesses/codex/hooks/tests/__pycache__/x.pyc"
echo "pyc" > "$wt_hub/harnesses/codex/hooks/foo.pyc"

paths_out="$(HOME="$work/wt_home" bash -c 'source "$0"; component_expected_paths harness-codex' "$wt_hub/setup/walkthrough-lib.sh")"
if [[ "$paths_out" == *"codex-hook-adapter.py"* ]]; then pass "component_expected_paths includes adapter"; else bad "component_expected_paths includes adapter"; fi
if [[ "$paths_out" != *"/tests/"* ]]; then pass "component_expected_paths skips tests"; else bad "component_expected_paths skips tests"; fi
if [[ "$paths_out" != *"__pycache__"* ]]; then pass "component_expected_paths skips pycache"; else bad "component_expected_paths skips pycache"; fi
if [[ "$paths_out" != *".pyc"* ]]; then pass "component_expected_paths skips pyc"; else bad "component_expected_paths skips pyc"; fi

wt_home="$work/wt_home"
mkdir -p "$wt_home"
NO_COLOR=1 HOME="$wt_home" bash -c 'source "$0"; run_setup_for "skills-core, config-tmux, config-zsh"' \
    "$wt_hub/setup/walkthrough-lib.sh" >/dev/null 2>&1
if ! grep -q "/home/jane" "$wt_home/.config/zsh/agentic-hub.zsh"; then pass "run_setup_for avoids /home/jane"; else bad "run_setup_for avoids /home/jane"; fi
if grep -q "$wt_home" "$wt_home/.config/zsh/agentic-hub.zsh"; then pass "run_setup_for uses live HOME"; else bad "run_setup_for uses live HOME"; fi

rc=0
wt_step1="$(NO_COLOR=1 HOME="$wt_home" bash -c 'source "$0"; step1_symlinks' "$wt_hub/setup/walkthrough-lib.sh" 2>&1)" || rc=$?
if [ "$rc" -eq 0 ] && [[ "$wt_step1" == *"All Basics components are in place."* ]]; then pass "step1_symlinks passes with Basics only"; else bad "step1_symlinks passes with Basics only"; fi

# 6. relink.sh: fallback hint and --sweep relative path + harness root coverage.
rl_hub="$work/agenKic-hub"
mkdir -p "$rl_hub/setup" "$rl_hub/skills/ops/kifune"
cp "$here/../relink.sh" "$rl_hub/setup/relink.sh"
echo "ok" > "$rl_hub/skills/ops/kifune/SKILL.md"

rl_home="$work/rl_home"
mkdir -p "$rl_home/.claude/skills" "$rl_home/.claude-work/skills" \
    "$rl_home/.agents/skills" "$rl_home/.gemini/config/skills" \
    "$rl_home/.claude/skills/agenKic-hub/skills/ops/kifune"
echo "ok" > "$rl_home/.claude/skills/agenKic-hub/skills/ops/kifune/SKILL.md"
ln -s "agenKic-sKills/skills/ops/kifune" "$rl_home/.claude/skills/kifune"
ln -s "$work/agenKic-sKills/skills/ops/kifune" "$rl_home/.claude-work/skills/kifune"
ln -s "$work/agenKic-sKills/skills/ops/kifune" "$rl_home/.agents/skills/kifune"
ln -s "$work/agenKic-sKills/skills/ops/kifune" "$rl_home/.gemini/config/skills/kifune"

out="$(cd /tmp && HOME="$rl_home" bash "$rl_hub/setup/relink.sh" --sweep 2>&1)"
if [ "$(readlink "$rl_home/.claude/skills/kifune")" = "agenKic-hub/skills/ops/kifune" ]; then pass "sweep resolves relative link from link dir"; else bad "sweep resolves relative link from link dir"; fi
if [ "$(readlink "$rl_home/.claude-work/skills/kifune")" = "$rl_hub/skills/ops/kifune" ]; then pass "sweep fixes .claude-* profile"; else bad "sweep fixes .claude-* profile"; fi
if [ "$(readlink "$rl_home/.agents/skills/kifune")" = "$rl_hub/skills/ops/kifune" ]; then pass "sweep fixes .agents"; else bad "sweep fixes .agents"; fi
if [ "$(readlink "$rl_home/.gemini/config/skills/kifune")" = "$rl_hub/skills/ops/kifune" ]; then pass "sweep fixes .gemini/config"; else bad "sweep fixes .gemini/config"; fi
if [[ "$out" == *"4 repointed, 0 skipped"* ]]; then pass "sweep reports 4 repointed"; else bad "sweep reports 4 repointed"; fi

rc=0
hint_out="$(bash "$rl_hub/setup/relink.sh" 2>&1)" || rc=$?
if [ "$rc" -ne 0 ] && [[ "$hint_out" == *"VAULT_SKILLS=/path/to/vault/Skills"* ]]; then pass "relink missing vault uses generic Skills hint"; else bad "relink missing vault uses generic Skills hint"; fi

# 7. relink.sh --providers: aligns T3 and Deva Code Antigravity symlinks without touching regular files.
p_home="$work/p_home"
mkdir -p "$p_home/.gemini/config/skills" \
    "$p_home/.t3/userdata/providers/antigravity/inst1/config" \
    "$p_home/.deva-code/userdata/providers/antigravity/inst2/config"
echo "# Global" > "$p_home/.gemini/GEMINI.md"
echo '{}' > "$p_home/.gemini/config/hooks.json"
echo '{}' > "$p_home/.gemini/config/mcp_config.json"
echo "custom" > "$p_home/.deva-code/userdata/providers/antigravity/inst2/GEMINI.md"

dry_out="$(HOME="$p_home" bash "$rl_hub/setup/relink.sh" --providers --dry-run 2>&1)"
if [[ "$dry_out" == *"7 would be updated, 1 skipped"* ]] && [ ! -L "$p_home/.t3/userdata/providers/antigravity/inst1/config/hooks.json" ]; then
    pass "providers --dry-run previews updates without creating links"
else
    bad "providers --dry-run previews updates without creating links"
fi

prov_out="$(HOME="$p_home" bash "$rl_hub/setup/relink.sh" --providers 2>&1)"
if [ "$(readlink "$p_home/.t3/userdata/providers/antigravity/inst1/GEMINI.md")" = "$p_home/.gemini/GEMINI.md" ] &&
   [ "$(readlink "$p_home/.t3/userdata/providers/antigravity/inst1/config/hooks.json")" = "$p_home/.gemini/config/hooks.json" ] &&
   [ "$(readlink "$p_home/.t3/userdata/providers/antigravity/inst1/config/mcp_config.json")" = "$p_home/.gemini/config/mcp_config.json" ] &&
   [ "$(readlink "$p_home/.t3/userdata/providers/antigravity/inst1/config/skills")" = "$p_home/.gemini/config/skills" ] &&
   [ "$(readlink "$p_home/.deva-code/userdata/providers/antigravity/inst2/config/hooks.json")" = "$p_home/.gemini/config/hooks.json" ] &&
   [ ! -L "$p_home/.deva-code/userdata/providers/antigravity/inst2/GEMINI.md" ] &&
   [ "$(cat "$p_home/.deva-code/userdata/providers/antigravity/inst2/GEMINI.md")" = "custom" ] &&
   [[ "$prov_out" == *"7 updated, 1 skipped"* ]]; then
    pass "providers links T3 and Deva Code while preserving non-symlinks"
else
    bad "providers links T3 and Deva Code while preserving non-symlinks"
fi

exit "$fail"
