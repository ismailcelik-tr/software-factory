#!/usr/bin/env python3
"""Guard hooks for a factory project.

PreToolUse: keeps each role to its own commands.
SubagentStop (argument "stop") and the SubagentHandback tool: a reviewer may not
end before recording its verdict. This build discards a Stop block once the
agent has handed back, so the hand-back itself is refused, once per agent.

A seatbelt, not a vault: it reads command text, so a determined rewrite can
get past it. The merge gate in cc-factory does not rely on it.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

CONFIG = Path(".factory") / "config.json"
BOARD = Path(".factory") / "board.json"
REVIEW_LANE = "review"
HANDBACK = "SubagentHandback"
MARKS = Path(".factory") / "log"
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


def unrecorded(board: dict, lens: str) -> list[int]:
    """Cards waiting for review whose latest change has no verdict from this lens."""
    missing = []
    for card in board.get("cards", {}).values():
        last = (card.get("rounds") or [{}])[-1]
        if card.get("lane") != REVIEW_LANE or not last.get("fast"):
            continue
        if card.get("reviews", {}).get(lens, {}).get("sha") != last.get("head"):
            missing.append(card["n"])
    return sorted(missing)


def _missing(agent: str, project: Path) -> str | None:
    """What a reviewer must do before it ends, or None."""
    if not agent.startswith(REVIEWER) or not (project / BOARD).exists():
        return None
    lens = agent[len(REVIEWER):]
    missing = unrecorded(json.loads((project / BOARD).read_text(encoding="utf-8")), lens)
    if not missing:
        return None
    n = missing[0]
    return (f"Your review of #{n} is not recorded, so it does not count. Run: "
            f"cc-factory verdict {n} {lens} GREEN --notes - (or CHANGES), with your numbered notes on stdin.")


def _stop(event: dict, project: Path) -> dict | None:
    if event.get("stop_hook_active"):
        return None
    reason = _missing(event.get("agent_type") or "", project)
    return {"decision": "block", "reason": reason} if reason else None


def _handback(event: dict, project: Path) -> tuple[str, str] | None:
    reason = _missing(event.get("agent_type") or "", project)
    if not reason:
        return None
    mark = project / MARKS / f"handback-{event.get('agent_id', 'main')}"
    if mark.exists():
        return None
    mark.parent.mkdir(parents=True, exist_ok=True)
    mark.write_text("")
    return "deny", reason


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
        if sys.argv[1:] == ["stop"]:
            block = _stop(event, project)
            if block:
                print(json.dumps(block))
            return 0
        agent = event.get("agent_type") if event.get("agent_id") else None
        if event.get("tool_name") == HANDBACK:
            found = _handback(event, project) if agent else None
        else:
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
