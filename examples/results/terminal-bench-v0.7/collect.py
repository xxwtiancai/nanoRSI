"""Recompute the four-task comparison from the public measurement ledger, offline."""
import json
from pathlib import Path
from statistics import mean

from nanorsi.ledger import Ledger
from nanorsi.runner import policy_tokens

HERE = Path(__file__).resolve().parent


def main():
    ledger = Ledger(HERE / "ledger.jsonl")
    print(f"Verified {ledger.verify()} events")
    rows = ledger.events()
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
    tokens = {label: [] for label in labels}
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
        tokens[label].append(cost)
    if expected:
        raise ValueError(f"Missing {len(expected)} test trials")

    seed, final = labels
    for task in tasks:
        print(task, *(f"{label} {passed[label][task]}/{k}" for label in labels))
    for label in labels:
        n = len(tokens[label])
        wins = sum(passed[label].values())
        print(f"{label}: {wins}/{n} ({wins/n:.1%}), {mean(tokens[label]):,.1f} tokens per trial")
    gain = sum(passed[final].values()) - sum(passed[seed].values())
    print(f"Change: {100 * gain / len(tokens[seed]):+.1f} percentage points, "
          f"{mean(tokens[final]) / mean(tokens[seed]) - 1:+.1%} tokens per trial")
    print("Recorded usage:", ledger.usage(rows))


if __name__ == "__main__":
    main()
