# Reframepen Worked Examples

## Example 1. Issue dispatch (`dispatch` mode)

Raw issue from backlog: `#48: Background worker retries sometimes execute the same webhook job twice.`

### Stage 1. Reframe

- **Candidate shapes**:
  1. **Non-atomic lease claim (`compare-and-swap` race)**: Two workers select the same pending row before either marks it claimed. Sign: duplicate start timestamps milliseconds apart.
  2. **Heartbeat lease expiry (`stale lease fencing`)**: A slow handler finishes after its TTL expires and commits without a fencing token. Sign: second run starts exactly `lease_ttl` seconds after the first.
  3. **Webhook delivery redelivery without idempotency key**: Downstream caller retries on timeout after server state already persisted. Sign: two distinct job IDs carry the same external event key.
- **Key terms**: `fencing token` (monotonic lock version checked on write), `compare-and-swap claim` (`UPDATE ... RETURNING` single atomic transition), `idempotency key` (deduplication key enforced by unique index), and `visibility timeout` (lease window exceeding p99 execution plus jitter).
- **Adjacent field**: Distributed block storage and Paxos leases reject zombie writers at commit time with fencing tokens. Analogy limit: here one SQLite or Postgres unique constraint suffices without full consensus.
- **Blind spots**: Crash recovery mid-flight, missing unique constraint migration on existing duplicate rows, and downstream HTTP retries triggering identical payloads.

### Stage 2. Decide direction (Coordinator gate)

- **Chosen direction**: Fix candidate 1 (`compare-and-swap` claim) paired with candidate 2 (`fencing token` guard on completion update), verified against local worker source `src/queue/worker.ts` and `src/queue/claim.sql`.
- **Rejected for this issue**: Rewriting the webhook HTTP client (different intake path) or adding an external Redis lock service (overbuilt scope).
- **Target role**: `Fix` child thread.

### Stage 3. Sharpen

1. **Specialist move**: Inspect SQL transaction isolation and isolation level around `claimNextJob`, and check how `completeJob` guards against expired leases.
2. **Rawest material**: `src/queue/worker.ts`, `src/queue/store.ts`, `tests/worker.retry.test.ts`, and recent retry failure logs.
3. **Methods and tools**: Add a concurrency reproducer spawning multiple parallel pollers over slow handlers before editing, then test atomic claim + monotonic `lease_epoch` fence.
4. **Outside check**: Concurrent stress test running 20 workers across 200 simulated slow jobs (`-count=20` or 20 iterations) passes with zero duplicate executions and green CI.

### Emitted `t3-seed-prompt` slots

```sh
--role fix \
--title "Fix: queue · duplicate-job-lease #48" \
--slug "duplicate-job-lease" \
--task "Read src/queue/worker.ts, src/queue/store.ts, and tests/worker.retry.test.ts directly. Address the duplicate execution root cause as an atomic compare-and-swap job claim paired with a monotonic fencing epoch checked on job completion. Write a failing multi-worker concurrency reproducer before changing production code. Do not add Redis or alter webhook HTTP ingestion (out of scope). Guard edge cases where a slow handler finishes after lease expiry." \
--done "The concurrent 20-worker stress test passes 20 consecutive runs with zero duplicate executions, all existing queue tests pass, and CI is green on PR."
```

---

## Example 2. Steering an active child thread (`steer` mode)

Orch inspects `Build: sync · watch-debounce #52` and sees the worker adding `setTimeout(..., 400)` retries to stop a watcher test flake.

### Stage 1. Reframe

- Fixed sleeps mask non-deterministic filesystem watcher readiness (`inotify` queue lag) under load. The real mechanism needed is a **readiness barrier** (explicit watcher-armed event or deterministic event-queue drain hook), not wall-clock delay guessing.

### Stage 2. Decide direction

- Redirect the `Build` child from arbitrary `setTimeout` polling to an explicit watcher-ready signal checked cleanly inside tests. Keep production API unchanged unless a readiness callback already exists.

### Stage 3. Sharpen and redirect message

```text
Stop adding wall-clock `setTimeout` delays in tests/watch.test.ts. Under parallel load, fixed sleeps still flake and waste runner time.

Instead, inspect src/sync/watcher.ts lines 1-120 directly. Find where the underlying FS watch handle transitions to ready, and expose an internal deterministic barrier or Promise for tests to await before firing writes (prototype checking whether `chokidar`/`fs.watch` `'ready'` event settles the race).

Outside check: Run the watcher test file 30 consecutive times under CPU load (`for i in $(seq 30); do ...`) with zero fixed sleeps added and zero failures.
```
