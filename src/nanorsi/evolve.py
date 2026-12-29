"""RRSI search. Reuse the measured incumbent as evidence and comparator. Each
candidate is proposed, screened, smoke-tested, measured, and judged against the
best score and the current cost. Only complete rounds advance the incumbent."""
from __future__ import annotations

import json
from pathlib import Path
from uuid import uuid4

from . import analyze, critic, harness, history, propose, runner, select
from . import evaluate as measuring
from .config import ConfigError
from .evaluate import EvalError, EvalResult
from .model import SearchFailed
from .tasks import by_split

VARIANTS = "ABCDEFGH"

def evolve(session, tasks: list[dict], notify=None) -> dict:
    """The baseline when the ledger has none, then every round it does not yet hold."""
    config, workspace = session.config, session.workspace
    if not harness.text(workspace / config.constitution).strip():
        raise ConfigError(f"{config.constitution} is missing or empty: the proposer needs its constitution")
    if session.ledger.frozen():
        return summary(session)
    ids = [task["task_id"] for task in by_split(tasks, "train")]
    index = {task["task_id"]: task for task in tasks}
    session.task_ids = ids
    baseline(session, index, ids)
    for t in range(config.evolve.rounds):
        if not session.ledger.count("round", t=t):
            done = round_(session, t, index, ids)
            if notify:
                notify(done)
    return summary(session)

def summary(session) -> dict:
    """Where the run stands: the incumbent, its measurement, what was spent."""
    label, directory, job, result = incumbent_of(session)
    return {"experiment": session.config.experiment_id, "harness": label, "job": job, "directory": str(directory),
            "tree_digest": harness.digest(harness.read_tree(directory)),
            "evolve": {**result.to_json(), "S": round(result.S, 6), "C": round(result.C, 1)},
            "rounds": len(_rounds(session)), "budget": session.ledger.usage(), "frozen": session.ledger.frozen()}

def _fresh(path: Path) -> Path:
    """Keep interrupted work for inspection, without inheriting files the new draft never wrote."""
    if path.exists() or path.is_symlink():
        path.rename(path.with_name(f"{path.name}.interrupted-{uuid4().hex}"))
    return path

def baseline(session, index: dict, ids: list[str]) -> None:
    """Measure the seed. Optional repeats estimate noise without replacing the original comparator."""
    if session.ledger.count("baseline"):
        return
    seed = harness.read_tree(session.workspace / session.config.harness_root)
    harness.validate(seed)
    harness.write_tree(seed, _fresh(session.state("harness", "seed")))
    e = session.config.evolve
    runs = []
    for i in range(e.calibration_runs):
        job = "base" if i == 0 else f"base{i + 1}"
        measured = measuring.evaluate(session, seed, "seed", index, ids, e.trials, job, "train")
        if measured.invalid(e.max_missing_frac):
            raise EvalError(f"baseline {job} has {measured.missing}/{measured.n_expected} ungraded trials. "
                            "Fix the runner and resume to retry missing trials.")
        runs.append(measured)
    result = runs[0]
    if e.delta is None:
        session._record("calibrated", delta=select.calibrate(result, e.delta_z, *runs[1:]), z=e.delta_z,
                        jobs=[r.job for r in runs], scores=[r.S for r in runs])
    session._record("baseline", harness="seed", tree_digest=harness.digest(seed), S=round(result.S, 6),
                    C=round(result.C, 1), missing=result.missing, delta=noise(session))

def round_(session, t: int, index: dict, ids: list[str]) -> dict:
    """One round: analyze the incumbent's evaluation, draft, measure, select, record."""
    e = session.config.evolve
    label, directory, job, incumbent = incumbent_of(session)
    work = session.state("rounds", f"r{t}")
    work.mkdir(parents=True, exist_ok=True)
    traces = analyze.build(session, _rows(session, job), index, work / "traces", e.fail_traces, e.success_traces)
    report = _analyze(session, t, traces, work, e.analyst_turns)
    edits = [row for row in session.ledger.events() if row.get("event") == "edit"]
    plan = _plan(session, t, incumbent.S, edits)
    parts = {"constitution": harness.text(session.workspace / session.config.constitution),
             "history": history.render(edits), "exploration": plan["exploration"], "report": report,
             "digests": _digests(work), "prune": history.prune_set(edits, t, e.prune_window)}
    cands = [_draft(session, t, variant, directory, traces, parts, work / variant, plan,
                    plan["reserved"] if position < e.explore_slots else [])
             for position, variant in enumerate(VARIANTS[:e.candidates])]
    for cand in cands:  # evaluate parallelizes the trials. One pool keeps workers a hard limit.
        if cand.gate_failure is None:
            _measure(session, cand, index, ids)
    winner, decisions = select.select_round(cands, incumbent, plan["best"], noise(session), e,
                                            history.accepted_counts(edits))
    _close(session, t, cands, winner, decisions, label, incumbent, plan)
    return {"t": t, "winner": winner.label if winner else None,
            "candidates": [{"variant": c.variant, "S": None if c.ev is None else round(c.ev.S, 4),
                            "gate": c.gate_failure} for c in cands]}

def _analyze(session, t: int, traces: list[dict], work: Path, turns: int) -> dict:
    """The analyst's report, read back from the round's directory when a resumed run already has it."""
    path = work / "report.json"
    if path.is_file():
        return json.loads(path.read_text(encoding="utf-8"))
    prior = harness.text(work.parent / f"r{t - 1}" / "report.json") if t else ""
    return analyze.analyze(session, traces, session.brief.get("analyst", ""),
                           json.loads(prior) if prior.strip() else {}, work, turns)

def _plan(session, t: int, score: float, edits: list[dict]) -> dict:
    """What conditions this round's proposals: the edit budget, the stall flag and the components it
    reserves, and the floor S*."""
    e = session.config.evolve
    path = [row["incumbent_S"] for row in _rounds(session)] + [score]
    tried = history.tried(edits)
    untried = [c for c in history.K if c not in tried]
    stalled = history.stall_flag(path, t, e.stall_window, noise(session))
    return {"budget": history.budget(t, e.rounds, e.edits_min, e.edits_max), "stalled": stalled,
            "reserved": untried if stalled and e.explore_slots else [], "best": max(path),
            "exploration": history.exploration(t, stalled, untried, e.explore_slots)}

def _draft(session, t: int, variant: str, directory: Path, traces: list[dict], parts: dict, out: Path,
           plan: dict, reserved: list[str]) -> select.Candidate:
    """One candidate: proposed, screened and dried — or stopped at a gate, with the reason kept."""
    cand = select.Candidate(variant, f"r{t}{variant}")
    _fresh(out).mkdir(parents=True)
    parts = {**parts, "variant": f"Draft variant {variant} of round {t}. Variants start independently from the same parent."}
    try:
        proposal, verdict = _admitted(session, directory, traces, parts, out, plan["budget"], reserved)
    except SearchFailed as failure:
        cand.gate_failure, cand.detail = "search_failed", str(failure)[:600]
        return cand
    if proposal is None:
        cand.gate_failure, cand.detail = "no_proposal", "the proposer ended without a usable proposal"
        return cand
    cand.edits, cand.tree = proposal["edits"], proposal["tree"]
    cand.detail = "; ".join(verdict["reasons"])[:300] or verdict.get("repair", "")
    (out / "diff.patch").write_text(proposal["diff"], encoding="utf-8")
    if not verdict["ok"]:
        cand.gate_failure, cand.detail = "critic_reject", cand.detail or "critic refused the proposal"
        return cand
    cand.job = f"{cand.label}-{harness.digest(cand.tree)}"
    smoke = runner.dry_run(Path(proposal["root"]))
    gates = {"critic": verdict, "smoke": smoke, "edits": cand.edits}
    (out / "gates.json").write_text(json.dumps(gates, ensure_ascii=False, indent=1), encoding="utf-8")
    if not smoke["ok"]:
        cand.gate_failure, cand.detail = "smoke_fail", smoke["error"]
        return cand
    harness.write_tree(cand.tree, _fresh(session.state("harness", cand.label)))
    return cand

def _admitted(session, directory: Path, traces: list[dict], parts: dict, out: Path, budget: int,
              reserved: list[str]) -> tuple:
    """Repair the last reviewed tree. Each attempt keeps its own files and the original comparison base."""
    before, previous, verdict, repair = harness.read_tree(directory), None, None, ""
    for attempt in range(session.config.evolve.repair_rounds + 1):
        room = out / f"attempt{attempt + 1}"
        try:
            proposal = propose.propose(session, room / "harness", before, traces, parts, room, budget=budget,
                                       reserved=reserved, repair=repair, turns=session.config.evolve.proposer_turns,
                                       draft=previous["tree"] if previous else before)
        except SearchFailed:
            if previous is None:
                raise
            break
        if proposal is None:
            break
        previous = proposal
        verdict = critic.screen(session, proposal, session.brief.get("critic", ""), room)
        if verdict["ok"]:
            break
        repair = json.dumps({**verdict, "your_declared_edits": proposal["edits"]}, ensure_ascii=False)
    return previous, verdict

def _measure(session, cand: select.Candidate, index: dict, ids: list[str]) -> None:
    """Evaluate a surviving candidate on the whole evolve set; an evaluation with too many verdictless
    trials never reaches the selection."""
    cand.ev = measuring.evaluate(session, cand.tree, cand.label, index, ids, session.config.evolve.trials,
                                 cand.job, "train")
    if cand.ev.invalid(session.config.evolve.max_missing_frac):
        cand.gate_failure, cand.detail = "eval_invalid", f"{cand.ev.missing} of {cand.ev.n_expected} trials had no verdict"

def _close(session, t: int, cands: list, winner, decisions: list, label: str, incumbent: EvalResult, plan: dict) -> None:
    """The round in the ledger: one event per edit with its measurement and verdict, then the round."""
    for cand, decision in zip(cands, decisions):
        _record_edits(session, t, cand, decision, cand is winner)
    session._record("round", t=t, budget=plan["budget"], stalled=plan["stalled"], reserved=plan["reserved"],
                    delta=noise(session), incumbent=label, incumbent_S=round(incumbent.S, 6), best=plan["best"],
                    winner=winner.label if winner else None, winner_job=winner.job if winner else None,
                    standing=winner.label if winner else label,
                    candidates=[{"variant": c.variant, "label": c.label, "gate_failure": c.gate_failure,
                                 "tree_digest": harness.digest(c.tree) if c.ev else None,
                                 "edits": len(c.edits), "detail": c.detail[:300], "decision": d.to_json()}
                                for c, d in zip(cands, decisions)])

def _record_edits(session, t: int, cand: select.Candidate, decision, won: bool) -> None:
    """One event per edit of one candidate; a candidate stopped at a gate gets one event without a measurement."""
    measured = cand.ev is not None and cand.gate_failure is None
    outcome = ("ACCEPTED" if won else "LOST" if decision.admissible else "REJECTED") if measured else cand.gate_failure
    for edit in cand.edits or [{}]:
        session._record("edit", t=t, variant=cand.variant, label=cand.label, edit_id=edit.get("id"),
                        component=edit.get("component"), hypothesis=edit.get("hypothesis"),
                        targets_mode=edit.get("targets_mode"), delta_S=decision.delta_S if measured else None,
                        delta_C=decision.delta_C if measured else None, accepted=won, outcome=outcome,
                        S=None if cand.ev is None else round(cand.ev.S, 6),
                        C=None if cand.ev is None else round(cand.ev.C, 1), bundle=len(cand.edits),
                        detail=(cand.detail or decision.reason)[:600])

def freeze(session) -> dict:
    """End the search: the standing harness is frozen with its digest. Only scoring may follow."""
    if session.ledger.frozen():
        raise EvalError("this workspace is already frozen")
    if not session.ledger.count("baseline"):
        raise EvalError("nothing to freeze: run `nanorsi evolve` first")
    label, directory, job, result = incumbent_of(session)
    frozen = {"harness": label, "job": job, "tree_digest": harness.digest(harness.read_tree(directory))}
    session._record("freeze", rounds=len(_rounds(session)), evolve_S=round(result.S, 6), evolve_C=round(result.C, 1), **frozen)
    return frozen

def score(session, label: str, tasks: list[dict], split: str) -> EvalResult:
    """Score an archived harness on a split that is scored once, after a freeze."""
    if split == "train" or not session.ledger.frozen():
        raise EvalError("val, test and holdout are scored only after `nanorsi freeze`")
    index = {task["task_id"]: task for task in tasks}
    ids = [task["task_id"] for task in by_split(tasks, split)]
    if not ids:
        raise EvalError(f"the {split} split has no tasks in this workspace")
    tree = archive(session, label, for_eval=True)
    return measuring.evaluate(session, tree, label, index, ids, session.config.evolve.trials, label, split)

def archive(session, label: str, *, for_eval: bool = False) -> dict:
    """Only ledger labels, never caller-supplied paths or an edited copy of a measured tree."""
    expected = {}
    for row in session.ledger.events():
        if row["event"] in ("baseline", "freeze"):
            expected[row["harness"]] = row["tree_digest"]
        elif row["event"] == "round":
            expected.update((c["label"], c["tree_digest"]) for c in row["candidates"] if c.get("tree_digest"))
    if label not in expected:
        raise EvalError(f"no archived harness named {label!r}")
    if for_eval and label != "seed" and expected[label] == expected["seed"]:
        raise EvalError(f"{label!r} is identical to seed. Use --harness seed.")
    tree = harness.read_tree(session.state("harness", label))
    if harness.digest(tree) != expected[label]:
        raise EvalError(f"archived harness {label!r} changed or is missing; restore the measured files")
    return tree

def incumbent_of(session) -> tuple:
    """The standing harness — the last round's winner, else the seed — with the job that measured it."""
    last = next((row for row in reversed(_rounds(session)) if row.get("winner")), None)
    label, job = (last["winner"], last["winner_job"]) if last else ("seed", "base")
    directory = session.state("harness", label)
    if session.ledger.count("baseline"):
        archive(session, label)
    result = measuring.collect(job, label, session.config.evolve.trials, "train", _rows(session, job))
    return label, directory, job, result

def noise(session) -> float:
    """The noise band delta: the configured value, else the one calibrated at the baseline."""
    if session.config.evolve.delta is not None:
        return session.config.evolve.delta
    rows = [row for row in session.ledger.events() if row.get("event") == "calibrated"]
    if not rows:
        raise EvalError("there is no noise band: set [evolve] delta or run the baseline")
    return float(rows[-1]["delta"])

def _rows(session, job: str) -> list[dict]:
    return list(measuring.trials(session, job, "train").values())

def _rounds(session) -> list[dict]:
    return sorted((row for row in session.ledger.events() if row.get("event") == "round"), key=lambda row: row["t"])

def _digests(work: Path) -> list[dict]:
    return [json.loads(path.read_text(encoding="utf-8")) for path in sorted((work / "digests").glob("*.json"))] \
        if (work / "digests").is_dir() else []
