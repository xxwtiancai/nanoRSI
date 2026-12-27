"""Workspace configuration: one TOML file, validated once, frozen by the ledger."""
from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path


class ConfigError(ValueError):
    pass


@dataclass(frozen=True)
class ModelConfig:
    model: str = "configure-your-model"
    base_url: str = ""
    api_key_file: str = ""
    max_tokens: int = 8192
    timeout_s: float = 600.0
    thinking: str = "disabled"
    temperature: float = 0.0  # rollouts must be comparable across harnesses; raise it to sample


@dataclass(frozen=True)
class RunnerConfig:
    kind: str = "agent"  # agent: the built-in terminal agent in a local directory; command: a workspace command
    command: list[str] = field(default_factory=list)
    timeout_s: int = 3600
    workers: int = 2


@dataclass(frozen=True)
class BudgetConfig:
    max_rollouts: int = 200
    max_improver_calls: int = 40
    max_seconds: int = 0  # wall-clock budget of one evolve run; 0 disables it


@dataclass(frozen=True)
class ExperimentConfig:
    mode: str = "recursive"  # recursive: the improver may rewrite itself; iterative: it stays as seeded
    generations: int = 3
    children: int = 2
    seed: int = 0


@dataclass(frozen=True)
class Config:
    experiment_id: str
    goal: str
    experiment: ExperimentConfig = field(default_factory=ExperimentConfig)
    model: ModelConfig = field(default_factory=ModelConfig)
    runner: RunnerConfig = field(default_factory=RunnerConfig)
    budget: BudgetConfig = field(default_factory=BudgetConfig)
    harness_root: str = "harness"
    tasks_manifest: str = "tasks/manifest.json"
    eval_command: list[str] = field(default_factory=list)


def _section(data: dict, name: str) -> dict:
    value = data.get(name, {})
    if not isinstance(value, dict):
        raise ConfigError(f"[{name}] must be a table")
    return value


def _command(section: dict, key: str) -> list[str]:
    value = section.get(key, [])
    if not isinstance(value, list) or any(not isinstance(part, str) for part in value):
        raise ConfigError(f"{key} must be an array of strings")
    return list(value)


def _bounded(section: dict, key: str, default: int, low: int, high: int) -> int:
    value = int(section.get(key, default))
    if not low <= value <= high:
        raise ConfigError(f"{key} must be between {low} and {high}")
    return value


def _experiment(exp: dict) -> tuple[str, ExperimentConfig]:
    goal = str(exp.get("goal", "")).strip()
    mode = str(exp.get("mode", "recursive"))
    if not goal:
        raise ConfigError("[experiment] goal is required")
    if mode not in {"recursive", "iterative"}:
        raise ConfigError("[experiment] mode must be recursive or iterative")
    return goal, ExperimentConfig(
        mode=mode, generations=_bounded(exp, "generations", 3, 1, 50), children=_bounded(exp, "children", 2, 1, 6),
        seed=int(exp.get("seed", 0)))


def load_config(path: Path) -> Config:
    try:
        data = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as error:
        raise ConfigError(f"cannot read {path}: {error}") from error
    exp = _section(data, "experiment")
    goal, experiment = _experiment(exp)
    model_section = _section(data, "model")
    model = ModelConfig(
        model=str(model_section.get("model", "configure-your-model")),
        base_url=str(model_section.get("base_url", "")),
        api_key_file=str(model_section.get("api_key_file", "")),
        max_tokens=int(model_section.get("max_tokens", 8192)),
        timeout_s=float(model_section.get("timeout_s", 600)),
        thinking=str(model_section.get("thinking", "disabled")),
        temperature=float(model_section.get("temperature", 0.0)),
    )
    if model.thinking not in {"enabled", "disabled"}:
        raise ConfigError("[model] thinking must be enabled or disabled")
    if not 0.0 <= model.temperature <= 2.0:
        raise ConfigError("[model] temperature must be between 0 and 2")
    runner_section = _section(data, "runner")
    runner = RunnerConfig(
        kind=str(runner_section.get("kind", "agent")),
        command=_command(runner_section, "command"),
        timeout_s=int(runner_section.get("timeout_s", 3600)),
        workers=_bounded(runner_section, "workers", 2, 1, 16),
    )
    if runner.kind not in {"agent", "command"}:
        raise ConfigError("[runner] kind must be agent or command")
    if runner.kind == "command" and not runner.command:
        raise ConfigError("[runner] command is required when kind is command")
    if runner.kind == "agent" and not _command(_section(data, "eval"), "command"):
        raise ConfigError("[eval] command is required with the built-in agent: only the evaluator can score its sandboxes")
    budget_section = _section(data, "budget")
    budget = BudgetConfig(
        max_rollouts=int(budget_section.get("max_rollouts", 200)),
        max_improver_calls=int(budget_section.get("max_improver_calls", 40)),
        max_seconds=int(budget_section.get("max_seconds", 0)),
    )
    if budget.max_rollouts < 1 or budget.max_improver_calls < 1 or budget.max_seconds < 0:
        raise ConfigError("[budget] limits must be positive (max_seconds may be 0 = off)")
    return Config(
        experiment_id=str(exp.get("id", Path(path).parent.name)),
        goal=goal, experiment=experiment, model=model, runner=runner, budget=budget,
        harness_root=str(_section(data, "harness").get("root", "harness")),
        tasks_manifest=str(_section(data, "tasks").get("manifest", "tasks/manifest.json")),
        eval_command=_command(_section(data, "eval"), "command"),
    )
