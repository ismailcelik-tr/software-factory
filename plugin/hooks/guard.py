#!/usr/bin/env python3
"""PreToolUse guard: keeps each role to its own commands in a factory project.

A seatbelt, not a vault: it reads command text, so a determined rewrite can
get past it. The merge gate in cc-factory does not rely on it.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

CONFIG = Path(".factory") / "config.json"
FACTORY_AGENT = "factory:"
REVIEWER = "factory:review-"
FILE_TOOLS = ("Write", "Edit", "MultiEdit", "NotebookEdit")

STEP = r"[^;&|\n]*"
HUMAN_ONLY = re.compile(r"\bcc-factory\s+(approve|resume|allow-merge)\b")
VERDICT = re.compile(r"\bcc-factory\s+verdict\s+\S+\s+(\S+)")
VERDICT_ANY = re.compile(r"\bcc-factory\s+verdict\b")
MERGE = re.compile(r"\bcc-factory\s+merge\b")
PUSH = re.compile(rf"\bgit\b{STEP}\bpush\b")
GH = re.compile(r"(?:^|[;&|(`\s])gh\s")
GH_MERGE = re.compile(rf"\bgh\s+pr\s+merge\b|\bgh\s+api\b{STEP}/merge\b")


def decide(tool: str, tool_input: dict, agent: str | None, base: str = "main") -> tuple[str, str] | None:
    """(decision, reason) for a call, or None to let the usual permissions decide. agent: None in the main conversation."""
    factory_agent = bool(agent and agent.startswith(FACTORY_AGENT))

    if tool in FILE_TOOLS:
        path = str(tool_input.get("file_path") or tool_input.get("notebook_path") or "").replace("\\", "/")
        if "/.factory/" not in path or "/.factory/worktrees/" in path:
            return None
        if path.endswith("/.factory/config.json") and not factory_agent:
            return "ask", "this changes the factory's own rules"
        return "deny", "the factory's files change only through cc-factory"

    if tool != "Bash":
        return None
    command = str(tool_input.get("command", ""))

    if HUMAN_ONLY.search(command):
        return "deny", "only a person runs this: /factory:approve, /factory:resume, /factory:allow-merge"

    if VERDICT_ANY.search(command):
        lenses = VERDICT.findall(command)
        if not lenses or not agent or any(agent != REVIEWER + lens for lens in lenses):
            return "deny", "only the reviewer of that lens records its verdict"

    if MERGE.search(command) and agent:
        return "deny", "only the main conversation runs cc-factory merge"

    if factory_agent and (PUSH.search(command) or GH.search(command)):
        return "deny", "factory agents never push or call GitHub: the conductor does that through cc-factory"

    pushes_base = re.search(rf"\bgit\b{STEP}\bpush\b{STEP}\b{re.escape(base)}\b", command)
    if not agent and (GH_MERGE.search(command) or pushes_base):
        return "ask", f"this merges or pushes to {base} around the factory's checks"
    return None


def _project(cwd: str) -> Path | None:
    here = Path(cwd or ".").resolve()
    for folder in (here, *here.parents):
        if (folder / CONFIG).is_file():
            return folder
    return None


def main() -> int:
    try:
        event = json.load(sys.stdin)
        project = _project(event.get("cwd", ""))
        if project is None:
            return 0
        try:
            base = json.loads((project / CONFIG).read_text(encoding="utf-8")).get("base", "main")
        except ValueError:
            base = "main"
        agent = event.get("agent_type") if event.get("agent_id") else None
        found = decide(event.get("tool_name", ""), event.get("tool_input") or {}, agent, base)
    except (OSError, ValueError, AttributeError):
        return 0

    if found:
        decision, reason = found
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": decision,
            "permissionDecisionReason": f"software factory: {reason}",
        }}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
