"""cc-factory: the factory's command line. Claude and people call this, nothing deeper."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

from factory.config import CONFIG_PATH, MODE_LOCAL, MODE_PR, Config
from factory.flow import CHANGES, GREEN, Factory, FlowError
from factory.git import Repo
from factory.shell import CommandError, run

EXIT_OK = 0
EXIT_REFUSED = 1
EXIT_ERROR = 2

MERGE_RULE = "Bash(cc-factory merge *)"
LOCAL_SETTINGS = ".claude/settings.local.json"
FACTORY_IGNORE = "*\n!.gitignore\n!config.json\n"


def _text(value: str) -> str:
    """A text option; "-" reads it from stdin."""
    return sys.stdin.read() if value == "-" else value


def _print_json(data) -> None:
    print(json.dumps(data, indent=2, ensure_ascii=False))


def _outcome(outcome) -> int:
    print(outcome.message)
    return EXIT_OK if outcome.ok else EXIT_REFUSED


def cmd_init(args) -> int:
    root = Repo.find(Path.cwd()).root
    path = root / CONFIG_PATH
    if path.exists() and not args.force:
        raise FlowError(f"{CONFIG_PATH} exists: edit it, or pass --force")
    config = Config(test=args.test, setup=args.setup or "", mode=args.mode, base=args.base,
                    issues_file=args.issues_file)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(config.to_dict(), indent=2) + "\n", encoding="utf-8")
    (root / ".factory/.gitignore").write_text(FACTORY_IGNORE, encoding="utf-8")
    push = "" if args.mode == MODE_LOCAL else " and push"
    print(f"wrote {CONFIG_PATH}. Review it, then commit .factory/{push} to {args.base}: "
          "the factory only follows rules that are on the base branch.")
    return EXIT_OK


def cmd_doctor(args) -> int:
    lines, ok = [], True

    def check(passed: bool, text: str) -> None:
        nonlocal ok
        ok = ok and passed
        lines.append(f"{'ok ' if passed else 'NO '} {text}")

    check(shutil.which("git") is not None, "git is installed")
    factory = Factory.open()
    config = factory.config
    check(True, f"rules from {factory.host.base_ref}: mode {config.mode}, test `{config.test}`")
    check(factory.repo.sha(factory.host.base_ref) is not None, f"{config.base} exists")
    if config.mode == MODE_PR:
        check(shutil.which("gh") is not None, "gh is installed")
        try:
            run(["gh", "auth", "status"], factory.repo.root)
            check(True, "gh is signed in")
        except (CommandError, OSError):
            check(False, "gh is signed in (run: gh auth login)")
    settings = factory.repo.root / LOCAL_SETTINGS
    allowed = settings.exists() and MERGE_RULE in settings.read_text(encoding="utf-8")
    check(allowed, "merging is allowed in this project" + ("" if allowed else " (run /factory:allow-merge)"))
    if factory.board.halted:
        check(False, f"the line is stopped: {factory.board.halted}")
    print("\n".join(lines))
    return EXIT_OK if ok else EXIT_REFUSED


def cmd_issues(args) -> int:
    _print_json(Factory.open().issues())
    return EXIT_OK


def cmd_triage(args) -> int:
    try:
        cards = json.loads(sys.stdin.read())
    except ValueError as error:
        raise FlowError(f"triage reads a JSON list on stdin: {error}") from error
    if not isinstance(cards, list) or not all(isinstance(c, dict) for c in cards):
        raise FlowError("triage reads a JSON list of cards on stdin")
    print(f"triaged {Factory.open().triage(cards)} issues")
    return EXIT_OK


def cmd_approve(args) -> int:
    done = Factory.open().approve(args.n)
    print("approved " + " ".join(f"#{n}" for n in done))
    return EXIT_OK


def cmd_next(args) -> int:
    factory = Factory.open()
    card = factory.next()
    if card is None:
        print(f"nothing to do: {factory.board.halted}" if factory.board.halted else "nothing approved is waiting")
        return EXIT_REFUSED
    _print_json(card)
    return EXIT_OK


def cmd_show(args) -> int:
    factory = Factory.open()
    card = factory.card(args.n)
    issue = factory.host.issue(args.n) or {}
    _print_json({**card, "body": issue.get("body", ""), "base_ref": factory.host.base_ref})
    return EXIT_OK


def cmd_start(args) -> int:
    _print_json(Factory.open().start(args.n))
    return EXIT_OK


def cmd_proof(args) -> int:
    try:
        data = json.loads(sys.stdin.read())
    except ValueError as error:
        raise FlowError(f"proof reads a JSON object on stdin: {error}") from error
    card = Factory.open().proof(args.n, data)
    print(f"#{args.n} -> {card['lane']}")
    return EXIT_OK


def cmd_built(args) -> int:
    return _outcome(Factory.open().built(args.n, _text(args.reply)))


def cmd_verdict(args) -> int:
    card = Factory.open().verdict(args.n, args.lens, args.verdict, _text(args.notes))
    print(f"#{args.n} {args.lens}: {args.verdict} -> {card['lane']}")
    return EXIT_OK


def cmd_merge(args) -> int:
    return _outcome(Factory.open().merge(args.n))


def cmd_park(args) -> int:
    Factory.open().park(args.n, args.reason)
    print(f"#{args.n} -> needs_you")
    return EXIT_OK


def cmd_status(args) -> int:
    factory = Factory.open()
    if args.json:
        _print_json(factory.board.data)
    else:
        print(factory.status())
    return EXIT_OK


def cmd_resume(args) -> int:
    Factory.open().resume()
    print("the line runs again")
    return EXIT_OK


def cmd_allow_merge(args) -> int:
    """A person's consent, for this project only, to merges no human reviewed."""
    repo = Repo.find(Path.cwd())
    path = repo.root / LOCAL_SETTINGS
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    allow = data.setdefault("permissions", {}).setdefault("allow", [])
    if MERGE_RULE not in allow:
        allow.append(MERGE_RULE)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

    if not repo.git("check-ignore", LOCAL_SETTINGS, check=False):
        exclude = Path(repo.git("rev-parse", "--path-format=absolute", "--git-path", "info/exclude"))
        exclude.parent.mkdir(parents=True, exist_ok=True)
        with open(exclude, "a", encoding="utf-8") as out:
            out.write(f"\n{LOCAL_SETTINGS}\n")
    print(f"added {MERGE_RULE} to {LOCAL_SETTINGS} (yours only, not committed). "
          "The factory may now merge in this project once every check passes.")
    return EXIT_OK


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="cc-factory", description="Claude Code Software Factory")
    sub = parser.add_subparsers(dest="command", required=True)

    def add(name, func, help):
        cmd = sub.add_parser(name, help=help)
        cmd.set_defaults(func=func)
        return cmd

    init = add("init", cmd_init, "write .factory/config.json")
    init.add_argument("--test", required=True, help="the command that runs the tests")
    init.add_argument("--setup", help="run once in each new worktree, e.g. npm ci")
    init.add_argument("--mode", choices=[MODE_PR, MODE_LOCAL], default=MODE_PR)
    init.add_argument("--base", default="main")
    init.add_argument("--issues-file", default="issues.json", help="local mode: the issues file")
    init.add_argument("--force", action="store_true")

    add("doctor", cmd_doctor, "check the setup")
    add("issues", cmd_issues, "print open issues the board has not seen, as JSON")
    add("triage", cmd_triage, "read triage cards (JSON list) from stdin")
    add("approve", cmd_approve, "approve issues: people only").add_argument("n", type=int, nargs="+")
    add("next", cmd_next, "print the next approved issue, as JSON")
    add("show", cmd_show, "print one card with its issue text").add_argument("n", type=int)
    add("start", cmd_start, "make the branch and worktree for an issue").add_argument("n", type=int)
    add("proof", cmd_proof, "record a reproduction (JSON on stdin)").add_argument("n", type=int)

    built = add("built", cmd_built, "a build round is committed: run the fast gate")
    built.add_argument("n", type=int)
    built.add_argument("--reply", default="", help="answers to the reviewers' notes; - reads stdin")

    verdict = add("verdict", cmd_verdict, "record a review: reviewers only")
    verdict.add_argument("n", type=int)
    verdict.add_argument("lens")
    verdict.add_argument("verdict", choices=[GREEN, CHANGES])
    verdict.add_argument("--notes", default="", help="numbered notes, each 'blocking:' or 'later:'; - reads stdin")

    add("merge", cmd_merge, "check everything again and merge").add_argument("n", type=int)
    park = add("park", cmd_park, "hand an issue to a person")
    park.add_argument("n", type=int)
    park.add_argument("reason")
    add("status", cmd_status, "show the board").add_argument("--json", action="store_true")
    add("resume", cmd_resume, "start a stopped line again: people only")
    add("allow-merge", cmd_allow_merge, "allow merges in this project: people only")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        return args.func(args)
    except (FlowError, CommandError) as error:
        print(f"cc-factory: {error}", file=sys.stderr)
        return EXIT_ERROR
