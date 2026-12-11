# Install

The repo ships two installers with the same behavior:

| Script | Platform |
|:---|:---|
| `setup/setup.sh` | Linux, macOS, and Git Bash on Windows |
| `setup/setup.ps1` | Windows PowerShell 5.1+ and PowerShell 7 |

Both scripts symlink components from the repository into their target locations. They do not copy skill directories, so a `git pull` updates linked skills in place. New to the hub? Read [Walkthrough](../WALKTHROUGH.md) or [Replicating This Setup](../tips/replicate-setup.md) to pick a minimal starting set.

## Interactive picker

Run the script with no arguments to open the picker:

```bash
./setup/setup.sh
```

```powershell
.\setup\setup.ps1
```

The picker lists every manifest under `setup/components/`: skill groups (`skills-core`, `skills-council`, `skills-design`, `skills-ops`, `skills-writing`), cross-harness ops links (`skills-ops-codex` for `~/.agents/skills/`, `skills-ops-agy` for `~/.gemini/config/skills/`), `workflows`, harness components, terminal configs, and external rice repos. On Windows, `setup.ps1` skips `type=external` components (`ext-statusline`, `ext-tmux-theme`, `ext-dots`) because `stow` has no Windows port.

Some components carry templates with `{{variable}}` placeholders. The installer prompts for each variable and writes the rendered file to the target.

## Preview and force options

Pass `--dry-run` (`-DryRun` in PowerShell) to print every action without changing files on disk:

```bash
./setup/setup.sh --dry-run
```

Without `--force`, `setup.sh` skips any target directory that differs from the repo copy and skips existing links that point outside the repo. Pass `--force` to back up existing targets and replace external links.

## Non-interactive install with a profile

Pass `--profile` (`-Profile` in PowerShell) with an answers file to skip prompts:

```bash
./setup/setup.sh --profile my-answers.yml
```

```powershell
.\setup\setup.ps1 -Profile my-answers.yml
```

Start from `setup/answers.example.yml`, copy it, and set `components:` plus your template variables. Keep secrets out of profile files and reference environment variables in rendered templates instead.

## Relative links inside git repositories

A target folder such as `~/.claude/skills` may sit inside a git working tree that holds this hub (such as a synced Obsidian vault). In that case, the installer creates relative symlinks so links work across machines and operating systems.

## After installation

- Verify the links exist at the target paths. See [Manual symlinks](symlinks.md) for per-OS commands and skill target folders.
- On Windows, relative symlink creation needs Developer Mode or an elevated shell. See the Windows notes in [Manual symlinks](symlinks.md).
- Each harness has its own config target. See [Harnesses](harnesses.md).
- For T3 Code or Grok Build setup, see [Setting up T3 Code](../tips/t3-code-setup.md) and [Connecting Grok Build](../tips/connecting-grok.md).
