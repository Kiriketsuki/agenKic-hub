# Setup

Installers for the agentic hub. Two equivalent scripts:

- `setup.sh` for Linux, macOS, and Git Bash on Windows.
- `setup.ps1` for Windows PowerShell 5.1+ and PowerShell 7.

## Interactive run

```bash
./setup/setup.sh
```

```powershell
.\setup\setup.ps1
```

Both scripts show a checkbox picker. Type a number to toggle a component,
`a` to select all, and press enter on an empty line to confirm. The script
then prompts for each template variable, with defaults taken from
`answers.example.yml`.

## Non-interactive run with a profile

```bash
cp setup/answers.example.yml my-answers.yml
# edit my-answers.yml
./setup/setup.sh --profile my-answers.yml
```

```powershell
.\setup\setup.ps1 -Profile my-answers.yml
```

Add `--dry-run` (bash) or `-DryRun` (PowerShell) to print actions without
touching the filesystem.

`setup.sh` also takes `--force`. Without it, the installer leaves two kinds of
target alone and prints why. The first is a real directory that differs from the repo copy
(`differs, merge by hand`). The second is an existing link that points outside the repo
(the message shows the old target). With `--force`, it backs up the directory
and replaces the link.

`setup.sh` counts every failed `mkdir`, `ln`, copy, render and clone. It prints
each failure as a `FAILED:` line and exits non-zero at the end when any failed.
A template with a `{{placeholder}}` that has no answer counts as a failure, and
the installer writes nothing for that file.

## Profile format

Flat `key: value` lines. Comments start with `#`. Arrays are comma lists.
The format needs no YAML parser, so keep it flat. Never put secrets in a
profile. Reference env vars from the rendered files instead.

```yaml
components: skills-core, config-tmux, config-zsh
user_name: Jane Dev
accent_color: "#7aa2f7"
```

`answers.example.yml` documents every valid variable with an example.

## Components

One manifest per component in `setup/components/*.conf`. Each manifest is a
flat `key=value` file with `name`, `desc`, and `type` (plus `source` and `target`, or `repo`, `clone_to`, `method`, and `run` for external components).
To add a component, add one manifest file. Three types exist:

- `link_children`: symlink each child of `source` into `target`.
- `install`: copy every file from `source` into `target`. The installer
  substitutes `{{variable}}` placeholders in files ending in `.tmpl` first,
  then drops the `.tmpl` suffix. It skips `README.md` files. A component
  whose source holds only a README prints "nothing installable yet" and
  does nothing (`config-statusline` and scaffolded harnesses stay in this state).
- `external`: clone a companion repository (`ext-statusline`, `ext-tmux-theme`, `ext-dots`) and run its installer or `stow` on Linux and macOS (`setup.ps1` skips `type=external` components on Windows).

The `skills-*` components link into `~/.claude/skills`. Two more link the ops
skills for other providers. `skills-ops-codex` links them into `~/.agents/skills`
for Codex. `skills-ops-agy` links them into `~/.gemini/config/skills` for
Antigravity (agy).

## Relative and absolute links

A `link_children` component writes a relative link when the target directory is
inside a git work tree and the source is inside the same tree. The installer
resolves the target directory first, so a link such as `~/.claude/skills` that
points into a vault counts as inside the vault. A synced vault then keeps
links such as `kifune -> agenKic-hub/skills/ops/kifune`, which work on every
machine. A target outside any such tree, such as `~/.agents/skills`, gets an
absolute link.

The installer keeps a relative link that already resolves to the source. It
rewrites an absolute link that points into the repo as a relative link. A
relative link has no junction or copy fallback on Windows, because a junction
is always absolute. Without Developer Mode or admin rights, the installer
reports the relative link as a failure. Before it removes the old link, it
makes a test link next to it. When the test link fails, the old link stays.
A failed link prints the `CreateSymbolicLinkW` error code and its message.
Error 87 on a Windows build before 1703 (build 15063) means that the build does
not support the unprivileged flag. Developer Mode does not help there. The
installer then tries once more without that flag, which works in an admin
shell.

A target directory that does not exist yet counts as inside a tree when its
nearest existing parent is inside that tree. When git is missing, or fails for
a reason other than "not a git repository", the installer prints a note and
writes an absolute link.

## Idempotence and backups

Re-running the installer replaces links it created. The installer removes a
dangling link at a target path and creates it again. It never overwrites a real file or
directory at a target path. It moves the existing path to `<path>.bak` first.
When `<path>.bak` already exists, it uses `<path>.bak.<YYYYmmddHHMMSS>`, so an
older backup is never deleted. When the existing file is byte-identical to the
new one, it skips both the backup and the write.

`setup.ps1` follows the dangling-link, backup-name, byte-identical skip, relative-link, and UTF-8 (no BOM) rules.
It skips `type=external` components and supports `-Force` on linked install targets.
It counts failed relative links and exits non-zero on failure.
It does not yet port the outside-the-repo link check or non-link failure counts.

## Repairing links after the rename

`relink.sh` repairs vault skill links after the skills regroup. Run `relink.sh --sweep --dry-run` to list stale links under `~/.claude`, any secondary Claude config directory, `~/.codex`, and `~/.config/opencode` (depth 3). A link is
stale when its target holds `agenKic-sKills`. A link is also stale when it dangles
and points into `agenKic-hub`. The sweep repoints a stale link only when the new target
exists in this repo. Run it without `--dry-run` to apply the change.

## Symlinks per OS

Linux and macOS:

```bash
ln -s /path/to/repo/skills/core/brainstorm ~/.claude/skills/brainstorm
```

Windows PowerShell (needs Developer Mode, or an elevated shell):

```powershell
New-Item -ItemType SymbolicLink -Path $HOME\.claude\skills\brainstorm `
    -Target C:\path\to\repo\skills\core\brainstorm
```

Without Developer Mode or admin rights, symlink creation fails. The
installers then fall back automatically and print which fallback ran:

- Directories: a junction (`New-Item -ItemType Junction`, or
  `cmd /c mklink /J`). Junctions need no elevation. cmd expands a
  `%NAME%` pair in a path, so `setup.sh` reports a failure and makes no
  junction when a path holds one.
- Files: a plain copy. A copy does not track later edits in the repo, so
  re-run the installer after pulling updates.

Git Bash note: plain `ln -s` in Git Bash silently copies. The installer
sets `MSYS=winsymlinks:nativestrict` so `ln -s` creates a real symlink or
fails cleanly into the fallback path.

## Templates

The installer renders any `.tmpl` file under a component source directory with the answers. Placeholders use `{{variable}}`. Templates hold no secrets. The rendered file references any secret as an env var instead.
