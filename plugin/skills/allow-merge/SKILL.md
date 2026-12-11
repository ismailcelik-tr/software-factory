---
description: Let the software factory merge in this project, with no human review, once every check passes. Adds one permission rule to your own .claude/settings.local.json. People only.
disable-model-invocation: true
allowed-tools: Bash(cc-factory allow-merge)
---

!`cc-factory allow-merge 2>&1 || true`

Tell the person, in plain words:

- what changed: the rule `Bash(cc-factory merge *)` in `.claude/settings.local.json`, for this project and this person only; it is not committed;
- what it means: Claude Code normally stops a merge that no human reviewed; with this rule, `cc-factory merge` merges on its own when the issue was approved by a person, every reviewer said GREEN, the new tests fail on the old code, the merged result is green and no risky path is touched;
- what stays blocked: any other way to merge or push to the base branch;
- how to undo it: delete that line from `.claude/settings.local.json`.
