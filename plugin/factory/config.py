"""The project's factory settings, kept in .factory/config.json on the base branch."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field, fields

CONFIG_PATH = ".factory/config.json"
MODE_PR = "pr"
MODE_LOCAL = "local"

# A project can replace this list with "ask_globs".
DEFAULT_ASK = [
    # sign-in and secrets
    "**/*auth*", "**/*auth*/**", "**/*login*", "**/*login*/**", "**/*password*",
    "**/*secret*", "**/*permission*", "**/*crypto*", "**/.env*",
    # data and deployment
    "**/migrations/**", "**/*.sql", "**/Dockerfile*", "**/docker-compose*", "**/*.tf",
    # dependencies
    "**/package.json", "**/package-lock.json", "**/yarn.lock", "**/pnpm-lock.yaml",
    "**/requirements*.txt", "**/pyproject.toml", "**/poetry.lock", "**/uv.lock", "**/Pipfile*",
    "**/go.mod", "**/go.sum", "**/Cargo.toml", "**/Cargo.lock", "**/Gemfile*",
    "**/composer.json", "**/pom.xml", "**/build.gradle*",
    # what decides whether a test run is green
    "**/conftest.py", "**/pytest.ini", "**/tox.ini", "**/setup.cfg", "**/jest.config.*",
    "**/vitest.config.*", "**/Makefile",
]

# Always on: these files decide what the factory itself may do.
ALWAYS_ASK = [
    ".factory/**", "**/.claude/**", "**/CLAUDE*.md", "**/AGENTS.md", "**/.mcp.json",
    ".github/**", ".gitlab-ci.yml", ".circleci/**", "**/.gitattributes", ".gitmodules",
]

DEFAULT_TESTS = [
    "**/tests/**", "**/test/**", "**/__tests__/**", "**/spec/**",
    "**/test_*", "**/*_test.*", "**/*.test.*", "**/*.spec.*",
]


DEFAULT_REVIEWERS = ["correctness", "shape", "security"]


class ConfigError(ValueError):
    pass


@dataclass
class Config:
    test: str
    mode: str = MODE_PR
    base: str = "main"
    setup: str = ""
    label: str = "factory"
    issues_file: str = "issues.json"
    reviewers: list[str] = field(default_factory=lambda: list(DEFAULT_REVIEWERS))
    max_rounds: int = 3
    max_lines: int = 400
    test_timeout: int = 900
    ci_timeout: int = 1200
    test_globs: list[str] = field(default_factory=lambda: list(DEFAULT_TESTS))
    ask_globs: list[str] = field(default_factory=lambda: list(DEFAULT_ASK))

    def to_dict(self) -> dict:
        return asdict(self)


def parse(text: str) -> Config:
    try:
        data = json.loads(text)
    except ValueError as error:
        raise ConfigError(f"{CONFIG_PATH} is not valid JSON: {error}") from error
    if not isinstance(data, dict):
        raise ConfigError(f"{CONFIG_PATH} must be a JSON object")

    sample = Config(test="x").to_dict()
    for key, value in data.items():
        if key not in sample:
            raise ConfigError(f"unknown setting: {key}")
        if type(value) is not type(sample[key]):
            raise ConfigError(f"{key} must be {type(sample[key]).__name__}")
        if isinstance(value, list) and not all(isinstance(item, str) for item in value):
            raise ConfigError(f"{key} must be a list of strings")

    if not str(data.get("test", "")).strip():
        raise ConfigError("set \"test\" to the command that runs your tests")
    if data.get("mode", MODE_PR) not in (MODE_PR, MODE_LOCAL):
        raise ConfigError(f"mode must be {MODE_PR} or {MODE_LOCAL}")
    if "reviewers" in data and not data["reviewers"]:
        raise ConfigError("reviewers cannot be empty")
    base = data.get("base", "main")
    if not base or base.startswith("-"):
        raise ConfigError("base must be a branch name")
    return Config(**{f.name: data[f.name] for f in fields(Config) if f.name in data})
