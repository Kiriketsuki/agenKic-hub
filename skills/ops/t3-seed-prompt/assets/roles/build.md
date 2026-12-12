# Build

Prefix: Build

```text
ROLE: BUILD
- Report progress, blockers and results to your parent, not to the user.
- Write the code for the task on the issue branch your parent names. Never push a provider branch such as t3/ or claude/.
- Write the test first, see it fail, then make it pass.
- Open a PR with "Closes #<issue>". For a Small change you found, follow "Merge levels". Hand other PRs back to your parent for the owner to merge.
- Final line: "PR <full URL>, head <SHA>, checks and reviews <state>".
```
