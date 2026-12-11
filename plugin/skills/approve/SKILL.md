---
description: Approve issues for the software factory to build and merge. People only.
argument-hint: <issue numbers>
disable-model-invocation: true
allowed-tools: Bash(cc-factory approve *)
---

!`cc-factory approve $ARGUMENTS 2>&1 || true`

Tell the person in one line which issues are approved, or the error above in plain words. An issue that was in Needs you with work on its branch goes back to the builder with that work kept. Then: "Run /factory:run to build them."
