"""Algorithm 2 of the paper, the selection side, as pure functions.

For every screened candidate H' with measurement (S', C'):

    Delta S = S' - S_t,   Delta C = (C' - C_t) / C_t
    c = [Delta C <= beta0 + beta1 * Delta S]           if Delta S > delta   (token budget)
        [w_s * Delta S - w_c * Delta C + w_n * nu > 0] otherwise
    admissible  iff  S' >= S* - delta  and  c
    H_{t+1} = argmax over admissible H' of S',  or H_t when none is admissible
    S*       = max(S*, S_{t+1})

So a candidate can never walk the line downhill through regressions small enough to look
like noise, a real gain must pay for the tokens it adds, and a gain inside the band survives
only by saving tokens or by landing a structural component the incumbent has never had."""
from __future__ import annotations

import math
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

def calibrate(ev: EvalResult, z: float) -> float:
    """delta = z * sd_null, the band in which a change of S is read as noise.

    sd_null is the standard deviation of the difference between two evaluations of the SAME
    harness, which is sqrt(2) times that of one. With k Bernoulli trials per task an unbiased
    estimate of a task's trial variance is p(1-p) k / (k-1). A run in which every task scored
    the same on every trial is not read as noise-free: the band is never smaller than one task
    at chance would make it. RRSI bootstraps over trials instead; with k = 2 that reads a
    saturated task as variance-free, which on a small task set would make the band collapse."""
    tasks = [result for result in ev.per_task.values() if result.rewards]
    if not tasks:
        return 0.0
    n, k = len(tasks), ev.k
    if k < 2:
        pooled = sum(sum(t.rewards) for t in tasks) / sum(len(t.rewards) for t in tasks)
        variance = max(pooled * (1 - pooled) / (n * k), 0.25 / (n * n * k))
    else:
        variance = max(sum(_spread(t.rewards) for t in tasks) / (n * n * (k - 1)), 0.25 / (n * n * (k - 1)))
    return z * math.sqrt(2.0 * variance)

def _spread(rewards: list[float]) -> float:
    mean = sum(rewards) / len(rewards)
    return mean * (1 - mean)
