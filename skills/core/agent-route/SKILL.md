---
name: agent-route
description: >-
  Recommend the best agent type for a task based on domain, complexity, and
  available specializations (/agent-route). Use when choosing a subagent,
  building a team, or spawning Agent or TeamCreate without an obvious
  subagent_type.
---

## How Agent Types Work

There are three layers of agents, checked in this order:

| Layer | Source | How to Use |
|:---|:---|:---|
| **Built-in** | Claude Code core | `subagent_type` param on Agent tool (e.g., `Explore`, `Plan`) |
| **Custom** | `~/.claude/agents/*.md` | `subagent_type` param matching the agent name from frontmatter |
| **Plugin** | Installed plugins | `subagent_type` with qualified name (e.g., `codex:codex-rescue`) |

Check the Agent tool's own list of agent types before you route. A name that is not
in that list does not exist, so do not recommend it. `references/agent-catalog.md`
lists the agent types on the author's machine. It is a snapshot, not the source of truth.

## Quick Routing Table

| Task Domain | First Choice | Fallback |
|:---|:---|:---|
| Codebase search/exploration (read-only) | `Explore` | `general-purpose` |
| Architecture/planning (read-only) | `Plan` | `Software Architect` |
| Bug investigation (read-only, never edits) | `diagnosis` | `general-purpose` |
| Implementation (full-stack) | `Senior Developer` | `general-purpose` |
| Backend/API design and build | `Backend Architect` | `Software Architect` |
| Frontend/UI build | `Frontend Developer` | `Senior Developer` |
| Python scripts, data processing, automation | `Python Specialist` | `general-purpose` |
| Code review | `Code Reviewer` | `general-purpose` |
| Security analysis | `Security Engineer` | `Code Reviewer` |
| Git, branching, CI/CD workflow | `Git Workflow Master` | `general-purpose` |
| Documentation | `Technical Writer` | `general-purpose` |
| Testing/QA | `Code Reviewer` | `general-purpose` |
| Pipeline orchestration | `Agents Orchestrator` | `general-purpose` |
| MCP server building | `MCP Builder` | `Senior Developer` |
| Robotics, ROS, vehicle control | `Robotics & ROS Engineer` | `general-purpose` |
| Aurrigo Visual Explainer pages | `Aurrigo Visual Explainer` | `general-purpose` |
| Teaching material, lectures, assessments | `Lecturer Assistant` | `Technical Writer` |
| Claude Code questions | `claude-code-guide` | -- |
| Second model on a diagnosis or implementation | `codex:codex-rescue` | `clodeks:codex-exec` |
| One scripted Codex task with a JSON result | `clodeks:codex-exec` | `codex:codex-rescue` |

Gaps: no agent exists for DevOps, SRE, database tuning, API testing or performance
benchmarking. Route that work to `Backend Architect` (databases, APIs),
`Git Workflow Master` (CI/CD) or `general-purpose`. Say so in the Reason line.

For the full list with tool access, read `references/agent-catalog.md`.

## Decision Factors

- **Scope**: Read-only investigation = `diagnosis`, implementation = developer agents, review = reviewer agents
- **Read-only types**: `Explore`, `Plan` and `diagnosis` cannot edit files. Do not route build work to them.
- **Domain specificity**: Generic coding = `Senior Developer`, specialized domain (ROS, MCP, Python) = domain agent
- **Blast radius**: Narrow file search = `Explore`, multi-file refactor = `Software Architect` then `Senior Developer`
- **Pipeline stage**: Planning = `Plan`, building = developer agents, review = `Code Reviewer`
- **Tool access**: Match the agent's tool access to what the task requires.

## Output Format

When invoked, produce:

```
Recommended: [Agent Name]
Layer: [built-in / custom / plugin]
subagent_type: "[exact value for Agent tool]"
Reason: [one sentence]
Fallback: [Agent Name] if [condition]
```

## Usage

```
/agent-route "investigate why the auth middleware is failing"
/agent-route "build a REST API for the fleet management system"
/agent-route "review the changes in this PR"
/agent-route  # describe the task and get a recommendation
```
