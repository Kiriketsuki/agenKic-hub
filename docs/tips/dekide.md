# Decision Models Kit (deKide)

Run fast, calibrated yes/no, choice, and rubric-score calls without burning generative LLM output tokens. The Rust kit lives in [deKide](https://github.com/Kiriketsuki/deKide), and this hub carries it as a submodule at `tools/deKide`.

Use the companion [decision-models](https://github.com/Kiriketsuki/agenKic-hub/blob/main/skills/core/decision-models/SKILL.md) skill to choose between plain code, a decision model, and a generative LLM.

## Read this first

- Google may use AI Studio Free Tier data to improve Google products. Keep private, confidential, and employer data off the Free Tier.
- Paid Tier keys (Google Cloud Billing, Google AI Ultra monthly credits, or TypeSafe paid balance) exclude API traffic from model training.
- The Free-Tier privacy guard fails closed on Gemini Free Tier unless GitHub confirms a public repository or you override it.
- Never commit an API key. Export `GEMINI_API_KEY` or `TYPESAFE_API_KEY`, or store a mode `0600` file at `~/.config/dekide/<provider>.key`.

## What the kit gives you

| Part | Purpose |
| :--- | :--- |
| Provider adapters | Built-in adapters for Google `gemini-decision-1` and TypeSafe `jev-latest` behind one normalized contract. |
| Declarative policies | Embedded `*.dekide.json` bundles (`spec-compliance`, `test-value`, `visual-oracle`, `workflow-gate`) with selective-prediction thresholds. |
| Calibration harness | `dekide eval` measures Brier score, ECE, precision/recall, risk-coverage sweeps, split conformal quantiles, and `--perturb` flip rates. |
| MCP server | `dekide mcp` runs a stdio JSON-RPC 2.0 server exposing `dekide_decide`, `dekide_policy`, `dekide_route`, `dekide_eval`, and `dekide_providers`. |
| Native hooks | `dekide hook` runs `agent-route`, `skill-suggest`, and `diff-risk-gate` in `shadow` or `active` mode with fail-open deadlines. |
| Pattern helpers | `gate`, `companion_choice`, `weighted_score`, and `top_score_level` keep control flow in deterministic Rust code. |

## Install and configure

Install `dekide` from the submodule with Rust 1.88 or newer:

```bash
git submodule update --init tools/deKide
cd tools/deKide
cargo install --locked --path .
```

Run the guided setup wizard or set keys and defaults directly:

```bash
dekide setup
dekide key set gemini
dekide config set default-provider gemini
dekide config set paid-tier true
dekide doctor --live
```

Check `dekide config` to inspect non-secret settings stored in `~/.config/dekide/config.json`.

## Run policies, presets, and evals

```bash
dekide preset route-skill --input "Investigate why login fails with HTTP 500."
dekide preset triage-thread --input "CI failed on the same error three times."
dekide policy spec-compliance --input @diff.json
dekide eval --policy spec-compliance --dataset evals/datasets/spec-compliance.jsonl --perturb
```

Read the [deKide README](https://github.com/Kiriketsuki/deKide#readme) for MCP setup, shadow hooks, calibration data, and Rust library usage.
