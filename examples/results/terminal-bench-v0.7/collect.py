"""Replay two selection decisions and check the held-out comparison, offline."""
import json
from pathlib import Path

from nanorsi import evaluate, history, select
from nanorsi.config import EvolveConfig
from nanorsi.ledger import Ledger
from nanorsi.runner import policy_tokens

HERE = Path(__file__).resolve().parent


def training_result(rows, label, job, tasks, k):
    """Count each graded slot once. Interrupted attempts have no reward."""
    trials = [r for r in rows if r["event"] == "scored" and r["split"] == "train"
              and r["job"] == job and r["harness"] == label and r["graded"]]
    expected = {(task, i) for task in tasks for i in range(k)}
    if len(trials) != len(expected) or {(r["task"], r["trial"]) for r in trials} != expected:
        raise ValueError(f"Incomplete or duplicate training trials for {label}")
    return evaluate.collect(job, label, k, "train", trials)


def replay(rows):
    """Recompute the winners using only evidence available at each decision."""
    settings = EvolveConfig(**rows[0]["evolve"])
    tasks = rows[0]["splits"]["train"]
    print("Training replay:", " + ".join(t.split("/")[-1] for t in tasks))
    print("Agent  Passes   Tokens/run  Decision")

    def show(result, decision):
        counts = [f"{sum(result.per_task[t].rewards):g}/{settings.trials}" for t in tasks]
        print(f"{result.harness:4}  {' + '.join(counts)}  {result.C:>9,.0f}  {decision}")

    baseline, = [r for r in rows if r["event"] == "baseline"]
    parent = training_result(rows[:baseline["seq"]], "seed", "base", tasks, settings.trials)
    best, path, accepted = parent.S, [parent.harness], []
    show(parent, "start")
    for step in (r for r in rows if r["event"] == "round"):
        prior = rows[:step["seq"]]
        candidates = []
        for item in step["candidates"]:
            label = item["label"]
            job = f"{label}-{item['tree_digest']}"
            edits = [r for r in prior if r["event"] == "edit" and r["label"] == label]
            result = training_result(prior, label, job, tasks, settings.trials)
            candidates.append(select.Candidate(item["variant"], label, job=job, edits=edits, ev=result))
        winner, _ = select.select_round(candidates, parent, best, step["delta"], settings,
                                        history.accepted_counts(accepted))
        if winner is None or winner.label != step["winner"] or winner.job != step["winner_job"]:
            raise ValueError(f"Replayed winner differs in round {step['t'] + 1}")
        for candidate in candidates:
            show(candidate.ev, "selected" if candidate is winner else "rejected")
        parent = winner.ev
        best = max(best, parent.S)
        accepted.extend(winner.edits)
        path.append(parent.harness)
    freeze, = [r for r in rows if r["event"] == "freeze"]
    if freeze["job"] != parent.job or freeze["harness"] != parent.harness:
        raise ValueError("Frozen agent differs from replayed winner")
    print("Selected:", " -> ".join(path))


def main():
    ledger = Ledger(HERE / "ledger.jsonl")
    print(f"Verified {ledger.verify()} events")
    rows = ledger.events()
    replay(rows)
    print("\nHeld-out trials (passes and total tokens per task)")
    config = rows[0]
    freeze, = [row for row in rows if row["event"] == "freeze"]
    labels = ("seed", freeze["harness"])
    tasks = config["splits"]["test"]
    split = json.loads((HERE / "split.json").read_text(encoding="utf-8"))["splits"]
    if tasks != [f"terminal-bench/{name}" for name in split["test"]] or set(tasks) & set(config["splits"]["train"]):
        raise ValueError("Unexpected test split")
    k = config["evolve"]["trials"]
    expected = {(label, task, i) for label in labels for task in tasks for i in range(k)}
    passed = {label: dict.fromkeys(tasks, 0) for label in labels}
    tokens = {label: dict.fromkeys(tasks, 0) for label in labels}
    for row in rows:
        if row["event"] != "scored" or row["split"] != "test":
            continue
        label, task = row["harness"], row["task"]
        key = (label, task, row["trial"])
        cost = policy_tokens(row["rollout"]["usage"])
        if key not in expected or row["seq"] <= freeze["seq"] or not row["graded"] or not cost:
            raise ValueError(f"Unpaired, incomplete or premature trial at event {row['seq']}")
        if row["reward"] not in (0, 1) or row["reward"] != row["verified_reward"]:
            raise ValueError(f"Unexpected verdict at event {row['seq']}")
        expected.remove(key)
        passed[label][task] += int(row["reward"])
        tokens[label][task] += cost
    if expected:
        raise ValueError(f"Missing {len(expected)} test trials")

    seed, final = labels
    for task in tasks:
        print(task, *(f"{label} {passed[label][task]}/{k} ({tokens[label][task]:,})" for label in labels))
    n = len(tasks) * k
    totals = {label: sum(tokens[label].values()) for label in labels}
    for label in labels:
        wins = sum(passed[label].values())
        print(f"{label}: {wins}/{n} ({wins/n:.1%}), {totals[label]/n:,.1f} tokens per trial")
    gain = sum(passed[final].values()) - sum(passed[seed].values())
    print(f"Change: {100 * gain / n:+.1f} percentage points, "
          f"{totals[final] / totals[seed] - 1:+.1%} tokens per trial")
    print("Recorded usage:", ledger.usage(rows))


if __name__ == "__main__":
    main()
