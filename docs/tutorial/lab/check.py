"""Run lessons in sequence. Only --jump creates a learner file, never replacing one."""
import argparse
import importlib
import inspect
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from environment import Context

ROOT = Path(__file__).resolve().parent
LESSONS = ("run", "grade", "remind", "propose", "review", "admit", "evolve_step", "compare", "choose revise draft", "make_task")


def require(condition, hint):
    if not condition:
        raise AssertionError(hint)


def expect(actual, expected, hint):
    require(type(actual) is type(expected) and actual == expected,
            f"{hint}\n  得到 {actual!r}\n  预期 {expected!r}")


def check_1(m):
    """观察跟随动作，达到预算即停。"""
    task = {"name": "颜色", "kind": "words", "text": "Red blue Red", "behavior": "early"}
    policy = {"verify": False, "retry": False}
    with TemporaryDirectory() as folder:
        output = Path(folder) / "result.txt"
        ctx = Context(task, policy, output)
        expect(m.run(ctx), ["done"], "未开启提醒，第一次 done 就应结束。")
        expect(ctx.actions, ["done"], "每一步只调用一次 ask。")
        require(not output.exists(), "done 不会生成文件，不要替模型写答案。")
        task["behavior"] = "invalid"
        ctx = Context(task, policy, output)
        expect(m.run(ctx), ["invalid"], "无效动作也会收到观察。未开启重试时，到这里就停。")
        require(not output.exists(), "无效动作不能生成答案。")
        retry = {"verify": False, "retry": True}
        ctx = Context(task, retry, output, limit=1)
        expect(m.run(ctx), ["invalid"], "重试也要占用步数，不能越过上限。")
        ctx = Context(task, retry, output)
        expect(m.run(ctx), ["invalid", "written", "done"], "开启重试后，把已有观察传给下一次 ask。")
        expect(ctx.actions, ["invalid", "write", "done"], "请区分收到的动作和执行后的观察。")
        require(output.is_file(), "收到 write 要调用 ctx.act，把结果写到磁盘上。")
        ctx = Context(dict(task, behavior="direct"), policy, Path(folder) / "new.txt")
        expect(m.run(ctx), ["written", "done"], "新任务要从空观察列表开始。")


def check_2(m):
    """用一份独立答案检查文件。"""
    with TemporaryDirectory() as folder:
        output = Path(folder) / "top3.txt"
        answer = "cat\ndog\napple\n"
        expect(m.grade(output, answer), 0, "没有交付文件，返回整数 0。")
        expect(m.grade(output, ""), 0, "要求交付空文件时，没有文件仍然不合格。")
        for raw, hint in [
            (b"", "空文件不能通过。"),
            (b"cat\ndog\npear\n", "第三个词错了，请核对整份内容。"),
            (b"dog\ncat\napple\n", "词相同、顺序错了也要判错。"),
            (b"cat\ndog\napple", "不要用 strip 丢掉末尾换行。"),
            (b"\xff", "内容不是有效的 UTF-8 时，返回 0。"),
        ]:
            output.write_bytes(raw)
            expect(m.grade(output, answer), 0, hint)
            expect(output.read_bytes(), raw, "判分器只能读文件，不得修复答案。")
        for expected in (answer, "蓝\n红\n", ""):
            output.write_bytes(expected.encode("utf-8"))
            expect(m.grade(output, expected), 1, "换一份正确答案也要通过，别写死词表。")


def check_3(m):
    """同一策略跨题生效，是否提醒过只属于当前题。"""
    policy = {"verify": True, "retry": False}
    expect(m.remind(dict(policy, verify=False), False), False, "先看策略是否开启了提醒。")
    expect(m.remind(policy, True), False, "每题只能提醒一次。")
    expect(m.remind(policy, False), True, "第一次 done 且策略开启时，请给一次核查机会。")
    task = {"name": "排名", "kind": "words", "text": "Dog cat dog APPLE Cat bee", "behavior": "early"}
    table = {"name": "名单", "kind": "table", "text": "name,age\nLin,18\n", "behavior": "early"}
    with TemporaryDirectory() as folder:
        for n, observations, reward in [(1, ["verify"], 0), (2, ["verify", "written"], 1)]:
            path = Path(folder) / f"words-{n}.txt"
            ctx = Context(task, policy, path, limit=n)
            expect(m.run(ctx), observations, "提醒占用第一次动作。到上限时保留已得到的观察。")
            expect(m.grade(path, "cat\ndog\napple\n"), reward, "即使用完步数，也要按文件内容判分。")
        path = Path(folder) / "rows.json"
        ctx = Context(table, policy, path)
        expect(m.run(ctx), ["verify", "written", "done"], "给新题重新设置提醒标记，保留策略。")
        expect(m.grade(path, '[{"name": "Lin", "age": 18}]\n'), 1, "新题要生成自己的交付物。")
        ctx = Context(dict(task, behavior="direct"), policy, Path(folder) / "direct.txt")
        expect(m.run(ctx), ["written", "verify", "done"], "连续两次 done 时，第二次要停止。")
        path = Path(folder) / "wrong.txt"
        ctx = Context(dict(task, behavior="wrong"), policy, path)
        m.run(ctx)
        require(path.is_file(), "测试反例需要实际执行 write。")
        expect(m.grade(path, "cat\ndog\napple\n"), 0, "提醒出现也可能写错，请按文件判分。")
        ctx = Context(dict(task, behavior="invalid"), dict(policy, retry=True), Path(folder) / "both.txt")
        expect(m.run(ctx), ["invalid", "written", "verify", "done"], "核查和重试要能同时工作。")
    expect(policy, {"verify": True, "retry": False}, "运行一题不能改写共享策略。")


def check_4(m):
    """移走支持假设的训练证据，提案也应消失。"""
    early = {"task": "A", "split": "train", "reward": 0, "actions": ["done"], "exists": False, "remaining": 3}
    other = dict(early, task="未讲过的题", actions=["invalid", "done"], remaining=1)
    expect(m.propose([]), [], "没有观察就没有修改依据。")
    cases: list[tuple[dict, str]] = [
        ({"exists": True}, "交付物存在时，应另查内容错误。"),
        ({"reward": None}, "接口故障没有判分，不能把它算作失败。"),
        ({"reward": 1}, "已经通过的记录不支持这项修复。"),
        ({"remaining": 0}, "没有剩余步数，提醒也来不及补交。"),
        ({"actions": ["done", "invalid"]}, "看最后一个动作，不要只检查 done 是否出现过。"),
        ({"actions": []}, "没有动作，不能推断过早结束。"),
        ({"split": "test"}, "保留题不能影响提案。"),
    ]
    for changed, hint in cases:
        expect(m.propose([dict(early, **changed)]), [], hint)
    expected = [{"verify": True}]
    expect(m.propose([early]), expected, "第一步就说 done 同样可能是过早结束。")
    expect(m.propose([other]), expected, "换题名和剩余步数之后，症状仍然成立。")
    rows = [dict(early, task="C", exists=True), other, dict(early, task="D", reward=None), early]
    saved = json.dumps(rows)
    expect(m.propose(rows), expected, "多条证据支持同一项修改，只提一次，别把题名带入策略。")
    expect(json.dumps(rows), saved, "保留原始记录，另建提案。")


def check_5(m):
    parent = {"verify": False, "retry": False}
    child = m.review(parent, {"verify": True})
    expect(child, {"verify": True, "retry": False}, "只打开提醒，保留其余设置。")
    require(child is not parent, "候选要有自己的副本。")
    expect(parent, {"verify": False, "retry": False}, "父版还要参加对照，不能原地修改。")
    expect(m.review(child, {"retry": True}), {"verify": True, "retry": True}, "保留上一轮的改动。")
    expect(m.review(child, {"verify": True}), None, "重复打开同一个开关没有产生改动。")
    expect(m.review(child, {"verify": False}), None, "练习只允许从关闭到开启。")
    for edit in ({}, {"answer": "the"}, {"retry": True, "answer": "the"},
                 {"retry": True, "verify": True}, {"verify": 1}, {"retry": "true"}):
        expect(m.review(parent, edit), None, f"应拒绝 {edit!r}。只允许一个合法开关，值必须是布尔量 True。")


def check_6(m):
    # 每行给出父版、候选、历史最佳分、新增结构数、能否入围和判据。
    cases = [
        ((1, 180874), (1, 142479), 1, 0, True, "同分时，真实的成本下降可以让候选入围。"),
        ((1, 100), (1, 100), 1, 0, False, "无收益时，选择分为零。它必须严格为正。"),
        ((1, 100), (1, None), 1, 0, False, "候选缺成本，不能把它当作免费。"),
        ((1, None), (1, 10), 1, 0, False, "父版缺成本，同样无法认定节省。"),
        ((0.5, 100), (0.6, None), 0.5, 0, True, "成本未知只让相对成本变化归零，提分仍然有效。"),
        ((0.99, 100), (0.98, 10), 1, 1, False, "门槛由历史最高分决定。再便宜也不能跌破门槛。"),
        ((0.017, 100), (0, 90), 0.017, 0, True, "刚好达到门槛也可继续。零分是有效分数。"),
        ((0, 100), (0.017, 100), 0, 0, False, "提升恰好等于容差时，仍使用带内规则。"),
        ((0, 100), (0.2, 1000), 0, 0, True, "提分 0.2 允许相对成本增加 9，恰好到上限可以入围。"),
        ((0, 100), (0.2, 1001), 0, 1, False, "超过上限时，结构奖励救不了候选。"),
        ((1, 100), (1, 103), 1, 1, True, "结构奖励 0.5 足以抵消 3% 的成本增加。"),
        ((1, 100), (1, 104), 1, 1, False, "同一份奖励抵消不了 4% 的成本增加。"),
        ((None, 100), (1, 10), 1, 0, False, "父版没有得分就无法比较。"),
        ((0, 100), (None, 10), 0, 0, False, "候选缺判不能当作零分。"),
    ]
    for base, child, best, novelty, expected, hint in cases:
        require(m.admit(base, child, best, novelty) is expected,
                f"{hint} 请核对父版 {base}、候选 {child}、历史最高分 {best}、新增结构数 {novelty}。")


def check_7(m):
    seed = {"verify": False, "retry": False}
    verify = {"verify": True, "retry": False}
    retry = {"verify": False, "retry": True}
    both = {"verify": True, "retry": True}
    edits = [{"verify": True}, {"retry": True}]
    calls = []

    def measure(policy):
        calls.append(policy.copy())
        require(policy in (seed, verify, retry, both), "越界提案应在评测前拦下。")
        return {(False, False): (0.5, 100), (True, False): (0.7, 100),
                (False, True): (0.8, 100), (True, True): (0.79, 90)}[policy["verify"], policy["retry"]]

    first = m.evolve_step(seed, [{"answer": "the"}, *edits], measure, 0.5)
    expect(first, (retry, 0.8, ["blocked", "eligible", "selected"]), "同一轮从同一父版出发，选入围者中得分最高的。")
    require(both not in calls and verify in calls and retry in calls, "第一轮每个候选只应用自己的提案。")
    parent, best, _ = first
    second = m.evolve_step(parent, edits, measure, best)
    expect(second, (both, 0.8, ["selected", "blocked"]), "第二轮可以略降分省成本，历史最高分仍要保留。")
    expect(parent, retry, "第二轮不要改写第一轮留下的父版。")

    def tied(policy):
        return (0.5, 100) if policy == seed else (0.6, 100)

    expect(m.evolve_step(seed, edits, tied, 0.5), (verify, 0.6, ["selected", "eligible"]),
           "两名入围者得分相同，先出现的获选。")
    expect(m.evolve_step(seed, edits, lambda p: (0.5, 100), 0.5), (seed, 0.5, ["rejected", "rejected"]),
           "审查通过后也可能无人入围。保留父版，并记录每个拒绝。")
    expect(m.evolve_step(seed, [], tied, 0.5), (seed, 0.5, []), "没有提案，下一轮仍从父版出发。")


def check_8(m):
    # 两边各判了五题。单看各自均分会得到 40% 和 60%。
    seed = {"a": [1], "b": [1], "c": [0], "d": [0], "e": [0], "f": [None]}
    final = {"f": [1], "b": [1], "a": [1], "d": [0], "c": [0], "e": [None]}
    expect(m.compare(seed, final),
           {"wins": 0, "ties": 4, "losses": 0, "excluded": ["e", "f"], "delta": 0},
           "请按题名配对。共同四题全平，缺的两题要列出来。")
    seed = {"x": [1, 0], "y": [1, None], "z": [0.1, 0.2], "w": [0, 0]}
    final = {"x": [None, 1], "y": [0, 0], "z": [0.15, 0.15], "w": [0, 0]}
    expect(m.compare(seed, final),
           {"wins": 1, "ties": 2, "losses": 1, "excluded": [], "delta": -0.125},
           "每题先去掉缺判再算均分。逐题差值为 +0.5、−1、0、0，四题等权。注意浮点舍入。")
    expect(m.compare({"z": [0], "b": []}, {"a": [1], "b": [1]}),
           {"wins": 0, "ties": 0, "losses": 0, "excluded": ["a", "b", "z"], "delta": None},
           "只有一边有分的题也要列入排除清单。没有共同题时，差值未知。")


def check_9(m):
    from history06 import CASES, HISTORY

    for name, parent, children, result, hint in CASES:
        actual = m.choose(parent, children)
        require(type(actual) is type(result) and actual == result, f"{name} · {hint} 输入 {parent}, {children}")
    for name, original, candidates, result in HISTORY:
        actual = m.choose(original, candidates)
        require(type(actual) is type(result) and actual == result, f"{name} 与历史选择不符。请分别配对两份提案。")
    rules = {"retry_invalid": False}
    trace = {"task": "t", "split": "train", "actions": ["invalid"], "exists": False, "remaining": 3, "reward": 0}
    change: dict
    for change in ({"reward": None}, {"reward": 1}, {"actions": []}, {"remaining": 0}, {"exists": True},
                   {"split": "test"}, {"actions": ["invalid", "done"]}):
        expect(m.revise(rules, [dict(trace, **change)]), rules, f"这条记录不支持修改提案器：{change!r}")
    edited = m.revise(rules, [dict(trace, task="unseen", actions=["done", "invalid"])])
    expect(edited, {"retry_invalid": True}, "未交付且最后一个动作无效。下一轮应允许提议重试。")
    expect(m.revise(rules, [trace]), edited, "只有一个 invalid 的记录也要识别。")
    expect(rules, {"retry_invalid": False}, "保留本轮的改进器。改写只能作用于下一轮。")
    expect(m.revise(edited, []), edited, "没有新证据，沿用已经获得的规则。")
    early = dict(trace, actions=["done"])
    expect(m.draft(rules, [trace, early]), [{"verify": True}], "第一轮的提案不能提前使用改写后的规则。")
    expect(m.draft(edited, [early, trace]), [{"verify": True}, {"retry": True}], "两个独立的候选要分开提。")
    expect(m.draft(edited, [trace, trace]), [{"retry": True}], "同一轮只提一次重试。")
    for change in ({"split": "test"}, {"exists": True}, {"reward": None}, {"remaining": 0}, {"actions": []}):
        expect(m.draft(edited, [dict(trace, **change)]), [], "规则打开后，仍要检查当前训练证据。")


def check_10(m):
    for text, expected in [("  PRE\npre\n B \n\n", "b\npre\n"), ("  \n\n", ""), ("猫\nC A\nc a", "c a\n猫\n")]:
        for split in ("train", "test"):
            task = m.make_task("example", text, split)
            expect(task, {"name": "example", "text": text, "split": split, "kind": "custom",
                          "behavior": "early", "expected": expected},
                   "去掉每行两头的空白，转小写、去空行、去重并排序。保持原始输入和划分不变。")
    for name, split in [("  ", "train"), ("demo", "val")]:
        try:
            m.make_task(name, "a", split)
        except ValueError:
            continue
        raise AssertionError("空白任务名和 train/test 之外的划分都应触发 ValueError。")


def definitions(module, lesson):
    return "\n\n".join(inspect.getsource(getattr(module, name)) for name in LESSONS[lesson - 1].split())


def main():
    if sys.version_info < (3, 11):  # noqa: UP036 - runs before installing any package
        raise SystemExit("需要 Python 3.11+ / Please use Python 3.11 or later.")
    parser = argparse.ArgumentParser(description="从第 1 课检查到指定课。默认检查你写的 my_rsi.py。")
    parser.add_argument("lesson", type=int, choices=range(1, 11))
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--reference", action="store_true", help="检查参考解")
    group.add_argument("--show", action="store_true", help="只看本课参考实现")
    group.add_argument("--jump", action="store_true", help="在新目录起步，填入前面各课的实现")
    args = parser.parse_args()
    learner = ROOT / "my_rsi.py"
    if args.show or args.jump:
        import reference
        import starter

        if args.show:
            print(definitions(reference, args.lesson))
            return
        blocks = [definitions(reference if n < args.lesson else starter, n) for n in range(1, 11)]
        header = (ROOT / "starter.py").read_text(encoding="utf-8").split("def run(")[0]
        with learner.open("x", encoding="utf-8") as f:
            f.write(header + "\n\n".join(blocks))
        print(f"新建 {learner.name}，请从第 {args.lesson} 课开始。")
        return
    if not args.reference and not learner.is_file():
        raise SystemExit("请先复制 starter.py 为 my_rsi.py，或在新副本里使用 --jump。")
    student = importlib.import_module("reference" if args.reference else "my_rsi")
    for n in range(1, args.lesson + 1):
        try:
            globals()[f"check_{n}"](student)
        except (AssertionError, NotImplementedError) as exc:
            raise SystemExit(f"第 {n} 课 {LESSONS[n-1]} · {exc}") from None
        print(f"OK {n:02d}  {LESSONS[n-1]}")


if __name__ == "__main__":
    try:
        main()
    except FileExistsError:
        raise SystemExit("my_rsi.py 已存在，已保留。请换一份练习目录再跳读。") from None
