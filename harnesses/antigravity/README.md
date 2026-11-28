# Antigravity (agy)

Config root: `~/.gemini/config/` (global). agy reads lifecycle hooks from
`hooks.json` in that directory.

| File | Purpose |
|:---|:---|
| `hooks/agy-hook-adapter.py` | Runs a plain-text hook script and wraps its stdout as `injectSteps` |
| `hooks.example.json` | Global `hooks.json` that adds the KIMemory index at session start |

Install:

1. Link the adapter: `ln -s <hub>/harnesses/antigravity/hooks/agy-hook-adapter.py ~/.local/bin/agy-hook-adapter`
2. Copy `hooks.example.json` to `~/.gemini/config/hooks.json`, or merge its entry into the existing file.

The adapter fails open. On any error, including bytes that are not UTF-8, it prints
`{}` and exits 0. The target gets 15 seconds, inside the 20 second hook timeout.
Tests: `python -m pytest harnesses/antigravity/hooks/tests`.
