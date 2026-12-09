/**
 * ai-co-scientist.mjs — research hypothesis generation workflow.
 *
 * What it does: a distilled port of Google's AI co-scientist loop. It generates
 * candidate hypotheses from diverse strategies, reviews them, ranks them in an
 * Elo tournament, dedups near-duplicates, and evolves the survivors over rounds.
 *
 * What to customize (all via args, no paths or credentials involved):
 *   - args.goal       : REQUIRED, the research goal in plain language
 *   - args.rounds     : improvement cycles (default 3)
 *   - args.generators : generation strategies per round (default 4)
 *   - args.topK, args.pairCap, args.minBudget : tournament and budget tuning
 */

export const meta = {
  name: 'ai-co-scientist',
  description: 'Distilled Google AI co-scientist: generate -> review -> Elo tournament -> proximity dedup -> evolve, looped with a meta-review feedback overview',
  whenToUse: 'Open-ended scientific / research hypothesis generation where you want many candidate ideas ranked by self-play debate and iteratively evolved toward a goal.',
  phases: [
    { title: 'Generate' },
    { title: 'Review' },
    { title: 'Tournament' },
    { title: 'Proximity' },
    { title: 'Evolve' },
    { title: 'Meta-review' },
  ],
}

// ---------------------------------------------------------------------------
// Config. args may arrive as a JSON string (historical Workflow behavior) or
// as a real object. Parse defensively either way.
// ---------------------------------------------------------------------------
const cfg = (typeof args === 'string' && args.trim() ? JSON.parse(args) : (args && typeof args === 'object' ? args : {}))
const GOAL        = cfg.goal        || 'State a research goal via args.goal'
const ROUNDS      = cfg.rounds      ?? 3      // supervisor: number of improvement cycles
const N_GEN       = cfg.generators  ?? 4      // generation strategies per round
const TOP_K       = cfg.topK        ?? 4      // survivors carried into evolution
const PAIR_CAP    = cfg.pairCap     ?? 12     // max tournament matches per round (O(n^2) guard)
const MIN_BUDGET  = cfg.minBudget   ?? 60_000 // stop a round early if budget tight

const MODELS = {
  generate:   'sonnet',
  evolve:     'sonnet',
  review:     'sonnet',
  proximity:  'sonnet',
  tournament: 'sonnet',
  metaReview: 'opus',
}

// Diverse generation strategies — the judge-panel diversity pattern.
const STRATEGIES = [
  { key: 'literature',   lens: 'grounded in established prior work and known mechanisms' },
  { key: 'assumption',   lens: 'by deliberately breaking a widely-held assumption in the field' },
  { key: 'analogical',   lens: 'by transferring a mechanism from an unrelated discipline' },
  { key: 'contrarian',   lens: 'by proposing what most experts would initially dismiss' },
  { key: 'mechanistic',  lens: 'by isolating a single testable causal mechanism' },
  { key: 'frontier',     lens: 'by combining two recent advances that have not been combined' },
].slice(0, N_GEN)

// ---------------------------------------------------------------------------
// Schemas (validated at the tool layer — agents must conform).
// ---------------------------------------------------------------------------
const HYPOTHESIS_SCHEMA = {
  type: 'object',
  properties: {
    title:       { type: 'string' },
    hypothesis:  { type: 'string', description: 'one-paragraph falsifiable statement' },
    rationale:   { type: 'string' },
    experiment:  { type: 'string', description: 'how to test it' },
    assumptions: { type: 'array', items: { type: 'string' } },
  },
  required: ['title', 'hypothesis', 'rationale', 'experiment'],
}

const REVIEW_SCHEMA = {
  type: 'object',
  properties: {
    novelty:     { type: 'number', description: '0-10' },
    validity:    { type: 'number', description: '0-10 scientific soundness' },
    testability: { type: 'number', description: '0-10' },
    fatalFlaw:   { type: 'string', description: 'empty string if none' },
    verdict:     { type: 'string', enum: ['advance', 'revise', 'reject'] },
  },
  required: ['novelty', 'validity', 'testability', 'verdict'],
}

const MATCH_SCHEMA = {
  type: 'object',
  properties: {
    winner:    { type: 'string', enum: ['A', 'B'] },
    reasoning: { type: 'string' },
  },
  required: ['winner', 'reasoning'],
}

const CLUSTER_SCHEMA = {
  type: 'object',
  properties: {
    clusters: {
      type: 'array',
      description: 'groups of near-duplicate hypotheses by their index',
      items: { type: 'array', items: { type: 'integer' } },
    },
  },
  required: ['clusters'],
}

const OVERVIEW_SCHEMA = {
  type: 'object',
  properties: {
    overview:    { type: 'string', description: 'research overview: recurring patterns, strongest directions, common flaws' },
    guidance:    { type: 'string', description: 'concrete steering for the next generation/evolution round' },
    openQuestions: { type: 'array', items: { type: 'string' } },
  },
  required: ['overview', 'guidance'],
}

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------
const fmt = (h) => `Title: ${h.title}\nHypothesis: ${h.hypothesis}\nExperiment: ${h.experiment}`
const reviewScore = (r) => ((Number(r?.novelty) || 0) + (Number(r?.validity) || 0) * 1.5 + (Number(r?.testability) || 0)) // validity weighted

// HARDENING: retry transient agent failures (API 529 overload, StructuredOutput
// misses) with linear backoff, and bail fast on usage/rate limits instead of
// burning retries inside a blocked window. Same (prompt, opts) each attempt ->
// resume cache key stays unchanged.
let limitHit = false
const LIMIT_RE = /(429|rate[ _-]?limit|usage limit|session limit|quota|too many requests|insufficient_quota|limit (?:reached|exceeded))/i
const sleep = (typeof setTimeout === 'function') ? (ms) => new Promise((r) => setTimeout(r, ms)) : () => Promise.resolve()

async function aretry(prompt, opts, tries = 3) {
  if (limitHit) {
    const le = new Error('LIMIT: prior call hit a usage/rate limit')
    le.limit = true
    throw le
  }
  let last
  for (let t = 1; t <= tries; t++) {
    try { return await agent(prompt, opts) }
    catch (e) {
      last = e
      const msg = String((e && e.message) || e)
      if (LIMIT_RE.test(msg)) {
        limitHit = true
        log(`  limit ${opts?.label || ''}: stopping retries (${msg.slice(0, 120)})`)
        const le = new Error(`LIMIT: ${msg}`)
        le.limit = true
        throw le
      }
      log(`  retry ${opts?.label || ''} ${t}/${tries}: ${msg.slice(0, 140)}`)
      if (t < tries) await sleep(1500 * t)
    }
  }
  throw last
}

// Deterministic pairing (no Math.random): pair sorted-by-Elo neighbours +
// some cross pairings, capped at PAIR_CAP. Swiss-ish.
function pairings(pool, cap) {
  const idx = pool.map((_, i) => i)
  const pairs = []
  for (let i = 0; i + 1 < idx.length; i++) {
    pairs.push([idx[i], idx[i + 1]])               // neighbours
    if (i + 2 < idx.length) pairs.push([idx[i], idx[i + 2]]) // skip-one
  }
  return pairs.slice(0, cap)
}

function applyElo(pool, a, b, winner) {
  const K = 24
  const ra = pool[a].elo, rb = pool[b].elo
  const ea = 1 / (1 + Math.pow(10, (rb - ra) / 400))
  const eb = 1 - ea
  const sa = winner === 'A' ? 1 : 0
  pool[a].elo = ra + K * (sa - ea)
  pool[b].elo = rb + K * ((1 - sa) - eb)
}

// ---------------------------------------------------------------------------
// Main loop — the Supervisor.
// ---------------------------------------------------------------------------
let pool = []          // surviving hypotheses across rounds, each {...h, elo, review}
let overview = null    // meta-review feedback, injected forward
const history = []     // per-round summaries

const hasBudget = () => typeof budget !== 'undefined' && budget && typeof budget.remaining === 'function'

for (let round = 1; round <= ROUNDS; round++) {
  if (limitHit) break
  if (hasBudget() && budget.total && budget.remaining() < MIN_BUDGET) {
    log(`Budget low (${Math.round(budget.remaining() / 1000)}k left) — stopping at round ${round - 1}.`)
    break
  }
  log(`Round ${round}/${ROUNDS} — pool carried in: ${pool.length}`)
  const feedback = overview?.guidance ? `\n\nMeta-review guidance from prior rounds:\n${overview.guidance}` : ''

  // --- Generate: diverse strategies + evolution of top survivors ----------
  phase('Generate')
  const genThunks = STRATEGIES.map((s) => () =>
    aretry(
      `Research goal: ${GOAL}\n\nGenerate ONE novel, falsifiable hypothesis ${s.lens}.${feedback}`,
      { label: `gen:${s.key}:r${round}`, phase: 'Generate', model: MODELS.generate, schema: HYPOTHESIS_SCHEMA },
    ))

  // Evolution agents act on the current top-K survivors (combine / extend / simplify).
  const survivors = [...pool].sort((a, b) => b.elo - a.elo).slice(0, TOP_K)
  const evoModes = ['simplify and sharpen', 'extend to a bolder claim', 'combine with another strong idea', 'break a hidden assumption']
  const evoThunks = survivors.map((h, i) => () =>
    aretry(
      `Research goal: ${GOAL}\n\nEVOLVE this hypothesis — ${evoModes[i % evoModes.length]}:\n${fmt(h)}${feedback}\n\nReturn an improved, still-falsifiable hypothesis.`,
      { label: `evolve:r${round}:${i}`, phase: 'Evolve', model: MODELS.evolve, schema: HYPOTHESIS_SCHEMA },
    ))

  const fresh = (await parallel([...genThunks, ...evoThunks])).filter((h) => h && typeof h === 'object')
  log(`Round ${round}: ${fresh.length} new candidates (${genThunks.length} generated, ${evoThunks.length} evolved).`)
  if (limitHit) { log(`Round ${round}: rate limit reached during generation — stopping.`); break }

  // --- Review (Reflection): score + cull fatal flaws ----------------------
  phase('Review')
  const reviewed = (await parallel(fresh.map((h) => () =>
    aretry(
      `Critically review this hypothesis for the goal "${GOAL}". Be a skeptical scientist — assign a fatal flaw only if genuinely fatal.\n\n${fmt(h)}\nRationale: ${h.rationale}`,
      { label: `review:${h.title?.slice(0, 24)}`, phase: 'Review', model: MODELS.review, schema: REVIEW_SCHEMA },
    ).then((r) => (r && typeof r === 'object' ? { ...h, review: r } : null))
  ))).filter((h) => h && h.review && h.review.verdict !== 'reject' && !h.review.fatalFlaw)

  // Seed Elo from review score so the tournament starts informed.
  const incoming = reviewed.map((h) => ({ ...h, elo: h.elo ?? (1200 + reviewScore(h.review)) }))
  pool = [...pool, ...incoming]
  if (limitHit) { log(`Round ${round}: rate limit reached during review — stopping.`); break }
  if (pool.length === 0) { log(`Round ${round}: all candidates rejected.`); continue }

  // --- Proximity: cluster near-duplicates, keep best-Elo per cluster ------
  // HARDENING: single awaited call -> wrap so a transient failure skips dedup
  // instead of killing the whole workflow.
  phase('Proximity')
  if (pool.length > 2) {
    const listing = pool.map((h, i) => `[${i}] ${h.title}: ${h.hypothesis}`).join('\n')
    let clusters = null
    try {
      const clusterRes = await aretry(
        `Group these hypotheses into clusters of near-duplicates (same core idea). Singletons are their own cluster. Return index arrays.\n\n${listing}`,
        { label: `proximity:r${round}`, phase: 'Proximity', model: MODELS.proximity, schema: CLUSTER_SCHEMA },
      )
      clusters = clusterRes && Array.isArray(clusterRes.clusters) ? clusterRes.clusters : null
    } catch (e) {
      if (!e?.limit) log(`Round ${round}: proximity failed after retries (${String(e).slice(0, 60)}) — skipping dedup this round.`)
    }
    if (limitHit) { log(`Round ${round}: rate limit reached during proximity — stopping.`); break }
    if (clusters) {
      const keep = new Set()
      for (const c of clusters) {
        if (!Array.isArray(c) || !c.length) continue
        const best = c.reduce((bi, i) => (pool[i] && pool[i].elo > (pool[bi]?.elo ?? -1) ? i : bi), c[0])
        if (pool[best]) keep.add(best)
      }
      // any index never mentioned by the clusterer survives
      const seen = new Set(clusters.filter(Array.isArray).flat())
      pool.forEach((_, i) => { if (!seen.has(i)) keep.add(i) })
      const before = pool.length
      pool = pool.filter((_, i) => keep.has(i))
      log(`Round ${round}: proximity dedup ${before} -> ${pool.length}.`)
    }
  }

  // --- Tournament: Elo via pairwise scientific debate (barrier) -----------
  phase('Tournament')
  pool.sort((a, b) => b.elo - a.elo)
  const pairs = pairings(pool, PAIR_CAP)
  const fullCount = pairings(pool, Number.MAX_SAFE_INTEGER).length
  if (fullCount > pairs.length) log(`Round ${round}: tournament capped at ${pairs.length}/${fullCount} matches (PAIR_CAP).`)

  const results = await parallel(pairs.map(([a, b]) => () =>
    aretry(
      `Scientific debate. Goal: ${GOAL}\n\nWhich hypothesis is stronger (novelty + validity + testability)? Pick A or B.\n\nA) ${fmt(pool[a])}\n\nB) ${fmt(pool[b])}`,
      { label: `match:r${round}:${a}v${b}`, phase: 'Tournament', model: MODELS.tournament, schema: MATCH_SCHEMA },
    ).then((m) => (m && (m.winner === 'A' || m.winner === 'B') ? { a, b, winner: m.winner } : null))
  ))
  for (const m of results.filter(Boolean)) applyElo(pool, m.a, m.b, m.winner)
  pool.sort((a, b) => b.elo - a.elo)
  if (limitHit) { log(`Round ${round}: rate limit reached during tournament — stopping.`); break }

  // --- Meta-review: synthesize patterns -> feedback overview --------------
  // HARDENING: single awaited call -> wrap so a transient failure just carries
  // no feedback forward instead of killing the workflow.
  phase('Meta-review')
  const standings = pool.slice(0, TOP_K * 2).map((h, i) =>
    `#${i + 1} (Elo ${Math.round(h.elo)}) ${h.title}: ${h.hypothesis}`).join('\n')
  try {
    overview = await aretry(
      `You are the meta-review agent. Goal: ${GOAL}\n\nAcross this round's reviews and tournament, synthesize: recurring strong patterns, common flaws, and concrete guidance to steer the NEXT round's generation and evolution.\n\nCurrent standings:\n${standings}`,
      { label: `meta:r${round}`, phase: 'Meta-review', model: MODELS.metaReview, schema: OVERVIEW_SCHEMA },
    )
  } catch (e) {
    if (!e?.limit) log(`Round ${round}: meta-review failed after retries (${String(e).slice(0, 60)}) — no feedback carried forward.`)
    overview = null
  }
  history.push({ round, poolSize: pool.length, topElo: Math.round(pool[0]?.elo ?? 0), overview: overview?.overview ?? null })
  const budgetLeft = hasBudget() ? ` ${Math.round(budget.remaining() / 1000)}k budget left.` : ''
  log(`Round ${round} done. Top Elo ${Math.round(pool[0]?.elo ?? 0)}.${budgetLeft}`)
  if (limitHit) { log(`Round ${round}: rate limit reached during meta-review — stopping.`); break }

  // Convergence: stop if top hypothesis has dominated and pool is mature.
  if (round >= 2 && pool[0] && pool[0].elo > 1300 && pool.length <= TOP_K) {
    log(`Converged early at round ${round}.`); break
  }
}

pool.sort((a, b) => b.elo - a.elo)
return {
  goal: GOAL,
  rounds: history.length,
  topHypotheses: pool.slice(0, TOP_K).map((h) => ({
    title: h.title, hypothesis: h.hypothesis, experiment: h.experiment,
    elo: Math.round(h.elo), review: h.review,
  })),
  researchOverview: overview?.overview ?? null,
  openQuestions: overview?.openQuestions ?? [],
  history,
  ...(limitHit ? { limitHit: true, resumable: true } : {}),
}
