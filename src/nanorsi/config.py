"""Load and validate a workspace. The search parameters follow the RRSI coding instance."""
from __future__ import annotations

import math
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

POSITIVE = ("calibration_runs", "rounds", "trials", "candidates", "edits_min", "edits_max", "prune_window", "fail_traces",
            "success_traces", "proposer_turns", "analyst_turns")
NON_NEGATIVE = ("stall_window", "explore_slots", "repair_rounds")
NUMBERS = ("delta", "delta_z", "beta0", "beta1", "w_s", "w_c", "w_n", "max_missing_frac")
CALIBRATE = "calibrate"  # [evolve] delta = "calibrate": estimate the noise band from the baseline's own trials

class ConfigError(ValueError):
    pass

@dataclass
class EvolveConfig:
    rounds: int = 20                    # T
    trials: int = 2                     # k trials per task and candidate
    candidates: int = 2                 # m proposals per round
    edits_min: int = 1                  # b_min, b_max: the annealed budget of edits one candidate may bundle
    edits_max: int = 4
    stall_window: int = 3               # w: rounds without gain past the noise band that make a stall
    explore_slots: int = 1              # m_draft: candidates reserved for never-tried components when stalled
    delta: float | None = 0.017         # the noise band; None = estimate it from the baseline's own trials
    calibration_runs: int = 1          # independent baseline evaluations for automatic calibration
    delta_z: float = 2.0                # z of delta = z * sd_null
    beta0: float = 0.1                  # cost rule: added tokens must be paid for by measured gain
    beta1: float = 44.5
    w_s: float = 0.0                    # the rule inside the noise band
    w_c: float = 15.0
    w_n: float = 0.5
    prune_window: int = 4               # n_prune
    repair_rounds: int = 5              # critic rejections a candidate may be repaired from
    fail_traces: int = 30               # n_fail_traces
    success_traces: int = 6             # n_success_traces
    max_missing_frac: float = 0.2       # more trials without a verdict than this invalidates an evaluation
    proposer_turns: int = 40
    analyst_turns: int = 30

@dataclass
class ModelConfig:
    model: str = ""
    base_url: str = ""
    api_key_file: str = ""
    temperature: float = 0.0
    thinking: str = "disabled"
    max_tokens: int = 4096
    timeout_s: int = 300

@dataclass
class RunnerConfig:
    kind: str = "agent"                 # "agent": the local shell; "command": a benchmark adapter's command
    command: list[str] = field(default_factory=list)
    timeout_s: int = 900                # one rollout's ceiling, verifier included for a fused runner
    workers: int = 2

@dataclass
class BudgetConfig:
    max_rollouts: int = 200
    max_calls: int = 600                # search-role invocations (each is several model calls)
    max_seconds: int = 0                # wall clock of the whole workspace; 0 leaves it open

@dataclass
class Config:
    experiment_id: str
    goal: str = ""
    evolve: EvolveConfig = field(default_factory=EvolveConfig)
    model: ModelConfig = field(default_factory=ModelConfig)
    runner: RunnerConfig = field(default_factory=RunnerConfig)
    budget: BudgetConfig = field(default_factory=BudgetConfig)
    harness_root: str = "harness"
    manifest: str = "tasks/manifest.json"
    eval_command: list[str] = field(default_factory=list)
    briefs: str = "search/briefs.md"
    constitution: str = "search/constitution.md"

def load(workspace: Path) -> Config:
    path = Path(workspace) / "nanorsi.toml"
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as error:
        raise ConfigError(f"cannot read {path}: {error}") from error
    experiment = data.get("experiment")
    if not isinstance(experiment, dict) or not isinstance(experiment.get("id"), str) or not experiment["id"].strip():
        raise ConfigError("[experiment] needs an id")
    config = Config(experiment["id"].strip(), goal=str(experiment.get("goal", "")))
    for attribute in ("evolve", "model", "runner", "budget"):
        setattr(config, attribute, _section(data, attribute, type(getattr(config, attribute))))
    for attribute, table, key in (("harness_root", "harness", "root"), ("manifest", "tasks", "manifest"),
                                  ("briefs", "search", "briefs"), ("constitution", "search", "constitution")):
        setattr(config, attribute, str(_section(data, table, dict).get(key) or getattr(config, attribute)))
    command = _section(data, "eval", dict).get("command", [])
    config.eval_command = [] if command == [] else _list(command)  # empty: the runner fuses the verification
    if config.evolve.delta == CALIBRATE:
        config.evolve.delta = None
    _check(config)
    return config

def _section(data: dict, name: str, cls):
    section = data.get(name, {})
    if not isinstance(section, dict):
        raise ConfigError(f"[{name}] must be a table")
    if cls is dict:
        return section
    unknown = sorted(set(section) - set(cls.__dataclass_fields__))
    if unknown:
        raise ConfigError(f"[{name}] has unknown key(s): {', '.join(unknown)}")
    try:
        return cls(**section)
    except TypeError as error:
        raise ConfigError(f"[{name}]: {error}") from error

def _check(config: Config) -> None:
    evolve = config.evolve
    for name in POSITIVE:
        _count(getattr(evolve, name), f"[evolve] {name}", 1)
    for name in NON_NEGATIVE:
        _count(getattr(evolve, name), f"[evolve] {name}", 0)
    for name in NUMBERS:
        value = getattr(evolve, name)
        if name == "delta" and value is None:
            continue
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ConfigError(f"[evolve] {name} must be a number")
    if evolve.delta is not None and (not 0 <= evolve.delta <= 1 or evolve.calibration_runs != 1):
        raise ConfigError('Fixed delta must be in [0, 1]. For repeated baselines set delta = "calibrate".')
    if evolve.candidates > 8:
        raise ConfigError("[evolve] candidates must be between 1 and 8")
    if evolve.edits_min > evolve.edits_max or evolve.explore_slots >= evolve.candidates \
            or not 0 <= evolve.max_missing_frac <= 1 or evolve.delta_z <= 0:
        raise ConfigError("[evolve] needs edits_min <= edits_max, explore_slots < candidates, delta_z > 0 "
                          "and 0 <= max_missing_frac <= 1")
    runner = config.runner
    if runner.kind not in ("agent", "command"):
        raise ConfigError(f"[runner] kind must be agent or command, not {runner.kind!r}")
    _count(runner.timeout_s, "[runner] timeout_s", 1)
    _count(runner.workers, "[runner] workers", 1)
    if runner.kind == "command" and not _command(runner.command):
        raise ConfigError('[runner] kind = "command" needs [runner] command')
    if runner.kind == "agent" and not _command(config.eval_command):
        raise ConfigError('[runner] kind = "agent" needs [eval] command: the local agent has no verifier of its own')
    _count(config.budget.max_rollouts, "[budget] max_rollouts", 1)
    _count(config.budget.max_calls, "[budget] max_calls", 0)
    _count(config.budget.max_seconds, "[budget] max_seconds", 0)

def _count(value, where: str, low: int) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < low:
        raise ConfigError(f"{where} must be an integer >= {low}")

def _command(value) -> bool:
    return isinstance(value, list) and bool(value) and all(isinstance(part, str) and part for part in value)

def _list(value) -> list[str]:
    if not _command(value):
        raise ConfigError("[eval] command must be a non-empty array of strings")
    return list(value)
