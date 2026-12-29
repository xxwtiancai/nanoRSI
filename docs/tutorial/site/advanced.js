// Counterfactual teaching cases. Inputs stay on this page.
function advanced(n, en, root) {
  const t = (zh, english) => en ? english : zh;
  const form = document.createElement("form");
  root.replaceChildren(form);
  form.onsubmit = event => event.preventDefault();
  const find = selector => form.querySelector(selector);
  const control = name => form.elements.namedItem(name);
  const value = name => control(name).value;
  const on = name => control(name).checked;
  const feedback = text => { find(".feedback").textContent = text; };
  function mount(title, question, content, update) {
    form.innerHTML = `<h2>${title}</h2><p>${question}</p>${content}<p class="feedback" role="status"></p>`;
    form.oninput = update;
    update();
  }
  function options(name, title, items, initial) {
    return `<fieldset class="seg" aria-label="${title}">${items.map(([key, label]) =>
      `<label><input type="radio" name="${name}" value="${key}" ${key === initial ? "checked" : ""}>${label}</label>`
    ).join("")}</fieldset>`;
  }
  function toggle(name, label, checked = false) {
    return `<label><input type="checkbox" name="${name}" ${checked ? "checked" : ""}> ${label}</label>`;
  }

  // Same fixed coefficients as admit(). No use of held-out scores.
  function judge(base, score, best, cost, novelty) {
    const floor = best - 0.017;
    const gain = score - base;
    const change = cost === null ? 0 : (cost - 100) / 100;
    const cap = 0.1 + 44.5 * gain;
    const merit = -15 * change + 0.5 * novelty;
    return {floor, gain, change, cap, merit,
      ok: score >= floor && (gain > 0.017 ? change <= cap : merit > 0)};
  }

  function costLab() {
    const scenarios = {
      tie: [1, 1, 1, 103],
      floor: [0.99, 0.98, 1, 90],
      gain: [0, 0.2, 0, 1000]
    };
    const group = options("scenario", t("人工分数", "Synthetic scores"), [
      ["tie", t("同分", "Tie")], ["floor", t("退步", "Drop")], ["gain", t("提分", "Gain")]
    ], "tie");
    mount(t("多花一个单位，还能入围吗？", "Will one extra unit change the decision?"),
      t("人工对照的父版成本固定为 100。把候选成本从 103 调到 104，再试试去掉结构奖励。",
        "The synthetic parent costs 100. Raise the candidate cost from 103 to 104, then remove the novelty bonus."),
      `${group}
       <div class="row"><label>${t("候选成本", "Candidate cost")} <input name="cost" type="range"></label>
       <strong data-price></strong></div>
       <div class="choices">${toggle("novelty", t("新增一类结构", "One new component"), true)}
       ${toggle("missing", t("成本缺失", "Missing cost"))}</div>
       <pre data-math></pre>`, event => {
        const [base, score, best, initial] = scenarios[value("scenario")];
        const slider = control("cost");
        if (!event || event.target.name === "scenario") {
          const mid = initial === 1000 ? 1000 : 100;
          slider.min = mid - 20;
          slider.max = mid + 20;
          slider.value = initial;
        }
        slider.disabled = on("missing");
        const price = slider.disabled ? null : Number(slider.value);
        const novelty = Number(on("novelty"));
        const j = judge(base, score, best, price, novelty);
        find("[data-price]").textContent = price ?? t("未知", "Unknown");
        const result = j.gain > 0.017
          ? `${t("允许的最大增幅", "Cost increase limit")} = 0.1 + 44.5 × ${j.gain.toFixed(2)} = ${j.cap.toFixed(2)}`
          : `${t("选择分", "Merit")} = −15 × ${j.change.toFixed(2)} + 0.5 × ${novelty} = ${j.merit.toFixed(2)}`;
        find("[data-math]").textContent = [
          `S   ${base.toFixed(2)} → ${score.toFixed(2)}`,
          `${t("最低分", "Floor")} = ${best} − 0.017 = ${j.floor.toFixed(3)}`,
          `ΔC = ${j.change.toFixed(2)}`,
          score < j.floor ? t("未过最低分，停止比较。", "Below the floor. Stop here.") : result
        ].join("\n");
        const why = score < j.floor
          ? t("候选低于历史门槛，节省成本也没用。", "Savings cannot rescue a score below the historical floor.")
          : j.gain > 0.017
            ? t("相对增幅可以等于上限，不能超过它。", "The cost increase may reach the limit but cannot exceed it.")
            : t("选择分必须严格大于零。", "Merit must be strictly positive.");
        feedback((j.ok ? t("入围。", "Eligible. ") : t("拒绝。", "Rejected. ")) + why +
          (slider.disabled ? t("成本未知时，增幅按零处理。", " Unknown cost gives zero cost change.") : ""));
      });
  }

  function inheritanceLab() {
    const rounds = options("round", t("观察轮次", "Round to inspect"), [
      ["1", t("第一轮", "Round 1")], ["2", t("第二轮", "Round 2")]
    ], "1");
    mount(t("追踪每个候选的父版", "Trace each candidate to its parent"),
      t("用一组人工成绩推演。先看 A 和 B 各自打开了什么，再进入第二轮。试着让第二轮没有候选获选。",
        "Use these synthetic scores. Inspect the switches in A and B, then enter round two and try to keep the parent."),
      `${rounds}
       <div data-switches><div class="choices">
        ${toggle("saving", t("双开时省 10%", "Save 10% with both on"), true)}
        ${toggle("resetSeed", t("模拟误用种子", "Simulate a reset to seed"))}
       </div></div>
       <table class="sheet"><thead><tr><th>${t("版本", "Agent")}</th><th>verify</th><th>retry</th>
        <th>S</th><th>C</th><th>${t("决定", "Decision")}</th></tr></thead><tbody></tbody></table>
       <pre data-lineage></pre>`, () => {
        const second = value("round") === "2";
        const reset = second && on("resetSeed");
        find("[data-switches]").hidden = !second;
        control("saving").disabled = reset;
        const best = second ? 0.80 : 0.50;
        const inherited = second && !reset;
        const parent = inherited ? "B" : "seed";
        const base = inherited ? 0.80 : 0.50;
        const price = on("saving") ? 90 : 100;
        const rows = inherited ? [["B", 0, 1, base, 100], ["A′", 1, 1, 0.79, price], ["B′", 0, 1, null, null]]
          : [["seed", 0, 0, base, 100], ["A", 1, 0, 0.70, 100], ["B", 0, 1, 0.80, 100]];
        const admitted = rows.map(([, , , score, cost], i) =>
          i > 0 && score !== null && judge(base, score, best, cost, 0).ok);
        const winner = [1, 2].filter(i => admitted[i]).sort((a, b) => rows[b][3] - rows[a][3])[0] ?? 0;
        const next = rows[winner][0];
        const verdict = i => {
          if (!i) return t("父版", "Parent");
          if (rows[i][3] === null) return t("拦截", "Blocked");
          if (i === winner) return t("获选", "Selected");
          return admitted[i] ? t("入围", "Eligible") : t("拒绝", "Rejected");
        };
        find("tbody").innerHTML = rows.map(([id, verify, retry, score, cost], i) =>
          `<tr><th>${id}</th><td>${verify}</td><td>${retry}</td><td>${score?.toFixed(2) ?? "·"}</td>
           <td>${cost ?? "·"}</td><td class="${i === winner ? "changed" : ""}">${verdict(i)}</td></tr>`
        ).join("");
        find("[data-lineage]").textContent =
          `${second ? "seed → B  |  " : ""}${parent} → ${next}\nbest = ${Math.max(best, rows[winner][3]).toFixed(2)}`;
        if (!second) return feedback(t("1 代表开启。A 只开核查，B 只开重试。两者都入围，B 分数更高。",
          "1 means on. A enables verification and B enables retry. Both qualify, and B scores higher."));
        if (reset) return feedback(t("这里错误地从种子重建两位候选。B 又赢了一遍，根本没试到双开版本。",
          "Resetting repeats the first two candidates. B wins again. The combined policy never runs."));
        const reason = winner
          ? t("A′ 虽然降了 0.01，仍过门槛 0.783，省下的成本使它获选。", "A′ drops by 0.01, clears 0.783 and wins on savings. ")
          : t("A′ 没省钱，选择分为零。没有候选入围，留下 B。", "A′ saves nothing and has zero merit. Keep B. ");
        feedback(reason + t("B′ 重复打开重试，被拦截且不测量。", "B′ tries to enable retry again, so it gets no trial."));
      });
  }

  function pairingLab() {
    const data = {
      1: [[[1], [1], [0], [0], [0], [null]], [[1], [1], [0], [0], [null], [1]]],
      2: [[[1, null], [1, 1], [0, 0], [0, 0]], [[1, 1], [1, 1], [0, 0], [0, null]]]
    };
    const mean = xs => xs.reduce((sum, x) => sum + x, 0) / xs.length;
    const graded = xs => xs.filter(x => x !== null);
    const pct = x => Number((x * 100).toFixed(1)) + "%";
    const samples = options("repeats", t("每题次数", "Trials per task"), [
      ["1", t("每题一次", "1&nbsp;trial")], ["2", t("每题两次", "2&nbsp;trials")]
    ], "1");
    const methods = options("method", t("权重", "Weighting"), [
      ["raw", t("按次", "Trials")], ["paired", t("按题", "Tasks")]
    ], "raw");
    mount(t("分数为什么变了？", "Why did the gap change?"),
      t("切换统计方式时，表里的原始成绩完全不动。先找出缺判的格子，再比较下方两个均分。",
        "The recorded grades stay fixed when you change the weighting. Find the missing grades and compare the two means."),
      `<div class="row">${samples}${methods}</div><table class="sheet" data-results></table>
       <div data-bars></div>`, () => {
        const paired = value("method") === "paired";
        const arms = data[value("repeats")];
        const names = [t("初始版", "Seed"), t("冻结版", "Final")];
        const columns = arms[0].map((_, i) => String.fromCharCode(97 + i));
        const missing = columns.filter((_, i) => arms.some(arm => !graded(arm[i]).length));
        const matrix = arms.map((arm, j) => `<tr><th>${names[j]}</th>` + arm.map((cell, i) =>
          `<td class="${paired && missing.includes(columns[i]) ? "skip" : ""}">${cell.map(x => x ?? "?").join(" ")}</td>`
        ).join("") + "</tr>").join("");
        find("[data-results]").innerHTML = `<thead><tr><th>${t("任务", "Task")}</th>${columns.map(c =>
          `<th>${c}</th>`).join("")}</tr></thead><tbody>${matrix}</tbody>`;
        const values = arms.map(arm => paired
          ? arm.filter((_, i) => !missing.includes(columns[i])).map(cell => mean(graded(cell)))
          : graded(arm.flat()));
        const means = values.map(mean);
        find("[data-bars]").innerHTML = means.map((m, i) =>
          `<label class="row"><span>${names[i]} ${values[i].reduce((a, b) => a + b, 0)}/${values[i].length}</span>
           <meter max="1" value="${m}">${pct(m)}</meter>
           <strong>${pct(m)}</strong></label>`
        ).join("");
        const units = values[0].length;
        const gap = Number(((means[1] - means[0]) * 100).toFixed(1));
        if (!paired) return feedback(t(`问号表示缺判。两边各有 ${units} 次有效执行，均分相差 ${gap} 个百分点。切换到共同题试试。`,
          `? means ungraded. Each side has ${units} graded trials. The gap is ${gap} percentage points. Try weighting shared tasks equally.`));
        feedback(missing.length
          ? t("去掉 e 和 f 后，两边在四道共同题上全部打平。被排除的两题仍无法比较。", "Drop e and f. The four shared tasks all tie. The excluded tasks remain unresolved.")
          : t("四题都能比较。先算每题的均分，只有一次判分的题也占四分之一。", "All four tasks are shared. Each task gets a quarter of the weight, even with only one grade."));
      });
  }

  // Match Python's splitlines, strip and code point ordering for the file exercise.
  function expectedFile(text) {
    const lines = text.split(/\r\n|[\n\r\v\f\x1c-\x1e\x85\u2028\u2029]/u);
    const names = lines.map(s => s.replace(/^[\p{White_Space}\x1c-\x1f]+|[\p{White_Space}\x1c-\x1f]+$/gu, "").toLowerCase());
    const compare = (a, b) => {
      const left = Array.from(a), right = Array.from(b);
      for (let i = 0; i < Math.min(left.length, right.length); i++) {
        const diff = left[i].codePointAt(0) - right[i].codePointAt(0);
        if (diff) return diff;
      }
      return left.length - right.length;
    };
    return Array.from(new Set(names.filter(Boolean))).sort(compare).map(name => name + "\n").join("");
  }

  function taskLab() {
    mount(t("给签到系统交一份名单", "Prepare a guest list"),
      t("每行一个人。先预测文件内容，包括最后一个换行。再试试空白行、重复名和多词姓名。输入仅保留在本页。",
        "One name per line. Predict the exact output, including the last newline. Try blank lines, duplicates and full names. Input stays on this page."),
      `<div class="work">
        <label>${t("原始名单", "Raw list")}<br><textarea name="inputLines" rows="5" spellcheck="false"></textarea></label>
        <label>${t("你的预测", "Your prediction")}<br><textarea name="predicted" rows="5" spellcheck="false"></textarea></label>
       </div><button class="primary" type="button">${t("核对文件", "Check output")}</button>
       <pre data-expected hidden></pre>`, () => {
        find("[data-expected]").hidden = true;
        feedback("");
      });
    control("inputLines").value = " ZoE \nAda\nzoe\nNew York";
    find("button").onclick = () => {
      const answer = expectedFile(value("inputLines"));
      const prediction = value("predicted");
      const output = find("[data-expected]");
      output.hidden = false;
      output.textContent = t("标准文件", "Expected") + "  " + JSON.stringify(answer) +
        "\n" + t("你的预测", "Predicted") + "  " + JSON.stringify(prediction);
      if (answer === prediction) return feedback(t("预测正确。换一组名字，试着让只检查文件存在的判分器误判。",
        "Correct. Try another input that could fool a checker testing only whether the file exists."));
      feedback(prediction + "\n" === answer
        ? t("只差最后一个换行。把光标移到末尾，按一次回车。", "Only the last newline is missing. Press Enter at the end.")
        : t("按整行处理，去掉两端空白、转成小写，再去重和排序。空名单应交空文件。", "Treat each line as one name. Trim, lowercase, deduplicate and sort. An empty list needs an empty file."));
    };
  }
  ({6: costLab, 7: inheritanceLab, 8: pairingLab, 10: taskLab})[n]();
}
