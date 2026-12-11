"""Running programs: git and gh by argv, the project's own commands through a shell."""

from __future__ import annotations

import os
import signal
import subprocess
from dataclasses import dataclass
from pathlib import Path

TAIL_LINES = 40
# Set by git for hooks; they would point a child's git at the wrong repository.
GIT_VARS = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_PREFIX")


class CommandError(RuntimeError):
    pass


def _env() -> dict:
    env = {k: v for k, v in os.environ.items() if k not in GIT_VARS}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


def run(argv: list[str], cwd: Path, *, check: bool = True, input: str | None = None) -> str:
    done = subprocess.run(
        argv, cwd=str(cwd), input=input, text=True, env=_env(),
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    if check and done.returncode != 0:
        detail = (done.stderr or done.stdout).strip()
        raise CommandError(f"{' '.join(argv[:3])} failed: {detail}")
    return done.stdout


@dataclass
class Result:
    ok: bool
    timed_out: bool
    tail: str


def run_script(command: str, cwd: Path, log: Path, timeout: int) -> Result:
    """Run one of the project's own commands (setup, tests), its output kept in log."""
    log.parent.mkdir(parents=True, exist_ok=True)
    posix = os.name == "posix"
    with open(log, "w", encoding="utf-8") as out:
        proc = subprocess.Popen(
            command, shell=True, cwd=str(cwd), env=_env(), stdout=out,
            stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=posix,
        )
        try:
            code = proc.wait(timeout=timeout)
            timed_out = False
        except subprocess.TimeoutExpired:
            if posix:
                os.killpg(proc.pid, signal.SIGKILL)
            else:
                proc.kill()
            proc.wait()
            code, timed_out = None, True

    lines = log.read_text(encoding="utf-8", errors="replace").splitlines()
    return Result(code == 0, timed_out, "\n".join(lines[-TAIL_LINES:]))
