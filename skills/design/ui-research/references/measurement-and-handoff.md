# Measurement and Handoff Reference

## Live browser and source checks

Inspect styles, motion, and accessibility attributes directly whenever you control a browser tab:

```js
// Layout, typography, radius, surface, and transition settings
(() => {
  const s = getComputedStyle($el);
  return {
    font: `${s.fontWeight} ${s.fontSize}/${s.lineHeight} ${s.fontFamily}`,
    padding: `${s.paddingTop} ${s.paddingRight} ${s.paddingBottom} ${s.paddingLeft}`,
    radius: s.borderRadius,
    shadow: s.boxShadow,
    transition: `${s.transitionProperty} ${s.transitionDuration} ${s.transitionTimingFunction}`,
  };
})();
```

Capture active CSS or Web Animations timing while an element opens or closes:

```js
document.getAnimations().map((anim) => ({
  target: anim.effect?.target?.tagName,
  timing: anim.effect?.getComputedTiming(),
}));
```

Verify accessibility behavior mechanically across keyboard interactions:

- Check initial `document.activeElement` right after opening and again after `Escape` or confirmation closes the widget.
- Check `role`, `aria-expanded`, `aria-controls`, `aria-activedescendant`, and focus-ring visibility on `:focus-visible`.
- Test both `1440 px` desktop density and `390 px` mobile width for touch targets and clipped labels.

When logins, paywalls, or anti-bot challenges block a live target, do not bypass the gate. Read official documentation, changelogs, engineering notes, or open-source repository source files instead and record that exact source class.

## Standalone handoff prompt template

Save handoff prompts outside the repository (session artifact folder or `$XDG_CACHE_HOME/ui-research/<slug>.md`). Keep decisions clear from open implementation choices so the next agent owns how to wire the code cleanly.

```markdown
# <Target capability or interaction change>

<Brief context stating the user problem, audience, and decision this work settles.>

## Starting context

<Relevant repository paths, existing components, and active design tokens.>

## Settled decisions

<Each interaction decision with exact timings, states, ARIA roles, copy, and rationale.>

## Research evidence

<Verified findings with source URLs, tags (measured, read in source, documented), and notable tradeoffs.>

## Open to your judgment

<Implementation questions intentionally left flexible, and what a strong result achieves.>
```

Omit empty sections. Never inject redundant warnings to run tests, check types, or avoid guessing.
