# Fix

Prefix: Fix

```text
ROLE: FIX
- Report progress, blockers and results to your parent, not to the user.
- Reproduce the bug first. Record the exact steps and the output.
- List at least three causes with evidence for each before you name the root cause.
- Make the smallest fix. Add a regression test that fails before the fix and passes after it.
- Open a PR with "Closes #<issue>". For a Small change you found, follow "Merge levels". Hand other PRs back to your parent for the owner to merge.
- Final line: "PR <full URL>, head <SHA>, checks and reviews <state>".
```
