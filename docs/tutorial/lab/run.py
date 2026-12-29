"""Wire the learner's functions into a two-round offline experiment.

This is a small, single-writer teaching journal. No network, subprocesses, or API key.
The v0.7 CLI has its own proposal engine, integrity checks and retry policy.
"""
import argparse
import ast
import importlib
import json
import sys
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from statistics import mean

from environment import Context

ROOT = Path(__file__).resolve().parent
SEED = {"verify": False, "retry": False}


def digest(data):
    return sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def protocol(module, tasks, control):
    """A student can add compare after a lesson 7 pause. Pin the search functions separately."""
    deferred = {"compare", "choose", "make_task"}
    if control:
        deferred.update(("revise", "draft"))
    tree = ast.parse(Path(module.__file__).read_text(encoding="utf-8"))
    search = [ast.dump(f) for f in tree.body if not (isinstance(f, ast.FunctionDef) and f.name in deferred)]
    return digest([control, tasks, search, (ROOT / "environment.py").read_text(encoding="utf-8")])


def load_tasks(module, source):
    raw = json.loads((source or ROOT / "tasks.json").read_text(encoding="utf-8"))
    if not isinstance(raw, list) or not raw:
        raise ValueError("任务包需要非空 JSON 列表。")
    tasks = []
    for item in raw:
        if not isinstance(item, dict) or not all(isinstance(item.get(k), str) for k in ("name", "split", "text")):
            raise ValueError("每道题都需要 name、split、text 三个字符串。")
        task = item
        if source:
            task = module.make_task(item["name"], item["text"], item["split"])
            if "behavior" in item:
                task["behavior"] = item["behavior"]
        if task["behavior"] not in ("direct", "early", "invalid", "offline", "wrong"):
            raise ValueError(f"未知的 behavior: {task['behavior']}")
        tasks.append(task)
    if len({t["name"] for t in tasks}) != len(tasks):
        raise ValueError("每道题的名字必须唯一。")
    if {t["split"] for t in tasks} != {"train", "test"}:
        raise ValueError("必须有训练题和测试题。")
    train = {t["text"] for t in tasks if t["split"] == "train"}
    if any(t["text"] in train for t in tasks if t["split"] == "test"):
        raise ValueError("训练和测试不能使用相同输入。")
    return tasks


class Lab:
    def __init__(self, module, out, tasks, control):
        self.module, self.out, self.tasks, self.control = module, out, tasks, control
        self.log = out / "ledger.jsonl"
        key = protocol(module, tasks, control)
        self.rows = []
        if self.log.exists():
            self.rows = [json.loads(line) for line in self.log.read_text(encoding="utf-8").splitlines()]
            if not self.rows or self.rows[0].get("protocol") != key:
                raise ValueError("实验条件改变。请另选 --out 目录。")
        else:
            if out.exists() and any(out.iterdir()):
                raise ValueError("请选择一个新的实验目录。")
            out.mkdir(parents=True, exist_ok=True)
            self.add("configured", protocol=key, control=control, seed=SEED,
                     tasks=[(t["name"], t["split"]) for t in tasks])

    def add(self, event, **fields):
        row = {"event": event, **fields}
        with self.log.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        self.rows.append(row)
        return row

    def events(self, kind):
        return [r for r in self.rows if r["event"] == kind]

    def trial(self, policy, label, task, index):
        for row in self.events("trial"):
            if row["policy"] == policy and row["task"] == task["name"]:
                return row
        # No task name enters the output path. Preserve unrecorded artifacts.
        folder = self.out / "runs" / f"{label}-{index}"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / "result.txt"
        if path.exists():
            raise ValueError("发现未记账的交付物。保留现场，请另选 --out。")
        inputs = {k: task[k] for k in ("kind", "text", "behavior")}
        ctx = Context(inputs, policy.copy(), path)
        try:
            observations = self.module.run(ctx)
            score = self.module.grade(path, task["expected"])
        except ConnectionError:
            observations, score = ["offline"], None
        return self.add("trial", label=label, policy=policy, split=task["split"], task=task["name"],
                        actions=ctx.actions, observations=observations, remaining=ctx.limit - len(ctx.actions),
                        exists=path.is_file(), path=path.relative_to(self.out).as_posix(), reward=score)

    def evaluate(self, policy, label, split):
        if split == "test" and not self.events("freeze"):
            raise ValueError("必须先冻结。")
        return [self.trial(policy, label, task, i) for i, task in enumerate(self.tasks)
                if task["split"] == split]

    def step(self, n):
        last = self.events("round")
        parent = last[-1]["policy"] if last else SEED
        label = last[-1]["standing"] if last else "seed"
        rules = last[-1]["next_rules"] if last else {"retry_invalid": False}
        traces = self.evaluate(parent, label, "train")
        if self.control:
            edits = self.module.propose(deepcopy(traces))
        else:
            edits = self.module.draft(rules.copy(), deepcopy(traces))
        edits.append({"answer": "memorized"})  # Negative control. The reviewer must block it.
        candidates: dict[str, str] = {}

        def measure(policy):
            if policy == parent:
                rows = traces
            else:
                if set(policy) != set(SEED) or not all(type(v) is bool for v in policy.values()):
                    raise ValueError("非法策略进入评测。请复查 review。")
                key = digest(policy)
                if key not in candidates:
                    candidates[key] = f"r{n}" if not candidates else f"r{n}-{len(candidates) + 1}"
                rows = self.evaluate(policy, candidates[key], "train")
            valid = [r for r in rows if r["reward"] is not None]
            if not valid:
                return None, None
            return mean(r["reward"] for r in valid), mean(len(r["actions"]) for r in valid)

        best = last[-1]["best"] if last else measure(parent)[0]
        selected, best, decisions = self.module.evolve_step(parent.copy(), edits, measure, best)
        winner = candidates[digest(selected)] if selected != parent else None
        updated = rules if self.control else self.module.revise(rules.copy(), deepcopy(traces))
        self.add("round", number=n, parent=label, standing=winner or label, winner=winner, policy=selected,
                 edits=edits, decisions=decisions, best=best, rules=rules, next_rules=updated)
        print(f"Round {n}  {label} -> {winner or label}  {decisions}")

    def save(self, name, data):
        (self.out / name).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    def finish(self):
        if not self.events("freeze"):
            last = self.events("round")[-1]
            self.add("freeze", label=last["standing"], policy=last["policy"], digest=digest(last["policy"]))
        frozen = self.events("freeze")[0]
        self.save("frozen.json", frozen)

        def results(policy, label):
            return {r["task"]: [r["reward"]] for r in self.evaluate(policy, label, "test")}

        before = results(SEED, "seed")
        after = results(frozen["policy"], frozen["label"]) if frozen["policy"] != SEED else None
        paired = self.module.compare(before, after) if after else None
        if not self.events("report"):
            trials = self.events("trial")
            self.add("report", final=frozen["label"], seed=before, frozen=after, paired=paired,
                     train_trials=sum(t["split"] == "train" for t in trials),
                     test_trials=sum(t["split"] == "test" for t in trials),
                     actions=sum(len(t["actions"]) for t in trials), model_calls=0)
        report = self.events("report")[0]
        if paired != report["paired"]:
            raise ValueError("当前 compare 与原报告不一致。请检查实现，使用新的 --out 做对照。")
        self.save("report.json", report)
        print(json.dumps(report, ensure_ascii=False, indent=2))


def main():
    if sys.version_info < (3, 11):  # noqa: UP036 - runs before installing any package
        raise SystemExit("需要 Python 3.11+ / Please use Python 3.11 or later.")
    parser = argparse.ArgumentParser(description="nanoRSI · 离线两轮实验 / Two-round offline lab")
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--tasks", type=Path, help="第 10 课自选任务 JSON")
    parser.add_argument("--reference", action="store_true", help="用参考实现")
    parser.add_argument("--control", action="store_true", help="固定改进器")
    parser.add_argument("--stop-after", type=int, choices=[1], help="第一轮结束后暂停")
    args = parser.parse_args()
    module = importlib.import_module("reference" if args.reference else "my_rsi")
    lab = Lab(module, args.out, load_tasks(module, args.tasks), args.control)
    for n in range(len(lab.events("round")) + 1, (args.stop_after or 2) + 1):
        lab.step(n)
    if not args.stop_after:
        lab.finish()


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, NotImplementedError, ImportError) as exc:
        raise SystemExit(str(exc)) from None
