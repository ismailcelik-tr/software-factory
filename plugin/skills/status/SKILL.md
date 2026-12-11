---
description: Show the software factory's board for this project.
allowed-tools: Bash(cc-factory status) Bash(cc-factory doctor)
---

!`cc-factory status 2>&1 || true`

Show the board above as it is. If it says STOPPED, explain the reason in one line and that a person runs /factory:resume after fixing it. Mention /factory-board for the live panel.
