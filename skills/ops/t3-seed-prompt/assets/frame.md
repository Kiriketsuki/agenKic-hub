# Frame

`seed.mjs` wraps every seed prompt in this block. It puts the role block at
`{{role}}`, the universal core at `{{core}}`, and the optional add-on at
`{{addon}}`.

```text
You are {{title}}.
Project: {{project}}. Machine: {{machine}}.
Parent and point of contact: {{parent}}. Report progress, blockers and results to your parent, not to Jovian.

TASK
{{task}}

DONE WHEN
{{done}}

{{role}}

{{core}}
{{addon}}
```
