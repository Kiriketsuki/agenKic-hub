# Manual symlinks

The setup scripts create these links for you. This page shows the manual commands for each OS when you want to link a single skill or directory by hand.

Link individual skill directories (for example `skills/core/brainstorm`), not the parent `skills/` folder, because harness loaders look for `SKILL.md` one level below the skills directory.

## Target directories by harness

| Harness | Global skills target | Notes |
|:---|:---|:---|
| Claude Code | `~/.claude/skills/<skill>` | Primary target for all `skills-*` manifests |
| Codex CLI | `~/.agents/skills/<skill>` | Target for `skills-ops-codex` |
| Antigravity (`agy`) | `~/.gemini/config/skills/<skill>` | Target for `skills-ops-agy` |
| Grok Build | `~/.grok/skills/<skill>` | Also auto-discovers `~/.claude/skills/` |

## Linux and macOS

```bash
ln -s "$HOME/agenKic-hub/skills/core/brainstorm" "$HOME/.claude/skills/brainstorm"
```

- Use an absolute source path unless you intend a relative link resolved from the link's parent folder.
- Remove a link with `rm`, not `rm -r`. The target directory survives.

## Windows (PowerShell)

```powershell
New-Item -ItemType SymbolicLink `
  -Path "$env:USERPROFILE\.claude\skills\brainstorm" `
  -Target "$env:USERPROFILE\agenKic-hub\skills\core\brainstorm"
```

!!! note "Developer Mode"
    Windows restricts symlink creation. Either enable Developer Mode (Settings > System > For developers) or run PowerShell as Administrator. With Developer Mode on, a normal shell can create symlinks.

### Junction fallback

If you cannot enable Developer Mode, use a directory junction. Junctions need no elevation, though they only work for absolute directory targets on local drives. Relative links inside a synced vault have no junction fallback.

```powershell
New-Item -ItemType Junction `
  -Path "$env:USERPROFILE\.claude\skills\brainstorm" `
  -Target "$env:USERPROFILE\agenKic-hub\skills\core\brainstorm"
```

### Copy fallback

As a last resort, copy the files. A copy does not track repository updates, so re-copy after each `git pull`.

```powershell
Copy-Item -Recurse `
  "$env:USERPROFILE\agenKic-hub\skills\core\brainstorm" `
  "$env:USERPROFILE\.claude\skills\brainstorm"
```

## Removing a link

```bash
# Linux / macOS
rm "$HOME/.claude/skills/brainstorm"
```

```powershell
# Windows: removes a symlink or junction safely in PowerShell 5.1 and 7
(Get-Item -LiteralPath "$env:USERPROFILE\.claude\skills\brainstorm" -Force).Delete()
```

Use `.Delete()` instead of `Remove-Item` on Windows PowerShell 5.1, where `Remove-Item` can fail or recurse unexpectedly on directory links.
