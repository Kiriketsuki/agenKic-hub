/**
 * council-loop.mjs — standalone adversarial council fix-loop (background Workflow).
 *
 * Reviews whatever is already in the working tree (a feature/PR branch) and drives it
 * to an UNCONDITIONAL FOR:
 *   Review (advocate ∥ critic [∥ questioner]) → Arbiter verdict → Fix in-PR → re-review … → Verify
 *
 * This is feature-loop.mjs Phase 5 lifted out so any branch — not just one built by
 * feature-loop — can be put through the same council gate.
 *
 * RULES:
 *   1. NO NEW ISSUES. Every follow-up, defect, or nit the council raises is handled as an
 *      IN-PR update — applied directly to the working tree on the current branch. The
 *      workflow NEVER creates a GitHub issue or new branch for follow-ups.
 *   2. GIT IS IN SCOPE. Each fix round stages its work and commits with a semantic
 *      conventional-commit message, then pushes to update the PR — so the branch carries a
 *      readable per-round history. On an unconditional FOR it optionally squash-merges into
 *      the parent (set `merge: true`); otherwise it leaves the converged, pushed branch for
 *      the caller (the driver or feature-loop) to merge. The verify gate guards the merge. A
 *      user prompt is opt-in: AGENKIC_MERGE_GATE=ask or a settings ask rule makes the run
 *      wait at the merge for approval.
 *
 * Invoke (from the driver, or nested via workflow()) BY ABSOLUTE scriptPath — the name registry
 * does NOT resolve ~/.claude/workflows/*.mjs (only built-ins), so `{ name: "council-loop" }` errors.
 * An absolute path resolves the same from any cwd/OS (a RELATIVE one would resolve against the
 * project cwd and break):
 *   Workflow({ scriptPath: "/absolute/path/to/.claude/workflows/council-loop.mjs", args: <TARGET> })
 *
 * TARGET = {
 *   title,                                    // what's under review (1 line)
 *   target: { branch, parentRef, pr, localOnly }, // parentRef e.g. "origin/main" (default). Pass branch when known;
 *                                             // a pr-only target gets its head branch resolved up front so the
 *                                             // branch pin and merge target lock are never empty
 *   scope,                                    // optional: explicit "review only X / ignore Y" note
 *   project: { name, buildCmd, testCmd, specFile },
 *   liveValidate,                             // optional: instructions to prove behavior on a REAL backend
 *   envNote,                                  // optional: env/setup note
 *   agentType,                                // fix-agent routing (default "Senior Developer")
 *   merge,                                    // optional: true to squash-merge into parentRef on an unconditional FOR that also passes the verify gate (default false)
 *   allowNoTests,                             // optional: true lets a verify that reports tests "none" pass the merge gate (default false)
 *   extraRules,                               // optional: project-specific rules appended
 *   council: {                                // ---- flexible tuning (all optional) ----
 *     advocates,         // default 1
 *     critics,           // default 1
 *     questioner,        // default false — set true to add a real Socratic questioner lens
 *     rounds,            // default 2 — debate depth per agent within one council. In exchange mode each round above 1 adds one critic reply to the disputed findings, at most 2 extra
 *     debate,            // default 'parallel' (legacy: every lens runs blind in parallel and the arbiter reads the texts).
 *                        // 'exchange': critics return structured findings, the advocate concedes or disputes each one, the
 *                        // questioner reads the code for the disputed ones only (the script skips it when nothing is disputed),
 *                        // and the arbiter rules on what stays contested. The questioner flag does not apply in exchange mode.
 *                        // A ledger carries each blocker across loops. From the second loop the critics review only the diff
 *                        // since the last reviewed commit plus the open ledger items. A blocker that survives 3 fix attempts
 *                        // stops the run with reason fix-not-landing. The result carries the ledger.
 *                        // Models: critics on model.critic, the rebuttal on sonnet unless model.advocate is set, the
 *                        // questioner on model.questioner, the arbiter on opus. Exchange mode needs critics >= 1.
 *     maxLoops,          // default 10 — bounded cap on council convenings (fix→re-review iterations)
 *     requireUnconditional, // default true — converge ONLY on unconditional FOR
 *     applyNonBlockers,  // default true — fold non-blockers (cosmetic + follow-ups) into fix rounds
 *     nonBlockerSweeps,  // default 2 — bounded fix rounds spent on non-blockers alone once the verdict is an unconditional FOR with zero blockers; leftovers land in inPrFollowUps
 *     model: { advocate, critic, questioner, arbiter, fixPlan, fix, fixReview, merge, verify }, // per-role model overrides; a value is one model name or an ordered fallback chain such as ['opus','sonnet']. Do not put fable first, see the note by M
 *     effort: { advocate, critic, fixPlan, fix, fixReview },         // per-role reasoning effort overrides
 *   },
 * }
 */

export const meta = {
  name: 'council-loop',
  description: 'Standalone adversarial council fix-loop over the working tree: review → fix in-PR + semantic commit/push → re-review until unconditional FOR with zero BLOCKING findings (non-blockers ride fix rounds and get up to nonBlockerSweeps bounded sweeps of their own before convergence; default 1v1, no questioner, 2 debate rounds, bounded at 10 councils), then optionally squash-merge. Never files issues; commits/pushes per round.',
  phases: [
    { title: 'Council', detail: 'advocate ∥ critic (∥ optional questioner) + arbiter; fix-then-review loop to unconditional FOR; each fix round commits semantically and pushes; follow-ups applied in-PR within a bounded sweep, never as issues' },
    { title: 'Verify', detail: 'build + tests on the final state; reports mergeable' },
    { title: 'Merge', detail: 'optional (merge:true): squash-merge into the parent on an unconditional FOR' },
  ],
}

// --- defensive args (a stringified payload silently loses scope on the first real run) ---
const A = typeof args === 'string' ? JSON.parse(args) : (args || {})
const T = A.target || {}
const PROJ = A.project || {}
const NAME = PROJ.name || 'this project'
const SPEC = PROJ.specFile || null
const BUILD = PROJ.buildCmd || 'npm run build'
const TEST = PROJ.testCmd || 'npm test'
const PARENT = T.parentRef || 'origin/main'
const PRREF = T.pr ? ` (PR ${T.pr})` : (T.branch ? ` (branch ${T.branch})` : '')
const TITLE = A.title || 'the changes on this branch'
const AGENT = A.agentType || 'Senior Developer'
const MERGE = A.merge === true
// A project with no test script reports tests "none". That only passes the merge gate when the
// caller opts in. Otherwise a missing test suite reads the same as a green one.
const ALLOW_NO_TESTS = A.allowNoTests === true

// council knobs — defaults: 1v1, no questioner, 2 debate rounds, bounded at 10 councils, unconditional FOR + zero findings
const C = Object.assign(
  { advocates: 1, critics: 1, questioner: false, rounds: 2, maxLoops: 10, requireUnconditional: true, applyNonBlockers: true, nonBlockerSweeps: 2, debate: 'parallel' },
  A.council || {})
// The debate mode. 'parallel' is the legacy path and the default, because a prompt change
// invalidates the resume journal of a run that is in flight. Any other value fails fast.
const DEBATE = (C.debate === undefined || C.debate === null) ? 'parallel' : C.debate
if (DEBATE !== 'parallel' && DEBATE !== 'exchange') throw new Error(`council.debate must be 'parallel' or 'exchange', got ${JSON.stringify(C.debate)}`)
const EXCHANGE = DEBATE === 'exchange'
// The exchange starts from critic findings and tracks the commit they read, so it needs a critic.
if (EXCHANGE && !(Number(C.critics) >= 1)) throw new Error('council.debate exchange needs council.critics of 1 or more')
// Exchange mode only: each round above 1 adds one critic reply to the disputed findings. The cap
// of 2 bounds the spend of a debate that does not settle.
const EXTRA_ROUNDS = Math.min(2, Math.max(0, Math.floor(Number(C.rounds) || 0) - 1))
// A role takes one model name or an ordered fallback chain. tryAgent walks the chain and
// drops an entry that the runtime rejects as unavailable, so a top tier that comes and goes
// costs one failed call per run instead of the whole run. Fable is the case this exists for:
// it disappeared on 2026-06-17 and every caller had to override three roles to opus by hand.
const M = Object.assign(
  { advocate: 'opus', critic: 'opus', questioner: 'sonnet', arbiter: ['opus'], fixPlan: ['opus'], fix: 'opus', fixReview: ['opus'], merge: 'sonnet', verify: 'sonnet' },
  (A.council && A.council.model) || {})
for (const role of Object.keys(M)) {
  M[role] = (Array.isArray(M[role]) ? M[role] : [M[role]]).filter(Boolean)
}
// Singleton floor. arbiter, fixPlan and fixReview are per-iteration singletons, not
// fan-out. Per workflow-model-tiering they never run below opus. An override map that
// demotes them (the usual mistake: fixPlan classed as fan-out) is clamped back up.
// The clamp reads the whole chain, so a chain that names no top tier falls back to opus.
// Fable is not kept. The account cannot serve it (spend limit, 2026-09-09), and a dead model
// returns an empty result that reads as a success, so a fallback chain does not rescue it.
for (const role of ['arbiter', 'fixPlan', 'fixReview']) {
  const kept = M[role].filter(m => m === 'opus')
  M[role] = kept.length ? kept : ['opus']
}
// Exchange mode: the advocate rebuttal is a per-finding concede or dispute, so it runs on sonnet.
// An explicit council.model.advocate still wins.
const M_REBUT = (A.council && A.council.model && A.council.model.advocate) ? M.advocate : ['sonnet']
// per-role reasoning effort. Bounds spend on the opus roles.
// 2026-09-09: every fable pin moved to opus. Fable 5.1 hit the account monthly
// spend limit, and an ordered fallback list does NOT rescue that. The subagent
// dies mid-turn on a 429 and agent() still resolves, so the list never advances
// and the role returns an empty result that reads as a success.
const E = Object.assign(
  { advocate: 'low', critic: 'low', fixPlan: 'medium', fix: 'low', fixReview: 'low' },
  (A.council && A.council.effort) || {})

// --- limit-aware retry + resumable stop ----------------------------------------------------
// Backs off on transient blips (529/overloaded/timeout) but BAILS FAST on a hard usage/rate
// limit: retrying inside a blocked window is futile and risks a degraded (empty) result being
// mistaken for a real one. A hard limit sets `limitHit`; the loop checks it at safe boundaries
// and stops with { resumable:true } so the run can be continued via
// Workflow({ scriptPath, args, resumeFromRunId }) — completed agent() calls replay from cache.
let limitHit = false
const LIMIT_RE = /(429|rate[ _-]?limit|usage limit|session limit|quota|too many requests|insufficient_quota|limit (?:reached|exceeded))/i
// A model the runtime refuses outright. This is not a transient blip, so a retry on the same
// model wastes a call. tryAgent marks the model dead for the rest of the run and moves to the
// next entry in the role chain. The pattern stays narrow on purpose: the word "model" alone
// appears in plenty of ordinary agent failures.
const MODEL_GONE_RE = /(unknown|invalid|unsupported|unavailable|not[ _-]?found|not available|no longer available|does not exist|no access|not[ _-]?permitted|deprecated)[^.\n]{0,40}model|model[^.\n]{0,40}(unknown|invalid|unsupported|unavailable|not[ _-]?found|not available|no longer available|does not exist|no access|not[ _-]?permitted|deprecated)/i
const deadModels = new Set()                             // models this run has proven unavailable
// Agent calls per council iteration, for the cost log line. tryAgent counts one call per
// invocation, whatever its retries. costIter follows the loop variable.
const iterCalls = new Map()
let costIter = 0
const sleep = (typeof setTimeout === 'function') ? (ms) => new Promise(r => setTimeout(r, ms)) : () => Promise.resolve()
async function tryAgent(prompt, opts, retries = 2) {
  const label = (opts && opts.label) || ''
  iterCalls.set(costIter, (iterCalls.get(costIter) || 0) + 1)
  // Resolve the role chain to the models still believed good. An opts.model may be a single
  // name or an ordered chain. An empty result means every candidate died, so fall back to the
  // session model by omitting model entirely rather than failing the run.
  const raw = (opts && opts.model !== undefined && opts.model !== null)
    ? (Array.isArray(opts.model) ? opts.model : [opts.model]).filter(Boolean)
    : []
  const chain = raw.filter(m => !deadModels.has(m))
  const attempts = chain.length ? chain : [null]
  let last
  for (let c = 0; c < attempts.length; c++) {
    const model = attempts[c]
    const o = Object.assign({}, opts)
    if (model) o.model = model; else delete o.model
    for (let i = 0; i <= retries; i++) {
      try { return await agent(prompt, o) }
      catch (e) {
        last = e
        const msg = String((e && e.message) || e)
        if (LIMIT_RE.test(msg)) {                        // hard limit. Stop, and do not burn retries
          limitHit = true
          log(`agent ${label} hit a usage/rate limit. Stopping for resume: ${msg.slice(0, 120)}`)
          const le = new Error(`LIMIT: ${msg}`); le.limit = true; throw le
        }
        if (model && MODEL_GONE_RE.test(msg)) {          // the model is gone. Retire it and take the next one
          deadModels.add(model)
          const next = attempts[c + 1] || 'the session model'
          log(`agent ${label} model ${model} is unavailable. Falling back to ${next} for the rest of this run: ${msg.slice(0, 120)}`)
          break
        }
        log(`agent ${label} attempt ${i + 1}/${retries + 1} failed: ${msg.slice(0, 140)}`)
        if (i < retries) await sleep(1500 * (i + 1))     // linear backoff, a no-op if timers are unavailable
        else throw last                                  // a real failure on a live model. Do not re-spend it on the next tier
      }
    }
  }
  throw last
}
// budget floor: stop before an expensive phase when the turn's token target is nearly spent
const FLOOR = (A.minBudget !== undefined && A.minBudget !== null) ? A.minBudget : 80000
const lowBudget = () => (typeof budget !== 'undefined' && budget && budget.total && typeof budget.remaining === 'function' && budget.remaining() < FLOOR)

// --- the two hard rules, injected into every agent that can touch the tree ---
const NOISSUE = `STRICT: Never create — or suggest deferring work to — a new GitHub issue or branch. Every follow-up, defect, or improvement the council raises is an IN-PR update: applied directly to the working tree on the current branch${PRREF}. There is exactly one destination for all findings — this PR.`
// BRANCH PIN — the shared checkout is used by MANY agents across councils; whatever branch a
// previous agent left checked out is NOT trustworthy. Every tree-touching agent must verify the
// branch FIRST, and nothing may ever be committed to or pushed to main/the parent branch.
// (Observed 2026-06-10 AutoClaims F3: a fix agent inherited a checkout left on `main`, committed
// the feature's entire implementation there and pushed — auto-merging the epic PR on GitHub and
// firing a version bump. The branch pin makes that class of accident impossible.)
const PARENT_BRANCH = PARENT.replace(/^origin\//, '')
// Council review F1 (2026-07-30): BRANCH_PIN used to collapse to '' when T.branch was unset
// (a documented pr-only input shape), silently removing every branch-safety instruction from
// the tree-mutating agents. Now: pr-only callers get the branch resolved up front (see the
// resolver agent below, before the loop); a caller with NEITHER branch nor pr runs in
// working-tree mode with a reduced pin that still forbids touching main/the parent.
const branchPin = () => T.branch
  ? `\nBRANCH PIN (critical): all work for this council happens ON BRANCH ${T.branch}. FIRST run \`git rev-parse --abbrev-ref HEAD\`; if the checkout is not on ${T.branch}, run \`git checkout ${T.branch}\` (then \`git pull --ff-only origin ${T.branch}\` if it has an upstream) BEFORE doing anything else. If the working tree is dirty with ANOTHER branch's work, STOP and report it instead of checking out over it. NEVER run \`git commit\` or \`git push\` while on ${PARENT_BRANCH} or main, and NEVER push to ${PARENT_BRANCH} or main — the ONLY branch you may push is ${T.branch}.`
  : `\nBRANCH PIN (critical, reduced — no target branch was resolved): FIRST run \`git rev-parse --abbrev-ref HEAD\`. If the checkout is on ${PARENT_BRANCH} or main, STOP and report — NEVER commit or push there. Work only on the branch already checked out, and never push any ref you did not verify by name.`
const COMMIT = (n) => `When the fixes build clean, commit them SEMANTICALLY: one conventional commit per logical fix (or per tightly related group), never one opaque "round ${n} fixes" blob. Each subject is \`<type>(<scope>): <what changed>\` and each body states (a) the council finding it addresses and (b) why the fix matters (the failure it prevents). STE form: short sentences, no em-dash, no semicolon, no contraction. Then push${T.branch ? ` with \`git push origin ${T.branch}\`` : ' to update the PR'}${PRREF}. Before committing, re-verify \`git rev-parse --abbrev-ref HEAD\`${T.branch ? ` prints ${T.branch}` : ' is the PR branch'} — if not, STOP and report. If there is nothing to commit (the work was already committed on a prior attempt), do NOT error — skip the commit and just ensure the branch is pushed${T.branch ? ` with a plain \`git push origin ${T.branch}\`` : ' with a plain \`git push origin <the verified current branch>\`'}. NEVER force-push. If the remote rejects the push (non-fast-forward or any other error), STOP: do not force, do not pull, do not rebase. Report pushed:false with the rejection text in notes. AFTER pushing, VERIFY the push landed: \`git ls-remote origin ${T.branch || '<branch>'}\` must print the same SHA as \`git rev-parse HEAD\`; report pushed:true/false accordingly. Do NOT squash, rebase, or merge — just commit + push this round's work.`

const SCOPENOTE = A.scope ? `\nReview scope: ${A.scope}` : ''
// Council review follow-up (2026-07-30): ENV was defined but never injected — envNote silently
// did nothing. It now leads both the review preamble and the fix rules, since environment
// context (repo location, cwd caveats) must be read BEFORE any git command runs.
const ENV = A.envNote ? `\nEnvironment: ${A.envNote}` : ''
const RULES = `${ENV}
Project rules you MUST follow when applying fixes:
- Immutability: never mutate inputs; return new objects/arrays.
- Many small focused files; JSDoc/types on exported APIs. No console.log in committed code.
- Validate inputs at boundaries; never trust client data. No hardcoded secrets (env vars + .env.example only).
- Preserve existing UX/visual treatment unless a finding explicitly requires changing it.
- If you add deps, update the lockfile (CI runs a clean install). Do NOT edit version files (CI bumps on merge).
- ${NOISSUE}${A.extraRules ? '\n- ' + A.extraRules : ''}`

// A function (not a const) so the pr-only branch resolution below is honored: T.branch may be
// assigned after module init, and every prompt built later must see the branch-pinned variant.
const branchRef = () => (T.localOnly === true ? T.branch : `origin/${T.branch}`)
const fetchPrefix = () => (T.localOnly === true ? '' : `git fetch origin ${T.branch} --quiet; `)
const review = () => T.branch
  // Branch-pinned review: reviewers run in PARALLEL on a shared checkout, so they must NEVER
  // checkout/mutate the tree. Review the COMMITTED state of the branch directly via refs.
  ? `${ENV}Inspect the changes under review with \`${fetchPrefix()}git diff ${PARENT}...${branchRef()} -- . ':(exclude)package-lock.json' ':(exclude)uv.lock'\` and read full files with \`git show ${branchRef()}:<path>\`. Do NOT \`git checkout\`, do NOT modify the working tree, and IGNORE the working tree's current state — the committed branch ${T.branch} is the single source of truth for this review.${SCOPENOTE}`
  : `${ENV}Inspect the changes under review with \`git diff ${PARENT} -- . ':(exclude)package-lock.json'\` (modified tracked files) and \`git status --porcelain\` (NEW untracked files — read those directly). Work is uncommitted in the working tree.${SCOPENOTE}`

// ---------------- Schemas ----------------
// severity is an ENUM so the isCosmetic split below can never diverge from what the arbiter
// intends to demote (council review F2, 2026-07-30: a free-form "minor" landed in blocking,
// which the convergence test then discarded).
const VERDICT_SCHEMA = { type: 'object', additionalProperties: false, required: ['verdict', 'unconditional', 'rationale'], properties: { verdict: { type: 'string', enum: ['FOR', 'AGAINST', 'CONDITIONAL'] }, unconditional: { type: 'boolean' }, conditions: { type: 'array', items: { type: 'string' } }, findings: { type: 'array', items: { type: 'object', additionalProperties: false, required: ['description', 'severity'], properties: { description: { type: 'string' }, file: { type: 'string' }, line: { type: 'integer' }, severity: { type: 'string', enum: ['critical', 'high', 'medium', 'low', 'cosmetic'] }, fix: { type: 'string' } } } }, followUps: { type: 'array', items: { type: 'string' } }, rationale: { type: 'string' } } }
// `pushed` is required. An optional flag that the model omits reads as undefined, and the
// stop check below must not depend on the model remembering to send it. `tests` and `testTail`
// carry the fix round's test evidence to the next arbiter.
const FIX_SCHEMA = { type: 'object', additionalProperties: false, required: ['applied', 'buildPassed', 'pushed', 'tests', 'testTail'], properties: { applied: { type: 'array', items: { type: 'object', additionalProperties: false, required: ['item'], properties: { item: { type: 'string' }, file: { type: 'string' }, change: { type: 'string' } } } }, buildPassed: { type: 'boolean' }, pushed: { type: 'boolean' }, tests: { type: 'string', enum: ['pass', 'fail', 'none'] }, testTail: { type: 'string' }, notes: { type: 'string' } } }
const FIXREVIEW_SCHEMA = { type: 'object', additionalProperties: false, required: ['ok'], properties: { ok: { type: 'boolean' }, issues: { type: 'array', items: { type: 'string' } }, notes: { type: 'string' } } }
const VERIFY_SCHEMA ={ type: 'object', additionalProperties: false, required: ['build', 'tests', 'mergeable'], properties: { build: { type: 'string', enum: ['pass', 'fail'] }, tests: { type: 'string', enum: ['pass', 'fail', 'none'] }, output: { type: 'string' }, mergeable: { type: 'boolean' } } }
const MERGE_SCHEMA = { type: 'object', additionalProperties: false, required: ['merged'], properties: { merged: { type: 'boolean' }, blocked: { type: 'boolean' }, output: { type: 'string' } } }
// Exchange mode schemas. Every field is required, so a model that skips a field fails the schema
// instead of sending an undefined that the script then misreads.
const str = { type: 'string' }
const FINDINGS_SCHEMA = { type: 'object', additionalProperties: false, required: ['reviewedSha', 'ledgerStatus', 'findings'], properties: {
  reviewedSha: str,
  ledgerStatus: { type: 'array', items: { type: 'object', additionalProperties: false, required: ['key', 'status', 'evidence'], properties: { key: str, status: { type: 'string', enum: ['resolved', 'open', 'regressed'] }, evidence: str } } },
  findings: { type: 'array', items: { type: 'object', additionalProperties: false, required: ['id', 'file', 'line', 'severity', 'claim', 'evidence', 'fix'], properties: { id: str, file: str, line: { type: 'integer' }, severity: { type: 'string', enum: ['critical', 'high', 'medium', 'low'] }, claim: str, evidence: str, fix: str } } } } }
const REBUTTAL_SCHEMA = { type: 'object', additionalProperties: false, required: ['responses'], properties: { responses: { type: 'array', items: { type: 'object', additionalProperties: false, required: ['id', 'stance', 'counterEvidence'], properties: { id: str, stance: { type: 'string', enum: ['concede', 'dispute'] }, counterEvidence: str } } } } }
const PROBE_SCHEMA = { type: 'object', additionalProperties: false, required: ['rulings'], properties: { rulings: { type: 'array', items: { type: 'object', additionalProperties: false, required: ['id', 'substantiated', 'quote'], properties: { id: str, substantiated: { type: 'boolean' }, quote: str } } } } }
const REPLY_SCHEMA = { type: 'object', additionalProperties: false, required: ['responses'], properties: { responses: { type: 'array', items: { type: 'object', additionalProperties: false, required: ['id', 'action', 'evidence'], properties: { id: str, action: { type: 'string', enum: ['withdraw', 'reinforce'] }, evidence: str } } } } }

const isCosmetic = (sev) => /^(low|cosmetic|nit|info|trivial)/i.test(sev || '')
const fmt = (f) => `${f.severity || ''}: ${f.description}${f.file ? ` (${f.file}${f.line ? ':' + f.line : ''})` : ''}${f.fix ? ` — fix: ${f.fix}` : ''}`

// ---------------- Phase 1: Council (fix-THEN-review loop → unconditional FOR) ----------------
phase('Council')

// Council review F1 (2026-07-30): a pr-only caller gets the head branch resolved BEFORE any
// tree-mutating agent runs, so the full BRANCH_PIN and the merge TARGET LOCK are never empty.
// Workflow scripts have no exec access, so a tiny read-only agent does the lookup.
if (!T.branch && T.pr) {
  const resolved = await tryAgent(
    `Run \`gh pr view ${T.pr} --json headRefName,baseRefName\` and report the result. Read-only: run NOTHING else.`,
    { label: 'resolve-branch', phase: 'Council', model: 'sonnet',
      schema: { type: 'object', additionalProperties: false, required: ['headRefName'], properties: { headRefName: { type: 'string' }, baseRefName: { type: 'string' } } } })
  if (resolved && resolved.headRefName) {
    T.branch = resolved.headRefName
    log(`resolved PR ${T.pr} head branch: ${T.branch}`)
  } else {
    log(`could not resolve the head branch for PR ${T.pr} — fix agents run with the reduced pin`)
  }
}

// Every lens carries a numbered role name. The arbiter input labels each block with it, so the
// arbiter knows which side wrote what and a failed lens cannot shift the numbers of the others.
const advNames = Array.from({ length: C.advocates }, (_, i) => `ADVOCATE-${i + 1}`)
const critNames = Array.from({ length: C.critics }, (_, i) => `CRITIC-${i + 1}`)
const roleNames = [...advNames, ...critNames, ...(C.questioner ? ['QUESTIONER'] : [])]
// A lens that returns only whitespace did no review. It counts the same as a null lens.
const hasText = (s) => typeof s === 'string' && s.trim().length > 0
let verdict = null, pending = null, iter = 0, stalled = false, converged = false
let sweeps = 0                         // non-blocker sweeps already spent (bounded by C.nonBlockerSweeps)
let stopReason = null                  // 'budget' | 'limit' | 'review-incomplete' | 'fix-plan-null' | 'fix-failed' | 'fix-review-null' | 'fix-review-empty' → resumable stop (never merges). 'fix-not-landing' (exchange mode) → a stop that is not resumable
let stopDetail = null                  // exchange mode: the exact cause of a stop, appended to the reason
let lastBlocking = []                  // blocking findings from the most recent judged round (surfaced top-level)
let lastFixTests = null                // { iter, tests, testTail } from the most recent fix round, shown to the arbiter
const history = []

// ---------------- Exchange mode (council.debate === 'exchange') ----------------
// The legacy path never calls anything in this block, so its prompts stay byte-identical.
// Ledger: one entry per blocker that an arbiter ruled, keyed by file, line and the first 60
// characters of the claim. Each entry also has a short id (L1, L2, ...) that critics and the
// arbiter cite, because a reworded claim or a shifted line would change the key.
const MAX_FIX_ATTEMPTS = 3
const ledger = new Map()
let ledgerSeq = 0
let lastReviewedSha = null             // the commit the critics last reviewed. The next review reads only the diff from it
let pendingKeys = []                   // ledger keys of the blockers that the next fix round works on
let notLanding = []                    // ledger entries that survived MAX_FIX_ATTEMPTS fix rounds
const ledgerKey = (file, line, claim) => `${file || ''}:${line || ''}:${String(claim || '').trim().slice(0, 60)}`.toLowerCase()
const ledgerList = () => Array.from(ledger.values())
const ledgerById = (id) => ledgerList().find(e => e.id === id) || null
const isOpen = (e) => e.status === 'open' || e.status === 'regressed'
const STATUS_RANK = { resolved: 0, open: 1, regressed: 2 }
const ID_RE = /^\s*\[([^\]]+)\]\s*/
const safeId = (s) => String(s || '').replace(/[^A-Za-z0-9_.-]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 24)
const where = (x) => `${x.file || '(no file)'}${x.line ? ':' + x.line : ''}`
const fmtFinding = (f) => `[${f.id}] ${f.severity} ${where(f)}: ${f.claim}\n    critic evidence: ${f.evidence}\n    proposed fix: ${f.fix}`
const fmtLedger = (e) => `[${e.id}] status=${e.status} fixAttempts=${e.attempts} ${e.severity} ${where(e)}: ${e.claim}${e.evidence ? `\n    latest evidence: ${e.evidence}` : ''}`
const fmtDebate = (f) => [fmtFinding(f), ...f.debate.map(d => `    ${d}`)].join('\n')

function newLedgerEntry(src, iter) {
  const key = ledgerKey(src.file, src.line, src.claim)
  const found = ledger.get(key)
  if (found) return found
  ledgerSeq++
  const entry = { id: `L${ledgerSeq}`, key, file: src.file || '', line: src.line || 0, severity: src.severity || 'high', claim: src.claim, evidence: src.evidence || '', status: 'open', attempts: 0, firstIter: iter, lastIter: iter }
  ledger.set(key, entry)
  return entry
}

// A critic may echo the ledger id (L1) or the full key. When two critics report on one entry,
// the worse status wins: regressed over open over resolved.
function applyLedgerStatus(results) {
  const reports = new Map()
  for (const r of results) {
    for (const s of r.ledgerStatus || []) {
      if (!s || typeof s !== 'object') continue
      const ref = String(s.key || '').trim()
      const e = ledgerById(ref.replace(/^\[|\]$/g, '')) || ledger.get(ref.toLowerCase())
      if (!e || !isOpen(e) || !(s.status in STATUS_RANK)) continue
      const prev = reports.get(e.key)
      if (!prev || STATUS_RANK[s.status] > STATUS_RANK[prev.status]) reports.set(e.key, { status: s.status, evidence: String(s.evidence || '') })
    }
  }
  for (const [key, rep] of reports) ledger.set(key, { ...ledger.get(key), status: rep.status, evidence: rep.evidence })
}

// Maps each arbiter blocker back to a ledger entry by the id that leads its text, then by its
// own file, line and description. The arbiter has the final word: an open entry that it did not
// block on this round becomes dismissed. Returns the entries blocked this round.
function rulingToLedger(v, findingsById, iter) {
  const items = [
    ...(v.conditions || []).map(c => ({ text: String(c), file: '', line: 0, severity: 'high' })),
    ...(v.findings || []).filter(f => !isCosmetic(f.severity)).map(f => ({ text: String(f.description || ''), file: f.file || '', line: f.line || 0, severity: f.severity })),
  ]
  const blocked = new Set()
  for (const it of items) {
    const m = ID_RE.exec(it.text)
    const ref = m ? m[1].trim() : ''
    const claim = it.text.replace(ID_RE, '').trim()
    const f = ref ? findingsById.get(ref) : null
    const entry = (ref && ledgerById(ref)) || (f ? newLedgerEntry(f, iter) : newLedgerEntry({ ...it, claim }, iter))
    blocked.add(entry.key)
    const cur = ledger.get(entry.key)
    ledger.set(entry.key, { ...cur, status: cur.status === 'regressed' ? 'regressed' : 'open', lastIter: iter })
  }
  for (const e of ledgerList()) if (!blocked.has(e.key) && isOpen(e)) ledger.set(e.key, { ...e, status: 'dismissed' })
  return Array.from(blocked).map(k => ledger.get(k))
}

const bumpAttempts = (keys) => { for (const k of keys) { const e = ledger.get(k); if (e) ledger.set(k, { ...e, attempts: e.attempts + 1 }) } }

const shaCmd = () => T.branch ? `git rev-parse ${branchRef()}` : 'git rev-parse HEAD'
const deltaReview = (sha) => T.branch
  ? `${ENV}This is a re-review after a fix round. Review ONLY the change since the last reviewed commit ${sha}: \`${fetchPrefix()}git diff ${sha}..${branchRef()} -- . ':(exclude)package-lock.json' ':(exclude)uv.lock'\`. Read full files with \`git show ${branchRef()}:<path>\`. Do NOT \`git checkout\`, do NOT modify the working tree, and IGNORE the working tree's current state.${SCOPENOTE}`
  : `${ENV}This is a re-review after a fix round. Review ONLY the change since the last reviewed commit ${sha}: \`git diff ${sha} -- . ':(exclude)package-lock.json'\` and \`git status --porcelain\` (read new untracked files directly).${SCOPENOTE}`
const councilHead = (n) => `You are ${n} in an adversarial council on ${TITLE}${PRREF} (${NAME}).`

function criticPrompt(n, sha) {
  const rule = `READ each cited file to confirm issues (no fabrication). Give each finding a short id that is unique in your list (F1, F2, ...), the file, the line (0 when no single line applies), a severity (critical, high, medium or low), the claim in one sentence, the evidence (a code quote or test output) and a one-line fix. Set reviewedSha to the full output of \`${shaCmd()}\`, run when you start.`
  if (!sha) {
    return `${councilHead(n)} The council runs as an exchange: an advocate answers each of your findings, and a questioner checks each disputed one in the code. ${review()}
${SPEC ? `Verify against ${SPEC} (acceptance criteria). ` : ''}Find REAL defects: ${SPEC ? 'spec violations, ' : ''}security gaps, bugs, missing error handling, mutation, broken build/tests, unmet acceptance criteria. ${rule} An empty findings list is a valid honest result. Leave ledgerStatus empty.`
  }
  const open = ledgerList().filter(isOpen)
  return `${councilHead(n)} The council runs as an exchange: an advocate answers each of your findings, and a questioner checks each disputed one in the code. ${deltaReview(sha)}
${rule}
Add a NEW finding ONLY when it is critical or high, or when the last fix caused it. Start the claim of such a regression with "REGRESSION:". The script drops every other new finding. Do not repeat an open ledger item as a finding. An empty findings list is a valid honest result.
Re-check each open ledger item below against the current code. Report each one in ledgerStatus: key is its ledger id (for example L1), status is resolved, open or regressed, and evidence is a code quote or test output.
OPEN LEDGER ITEMS:
${open.length ? open.map(fmtLedger).join('\n') : '(none)'}`
}

// One rebuttal agent per advocate. A finding stays disputed when any advocate disputes it. An
// advocate that gives no answer for an id does not defend it, so the finding counts as conceded.
async function rebut(items, iter, r) {
  const raw = await parallel(advNames.map(n => () => tryAgent(
`${councilHead(n)} ${review()}
The critics raised the findings below.${r > 1 ? ' The critics reinforced them after your last rebuttal, and their replies are under each finding.' : ''} For each id, READ the cited code and answer. stance is concede when the defect is real, dispute when the code or the tests show that it is wrong. counterEvidence is the file:line, code quote or test output that decides it (for a concede, say what you checked). Do not dispute a finding that you cannot refute with evidence. Answer every id.
FINDINGS:
${items.map(fmtDebate).join('\n')}`,
    { label: r > 1 ? `${n.toLowerCase()}-rebuttal-r${r}#${iter}` : `${n.toLowerCase()}-rebuttal#${iter}`, phase: 'Council', model: M_REBUT, effort: E.advocate, schema: REBUTTAL_SCHEMA })))
  if (limitHit) return { stop: 'limit' }
  const dead = advNames.filter((_, i) => !raw[i] || !Array.isArray(raw[i].responses))
  if (dead.length) return { stop: 'review-incomplete', detail: `${dead.join(', ')} returned no rebuttal` }
  const conceded = [], disputed = []
  for (const f of items) {
    const notes = []
    let dispute = false
    advNames.forEach((n, i) => {
      const resp = raw[i].responses.find(x => x && String(x.id).trim() === f.id)
      if (resp && resp.stance === 'dispute') { dispute = true; notes.push(`${n} disputes${r > 1 ? ` (round ${r})` : ''}: ${resp.counterEvidence}`) }
      else notes.push(resp ? `${n} concedes${r > 1 ? ` (round ${r})` : ''}: ${resp.counterEvidence}` : `${n} gave no answer, counted as a concede`)
    })
    const next = { ...f, debate: [...f.debate, ...notes] }
    if (dispute) disputed.push(next); else conceded.push(next)
  }
  return { conceded, disputed }
}

// One reply agent per critic that owns a disputed finding. A missing answer keeps the finding.
async function criticReply(items, iter, r) {
  const owners = critNames.filter(n => items.some(f => f.critic === n))
  const raw = await parallel(owners.map(n => () => tryAgent(
`${councilHead(n)} ${review()}
The advocate disputes your findings below. READ the counter-evidence and the code again. For each id, action is withdraw when the advocate is right, reinforce when the defect is still real. evidence is the file:line, code quote or test output that decides it. Answer every id.
DISPUTED FINDINGS:
${items.filter(f => f.critic === n).map(fmtDebate).join('\n')}`,
    { label: `${n.toLowerCase()}-reply-r${r}#${iter}`, phase: 'Council', model: M.critic, effort: E.critic, schema: REPLY_SCHEMA })))
  if (limitHit) return { stop: 'limit' }
  const dead = owners.filter((_, i) => !raw[i] || !Array.isArray(raw[i].responses))
  if (dead.length) return { stop: 'review-incomplete', detail: `${dead.join(', ')} returned no reply to the rebuttal` }
  const withdrawn = [], disputed = []
  for (const f of items) {
    const resp = raw[owners.indexOf(f.critic)].responses.find(x => x && String(x.id).trim() === f.id)
    if (resp && resp.action === 'withdraw') { withdrawn.push(f.id); continue }
    disputed.push({ ...f, debate: [...f.debate, resp ? `${f.critic} reinforces (round ${r}): ${resp.evidence}` : `${f.critic} gave no reply, so the finding stands`] })
  }
  return { withdrawn, disputed }
}

// One exchange council: critics, rebuttal, optional critic replies, questioner on disputes only,
// then the arbiter. Returns { stop, detail } or { verdict, findingsById }.
async function exchangeReview(iter) {
  const sha = lastReviewedSha
  const raw = await parallel(critNames.map(n => () => tryAgent(criticPrompt(n, sha),
    { label: `${n.toLowerCase()}#${iter}`, phase: 'Council', model: M.critic, effort: E.critic, schema: FINDINGS_SCHEMA })))
  if (limitHit) return { stop: 'limit' }
  // The #20 rule holds here too: a critic that did not run means unreviewed code, never "no findings".
  const dead = critNames.filter((_, j) => !raw[j] || !Array.isArray(raw[j].findings))
  if (dead.length) return { stop: 'review-incomplete', detail: `${dead.join(', ')} returned no findings` }
  // Every critic must name the commit it read. Two different commits mean two different reviews,
  // and the next delta would start from a commit that one of them never saw.
  const shas = raw.map(r => String(r.reviewedSha || '').trim().toLowerCase())
  if (shas.some(s => !/^[0-9a-f]{7,40}$/.test(s))) return { stop: 'review-incomplete', detail: `a critic reported no valid reviewedSha (${shas.join(', ')})` }
  const longest = shas.reduce((a, b) => (b.length > a.length ? b : a))
  if (!shas.every(s => longest.startsWith(s))) return { stop: 'review-incomplete', detail: `the critics reviewed different commits (${shas.join(', ')})` }

  const findings = [], dropped = []
  raw.forEach((r, j) => {
    const used = new Set()
    r.findings.filter(f => f && typeof f === 'object').forEach((f, k) => {
      const base = `${critNames[j]}-${safeId(f && f.id) || `F${k + 1}`}`
      const id = used.has(base) ? `${base}-${k + 1}` : base
      used.add(id)
      const item = { id, critic: critNames[j], file: String(f.file || ''), line: Number.isInteger(f.line) ? f.line : 0, severity: f.severity, claim: String(f.claim || ''), evidence: String(f.evidence || ''), fix: String(f.fix || ''), debate: [] }
      // A delta review admits a new finding only at critical or high, or as a regression.
      if (sha && item.severity !== 'critical' && item.severity !== 'high' && !/^\s*REGRESSION\b/i.test(item.claim)) dropped.push(id)
      else findings.push(item)
    })
  })
  if (dropped.length) log(`exchange round ${iter}: dropped ${dropped.length} new finding(s) below high in the delta review: ${dropped.join(', ')}`)
  applyLedgerStatus(raw)

  let conceded = [], disputed = [], withdrawn = []
  if (findings.length) {
    const rb = await rebut(findings, iter, 1)
    if (rb.stop) return rb
    conceded = rb.conceded; disputed = rb.disputed
  }
  for (let r = 1; r <= EXTRA_ROUNDS && disputed.length; r++) {
    if (r > 1) {
      const rb = await rebut(disputed, iter, r)
      if (rb.stop) return rb
      conceded = [...conceded, ...rb.conceded]; disputed = rb.disputed
      if (!disputed.length) break
    }
    const rp = await criticReply(disputed, iter, r)
    if (rp.stop) return rp
    withdrawn = [...withdrawn, ...rp.withdrawn]; disputed = rp.disputed
  }

  if (disputed.length) {
    const q = await tryAgent(
`You are the QUESTIONER in an adversarial council on ${TITLE}${PRREF} (${NAME}). ${review()}
You do NOT argue for or against merging. The advocate disputes each finding below. READ the cited code yourself and rule on each one. substantiated is true when the code shows the defect that the critic claims, false when it does not. quote is the code line or test output that decides your ruling. Give one ruling per id. Do not raise new findings.
DISPUTED FINDINGS:
${disputed.map(fmtDebate).join('\n')}`,
      { label: `questioner#${iter}`, phase: 'Council', model: M.questioner, schema: PROBE_SCHEMA })
    if (limitHit) return { stop: 'limit' }
    if (!q || !Array.isArray(q.rulings)) return { stop: 'review-incomplete', detail: 'the questioner returned no rulings' }
    disputed = disputed.map(f => {
      const ru = q.rulings.find(x => x && String(x.id).trim() === f.id)
      return { ...f, debate: [...f.debate, ru ? `QUESTIONER: ${ru.substantiated ? 'SUBSTANTIATED' : 'UNSUBSTANTIATED'}. Quote: ${ru.quote}` : 'QUESTIONER: no ruling'] }
    })
  }
  log(`exchange round ${iter}: ${findings.length} finding(s), ${conceded.length} conceded, ${disputed.length} contested, ${withdrawn.length} withdrawn, questioner ${disputed.length ? 'ran' : 'skipped'}`)

  const verdictOut = await tryAgent(
`You are the ARBITER of an adversarial council on ${TITLE}${PRREF} (${NAME}). The council ran as an exchange: the critics raised findings, the advocate conceded or disputed each one${EXTRA_ROUNDS ? ', the critics replied to the disputes' : ''}, and the questioner read the code for each disputed finding. ${review()}
Rule with the verdict schema. Block ONLY on a defect in correctness, security, or a stated requirement${SPEC ? ` (the acceptance criteria in ${SPEC} count)` : ''}. Put everything else in followUps and do NOT block on it. "unconditional" = true ONLY if FOR with ZERO blocking conditions/findings: build+tests pass${SPEC ? `, acceptance criteria in ${SPEC} met` : ''}, no security gaps${A.liveValidate ? ', backend behavior validated live' : ''}. Verify a finding in the code before you block on it. Drop a finding that the questioner ruled UNSUBSTANTIATED unless you confirm it yourself in the code. Drop findings that are pre-existing or unrelated. Each blocking finding needs file+line+fix.
Start the description of every blocking finding and every condition with its id in square brackets: a finding id such as [${critNames[0] || 'CRITIC-1'}-F1], a ledger id such as [L1], or [NEW] for a defect that nobody raised. The script tracks each blocker by that id across fix rounds. ${NOISSUE}
${lastFixTests ? `Test evidence from fix round ${lastFixTests.iter} (\`${TEST}\`, reported tests=${lastFixTests.tests}). Last lines of the output:\n${lastFixTests.testTail || '(no output reported)'}\n` : ''}CONCEDED FINDINGS (the advocate agreed):
${conceded.length ? conceded.map(fmtDebate).join('\n') : '(none)'}

CONTESTED FINDINGS (the rebuttal, the critic replies and the questioner ruling follow each one):
${disputed.length ? disputed.map(fmtDebate).join('\n') : '(none)'}

WITHDRAWN BY THE CRITIC: ${withdrawn.length ? withdrawn.join(', ') : '(none)'}

LEDGER (blockers from earlier rounds, with the status that the critics reported this round):
${ledger.size ? ledgerList().map(fmtLedger).join('\n') : '(empty)'}`,
    { label: `arbiter#${iter}`, phase: 'Council', model: M.arbiter, schema: VERDICT_SCHEMA })
  if (verdictOut) lastReviewedSha = longest
  return { verdict: verdictOut, findingsById: new Map(findings.map(f => [f.id, f])) }
}

// One log line per council iteration with its agent count, so the cost of each mode is visible.
const costLogged = new Set()
function logCostUpTo(n) {
  for (let k = 1; k <= n; k++) {
    if (costLogged.has(k) || !iterCalls.has(k)) continue
    costLogged.add(k)
    log(`council iteration ${k}: ${iterCalls.get(k)} agent call(s) (${DEBATE} mode)`)
  }
}

// The legacy council (debate: 'parallel'). Every lens runs blind in parallel and the arbiter reads
// the labelled texts. This body moved here unchanged from the loop. The legacy prompt snapshot in
// workflows.smoke.mjs proves that its prompts stay byte-identical.
async function legacyReview(iter) {
  const lenses = [
    ...advNames.map(n => () => tryAgent(
`You are ${n} in an adversarial council on ${TITLE}${PRREF} (${NAME}). ${review()}
${SPEC ? `Verify against ${SPEC} (acceptance criteria). ` : ''}Argue FOR merging with the strongest evidence-based case; ground every claim in file:line; honestly flag what you cannot defend. <=${C.rounds} rounds. Output text.`,
      { label: `${n.toLowerCase()}#${iter}`, phase: 'Council', model: M.advocate, effort: E.advocate })),
    ...critNames.map(n => () => tryAgent(
`You are ${n} in an adversarial council on ${TITLE}${PRREF} (${NAME}). ${review()}
READ each cited file to confirm issues (no fabrication). Find REAL blocking defects: ${SPEC ? 'spec violations, ' : ''}security gaps, bugs, missing error handling, mutation, broken build/tests, unmet acceptance criteria. Every finding needs file:line + one-line fix + severity. "No blocking issues" is a valid honest result. <=${C.rounds} rounds. Output text.`,
      { label: `${n.toLowerCase()}#${iter}`, phase: 'Council', model: M.critic, effort: E.critic })),
    ...(C.questioner ? [() => tryAgent(
`You are the QUESTIONER in an adversarial council on ${TITLE}${PRREF} (${NAME}). ${review()}
You do NOT argue for or against merging. Probe every claim — from any agent — that lacks a file:line or test/output citation. For each: state the specific question, then READ the code yourself and mark it SUBSTANTIATED or UNSUBSTANTIATED. Claims you mark UNSUBSTANTIATED must be excluded from fixes by the arbiter. <=${C.rounds} rounds. Output text.`,
      { label: `questioner#${iter}`, phase: 'Council', model: M.questioner })] : []),
  ]
  const raw = await parallel(lenses)                    // nulls for failed lenses (parallel swallows throws)
  if (limitHit) return { stop: 'limit' }
  // NEVER judge unreviewed code as converged: require every critic to have actually run this round.
  // A limit/blip that silently nulls the critics would otherwise read as "no findings" → spurious merge.
  // An empty or whitespace critic is the same failure, so the check reads the text, not only null.
  if (!critNames.every((_, j) => hasText(raw[advNames.length + j]))) return { stop: 'review-incomplete' }
  // Label every block with its role. A failed lens keeps its slot with a placeholder. The old
  // input dropped nulls and numbered the rest 1..n, so the arbiter could not tell an advocate
  // from a critic, and one failed lens renumbered every block after it.
  const sides = roleNames.map((role, i) => `--- ${role} ---\n${hasText(raw[i]) ? raw[i] : '(no output: this lens failed or returned nothing this round)'}`)

  // CONVERGENCE TRAP (do not regress): with liveValidate:true the unconditional bar below includes
  // "backend behavior validated live" — UNSATISFIABLE when the change under review precedes its own
  // deployment (e.g. a scaffold feature in a spec-loop run). Combined with requireUnconditional:true
  // the council then churns to maxLoops without ever converging or merging (observed 2026-06-10,
  // AutoLLM F1: clean FOR twice, never unconditional). Callers MUST scope liveValidate to features
  // whose backend exists at review time (spec-loop: liveValidateFeatures), or relax
  // council.requireUnconditional. Do NOT edit the prompt text below to "fix" this — prompt changes
  // invalidate resume journals for in-flight runs.
  const v = await tryAgent(
`You are the ARBITER of an adversarial council on ${TITLE}${PRREF} (${NAME}). Independently verify contested claims by reading the cited code. ${review()}
"unconditional" = true ONLY if FOR with ZERO blocking conditions/findings: build+tests pass${SPEC ? `, acceptance criteria in ${SPEC} met` : ''}, no security gaps${A.liveValidate ? ', backend behavior validated live' : ''}. Drop findings you cannot verify in code, that are pre-existing/unrelated${C.questioner ? ', or that the QUESTIONER marked UNSUBSTANTIATED' : ''}. Demote LOW/cosmetic nits to in-PR follow-ups (put them in followUps; do NOT block on them). Each blocking finding needs file+line+fix. ${NOISSUE}
${lastFixTests ? `Test evidence from fix round ${lastFixTests.iter} (\`${TEST}\`, reported tests=${lastFixTests.tests}). Last lines of the output:\n${lastFixTests.testTail || '(no output reported)'}\n` : ''}Council positions:
${sides.join('\n\n')}`,
    { label: `arbiter#${iter}`, phase: 'Council', model: M.arbiter, schema: VERDICT_SCHEMA })
  return { verdict: v }
}

try {
for (iter = 1; iter <= C.maxLoops; iter++) {
  costIter = iter
  logCostUpTo(iter - 1)
  if (lowBudget()) { stopReason = 'budget'; break }   // stop before spending a whole round we can't finish
  // fix FIRST (from the previous round's findings) so each review reflects the latest code — all in-PR
  if (pending && pending.length) {
    // fix pipeline: plan (opus, medium) -> implement (opus, low) -> review (opus, low)
    const plan = await tryAgent(
`Plan the fixes for these council findings on ${TITLE}${PRREF} (${NAME}). READ the cited code first. For each finding: the exact file(s) and change, the order of application, risks and interactions between fixes, and the semantic commit split (one conventional commit per logical fix, subject + one-line why). Do NOT edit anything. Output a numbered plan as text.
${pending.map((b, i) => `${i + 1}. ${b}`).join('\n')}`,
      { label: `fix-plan#${iter}`, phase: 'Council', model: M.fixPlan, effort: E.fixPlan })
    if (limitHit) { stopReason = 'limit'; break }
    // agent() resolves to null when the subagent dies. A fix agent with no plan used to run
    // anyway. On 2026-09-09 two fix-plan agents died this way and the loop pushed four commits
    // with no plan behind them. A null or blank plan stops the run.
    if (typeof plan !== 'string' || !plan.trim()) {
      log(`fix plan round ${iter} returned no plan. Stopping before any fix is applied.`)
      stopReason = 'fix-plan-null'
      break
    }
    const fix = await tryAgent(
`Apply these council-raised fixes to ${TITLE}${PRREF} as IN-PR updates in the working tree. Follow the plan below. Implement each fully, verify by reading the result, then run \`${BUILD}\`${A.liveValidate ? ' and re-validate the backend if a fix touched it' : ''}. Then run \`${TEST}\` and report tests as pass, fail, or none (no test script), with testTail set to the last 40 lines of the test output. The test result is evidence for the next council round.${branchPin()}
${pending.map((b, i) => `${i + 1}. ${b}`).join('\n')}

PLAN (from the planning agent — deviate only with a stated reason in notes):
${plan}

${RULES}
${COMMIT(iter)}`,
      { label: `fix#${iter}`, phase: 'Council', model: M.fix, effort: E.fix, agentType: AGENT, schema: FIX_SCHEMA })
    if (limitHit) { stopReason = 'limit'; break }
    // Council review F3 (2026-07-30): the fix result used to be discarded. A build failure or
    // an unlanded push means the next review would re-read IDENTICAL committed code and
    // re-litigate the same findings until maxLoops — a silent budget burn misreported as
    // "did not converge". Stop resumable with the real cause instead.
    // Every term needs a positive result. A null fix is a dead agent, so it stops too. The old
    // check started with `fix &&`, which let a null fix fall through to the fix review.
    if (!fix || fix.buildPassed !== true || (T.branch && fix.pushed !== true)) {
      log(fix
        ? `fix round ${iter} did not land (buildPassed=${fix.buildPassed} pushed=${fix.pushed}): ${(fix.notes || '').slice(0, 200)}`
        : `fix round ${iter} returned no result. Stopping before review.`)
      stopReason = 'fix-failed'
      break
    }
    lastFixTests = { iter, tests: fix.tests, testTail: String(fix.testTail || '').slice(-2000) }
    // Exchange mode: a fix round that landed is one attempt at each blocker it worked on. A fix
    // review reject keeps pendingKeys, so the re-fix counts as another attempt.
    if (EXCHANGE) bumpAttempts(pendingKeys)
    // fix review: a cheap pass that checks each pending item actually landed as planned
    // BEFORE the full council re-reviews. On a reject, the issues become the next round's
    // pending and we re-fix (bounded by maxLoops and the budget guard) instead of burning a
    // full advocate/critic/arbiter round on a botched fix.
    const fr = await tryAgent(
`Review the fix commits just pushed for ${TITLE}${PRREF} (${NAME}). ${review()}
Check ONLY that each item below was fully and correctly implemented (read the code, no fabrication), that no fix introduced an obvious new defect, and that the commits are semantic (one logical fix per commit, body states the finding and why the fix matters). Do NOT re-review the whole PR. ok=true if all items landed. Otherwise list each problem as a self-contained fix instruction in issues.
${pending.map((b, i) => `${i + 1}. ${b}`).join('\n')}`,
      { label: `fix-review#${iter}`, phase: 'Council', model: M.fixReview, effort: E.fixReview, schema: FIXREVIEW_SCHEMA })
    if (limitHit) { stopReason = 'limit'; break }
    // A null fix review never checked the fix. Treating it as a pass let unchecked work reach
    // the council and the merge.
    if (!fr) {
      log(`fix review round ${iter} returned no result. Stopping.`)
      stopReason = 'fix-review-null'
      break
    }
    if (fr.ok !== true) {
      // A reject with no issues gives the next fix round nothing to act on. Clearing pending
      // here used to treat the reject as a pass.
      if (!Array.isArray(fr.issues) || !fr.issues.length) {
        log(`fix review round ${iter} rejected the fix but listed no issues. Stopping.`)
        stopReason = 'fix-review-empty'
        break
      }
      log(`fix review round ${iter} rejected ${fr.issues.length} item(s) — re-fixing next round`)
      pending = fr.issues
      continue
    }
    pending = null
  }

  // Exchange mode returns { stop, detail } or { verdict }. The legacy path returns the same shape.
  const rv = EXCHANGE ? await exchangeReview(iter) : await legacyReview(iter)
  if (rv.stop) { stopReason = rv.stop; stopDetail = rv.detail || null; break }
  verdict = rv.verdict

  // agent() resolves to null (not a throw) on a terminal API error — e.g. a hard session limit
  // that exhausted the harness's own retries. A null arbiter means this round was never judged:
  // stop resumable instead of dereferencing null (this exact crash killed run wf_a995c3db on
  // 2026-06-10: "null is not an object (evaluating 'verdict.verdict')").
  if (!verdict) { stopReason = limitHit ? 'limit' : 'review-incomplete'; break }

  history.push({ iter, verdict: verdict.verdict, unconditional: verdict.unconditional })
  log(`council round ${iter}/${C.maxLoops}: ${verdict.verdict}${verdict.unconditional ? ' (unconditional FOR)' : ''}`)

  // blocking = conditions + non-cosmetic findings. nonBlocking = explicit follow-ups + cosmetic findings (all in-PR, never issues).
  const blocking = [
    ...(verdict.conditions || []),
    ...((verdict.findings || []).filter(f => !isCosmetic(f.severity)).map(fmt)),
  ]
  const nonBlocking = [
    ...(verdict.followUps || []),
    ...((verdict.findings || []).filter(f => isCosmetic(f.severity)).map(fmt)),
  ]
  lastBlocking = blocking
  // Exchange mode: record the ruling in the ledger. A blocker that already took MAX_FIX_ATTEMPTS
  // fix rounds and still blocks will not land by repeating the loop, so the run stops.
  if (EXCHANGE) {
    const blockedNow = rulingToLedger(verdict, rv.findingsById, iter)
    notLanding = blockedNow.filter(e => e.attempts >= MAX_FIX_ATTEMPTS)
    if (notLanding.length) {
      stopReason = 'fix-not-landing'
      stopDetail = notLanding.map(e => `[${e.id}] ${where(e)}: ${e.claim} (${e.attempts} fix attempts)`).join(' | ')
      break
    }
    pendingKeys = blockedNow.map(e => e.key)
  }
  const verdictOk = verdict.verdict === 'FOR' && (!C.requireUnconditional || verdict.unconditional)
  // converged = verdict passes AND ZERO blocking findings remain. Council review F2 (2026-07-30):
  // the !blocking.length term is load-bearing — without it, an arbiter that says "unconditional FOR"
  // while still listing a non-cosmetic finding (or any plain FOR under requireUnconditional:false)
  // converged PAST its own blocker and could auto-merge it. The council's findings outrank the
  // arbiter's self-reported flag.
  // Ultracode fix (2026-08-13, #354 run wf_83839751): non-blockers no longer gate convergence. The
  // old `(!C.applyNonBlockers || !nonBlocking.length)` term let the arbiter hold an unconditional
  // FOR hostage by re-emitting a fresh "optional nit" follow-up every round — eight straight
  // unconditional FORs churned to maxLoops and reported "did not converge". That change made an
  // unconditional FOR with zero blockers converge immediately. The sweep below supersedes the
  // immediate part of it, and keeps the cap that stopped the churn.
  // Ultracode fix (2026-08-25): the 2026-08-13 change threw the baby out. It converged the
  // INSTANT blockers hit zero, so with applyNonBlockers:true the non-blockers never got a fix
  // round to ride and always fell out as inPrFollowUps. The caller then applied them by hand,
  // which is the exact work this loop exists to do. A BOUNDED sweep restores that without
  // reopening the churn: when an unconditional FOR carries non-blockers, spend up to
  // C.nonBlockerSweeps fix rounds on them, then converge whatever the arbiter still emits.
  // The cap is what stops a "fresh optional nit every round" arbiter from holding the FOR
  // hostage to maxLoops. Blockers are unaffected: they still gate convergence with no cap.
  if (verdictOk && !blocking.length) {
    // Sweep only when another iteration remains. A sweep on the last iteration set pending and
    // then left the loop, so an unconditional FOR with zero blockers reported "did not converge".
    if (C.applyNonBlockers && nonBlocking.length && sweeps < C.nonBlockerSweeps && iter < C.maxLoops) {
      sweeps++
      log(`unconditional FOR with ${nonBlocking.length} non-blocker(s) — sweep ${sweeps}/${C.nonBlockerSweeps} applying them in-PR before converging`)
      pending = nonBlocking
      continue
    }
    if (nonBlocking.length) log(`converging with ${nonBlocking.length} non-blocker(s) left after ${sweeps} sweep(s) — returned as inPrFollowUps`)
    converged = true
    break
  }

  // when applyNonBlockers, drive non-blockers to zero too; otherwise only blockers feed the next round
  const toFix = C.applyNonBlockers ? [...blocking, ...nonBlocking] : blocking
  // nothing actionable left but still not converged → re-running would re-review identical code. Stop, report honestly.
  if (!toFix.length) { stalled = true; break }
  pending = toFix
}
} catch (e) { if (e && e.limit) { stopReason = stopReason || 'limit' } else throw e }
logCostUpTo(iter)
costIter = 0                           // verify and merge calls are not part of a council iteration
// Exchange-mode state for every result below. The legacy path reports an empty ledger.
const councilExtra = () => ({ debate: DEBATE, lastReviewedSha, agentCalls: Object.fromEntries(Array.from(iterCalls).filter(([k]) => k > 0)) })

// Resumable stop: bail BEFORE Verify/Merge. Burns no more of the blocked window, and — crucially —
// a degraded/limit-killed round can NEVER reach the merge step. Resume later with resumeFromRunId;
// the journal replays every completed agent() from cache, so only the unfinished round re-runs live.
if (stopReason && !converged) {
  const why = stopReason === 'budget' ? 'turn token budget nearly exhausted'
            : stopReason === 'review-incomplete' ? 'a council reviewer did not complete (likely a limit/blip) — refusing to judge unreviewed code'
            : stopReason === 'fix-failed' ? 'a fix round did not land (no result, build failed, or the push never reached the remote) — re-reviewing identical code would burn rounds for nothing'
            : stopReason === 'fix-plan-null' ? 'the fix plan agent returned no plan. No fix runs without a plan'
            : stopReason === 'fix-review-null' ? 'the fix review agent returned no result. Unchecked fixes do not reach the council'
            : stopReason === 'fix-review-empty' ? 'the fix review rejected the fix but listed no issues, so the next fix round has nothing to act on'
            : stopReason === 'fix-not-landing' ? `a blocker survived ${MAX_FIX_ATTEMPTS} fix attempts, so another round would repeat a fix that does not land`
            : 'hit a usage/rate limit'
  // A blocker that does not land is not a transient failure. A resume would replay the same
  // stop, so this one path is not resumable and needs a person.
  const resumable = stopReason !== 'fix-not-landing'
  const detail = stopDetail ? ` (${stopDetail})` : ''
  log(`council-loop stopping (${resumable ? 'resumable' : 'not resumable'}): ${why}${detail} at round ${iter}`)
  return {
    title: TITLE,
    target: { branch: T.branch, parentRef: PARENT, pr: T.pr },
    council: { config: C, iterations: history.length, stoppedAtRound: iter, history, finalVerdict: verdict, ...councilExtra() },
    verify: null, verified: false, merge: null, councilConverged: false, converged: false, resumable,
    reason: resumable
      ? `stopped early — ${why}${detail}. Resume after limits/budget reset: Workflow({ scriptPath, args, resumeFromRunId }).`
      : `stopped — ${why}${detail}. Fix the blocker by hand or change the approach, then start a new run.`,
    unresolvedBlockers: lastBlocking,
    notLanding,
    ledger: ledgerList(),
    inPrFollowUps: [],
  }
}

// ---------------- Phase 2: Verify ----------------
phase('Verify')
let verify = null, merge = null
// The merge gate. Every term needs a positive result. A null verify, a failed build, failing
// tests, tests "none" without allowNoTests, or a mergeable flag that is not exactly true all
// block the merge. The old gate read only `mergeable !== false`, so a verify that reported a
// failed build or failing tests still merged.
const verifyGate = (v) => {
  if (!v) return { ok: false, why: 'the verify agent returned no result' }
  if (v.build !== 'pass') return { ok: false, why: `the build did not pass (build=${v.build})` }
  if (v.tests === 'none' && !ALLOW_NO_TESTS) return { ok: false, why: 'the verify agent found no tests and allowNoTests is not set' }
  if (v.tests !== 'pass' && v.tests !== 'none') return { ok: false, why: `the tests did not pass (tests=${v.tests})` }
  if (v.mergeable !== true) return { ok: false, why: `the verify agent did not report mergeable:true (mergeable=${v.mergeable})` }
  return { ok: true, why: null }
}
let gate = { ok: false, why: 'verify did not run' }
try {
  verify = await tryAgent(
`Final verification of ${TITLE}${PRREF} — do NOT change code, only verify and report.${branchPin()}
1. \`${BUILD}\` (must pass). 2. \`${TEST}\` (report pass/fail+counts; "none" if no test script).${A.liveValidate ? ' 3. Re-run the backend reset/health to confirm it still applies cleanly.' : ''}
Report concise excerpts + whether mergeable.`,
    { label: 'verify', phase: 'Verify', model: M.verify, schema: VERIFY_SCHEMA })
  gate = verifyGate(verify)
  if (!gate.ok) log(`verify gate failed: ${gate.why}`)

  // ---------------- Phase 3: Merge (optional — squash-merge on an unconditional FOR) ----------------
  // Ultracode review (2026-08-02): in pure working-tree mode T.branch and T.pr
  // both stay undefined, and every merge-phase command template then renders a
  // bare `gh pr merge`. That is the exact call the TARGET LOCK forbids, so the
  // merge phase requires a resolved target.
  if (MERGE && converged && !T.branch && !T.pr) {
    log('merge requested but no branch or PR was resolved (working-tree mode). Skipping squash-merge to avoid a bare gh pr merge.')
  } else if (MERGE && converged && gate.ok) {
    phase('Merge')
    merge = await tryAgent(
`${TITLE}${PRREF} reached an UNCONDITIONAL FOR and verification passed. Squash-merge it now. Stop and report if any step fails — never force.
TARGET LOCK (critical): the ONLY thing you may merge is the PR whose head branch is EXACTLY ${T.branch || '(the target branch)'} and whose base is ${PARENT.replace(/^origin\//, '')}. NEVER run \`gh pr view\`, \`gh pr ready\`, or \`gh pr merge\` WITHOUT an explicit PR number or branch argument — a bare call resolves against the checkout's current branch, which may be a DIFFERENT PR (e.g. the epic PR). Before step 3, confirm with \`gh pr view <ref> --json headRefName,baseRefName\` that headRefName is ${T.branch || 'the target branch'}; if it is anything else, report blocked:true and STOP.
0. IDEMPOTENCY (resume-safe): first run \`gh pr view ${T.pr || T.branch || ''} --json state,mergedAt,headRefName\`. If state is MERGED AND headRefName is ${T.branch || 'the target branch'}, do NOT merge again — report merged:true with that state and stop.
0b. ENSURE A PR EXISTS: if step 0 reported "no pull requests found" (the branch was pushed by a build agent without opening a PR), create one now targeting the parent: \`gh pr create --base ${PARENT.replace(/^origin\//, '')} --head ${T.branch || ''} --title "<type>(<scope>): <description>" --body "<one-paragraph summary of the change>"\` — the title MUST follow the conventional-commit format (e.g. \`feat(scaffold): ...\`). Then continue with the new PR number.
1. Do NOT commit, push, or edit any file. The fix rounds already committed and pushed the branch. If \`git status --porcelain\` shows uncommitted changes, leave them alone and report them in output.
2. SELF-HEAL DRAFT STATE (a draft PR is the real merge blocker, not the approval hook): run \`gh pr ready ${T.pr || T.branch || ''} 2>&1 || true\` BEFORE attempting the merge (\`2>&1\` folds stderr into stdout so it is captured, not discarded; the \`|| true\` only guards the exit code). Capture and report the combined output verbatim regardless of exit code (so unexpected output, e.g. a permissions error, is surfaced rather than swallowed). If the PR was already out of draft this is a harmless no-op.
3. Squash-merge into ${PARENT}: \`gh pr merge ${T.pr || T.branch || ''} --squash --delete-branch\`.
3b. SYNC THE LOCAL PARENT AFTER A SUCCESSFUL MERGE (critical for stacked runs): the squash-merge happened on GitHub only, so the LOCAL ${PARENT_BRANCH} branch is now stale — any later worktree branched from it will carry pre-squash lineage and its PR will hit a phantom merge conflict against the squashed parent. Run \`git fetch origin\`. Then check \`git worktree list\` and \`git rev-parse --abbrev-ref HEAD\`. If ${PARENT_BRANCH} is the current checkout, run \`git merge --ff-only origin/${PARENT_BRANCH}\`. If ${PARENT_BRANCH} is not checked out in any worktree, run \`git fetch origin ${PARENT_BRANCH}:${PARENT_BRANCH}\` (git refuses a non-fast-forward update, which is the point). If ${PARENT_BRANCH} is checked out in a different worktree, do not touch it. NEVER reset a branch, move it with a force flag, or force-push. If the sync command fails, STOP and report the failure verbatim in output. The merge itself still counts, so keep merged:true. Report which sync command ran and its result.
4. IF THE MERGE FAILS, diagnose the REAL reason — run \`gh pr view ${T.pr || T.branch || ''} --json isDraft,statusCheckRollup,mergeable\` and report exactly ONE of these as the stop reason, set blocked:true, and do NOT retry:
   - "draft state" when isDraft is true (you should have cleared this in step 2; if it persists, report it).
   - "failing required checks" when statusCheckRollup contains ANY check whose state is FAILURE or CANCELLED (statusCheckRollup is an ARRAY of check objects — treat any FAILURE/CANCELLED entry as failing; an empty array means no checks are configured, so do NOT attribute the failure to checks).
   - "merge conflict" when mergeable is CONFLICTING.
   NEVER report "approval hook" (or "needs approval") as the stop reason — the approval gate is not the blocker; identify and report the actual draft/checks/conflict cause from the gh pr view output above.
Report the merge result (merged, blocked, and output including the gh pr ready stdout/stderr and any gh pr view diagnostic).`,
      { label: 'merge', phase: 'Merge', model: M.merge, agentType: AGENT, schema: MERGE_SCHEMA })
  } else if (MERGE && converged) {
    log(`converged but the verify gate failed (${gate.why}). Skipping squash-merge.`)
  }
} catch (e) {
  if (e && e.limit) {
    log('council-loop hit a usage/rate limit during verify/merge — resumable')
    return {
      title: TITLE, target: { branch: T.branch, parentRef: PARENT, pr: T.pr },
      council: { config: C, iterations: history.length, history, finalVerdict: verdict, ...councilExtra() },
      verify, verified: false, merge: null, councilConverged: converged, converged: false, resumable: true,
      reason: 'hit a usage/rate limit during verify/merge. Resume with resumeFromRunId once limits reset.',
      unresolvedBlockers: lastBlocking,
      ledger: ledgerList(),
      inPrFollowUps: [],
    }
  }
  throw e
}

// A null verify is a dead agent, not a verdict. Stop resumable so a resume re-runs verify.
// Nothing merged on this path because the gate above needs a verify result.
if (!verify) {
  log('council-loop stopping (resumable): the verify agent returned no result')
  return {
    title: TITLE, target: { branch: T.branch, parentRef: PARENT, pr: T.pr },
    council: { config: C, iterations: history.length, history, finalVerdict: verdict, ...councilExtra() },
    verify: null, verified: false, merge: null, councilConverged: converged, converged: false, resumable: true,
    reason: 'stopped early. The verify agent returned no result, so the merge gate refused to merge. Resume with resumeFromRunId to re-run verify.',
    unresolvedBlockers: lastBlocking,
    ledger: ledgerList(),
    inPrFollowUps: [],
  }
}

// outstanding in-PR follow-ups (explicit follow-ups + cosmetic findings). With applyNonBlockers these are empty on convergence;
// otherwise the driver folds them into the PR — NEVER an issue.
const inPrFollowUps = [
  ...((verdict && verdict.followUps) || []),
  ...(((verdict && verdict.findings) || []).filter(f => isCosmetic(f.severity)).map(fmt)),
]
// Convergence and verification stay separate fields. `converged` is the AND of both, because
// every caller reads it as "ready to merge". A council FOR on code that fails its build is not.
const verified = gate.ok
const reason = !converged
  ? (stalled
    ? 'non-unconditional verdict with no actionable findings left — could not progress without re-litigating identical code'
    : `did not converge within ${C.maxLoops} council(s)`)
  : !verified
    ? `the council converged, but the verify gate failed: ${gate.why}. Nothing was merged.`
    : (inPrFollowUps.length ? 'unconditional FOR — zero blocking findings (remaining non-blockers returned as in-PR follow-ups)' : 'unconditional FOR — zero findings remaining')
// A merge agent that died leaves a verified branch unmerged. The merge prompt is idempotent,
// so a resume can re-run it.
const mergeDied = MERGE && converged && verified && !!(T.branch || T.pr) && !merge

return {
  title: TITLE,
  target: { branch: T.branch, parentRef: PARENT, pr: T.pr },
  // iterations = judged rounds (history entries). The raw loop variable over-counted by one on
  // maxLoops exhaustion (council review F4, 2026-07-30).
  council: { config: C, iterations: history.length, history, finalVerdict: verdict, ...councilExtra() },
  verify,
  verified,             // true only when the verify gate passed (build pass, tests pass or allowed none, mergeable true)
  merge,                // squash-merge result when merge:true + converged + verified; null otherwise
  councilConverged: converged,  // the council verdict alone
  converged: converged && verified,
  resumable: mergeDied, // true only when the merge agent died after a passed gate
  reason: mergeDied ? `${reason} The merge agent returned no result. Resume with resumeFromRunId to re-run the merge.` : reason,
  unresolvedBlockers: lastBlocking,  // blocking findings from the last judged round — empty on convergence
  ledger: ledgerList(), // exchange mode: every blocker with its status and fix attempts. Empty in the legacy mode
  inPrFollowUps,        // apply in-PR / fold into the PR — never file as a GitHub issue
}
