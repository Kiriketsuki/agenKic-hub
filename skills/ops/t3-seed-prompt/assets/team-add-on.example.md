# Team add-on example

`seed.mjs` appends this block only when you pass `--addon <path>`. Copy this example into a project or private file and pass its path with `--addon <path>`. Never put a group add-on into an unrelated project prompt.

```text
TEAM ADD-ON
- Compute budget: use remote CI sandboxes when local or self-hosted runners are queued, while quota remains.
- Org and reporting lines: follow your team org chart (for example, Owner: <subteam> reports under Owner: <area>).
- Slack channels: #team-agents (<agents-channel-id>) is for agent-to-agent working traffic. #team-requirements (<requirements-channel-id>) holds formal requirements, and the requirements coordinator posts there. The chief-of-staff bot never posts requirements directly.
- Requirements flow: hand a topic to the requirements coordinator only when hardening it for the team lead, and only after the user completes an interview with an owner. Follow "Team Slack channel routing" in the t3-thread-naming skill.
- Backlog close-out: new team work requested by the user goes into the chief-of-staff bot backlog rather than directly into a new thread, unless the user says to start it immediately.
```
