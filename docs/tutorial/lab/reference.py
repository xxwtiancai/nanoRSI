"""十课参考实现。先尝试独立作答，再按课查看。"""
from statistics import mean


def run(ctx):
    """第 1 课。每次运行都从空观察开始，动作次数受同一上限约束。"""
    observations: list[str] = []
    already_reminded = False
    for _ in range(ctx.limit):
        action = ctx.ask(observations)
        if action == "done":
            if remind(ctx.policy, already_reminded):
                already_reminded = True
                observations.append("verify")
                continue
            observations.append("done")
            break
        observations.append(ctx.act(action))
        if action == "invalid" and not ctx.policy["retry"]:
            break
    return observations


def grade(path, expected):
    """第 2 课。逐字比较，保留换行符和空白。"""
    try:
        actual = path.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return 0
    return int(actual == expected)


def remind(policy, already_reminded):
    """第 3 课。启用核查后，每题只有第一次 done 会收到提醒。"""
    return policy["verify"] and not already_reminded


def propose(traces):
    """第 4 课。只有证据支持提前结束、仍有机会补交时，才提出一次提醒。"""
    for trace in traces:
        if trace["split"] != "train" or trace["reward"] != 0:
            continue
        if trace["exists"] or trace["remaining"] <= 0:
            continue
        actions = trace["actions"]
        if actions and actions[-1] == "done":
            return [{"verify": True}]
    return []


def review(parent, edit):
    """第 5 课。只准开启一个现有开关。检查通过后才制作候选副本。"""
    if not isinstance(edit, dict) or len(edit) != 1:
        return None
    key, value = next(iter(edit.items()))
    if key not in ("verify", "retry") or value is not True or parent.get(key) is not False:
        return None
    child = parent.copy()
    child[key] = True
    return child


def admit(base, child, best, novelty=0):
    """第 6 课。复现 v0.7 的固定容差配置。判分和成本完整性在上游确定。"""
    old_score, old_cost = base
    score, cost = child
    if old_score is None or score is None or best is None:
        return False
    if score < best - 0.017:
        return False

    gain = score - old_score
    change = (cost - old_cost) / old_cost if old_cost and cost else 0
    if gain > 0.017:
        return change <= 0.1 + 44.5 * gain
    return -15 * change + 0.5 * novelty > 0


def evolve_step(parent, edits, measure, best):
    """第 7 课。固定本轮比较对象，等所有候选都判完再确定下一轮的父版。"""
    base = measure(parent)
    decisions = []
    eligible = []
    for index, edit in enumerate(edits):
        child = review(parent, edit)
        if child is None:
            decisions.append("blocked")
            continue
        result = measure(child)
        if not admit(base, result, best):
            decisions.append("rejected")
            continue
        decisions.append("eligible")
        eligible.append((result[0], index, child))

    if not eligible:
        return parent, best, decisions
    # max 只看得分，同分时保留先入围的候选。
    score, index, winner = max(eligible, key=lambda item: item[0])
    decisions[index] = "selected"
    return winner, max(best, score), decisions


def compare(seed, final):
    """第 8 课。先在每题内部平均，再让每道共同题占同样的权重。"""
    excluded = []
    changes = []
    for name in sorted(seed.keys() | final.keys()):
        before = [x for x in seed.get(name, []) if x is not None]
        after = [x for x in final.get(name, []) if x is not None]
        if not before or not after:
            excluded.append(name)
            continue
        changes.append(round(mean(after) - mean(before), 12))
    return {
        "wins": sum(x > 0 for x in changes),
        "ties": changes.count(0),
        "losses": sum(x < 0 for x in changes),
        "excluded": excluded,
        "delta": mean(changes) if changes else None,
    }


def choose(parent, children):
    """第 9 课历史重放。v0.6 是按净增通过数选优。"""
    winner, best_gain = None, 0
    for number, child in enumerate(children, 1):
        if child is None:
            continue
        gain = 0
        for old, new in zip(parent, child, strict=True):
            if old is not None and new is not None:
                gain += new - old
        if gain > best_gain:
            winner, best_gain = number, gain
    return winner


def revise(rules, traces):
    """第 9 课。下一轮的提案器可以新增一类提案。"""
    updated = rules.copy()
    for t in traces:
        if t["split"] != "train" or t["reward"] != 0:
            continue
        if t["actions"] and t["actions"][-1] == "invalid" and not t["exists"] and t["remaining"] > 0:
            updated["retry_invalid"] = True
    return updated


def draft(rules, traces):
    """第 9 课。上一轮决定能提什么，本轮证据决定有没有必要提。"""
    edits = propose(traces)
    if rules["retry_invalid"]:
        # 用关闭开关的副本询问当前证据能否单独支持这条规则。
        evidence = revise({"retry_invalid": False}, traces)
        if evidence["retry_invalid"]:
            edits.append({"retry": True})
    return edits


def make_task(name, text, split):
    """第 10 课。独立计算预期答案，原始输入保持不变。"""
    if not name.strip() or split not in ("train", "test"):
        raise ValueError("需要任务名以及 train 或 test 划分。")
    unique = set()
    for line in text.splitlines():
        clean = line.strip().lower()
        if clean:
            unique.add(clean)
    expected = "".join(item + "\n" for item in sorted(unique))
    return {"name": name, "text": text, "split": split, "kind": "custom",
            "behavior": "early", "expected": expected}
