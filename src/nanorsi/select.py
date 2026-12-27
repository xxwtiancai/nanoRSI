"""RRSI Algorithm 2 and calibration. See docs/specification.md for the rules."""
from __future__ import annotations

import math
import random
import statistics
from dataclasses import dataclass, field

from . import history
from .evaluate import EvalResult, relative_cost_change


@dataclass
class Candidate:
    variant: str                      # "A", "B", ...
    label: str                        # r{t}{V}: what its harness tree is archived as
    job: str = ""                     # what its measurement is recorded as: the label and the tree's digest
    edits: list[dict] = field(default_factory=list)    # each tagged (component, hypothesis, ...)
    tree: dict = field(default_factory=dict)
    ev: EvalResult | None = None
    gate_failure: str | None = None   # no_proposal / critic_reject / smoke_fail / eval_invalid
    detail: str = ""

    @property
    def components(self) -> list[str]:
        return [edit["component"] for edit in self.edits if edit.get("component")]

@dataclass
class Decision:
    variant: str
    admissible: bool
    reason: str
    S: float | None = None
    C: float | None = None
    delta_S: float | None = None
    delta_C: float | None = None
    novelty: int = 0

    def to_json(self) -> dict:
        return dict(self.__dict__, S=None if self.S is None else round(self.S, 6),
                    delta_S=None if self.delta_S is None else round(self.delta_S, 6),
                    delta_C=None if self.delta_C is None else round(self.delta_C, 6))

def cost_rule(delta_S: float, delta_C: float, nov: int, delta: float, evolve) -> tuple[bool, str]:
    """c of Algorithm 2, line 5."""
    if delta_S > delta:
        allowance = evolve.beta0 + evolve.beta1 * delta_S
        ok = delta_C <= allowance
        return ok, (f"gain {delta_S:+.4f} is beyond the band; cost change {delta_C:+.3f} "
                    f"{'<=' if ok else '>'} allowance {allowance:.3f} (beta0 + beta1 * gain)")
    shaped = evolve.w_s * delta_S - evolve.w_c * delta_C + evolve.w_n * nov
    ok = shaped > 0
    return ok, (f"gain {delta_S:+.4f} is within the band; {evolve.w_s} * gain - {evolve.w_c} * cost change "
                f"+ {evolve.w_n} * novelty = {shaped:+.4f} {'>' if ok else '<='} 0 (novelty {nov})")

def judge(cand: Candidate, incumbent: EvalResult, best: float, delta: float, evolve, counts: dict) -> Decision:
    """best is S*: the highest incumbent score the run has ever had."""
    if cand.ev is None or cand.gate_failure:
        return Decision(cand.variant, False, cand.gate_failure or "not evaluated")
    dS = cand.ev.S - incumbent.S
    dC = relative_cost_change(cand.ev.C, incumbent.C)
    nov = history.novelty(cand.components, counts)
    decision = Decision(cand.variant, False, "", cand.ev.S, cand.ev.C, dS, dC, nov)
    if best - delta > cand.ev.S:
        decision.reason = f"below the floor: S' {cand.ev.S:.4f} < S* {best:.4f} - delta {delta:.4f}"
        return decision
    ok, why = cost_rule(dS, dC, nov, delta, evolve)
    decision.admissible, decision.reason = ok, f"admissible: {why}" if ok else f"cost rule failed: {why}"
    return decision

def select_round(cands: list[Candidate], incumbent: EvalResult, best: float, delta: float, evolve,
                 counts: dict) -> tuple[Candidate | None, list[Decision]]:
    """Judge every candidate; the admissible one with the highest S' wins, or the incumbent stays."""
    decisions = [judge(cand, incumbent, best, delta, evolve, counts) for cand in cands]
    ranked = [(d.S, cand) for cand, d in zip(cands, decisions, strict=True) if d.admissible and d.S is not None]
    return (max(ranked, key=lambda pair: pair[0])[1] if ranked else None), decisions

def calibrate(ev: EvalResult, z: float, *repeats: EvalResult) -> float:
    """RRSI calibrate.py: repeated seed scores, falling back to within-task resampling."""
    runs = (ev, *repeats)
    if repeats:
        spread = statistics.stdev(run.S for run in runs)
        if spread:
            return round(z * (spread * math.sqrt(2)), 6)
    # Keep each task's number of graded trials and their original order. Every trial has unit weight.
    pooled: dict[str, list[float]] = {}
    for run in runs:
        for task, result in run.per_task.items():
            pooled.setdefault(task, []).extend(result.rewards)
    count = sum(map(len, pooled.values()))
    if not count:
        return 0.0
    rng = random.Random(7)
    samples = (sum(rng.choice(values) for values in pooled.values() for _ in values) / count for _ in range(2000))
    sd_null = math.sqrt(2) * statistics.pstdev(samples) * math.sqrt(sum(run.k for run in runs) / ev.k)
    return round(z * sd_null, 6)
