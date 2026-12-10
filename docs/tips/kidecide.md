# Decision Models Kit (kidecide)

Run fast, calibrated yes/no, choice, and rubric-score calls without burning generative LLM output tokens. The kit lives in its own repository, [kidecide](https://github.com/Kiriketsuki/kidecide), and this hub carries it as a submodule at `tools/kidecide`.

Use the companion [decision-models](https://github.com/Kiriketsuki/agenKic-hub/blob/main/skills/core/decision-models/SKILL.md) skill to decide when a decision model fits and when plain code or a generative LLM works better.

## Read this first

- Google may use AI Studio Free Tier data to improve Google products. Keep private, confidential, or employer data off the Free Tier.
- Paid Tier keys (Google Cloud Billing, Google AI Ultra monthly API credits, or TypeSafe paid balance) exclude API traffic from model training.
- Never commit an API key. Export `GEMINI_API_KEY` or `TYPESAFE_API_KEY`, or store a mode `0600` file at `~/.config/kidecide/<provider>.key`.

## What the kit gives you

| Part | Purpose |
| :--- | :--- |
| Provider adapters | Built-in adapters for Google `gemini-decision-1` and TypeSafe `jev-latest` behind one normalized contract. |
| Provider registry | Register any custom HTTP or local classifier through `registerProvider()`. |
| Pattern helpers | `gate()`, `companionChoice()`, `weightedScore()`, and `topScoreLevel()` keep control flow in deterministic code. |
| Reusable presets | Ready-to-run specs for `route-skill`, `triage-thread`, `gate-review`, and `classify-item`. |
| Zero dependencies | Runs directly on Node.js 20 or newer using built-in `fetch`. |

## Get the kit

```bash
git submodule update --init tools/kidecide
cd tools/kidecide
cp kidecide.env.example kidecide.env
```

Set a free-tier Gemini API key from Google AI Studio. Verify access with the doctor command:

```bash
export GEMINI_API_KEY="your-key"
node bin/kidecide.mjs doctor --live
```

Run a preset:

```bash
node bin/kidecide.mjs preset route-skill --input "Investigate why login fails with HTTP 500."
node bin/kidecide.mjs preset triage-thread --input "CI failed on the same error three times."
```

Read the [kidecide README](https://github.com/Kiriketsuki/kidecide#readme) for custom provider adapters, library usage, and test commands.
