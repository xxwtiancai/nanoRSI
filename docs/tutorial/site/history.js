// Reconstruct the six validation decisions in the published v0.6 study.
function historyLab(en, root) {
  const t = (zh, english) => en ? english : zh;
  const data = BOOK.history;
  const form = document.createElement("form");
  root.replaceChildren(form);
  form.onsubmit = event => event.preventDefault();
  const find = selector => form.querySelector(selector);
  const radios = name => [...form.querySelectorAll(`input[name="${name}"]`)];
  const value = name => form.elements.namedItem(name).value;
  const generation = n => t(`第 ${n + 1} 代`, `Gen ${n + 1}`);
  const groups = {iterative: t("固定组", "Fixed"), recursive: t("自改组", "Recursive")};
  const arc = `<svg class="branch" viewBox="0 0 94 26" aria-hidden="true">
    <path d="M2 25 C20 25 14 3 40 3 H53 C78 3 75 25 92 25 M46 0 L51 3 L46 7"/></svg>`;

  function options(name, items, initial) {
    return items.map(([key, label]) =>
      `<label><input type="radio" name="${name}" value="${key}" ${key === initial ? "checked" : ""}>${label}</label>`
    ).join("");
  }
  function lane(style, label, rewrite = false) {
    return `<span class="cell ${style}"><span class="node">${rewrite ? arc : ""}</span>
      <span class="desc">${label}</span></span>`;
  }
  function outcome(row) {
    return row.chosen ? t("采纳", "Pick") + " c" + row.chosen : t("沿用父版", "Keep");
  }
  function column(row, i) {
    const fixed = data.iterative[i];
    const rewrite = row.edits.length ? t("改写后", "after rewrite, ") : "";
    const summary = `${groups.iterative} ${outcome(fixed)} · ${groups.recursive} ${rewrite}${outcome(row)}`;
    return `<button class="col gen" type="button" aria-label="${generation(i)} · ${summary}">
      <span class="axis">${generation(i)}</span>
      ${lane(fixed.chosen ? "fixed adopt" : "fixed", outcome(fixed))}
      ${lane(row.chosen ? "live adopt" : "live", outcome(row), row.edits.length)}
    </button>`;
  }
  function frozen(rows) {
    return rows.reduce((label, row, i) => row.chosen ? `g${i + 1}/c${row.chosen}` : label, "seed");
  }

  const eras = data.recursive.map((_, i) => [i, generation(i)]);
  const tasks = data.recursive[0].parent.map((_, i) => i + 1);
  form.innerHTML = `<figure id="record">
    <figcaption><strong>${t("同一个起点，两组各跑三代", "Same seed, three generations each")}</strong>
      <span>Terminal-Bench 2.0 · nanoRSI v0.6</span></figcaption>
    <div class="track" id="tracks">
      <div class="col"><div class="axis">${t("实验组", "Group")}</div>
        <div class="cell lane">${groups.iterative}<small>${t("指令固定", "Fixed instructions")}</small></div>
        <div class="cell lane">${t("自改组", "Self-edit")}<small>${t("允许自改", "Recursive group")}</small></div>
      </div>
      ${data.recursive.map(column).join("")}
      <div class="col"><div class="axis">${t("冻结", "Frozen")}</div>
        ${lane("fixed finish", frozen(data.iterative))}${lane("live finish", frozen(data.recursive))}
      </div>
    </div>
    <div class="footline">
      <span>${t("实心为采纳，空心为沿用，弯线为自改写。", "Filled dots mark adoptions, open dots keep the parent, arcs mark rewrites.")}</span>
      <fieldset class="seg" aria-label="${t("选择代数", "Choose a generation")}">${options("era", eras, 1)}</fieldset>
    </div>
  </figure>
  <p class="meta" id="recordNote" aria-live="polite"></p>
  <fieldset class="quiz" id="hypothesis">
    <legend>${t("哪一次自改产生了最终保留的执行版本？", "Which rewrite produced the frozen agent?")}</legend>
    <div class="choices">${options("claim", [
      ["first", t("第二代的第一次自改", "First rewrite in Gen 2")],
      ["last", t("第三代的第二次自改", "Second rewrite in Gen 3")],
      ["none", t("两次都没有", "Neither")]
    ])}</div>
    <p class="feedback" id="explain" role="status"></p>
  </fieldset>
  <section id="practice">
    <h2>${t("亲手重做一代选择", "Replay a generation")}</h2>
    <div class="work">
      <div>
        <p>${t("自改组第二代的两个候选各过三题，为什么都没能取代父版？换个组别或代数，用同一个规则重算。",
          "Both candidates in the recursive group passed three tasks in Gen 2. Why did neither replace the parent? Try the same rule in another group or generation.")}</p>
        <h3>${t("先找共同题，再数通过数", "Pair tasks before counting passes")}</h3>
        <p>${t("1 是通过，0 是失败，「缺」表示没有判分。对齐一个候选，划掉任一方缺判的列。只在剩下的题上比较，候选必须比父版多过至少一题。",
          "A 1 is a pass, a 0 is a failure and a dash means no grade. Pair one candidate with the parent. Drop columns missing either grade. The candidate must pass at least one more shared task.")}</p>
      </div>
      <div>
        <div class="row">
          <fieldset class="seg" aria-label="${t("选择实验组", "Choose a group")}">${options("arm",
            [["recursive", groups.recursive], ["iterative", groups.iterative]], "recursive")}</fieldset>
          <select id="round" aria-label="${t("复算代数", "Generation to replay")}">
            ${eras.map(([i, label]) => `<option value="${i}">${label}</option>`).join("")}
          </select>
        </div>
        <table class="sheet" aria-label="${t("当代验证题逐题得分", "Validation grades by task")}">
          <thead><tr><th scope="col">${t("验证题", "Task")}</th>
          ${tasks.map(n => `<th scope="col">${n}</th>`).join("")}</tr></thead>
          <tbody id="grades"></tbody>
        </table>
        <div class="row meta"><span id="ref"></span>
          <a class="link" id="raw" target="_blank" rel="noopener">${t("核对账本 ↗", "View ledger ↗")}</a></div>
        <fieldset class="seg" id="pairing" aria-label="${t("标出共同题", "Highlight shared tasks")}">
          ${options("mask", [[0, t("原始成绩", "All grades")], [1, t("对齐 c1", "Pair c1")], [2, t("对齐 c2", "Pair c2")]], 0)}
        </fieldset>
        <p class="meta" id="maskText" aria-live="polite"></p>
        <fieldset class="quiz"><legend>${t("你的选择", "Your decision")}</legend>
          <div class="choices">${options("answer", [
            [1, t("采纳 c1", "Pick c1")], [2, t("采纳 c2", "Pick c2")], [0, t("保留父版", "Keep the parent")]
          ])}</div>
        </fieldset>
        <div class="feedback" id="graded" role="status"></div>
      </div>
    </div>
    <details id="proof"><summary>${t("为什么每一代都要重新测量父版？", "Why measure the parent again?")}</summary>
      <p>${t("同一程序再次运行，模型回复和能判分的任务都可能变化。用当代的 gN/parent 和每个候选分别配对，避免拿上代的最高分当作这代的起点。",
        "Replies and missing grades can change between runs of the same program. Compare each candidate with gN/parent from this generation. Last generation’s winning score may cover different tasks.")}</p>
    </details>
  </section>`;

  const columns = form.querySelectorAll(".gen");
  const round = find("#round");
  const grades = find("#grades");
  const current = () => data[value("arm")][Number(round.value)];
  function show(i) {
    round.value = i;
    radios("era")[i].checked = true;
    columns.forEach((button, j) => {
      button.classList.toggle("selected", i === j);
      button.setAttribute("aria-pressed", String(i === j));
    });
    const notation = t("g1/c2 表示第一代的二号候选。", "g1/c2 means candidate 2 from Gen 1. ");
    const change = data.recursive[i].edits.length
      ? t("自改组在生成候选前改写了两份指令。", "The recursive group rewrote two instruction files before proposing candidates.")
      : t("两组从同一初始版出发，尚未自改。", "Both groups started with the same seed, before any rewrite.");
    find("#recordNote").textContent = notation + generation(i) + " · " + change;
    const row = current();
    const values = [row.parent, ...row.children];
    grades.innerHTML = values.map((scores, j) => {
      const cells = scores ? scores.map(x => x === null ? `<td class="miss">${t("缺", "—")}</td>` : `<td>${x}</td>`).join("")
        : `<td class="empty" colspan="${tasks.length}">${t("提案无效，没有试验", "Invalid proposal, no trials")}</td>`;
      return `<tr><th scope="row">${j ? "c" + j : t("父版", "Parent")}</th>${cells}</tr>`;
    }).join("");
    const arm = value("arm");
    find("#ref").textContent = `${t("事件", "Event")} ${row.seq} · ${groups[arm]} ${generation(i)}`;
    find("#raw").href = "https://github.com/xxwtiancai/nanoRSI/blob/d69121c90b40db1ae93630a3f7f418b7f6dd97d4/" +
      `examples/results/terminal-bench-v0.6/records/${arm}/ledger.jsonl#L${row.seq + 1}`;
    radios("answer").forEach(input => { input.checked = false; });
    find("#graded").textContent = "";
    radios("mask").forEach((input, j) => {
      input.disabled = !values[j];
      input.checked = j === 0;
    });
    highlight();
  }

  function shared(row, child) {
    return tasks.filter(n => row.parent[n - 1] !== null && child[n - 1] !== null);
  }
  function highlight() {
    const j = Number(value("mask"));
    const row = current();
    const child = row.children[j - 1];
    const keep = child ? shared(row, child) : [];
    [...grades.rows].forEach((tr, i) => {
      const paired = j && (i === 0 || i === j);
      tr.classList.toggle("quiet", !!j && !paired);
      if (tr.cells.length !== tasks.length + 1) return;
      for (const n of tasks) {
        tr.cells[n].classList.toggle("skip", !!paired && !keep.includes(n));
        tr.cells[n].classList.toggle("changed", !!paired && keep.includes(n) && row.parent[n - 1] !== child[n - 1]);
      }
    });
    find("#maskText").textContent = child
      ? t(`共同题为 ${keep.join("、")}，共 ${keep.length} 道。蓝底标出得分不同的共同题。`,
          `Shared tasks (${keep.length}) are ${keep.join(", ")}. Blue marks different scores on shared tasks.`)
      : t("各候选分开对齐。无效提案直接跳过。", "Pair each candidate separately. Skip invalid proposals.");
  }
  function grade() {
    const row = current();
    const correct = Number(value("answer")) === (row.chosen || 0);
    const detail = row.children.map((child, i) => {
      const label = "c" + (i + 1);
      if (!child) return label + t(" 提案无效。", " was invalid.");
      const keep = shared(row, child);
      const passes = scores => keep.reduce((sum, n) => sum + scores[n - 1], 0);
      return t(`${label} 与父版只比 ${keep.length} 题，${passes(child)} 比 ${passes(row.parent)}。`,
        `${label} vs parent on ${keep.length} tasks, ${passes(child)} to ${passes(row.parent)}.`);
    });
    const choice = row.chosen ? t(`采纳 c${row.chosen}。`, `Pick c${row.chosen}.`)
      : t("没有严格改善，保留父版。", "No gain. Keep the parent.");
    find("#graded").textContent = [correct ? t("判断正确。", "Correct.") : t("再看共同题。", "Check the shared tasks."), ...detail, choice].join(" ");
  }

  const claims = {
    first: t("第二代确实改了指令，但两个候选都与父版打平。", "The instructions changed in Gen 2. Both candidates tied their parent."),
    last: t("看冻结标签 g1/c2。第三代有候选取代它吗？", "Look at g1/c2. Did any Gen 3 candidate replace it?"),
    none: t("对。两次改写都晚于唯一一次采纳。", "Correct. Both rewrites came after the only adoption.")
  };
  columns.forEach((button, i) => { button.onclick = () => show(i); });
  round.onchange = () => show(Number(round.value));
  for (const input of radios("era")) input.onchange = () => show(Number(input.value));
  for (const input of radios("arm")) input.onchange = () => show(Number(round.value));
  for (const input of radios("mask")) input.onchange = highlight;
  for (const input of radios("answer")) input.onchange = grade;
  for (const input of radios("claim")) input.onchange = () => { find("#explain").textContent = claims[input.value]; };
  show(1);
}
