---
name: decision-models
description: >-
  Use when routing prompts, classifying items, scoring candidates against a
  rubric, gating reviews, or triaging agent threads with a calibrated decision
  model instead of a generative LLM (/decision-models). Covers Google Gemini
  Decision 1, TypeSafe AI Jev, the deKide CLI, MCP server, and hooks, and when
  to use plain code or a generative model instead.
---

# Decision models

Use a decision model when application code needs calibrated probabilities over closed outcomes rather than generated text. Decision models evaluate a shared input against typed questions in one pass and bill only input tokens.

## When to use a decision model

Match the task to the cheapest reliable layer first.

| Layer | Use it for | Skip it for |
| :--- | :--- | :--- |
| Deterministic code | Regex, syntax checks, arithmetic, sums, counts, date comparisons, exact allowlists | Semantic judgment over unstructured text or media |
| Decision model | Skill or subagent routing, thread triage, fixed-list classification, rubric scoring, policy gates, multimodal screening | Writing prose or code, open-ended extraction, multi-hop root-cause analysis |
| Generative LLM | Design, code generation, prose, adversarial critique, multi-step debugging, arbitrary JSON extraction | High-volume yes/no gates or fixed-set routing where parsing text wastes latency |

## Supported providers

Read [references/providers.md](references/providers.md) for verified endpoints, limits, calibration details, and billing terms.

| Provider | Model | Primitives | Modalities | Paid input price | Output billing | Free tier |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| Google Decisions API | `gemini-decision-1` | `noul`, `choice`, `score` | Text, image, audio, video, PDF (262K tokens) | USD 0.10 per 1M tokens | USD 0 (0 output tokens) | Yes (AI Studio: 200 RPM, 50K TPM, 10K RPD) |
| TypeSafe AI System One | `jev-latest` (`jev-1.14.0`) | `noul`, `choice`, `score`, `box` | Text, PNG/JPEG images (64K default, 262K opt-in) | USD 0.042 per 1M tokens | USD 0 (output tokens free) | No ongoing free tier (prepaid balance) |

### Privacy and billing guard

- Google may use AI Studio Free Tier data to improve Google products. Send only public, personal, or synthetic inputs on the Free Tier.
- Use a Paid Tier API key (Google Cloud Billing or Google AI Ultra monthly API credits) or TypeSafe paid API for private or confidential data. Neither paid tier trains on API traffic.
- Never commit an API key to a repository. Export `GEMINI_API_KEY` or `TYPESAFE_API_KEY`, or store a mode `0600` file at `~/.config/dekide/<provider>.key` with `dekide key set <provider>`.

## Question primitives

Every decision request pairs one shared input with a map of independent questions. Shared input counts once per request regardless of question count.

1. **`noul` (yes/no):** Evaluates a binary statement and returns a calibrated probability (`0.01` to `0.99` on Gemini) plus confidence. Prefer positive phrasing and invert in code when needed.
2. **`choice` (single-select):** Scores 2 to 255 fixed options and returns the top option, per-option probabilities, and confidence. Always plan for inputs that fit no option.
3. **`score` (rubric rating):** Rates input across ordered levels (2 to 10 levels recommended) and returns a probability-weighted expected score, per-level probabilities, and confidence.
4. **`box` (bounding box, TypeSafe Jev 1.14 only):** Locates an object in an image as fractional edge coordinates.

## Core design patterns

Read [references/patterns.md](references/patterns.md) for code patterns and known failure modes.

- **Companion noul:** Pair every `choice` question with a `noul` scope check. Choice questions always distribute probability across your options even when none applies.
- **Confidence routing:** Read the answer value to pick the action. Read `confidence` to decide whether code acts automatically or escalates to an LLM or human.
- **Batch independent checks:** Put routing, safety, urgency, and scope checks for the same input into one request. Questions stay isolated and latency stays nearly flat.
- **Avoid positional catch-all keys:** Gemini sorts choice option keys alphabetically in UTF-8 byte order. Use a neutral key such as `other` with explicit criteria rather than `none_of_the_above`.
- **Keep math and filtering in code:** Filter noisy context before sending it. Compute counts, sums, thresholds, and date comparisons in ordinary code.

## High-value fits in an agentic hub

- **Prompt and skill routing:** Run a `choice` over your skill or agent catalog with a companion `noul` scope check before spawning a subagent. Escalate to the main LLM when confidence drops below your threshold.
- **Thread and loop triage:** Evaluate an agent thread tail in one pass for `is_done`, `needs_human`, `is_looping`, `bucket`, and `urgency`.
- **Fixed-category workflow steps:** Replace generative LLM calls that pick labels from a fixed list, such as transaction categories or email cadence. Keep all totals in code.
- **Pre-review gating:** Screen diffs or PR summaries for risk level and scope creep before launching a multi-agent review council.
- **Multimodal UI checks:** Send screenshots to `gemini-decision-1` with binary visual checks (layout overlap, clipped text, broken state) in one pass.

## Quick start with deKide

This hub carries the Rust kit at `tools/deKide` (`Kiriketsuki/deKide`). It requires Rust 1.88 or newer to install.

Initialize the submodule and install `dekide`:

```bash
git submodule update --init tools/deKide
cargo install --locked --path tools/deKide
```

Run setup, verify your key, and check live connectivity:

```bash
dekide setup
dekide doctor --live
```

Run shipped presets or policy bundles against text or `@file`:

```bash
dekide preset route-skill --input "Find why OAuth refresh returns 401."
dekide preset triage-thread --input "Round 3 review still flags the same lock race."
dekide preset gate-review --input "Refactor token verification and session rotation."
dekide policy spec-compliance --input @diff.json
```

Run a custom question spec file, switch providers, or evaluate calibration:

```bash
dekide decide --spec tools/deKide/presets/classify-item.json --input "Export fails on empty CSV."
dekide preset route-skill --provider typesafe --input "Audit the CI workflow."
dekide eval --policy spec-compliance --dataset tools/deKide/evals/datasets/spec-compliance.jsonl --perturb
```

Use `dekide mcp` to expose the stdio MCP server and `dekide hook <kind> --mode shadow` for opt-in native hooks. Use the `dekide` Rust crate (`Config`, `DecisionClient`, `evaluate_policy`, `gate`, `companion_choice`) for direct integration.
