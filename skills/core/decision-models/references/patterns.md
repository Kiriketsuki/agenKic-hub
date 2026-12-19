# Decision model patterns and failure modes

Use these patterns to turn calibrated probabilities into reliable control flow in code.

## Composable patterns

### 1. Companion noul plus choice

A `choice` question always spreads probability across its options, even when the input matches none of them. Pair it with a `noul` scope check in the same request, then gate both in code with `companion_choice` from `dekide` (`tools/deKide`).

```rust
use dekide::{CompanionChoiceOptions, Config, DecisionClient, DecisionRequest, companion_choice};

let request: DecisionRequest = serde_json::from_str(r#"{
  "input": "Fix the OAuth refresh error.",
  "questions": {
    "in_scope": { "type": "noul", "instructions": "Does this request ask for a coding task?" },
    "role": {
      "type": "choice",
      "instructions": "Which specialist role fits first?",
      "criteria": {
        "diagnose": "Investigate a bug or failing test.",
        "implement": "Write or edit code.",
        "review": "Review a diff or pull request.",
        "other": "Anything outside the roles above."
      }
    }
  }
}"#)?;

let res = DecisionClient::new(Config::load()?).decide(&request)?;
let decision = companion_choice(
    &res.answers["in_scope"],
    &res.answers["role"],
    &CompanionChoiceOptions {
        scope_threshold: 0.6,
        choice_threshold: 0.75,
        fallback: "ask_main_llm".into(),
    },
)?;
```

Run the same pattern from the CLI with `dekide preset route-skill --input "..."`.

### 2. Confidence gating

Separate the chosen action from certainty. Use the answer value to pick the branch and `confidence` to decide whether code runs automatically or escalates. Set thresholds against labeled examples from your own traffic based on false-positive cost.

### 3. Atomic checks composed in code

Ask narrow, literal questions in parallel rather than hiding three conditions inside one prompt. Combine the returned probabilities in code with `if` statements or `weightedScore()`.

### 4. Pre-screen before an expensive LLM

Ask one cheap `noul` or small bundle of checks before spawning a multi-agent workflow or council. Skip the generative stage when the screen passes with high confidence, and escalate uncertain or high-risk cases.

## Known failure modes to avoid

Both Google and TypeSafe document consistent limits on single-pass decision models.

1. **Literal reading:** Models answer the exact wording in `instructions`, not unstated intent. State boundary conditions directly in `criteria`.
2. **Math and counting:** Do not ask a decision model to sum numbers, compare numeric magnitudes, or count items in a list. Compute arithmetic and counts in code.
3. **Date and time ordering:** Models read dates as text. Parse or extract date parts, then compare timestamps in code.
4. **Multi-hop indirection:** Deep chains of reasoning across several documents belong on a generative reasoning model.
5. **Noisy context:** Large states full of unrelated text lower accuracy. Filter to the relevant fields before sending the request.
6. **Adversarial user text:** Untrusted input can argue for its own classification. Write explicit criteria, test adversarial examples, and keep a human or second check on high-stakes actions.
7. **Option ordering and tie-breaking:** Gemini sorts choice keys alphabetically in UTF-8 byte order and breaks exact ties to the first key. Jev can lean slightly toward earlier options. Avoid positional keys like `none_of_the_above`, and test option order sensitivity on critical rubrics.
8. **Exponential score scales:** Score returns the probability-weighted average of array indices (`0, 1, 2, ...`). Keep rubric levels evenly spaced rather than exponential (`1, 10, 100`).
