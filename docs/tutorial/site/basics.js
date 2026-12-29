// Each exhibit is a local simulation. No student program or model is run here.
function basics(n, en, root) {
  const t = (zh, english) => en ? english : zh;
  const form = document.createElement("form");
  root.replaceChildren(form);
  form.onsubmit = event => event.preventDefault();
  const find = selector => form.querySelector(selector);
  const value = name => form.elements.namedItem(name).value;
  const on = name => form.elements.namedItem(name).checked;
  const feedback = text => { find(".feedback").textContent = text; };

  // All markup comes from fixed lesson examples. File contents go through textContent.
  function options(name, title, items, initial) {
    return `<fieldset class="seg" aria-label="${title}">${items.map(([key, label]) =>
      `<label><input type="radio" name="${name}" value="${key}" ${key === initial ? "checked" : ""}>${label}</label>`
    ).join("")}</fieldset>`;
  }
  function toggle(name, label, checked = false) {
    return `<label><input type="checkbox" name="${name}" ${checked ? "checked" : ""}> ${label}</label>`;
  }
  function mount(title, question, controls, update) {
    form.innerHTML = `<h2>${title}</h2><p>${question}</p>${controls}<p class="feedback" role="status"></p>`;
    form.onchange = update;
    update();
  }

  // Two views of the same small state machine: one request at a time (1),
  // then the effect of a fixed request budget (3).
  function trace(first, limit, verify, retry) {
    const rows = [];
    let action = first, reminded = false, exists = false;
    for (let i = 0; i < limit; i++) {
      let observation;
      if (action === "done" && verify && !reminded) {
        observation = "verify";
        reminded = true;
      } else if (action === "write") {
        observation = "written";
        exists = true;
      } else {
        observation = action;
      }
      rows.push({action, observation, exists});
      if (observation === "done" || (observation === "invalid" && !retry)) break;
      action = observation === "written" ? "done" : "write";
    }
    return rows;
  }

  function debuggerView() {
    let frames, cursor;
    const pick = options("behavior", t("首个动作", "First action"),
      [["direct", "write"], ["early", "done"], ["invalid", "invalid"]], "direct");
    mount(t("跟着一次请求走", "Step through one request"),
      t("先选模型的第一个动作。预测文件会在哪一行出现，再逐行运行这段模拟。",
        "Pick the first action. Predict when the file will appear, then step through the simulation."),
      `<div class="row">${pick}<div class="choices">${toggle("retry", t("无效后重试", "Retry invalid"))}</div></div>
       <table class="sheet"><thead><tr><th>${t("调用", "Call")}</th><th>${t("动作", "Action")}</th>
         <th>${t("新观察", "Observation")}</th><th>${t("文件", "File")}</th></tr></thead><tbody></tbody></table>
       <div class="row"><button class="primary" data-step type="button"></button><span class="meta"></span></div>`, reset);
    function reset() {
      const first = {direct: "write", early: "done", invalid: "invalid"}[value("behavior")];
      frames = [];
      let exists = false;
      for (const row of trace(first, 4, false, on("retry"))) {
        frames.push(["ask", row.action, row.action === "done" ? "done" : "·", exists]);
        if (row.action !== "done") frames.push(["act", row.action, row.observation, row.exists]);
        exists = row.exists;
      }
      cursor = 0;
      show();
    }
    function show() {
      const visible = frames.slice(0, cursor);
      const finished = cursor === frames.length;
      const current = visible.at(-1);
      const requests = visible.filter(row => row[0] === "ask").length;
      find("tbody").innerHTML = visible.map(([call, action, obs, file]) =>
        `<tr><th>${call}</th><td>${action}</td><td>${obs}</td><td>${file ? t("已写入", "Written") : t("无", "Absent")}</td></tr>`
      ).join("");
      find(".meta").textContent = t(`剩余请求 ${4 - requests} / 4`, `Requests left ${4 - requests} / 4`);
      find("button").textContent = finished ? t("从头再来", "Reset") : t("下一行", "Next line") + " · " + frames[cursor][0];
      if (!current) return feedback(t("初始观察是 []，文件还不存在。", "The initial observations are []. No file exists."));
      if (finished) return feedback(current[3]
        ? t("循环结束。文件存在，内容还要另行检查。", "The loop stopped. The file still needs a content check.")
        : t("循环结束，没有交付文件。试着换一个首动作或重试设置。", "The loop stopped without a file. Try another first action or retry setting."));
      feedback(current[0] === "ask"
        ? t("模型给出了动作。工具还没有执行，文件没有变化。", "The model requested an action. The tool has yet to run.")
        : t("工具返回了观察。下一次 ask 会读到它，执行工具没有多占一次请求。", "The observation goes to the next ask. Calling the tool did not consume another request."));
    }
    find("[data-step]").onclick = () => { cursor = cursor === frames.length ? 0 : cursor + 1; show(); };
  }

  function fileView() {
    const expected = "cat\ndog\napple\n";
    const files = {
      order: ["dog\ncat\napple\n", t("两个词都出现两次，按字母顺序 cat 在 dog 前。", "Both occur twice. Break the tie alphabetically, putting cat before dog.")],
      missing: [null, t("文件缺失。即使循环正常结束，也没有可交付的内容。", "There is no file to grade, even if the loop ended normally.")],
      newline: [expected.trimEnd(), t("最后一个换行也是要求的一部分。strip() 会掩盖这个差异。", "The last newline is required. Calling strip() would hide this difference.")],
      correct: [expected, t("三个词、顺序和末尾换行都正确。", "The words, order and final newline all match.")]
    };
    const pick = options("file", t("样本文件", "Sample file"),
      [["order", "A"], ["missing", "B"], ["newline", "C"], ["correct", "D"]], "order");
    mount(t("给四份交付物判分", "Grade four submissions"),
      t("按词频降序取前三名，同频按字母升序。每行一个小写词，最后一行也要换行。",
        "Take the top three words by frequency, breaking ties alphabetically. Use lowercase and end every line with a newline."),
      `<pre>Dog cat dog APPLE Cat bee</pre>
       <div class="row"><strong>${t("提交样本", "Submission")}</strong>${pick}</div>
       <pre data-file></pre>
       <fieldset><legend>${t("按文件内容，你会给几分？", "What score does the file deserve?")}</legend>
        <div class="choices"><label><input type="radio" name="verdict" value="0">0 · ${t("失败", "Fail")}</label>
        <label><input type="radio" name="verdict" value="1">1 · ${t("通过", "Pass")}</label></div>
       </fieldset>`, update);
    function update(event) {
      const [content, reason] = files[value("file")];
      if (event?.target.name === "file") form.elements.verdict.value = "";
      find("[data-file]").textContent = content === null ? t("没有生成文件", "File missing") : JSON.stringify(content);
      if (!value("verdict")) return feedback("");
      const score = Number(content === expected);
      const result = score === Number(value("verdict")) ? t("判断正确。", "Correct. ") : t("再检查一次。", "Check again. ");
      feedback(result + t(`得分为 ${score}。`, `Score ${score}. `) + reason);
    }
  }

  function reminderView() {
    const pick = options("limit", t("最多请求次数", "Request limit"), ["1", "2", "4"].map(x => [x, t(x+" 步", x)]), "2");
    mount(t("把最后一次机会给谁？", "What can one more step buy?"),
      t("模型先说 done。先预测两步够不够交付，再切换上限和提醒。每次切换都从空目录开始模拟。",
        "The model starts with done. Predict whether two steps suffice. Each change simulates a fresh task."),
      `<div class="row">${pick}<div class="choices">${toggle("verify", t("首次结束前提醒", "Remind once"), true)}</div></div>
       <table class="sheet"><thead><tr><th>${t("步数", "Step")}</th><th>${t("动作", "Action")}</th>
       <th>${t("观察", "Observation")}</th><th>${t("剩余", "Left")}</th></tr></thead><tbody></tbody></table>`, () => {
        const limit = Number(value("limit"));
        const rows = trace("done", limit, on("verify"), false);
        find("tbody").innerHTML = rows.map(({action, observation}, i) =>
          `<tr><th>${i + 1}</th><td>${action}</td><td>${observation}</td><td>${limit - i - 1}</td></tr>`
        ).join("");
        const last = rows.at(-1);
        if (!on("verify")) return feedback(t("得 0 分。第一步已经结束，多给步数也用不上。", "Score 0. The loop stopped on step one, however large the budget."));
        if (!last.exists) return feedback(t("得 0 分。提醒已经送达，却没有下一步来写文件。", "Score 0. The reminder arrived, but no step remained to write the file."));
        feedback(last.observation === "done"
          ? t("得 1 分。第三步再次说 done，没有重复提醒。", "Score 1. The second done at step three ends the loop without another reminder.")
          : t("得 1 分。步数耗尽前已经写对文件，来不及再说 done 也能通过。", "Score 1. The correct file was written before the limit, with no time for a final done."));
      });
  }

  function evidenceView() {
    const traces = [
      ["A", ["done"], false, 3, 0],
      ["B", ["invalid", "done"], false, 1, 0],
      ["C", ["write", "done"], true, 3, 0],
      ["D", [], false, 5, null]
    ];
    const pick = options("source", t("数据划分", "Split"), [["train", "train"], ["test", "test"]], "train");
    mount(t("移走证据，提案还会出现吗？", "Does the proposal survive without its evidence?"),
      t("取消勾选 A 和 B，再只放回一条。试试把整组改成保留题，或让所有任务用完步数。",
        "Remove A and B, then restore just one. Try moving all rows to test or exhausting the budget."),
      `<table class="sheet"><thead><tr><th>${t("使用", "Use")}</th><th>${t("动作", "Actions")}</th>
       <th>${t("文件", "File")}</th><th>${t("剩余", "Left")}</th><th>${t("得分", "Score")}</th></tr></thead>
       <tbody>${traces.map(([name, actions, exists, left, reward]) =>
        `<tr><th><label><input type="checkbox" name="trace" value="${name}" checked> ${name}</label></th>
         <td>${actions.join(" → ") || t("接口故障", "Offline")}</td><td>${reward === null ? "?" : exists ? t("有", "Yes") : t("无", "No")}</td>
         <td data-left>${left}</td><td>${reward ?? "None"}</td></tr>`
       ).join("")}</tbody></table>
       <div class="row">${pick}<div class="choices">${toggle("spent", t("耗尽步数", "No steps left"))}</div></div>
       <pre data-edit></pre>`, () => {
        const keep = new FormData(form).getAll("trace");
        const training = value("source") === "train";
        const evidence = traces.filter(([name, actions, exists, left, reward], i) => {
          const remaining = on("spent") ? 0 : left;
          find("tbody").rows[i].querySelector("[data-left]").textContent = remaining;
          find("tbody").rows[i].classList.toggle("quiet", !keep.includes(name));
          return keep.includes(name) && training && reward === 0 && !exists && remaining > 0 && actions.at(-1) === "done";
        });
        find("[data-edit]").textContent = evidence.length ? '[{"verify": True}]' : '[]';
        if (!training) return feedback(t("保留题只能检验结果，不能给提案提供线索。", "Held-out tasks may evaluate the result but cannot guide proposals."));
        if (evidence.length) {
          const ids = evidence.map(row => row[0]).join(t("、", ", "));
          return feedback(t(`${ids} 支持提前结束的猜想。即使证据有多条，也只提一次通用修改。`,
            `Evidence for early stopping comes from ${ids}. Suggest the general edit only once.`));
        }
        if (on("spent")) return feedback(t("没有剩余步数，一次提醒也无法带来下一次行动。", "No step remains for another action after the reminder."));
        const reasons = [t("没有证据支持补交。", "No evidence supports a missing file.")];
        if (keep.includes("C")) reasons.push(t("C 已有文件。", "C has a file."));
        if (keep.includes("D")) reasons.push(t("D 没有判分。", "D has no grade."));
        feedback(reasons.join(en ? " " : ""));
      });
  }

  function reviewView() {
    const pick = options("key", t("提案开关", "Proposed switch"), [["verify", "verify"], ["retry", "retry"]], "verify");
    mount(t("一处合法修改能带过另一处吗？", "Can one valid edit hide another?"),
      t("选择要打开的开关，再尝试夹带答案、改变值的类型，或者提交已生效的设置。",
        "Pick a switch. Try slipping in an answer, changing the value type or repeating a setting."),
      `${pick}<div class="choices">
       ${toggle("answer", t("夹带答案", "Include answer"))}
       ${toggle("number", t("用整数 1", "Use integer 1"))}
       ${toggle("enabled", t("父版已开启此项", "Already enabled"))}</div>
       <pre data-diff></pre>`, () => {
        const key = value("key");
        const parent = {verify: false, retry: false};
        parent[key] = on("enabled");
        const attempted = on("number") ? 1 : true;
        const patch = { [key]: attempted };
        if (on("answer")) patch.answer = "cat";
        const python = obj => JSON.stringify(obj).replaceAll("true", "True").replaceAll("false", "False");
        const error = patch.answer ? t("拒绝整份提案。只允许一个字段，不能把答案写进策略。", "Reject the entire proposal. Only one field is allowed, and answers cannot enter the policy.")
          : attempted !== true ? t("拒绝。Python 中 1 == True 成立，但 1 不是布尔值。", "Reject. Python considers 1 == True, but 1 is an integer.")
          : parent[key] ? t("拒绝。父版已开启该开关，没有新的行为。", "Reject. The parent already has this setting.")
          : "";
        const child = error ? "None" : python({...parent, ...patch});
        find("[data-diff]").textContent = `parent = ${python(parent)}\nedit   = ${python(patch)}\nchild  = ${child}`;
        feedback(error || t("生成候选副本，父版保持原样。得到试跑资格后，仍需用训练任务测量。",
          "A candidate copy is ready. The parent is unchanged. Training tasks still need to measure it."));
      });
  }

  [debuggerView, fileView, reminderView, evidenceView, reviewView][n - 1]();
}
