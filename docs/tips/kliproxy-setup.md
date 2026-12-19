# Pooled Claude and Codex Hub

Put your Claude and Codex logins on one host and share their quota across your machines. The kit lives in its own repository, [kliproxy-setup](https://github.com/Kiriketsuki/kliproxy-setup), and this hub carries it as a submodule at `tools/kliproxy-setup`.

Use [multi-account setup](multi-account.md) if one config directory for each account is sufficient for you. That setup needs no proxy.

## Read this first

- A proxy for subscription accounts can be against the terms of your plan. An account can get a ban. You carry that risk.
- Pool your own accounts only. An employer owns its seats, so get approval before you pool a work account.
- Use each pooled account through its provider client, for example Claude Code for a Claude account, and through no other client.

## What the kit adds

| Part | Purpose |
|---|---|
| Two pools | Personal and work accounts run as two proxy processes and never mix. |
| Claude and Codex support | Routes both Claude and Codex accounts (`./login.sh --provider codex`). |
| Router | Sends new sessions to the seat whose quota expires first. |
| Seat weights | Ranks spare accounts behind primary seats so standby seats drain only when primary quota runs low. |
| Spend guard | Takes a Claude seat out of the pool before it can bill extra usage. |
| Status endpoint | Gives the state of each seat as JSON, for a statusline or T3 stats page. |
| Shell function | Selects the pool from the current directory. |

A hub session keeps its normal config directory and its claude.ai login. Session history, memory, Artifacts and connectors work as in a direct session.

## Wiring with T3 Code

T3 Code background services do not load interactive shell wrappers. Follow [Setting up T3 Code](t3-code-setup.md) to set `ANTHROPIC_BASE_URL`, `ANTHROPIC_CUSTOM_HEADERS`, `ENABLE_PROMPT_CACHING_1H`, and `CLAUDE_HUB_POOL` on each T3 Claude provider instance.

Codex accounts work in the router and `./login.sh --provider codex`. Codex has no shell wrapper in `kliproxy-setup`, and no live hub run confirms Codex yet.

## Get the kit

```bash
git submodule update --init tools/kliproxy-setup
cd tools/kliproxy-setup
cp hub.env.example hub.env
```

Then follow the README of the kit. It covers the host setup, the logins, seat weights, the client setup and the tailnet policy.

## Cost note

A session that moves to a different seat sends its whole history again. Keep long sessions small. Read the router section of the README before you run many large sessions.
