"""把本文件复制为 my_rsi.py，逐课补完函数。不要覆盖已有作业。"""
from statistics import mean  # noqa: F401 - supplied for the lesson 8 implementation


def run(ctx):
    """第 1 课。最多请求 ctx.limit 次，返回按时间排列的观察列表。"""
    # TODO 每题从 observations = [] 和 already_reminded = False 开始。
    # 每步用 ctx.ask(observations) 取一个动作。
    # done 时问 remind(ctx.policy, already_reminded)，按结果记 verify 或 done。
    # 其他动作交给 ctx.act(action)。无效动作后能否重试看 ctx.policy["retry"]。
    raise NotImplementedError("请补完 run，让每次执行都有自己的观察记录。")


def grade(path, expected):
    """第 2 课。读取文件，UTF-8 内容完全相同返回 1，缺失或错误返回 0。"""
    # TODO 保留结尾换行。文件读不到或无法解码时也要给出判分。
    raise NotImplementedError("请补完 grade，让任务根据磁盘上的文件判分。")


def remind(policy, already_reminded):
    """第 3 课。收到 done 时，是否应该先提醒一次？"""
    # 前两课保留 False。第 3 课再根据策略开关和本题的提醒记录改写。
    return False


def propose(traces):
    """第 4 课。根据训练记录返回通用的策略修改列表，没有证据就返回空列表。"""
    # TODO 找到提前结束且还有机会补交的失败。相同建议只提一次。
    raise NotImplementedError("请补完 propose，先试着区分缺文件和文件内容错误。")


def review(parent, edit):
    """第 5 课。返回新策略或 None，保持父版不变。

    只允许把 verify 或 retry 中的一个开关从 False 改为 True。
    提案必须恰好有这一个键，值是布尔量。夹带答案、重复修改都拒绝。
    """
    raise NotImplementedError("先检查整份提案，再决定能否把改动写入副本。")


def admit(base, child, best, novelty=0):
    """第 6 课。根据 v0.7 的本次配置返回能否入围的布尔值。

    base 和 child 都是 (得分, 成本)。缺判不能入围，任一成本未知时相对成本变化记 0。
    先守住历史最高分 best 减 0.017 的门槛。再算相对父版的提分和相对成本变化。
    提分大于 0.017 时，成本增幅最多为 0.1 + 44.5 × 提分。
    其余情况要求 −15 × 相对成本变化 + 0.5 × 新增结构数 novelty 严格大于 0。
    """
    raise NotImplementedError("先分清历史最高分和父版分数，再判断应该用哪条成本规则。")


def evolve_step(parent, edits, measure, best):
    """第 7 课。返回 (下一轮的父版, 更新后的历史最高分, 按原顺序排列的决定列表)。

    每个提案都单独交给 review，未通过记 blocked。measure(策略) 返回 (得分, 成本)。
    用 admit 比较候选与本轮父版，本课新增结构数为 0。未入围记 rejected。
    入围者记 eligible，得分最高的一个改记 selected，同分取靠前的。
    没人入围就保留父版。best 已包含本轮父版，更新时只考虑最终获选者。
    """
    raise NotImplementedError("候选都从同一个父版出发。先逐个判定入围，再选优。")


def compare(seed, final):
    """第 8 课。两份字典都把题名映射到一组分数，缺判记 None。

    每侧单独去掉缺判。任一侧没有成绩的题，按题名排序列入 excluded。
    对每道共同题，用冻结版均分减去初始版均分，逐题差值四舍五入到小数点后 12 位。
    返回含 wins、ties、losses、excluded、delta 的字典。前三项按题计数。
    delta 是逐题差值的等权平均，没有共同题时填 None。
    """
    raise NotImplementedError("先列两边出现过的所有题名。重复次数多的题也只算一票。")


def choose(parent, children):
    """第 9 课历史对照。返回从 1 起的候选编号，或 None 保留父版。

    每个候选分别与父版比共同有判分的题。跳过无效提案，但不重排编号。
    选通过题数净增最多且为正的一个。平手取最先出现的候选。
    """
    raise NotImplementedError("从 history06.py 中的人工反例开始。0 是判分，None 是缺判。")


def revise(rules, traces):
    """第 9 课。根据旧版训练轨迹提出下一轮使用的改进器规则副本。

    未交文件、得 0 分、最后动作 invalid 且有剩余步数，才打开 retry_invalid。
    没有相关证据就保留已有规则。这里不直接改执行器。
    """
    raise NotImplementedError("返回规则字典，保留原对象。")


def draft(rules, traces):
    """第 9 课。把上一轮保留的规则用于本轮训练记录。

    先用 propose 生成原有建议。只有已打开 retry_invalid 且本轮仍有相应
    失败证据时，才额外提出一个独立的重试候选。不在这里修改任何执行策略。
    """
    raise NotImplementedError("检查上轮的开关和本轮的证据，两者缺一不可。")


def make_task(name, text, split):
    """第 10 课。打包自选的逐行去重任务。名字不能为空，split 只能是 train 或 test。

    返回 name、text、split、kind、behavior、expected 六项。独立计算标准答案。
    """
    raise NotImplementedError("先手算两个输入的期望输出。不要调用模拟执行器生成标准答案。")
