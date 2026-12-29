"""离线练习环境。根据输入生成文件，任务的标准答案留给独立判分器。"""
import csv
import json
from collections import Counter
from io import StringIO


def _output(kind, text):
    """模拟模型执行一次 write 时做的工作。"""
    if kind == "words":
        counts = Counter(text.lower().split())
        words = sorted(counts, key=lambda word: (-counts[word], word))
        return "".join(word + "\n" for word in words[:3])
    if kind == "table":
        rows = [{"name": row["name"], "age": int(row["age"])} for row in csv.DictReader(StringIO(text))]
        return json.dumps(rows, ensure_ascii=False) + "\n"
    if kind == "custom":
        lines = {line.strip().lower() for line in text.splitlines() if line.strip()}
        return "".join(line + "\n" for line in sorted(lines))
    raise ValueError(f"不认识任务类型 {kind!r}，请检查 kind。")


class Context:
    """一题一次执行。调用方传入任务输入、执行策略、交付路径和步数上限。"""

    def __init__(self, task, policy, path, limit=4):
        self.kind = task["kind"]
        self.text = task["text"]
        self.behavior = task["behavior"]
        self.policy = policy
        self.path = path
        self.limit = limit
        self.actions = []

    def ask(self, observations):
        """根据已有观察返回一个预设动作，记录每次请求。"""
        if len(self.actions) >= self.limit:
            raise RuntimeError("请求次数超出 ctx.limit，提醒和重试也会占用步数。")
        if self.behavior == "offline":
            raise ConnectionError("模拟接口不可用，本次没有判分。")
        first = {"early": "done", "invalid": "invalid", "direct": "write", "wrong": "write"}
        if self.behavior not in first:
            raise ValueError(f"不认识动作模式 {self.behavior!r}，请检查 behavior。")
        if not observations:
            action = first[self.behavior]
        elif observations == ["verify"] or observations == ["invalid"]:
            action = "write"
        else:
            action = "done"
        self.actions.append(action)
        return action

    def act(self, action):
        """执行动作，返回交给下一次 ask 的观察。"""
        if action == "invalid":
            return "invalid"
        if action != "write":
            raise ValueError("只有 write 和 invalid 交给 act，done 由 run 处理。")
        answer = _output(self.kind, self.text)
        if self.behavior == "wrong":
            answer += "多余的一行\n"
        self.path.write_bytes(answer.encode("utf-8"))
        return "written"
