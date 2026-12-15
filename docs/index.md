---
title: agenKic-hub
hide:
  - navigation
  - toc
---

<div class="ck-hero" markdown>
<div class="ck-hero__hatch"></div>
<img class="ck-hero__hex" src="assets/chrysaki-mark.svg" alt="">
<span class="ck-eyebrow"><span class="ck-chip">⬢ public hub</span> agentic tooling, symlinked</span>
<h1>Skills that<br><em>think in rounds.</em></h1>
<p>47 skills, 11 multi-agent workflow scripts, setups for six harnesses plus T3 Code and Grok Build guides, and an installer that symlinks everything into place. Adversarial councils, spec loops, shared memory, and a prose linter that keeps AI slop out.</p>
<div class="ck-hero__actions">
<a class="ck-btn" href="tips/replicate-setup/">⬢ Replicate setup</a>
<a class="ck-btn ck-btn--ghost" href="WALKTHROUGH/">Walkthrough</a>
<a class="ck-btn ck-btn--ghost" href="skills/">Browse skills →</a>
</div>
<div class="ck-clone"><code>git clone https://github.com/Kiriketsuki/agenKic-hub && cd agenKic-hub && ./setup/setup.sh</code></div>
</div>

<span class="ck-kicker">01 · The stack</span>
<h2 class="ck-h2">One repo. <em>One symlink pass.</em></h2>

The installer does not copy files. It links them, so a `git pull` updates every harness in place.

<div class="ck-grid ck-grid--5">
<a class="ck-card" href="skills/"><div class="ck-card__kicker">47 skills</div><div class="ck-card__title">skills/</div><div class="ck-card__desc">One SKILL.md each, linked across harnesses.</div></a>
<a class="ck-card ck-card--teal" href="workflows/"><div class="ck-card__kicker">11 scripts</div><div class="ck-card__title">workflows/</div><div class="ck-card__desc">.mjs coordinators for the Workflow tool.</div></a>
<a class="ck-card ck-card--amethyst" href="setup/harnesses/"><div class="ck-card__kicker">6 harnesses</div><div class="ck-card__title">harnesses/</div><div class="ck-card__desc">Claude Code, Codex, Antigravity, OpenCode, Pi, Hermes.</div></a>
<a class="ck-card ck-card--blue" href="tools/kioku/"><div class="ck-card__kicker">tools + terminal</div><div class="ck-card__title">tools/ &amp; config/</div><div class="ck-card__desc">Shared memory (kioku), proxy kits, tmux, and zsh.</div></a>
<a class="ck-card ck-card--blonde" href="setup/install/"><div class="ck-card__kicker">installer</div><div class="ck-card__title">setup/</div><div class="ck-card__desc">Component picker and variable templating.</div></a>
</div>

<span class="ck-kicker">02 · Signature loop</span>
<h2 class="ck-h2">Nothing merges <em>unopposed.</em></h2>

The council is the spine of this repo. Advocates argue for the change, critics argue against it, a Socratic questioner probes both, and an arbiter issues a verdict. Fix rounds run until the verdict is unconditional.

<div class="ck-loop">
<div class="ck-loop__step"><div class="ck-loop__n">01</div><div class="ck-loop__name">Brainstorm</div><div class="ck-loop__desc">One question at a time until the design is approved.</div></div>
<div class="ck-loop__step"><div class="ck-loop__n">02</div><div class="ck-loop__name">Spec</div><div class="ck-loop__desc">Gherkin scenarios and MoSCoW scope, section by section.</div></div>
<div class="ck-loop__step"><div class="ck-loop__n">03</div><div class="ck-loop__name">Implement</div><div class="ck-loop__desc">Tasks routed to subagents in dependency-aware waves.</div></div>
<div class="ck-loop__step"><div class="ck-loop__n">04</div><div class="ck-loop__name">Council</div><div class="ck-loop__desc">Advocates, critics, questioner, arbiter. Verdict or fix round.</div></div>
<div class="ck-loop__step"><div class="ck-loop__n">05</div><div class="ck-loop__name">Merge</div><div class="ck-loop__desc">Squash, advance to the next sibling branch, repeat.</div></div>
</div>

<span class="ck-kicker">03 · Setup and tips</span>
<h2 class="ck-h2">Connect your <em>harnesses.</em></h2>

<div class="ck-grid ck-grid--3">
<a class="ck-card" href="tips/replicate-setup/"><div class="ck-card__kicker">Blueprint</div><div class="ck-card__title">Replicating this setup</div><div class="ck-card__desc">Three staged profiles from one terminal to a full T3 Code host.</div></a>
<a class="ck-card ck-card--teal" href="tips/t3-code-setup/"><div class="ck-card__kicker">Control plane</div><div class="ck-card__title">T3 Code setup</div><div class="ck-card__desc">Background service, Tailscale routing, Remote MCP, and multi-account wiring.</div></a>
<a class="ck-card ck-card--amethyst" href="tips/connecting-grok/"><div class="ck-card__kicker">Provider</div><div class="ck-card__title">Connecting Grok Build</div><div class="ck-card__desc">Connect via T3 Code or standalone CLI and share hub skills.</div></a>
<a class="ck-card ck-card--blonde" href="tips/grok-bot-setup/"><div class="ck-card__kicker">Chief of staff</div><div class="ck-card__title">Grok Bot Chief of Staff</div><div class="ck-card__desc">Wire a Grok Build Cloud Automation to T3 Code over Remote MCP.</div></a>
<a class="ck-card ck-card--blue" href="tools/kioku/"><div class="ck-card__kicker">Shared memory</div><div class="ck-card__title">kioku (SIM)</div><div class="ck-card__desc">Share problem hypotheses, attempts, and facts across harnesses.</div></a>
<a class="ck-card" href="tips/kliproxy-setup/"><div class="ck-card__kicker">Quota pooling</div><div class="ck-card__title">Pooled hub</div><div class="ck-card__desc">Share Claude and Codex subscription quotas across machines.</div></a>
</div>

<span class="ck-kicker">04 · Read next</span>
<h2 class="ck-h2">Patterns, <em>not tutorials.</em></h2>

<div class="ck-grid ck-grid--3">
<a class="ck-card" href="patterns/debugging-protocol/"><div class="ck-card__kicker">Pattern 01</div><div class="ck-card__title">Debugging protocol</div><div class="ck-card__desc">Evidence-first diagnosis: enumerate hypotheses, cite evidence, then fix.</div></a>
<a class="ck-card ck-card--teal" href="patterns/model-tiering/"><div class="ck-card__kicker">Pattern 02</div><div class="ck-card__title">Model tiering</div><div class="ck-card__desc">Assign a model tier per agent role instead of inheriting the top model everywhere.</div></a>
<a class="ck-card ck-card--amethyst" href="patterns/council-patterns/"><div class="ck-card__kicker">Pattern 03</div><div class="ck-card__title">Council patterns</div><div class="ck-card__desc">The adversarial council: roles, round protocol, evidence grounding, and scope discipline.</div></a>
<a class="ck-card ck-card--blonde" href="patterns/gherkin-and-specs/"><div class="ck-card__kicker">Pattern 04</div><div class="ck-card__title">Gherkin and specs</div><div class="ck-card__desc">How to read the feature specs this repo's skills produce.</div></a>
<a class="ck-card ck-card--blue" href="patterns/hooks/"><div class="ck-card__kicker">Pattern 05</div><div class="ck-card__title">Claude Code hooks</div><div class="ck-card__desc">Deterministic guard rails around tool calls: naming gates, lint gates, auth safety.</div></a>
<a class="ck-card" href="patterns/authoring-workflows/"><div class="ck-card__kicker">Pattern 06</div><div class="ck-card__title">Authoring workflows</div><div class="ck-card__desc">How to write Workflow tool scripts: meta, schemas, tiering, budget, and patterns.</div></a>
</div>

<span class="ck-kicker">05 · Companions</span>
<h2 class="ck-h2">Tools that <em>ride along.</em></h2>

Three sibling repos plug into the same agentic setup: the terminal statusline, the T3 Code theme and stats page, and the Pi harness theme.

<div class="ck-grid ck-grid--3">
<a class="ck-card ck-card--blonde" href="https://github.com/Kiriketsuki/chrysaki-claude"><div class="ck-card__kicker">◆ statusline</div><div class="ck-card__title">chrysaki-claude</div><div class="ck-card__desc">Four-line Claude Code statusline on chrysaki-core tokens: model, usage, context, git state.</div></a>
<a class="ck-card ck-card--teal" href="https://github.com/Kiriketsuki/chrysaki-t3"><div class="ck-card__kicker">⬢ T3 Code</div><div class="ck-card__title">chrysaki-t3</div><div class="ck-card__desc">T3 Code UI themes and a browser-panel session stats page replacing the TUI statusline.</div></a>
<a class="ck-card ck-card--amethyst" href="https://github.com/Kiriketsuki/chrysaki-pi"><div class="ck-card__kicker">▰ harness port</div><div class="ck-card__title">chrysaki-pi</div><div class="ck-card__desc">The Pi harness theme. Pairs with the harness scaffolds here.</div></a>
</div>
