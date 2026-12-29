// A small offline reader. The book and its exercises are local, authored materials.
const page = document.querySelector("#page");
const symbols = ["run", "grade", "remind", "propose", "review", "admit", "evolve_step", "compare", "choose · revise · draft", "make_task"];
const repo = "https://github.com/xxwtiancai/nanoRSI";
const lab = document.documentElement.dataset.lab;
let english = false;
let lesson = 0;
const t = (zh, en) => english ? en : zh;
const chapters = () => english ? BOOK.en : BOOK.zh;
const number = n => String(n).padStart(2, "0");
const path = (route, en = english) => "#" + (en ? "en-" : "") + route;
const title = n => chapters()[n - 1].split("\n")[0].slice(2);
const link = n => path("lesson-" + n);
const live = () => path(t("接入模型", "use-a-model"));
const kit = label => `<a download="nanoRSI-lab.zip" href="data:application/zip;base64,${BOOK.kit}">${label} ↓</a>`;

function escapeHTML(value) {
  return value.replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;").replaceAll('"', "&quot;");
}

// Only the constructs used in the Markdown chapters. Never evaluate code or insert raw Markdown HTML.
function inline(text) {
  const pattern = /`([^`]+)`|\*\*(.+?)\*\*|\[([^\]]+)\]\(([^)]+)\)/g;
  let html = "", i = 0;
  for (const match of text.matchAll(pattern)) {
    html += escapeHTML(text.slice(i, match.index));
    const [, code, bold, name, ref] = match;
    if (code) html += "<code>" + escapeHTML(code) + "</code>";
    if (bold) html += "<strong>" + inline(bold) + "</strong>";
    if (ref) {
      const url = ref.startsWith("#") ? path(ref.slice(1))
        : ref.startsWith("docs/tutorial/README") ? path("course")
        : ref.startsWith("../lab/") ? lab + ref.slice(7)
        : ref.startsWith("https://") ? ref
        : ref.startsWith("../../specification.md") ? repo + "/blob/main/docs/" + ref.slice(6)
        : ref.endsWith("/") ? repo + "/tree/main/" + ref
        : repo + "/blob/main/" + ref.replace(/^\.\.\/\.\.\/\.\.\//, "");
      html += `<a href="${escapeHTML(url)}">${inline(name)}</a>`;
    }
    i = match.index + match[0].length;
  }
  return html + escapeHTML(text.slice(i));
}

function codeBox(code, lang) {
  const label = {bash:"Bash", python:"Python", text:t("预期输出","Example output")}[lang] || lang;
  return `<div class="snippet"><div><span>${label}</span><button type="button" data-copy>${t("复制","Copy")}</button></div><pre><code>${escapeHTML(code)}</code></pre></div>`;
}

function article(source) {
  const lines = source.trim().split("\n");
  let out = "";
  while (lines.length) {
    const line = lines.shift();
    if (!line) continue;
    if (line.startsWith("```")) {
      const code = [];
      while (lines.length && lines[0] !== "```") code.push(lines.shift());
      lines.shift();
      out += codeBox(code.join("\n"), line.slice(3));
    } else if (/^###? /.test(line)) {
      const [tag, name] = line.startsWith("###") ? ["h3",line.slice(4)] : ["h2",line.slice(3)];
      const id = name.toLowerCase().replace(/[^\p{L}\d_ -]/gu, "").replaceAll(" ", "-");
      out += `<${tag} id="${id}">${inline(name)}</${tag}>`;
    } else if (/^<a id="[\p{L}-]+"><\/a>$/u.test(line)) {
      out += line;
    } else if (line.startsWith("> ")) {
      if (line !== "> [!WARNING]") out += '<p class="warning">'+inline(line.slice(2))+"</p>";
    } else if (line.startsWith("![")) {
      const image = line.match(/^!\[(.*)\]\(docs\/assets\/brand\/pilot\.svg\)$/);
      if (image) out += `<img class="pilot" alt="${escapeHTML(image[1])}" src="assets/brand/pilot.svg">`;
    } else if (line.startsWith("|")) {
      const cells = (row, tag) => row.slice(1,-1).split("|").map(x=>`<${tag}>${inline(x.trim())}</${tag}>`).join("");
      out += '<div class="table-wrap"><table><thead><tr>'+cells(line,"th")+"</tr></thead><tbody>";
      lines.shift();
      while (lines[0]?.startsWith("|")) out += "<tr>"+cells(lines.shift(),"td")+"</tr>";
      out += "</tbody></table></div>";
    } else if (line.startsWith("- ")) {
      const items = [line];
      while (lines[0]?.startsWith("- ")) items.push(lines.shift());
      out += "<ul>"+items.map(item=>"<li>"+inline(item.slice(2))+"</li>").join("")+"</ul>";
    } else out += "<p>" + inline(line) + "</p>";
  }
  return out;
}

function shell(route) {
  document.documentElement.lang = english ? "en" : "zh-CN";
  document.querySelector(".brand").href = path("home");
  const learning = lesson || route==="course" || route==="tutorial";
  const links = learning
    ? `<a href="${path("course")}">${t("十课目录","Lessons")}</a>${kit(t("练习包","Lab"))}<a href="${live()}">${t("接入模型","Live run")}</a>`
    : `<a href="${path(t("快速开始","quick-start"))}">${t("运行","Start")}</a>
       <a href="${path(t("源码与数据","source-and-data"))}">${t("源码","Source")}</a>
       <a href="${path(t("terminal-bench-20-小规模实测","terminal-bench-20-pilot"))}">${t("实验","Results")}</a>
       <a href="${path("course")}">${t("教程","Course")}</a>`;
  document.querySelector("nav").innerHTML = links +
    `<a href="${path(learning ? route : "home",!english)}" lang="${t("en","zh-CN")}">${t("English","中文")}</a>`;
  document.querySelector("footer").innerHTML = `<span>nanoRSI · Apache 2.0</span>
    <a href="${repo}">GitHub ↗</a><a href="${path("home")}">${t("返回首页","Home")} ↑</a>`;
}

function menu() {
  return `<section id="course"><h2>${t("十课，写完同一个 Python 项目","Ten lessons, one Python project")}</h2>
  <p class="intro">${t("先执行，再判分。每一课留下一个能被下一课调用的函数，最后把它们连成两轮搜索。","Start with actions and a grader. Each function feeds the next lesson, leading to a two-round search.")}</p>
  <ol class="contents">${chapters().map((_,i) => `<li><a href="${link(i+1)}">
    <span class="num">${number(i+1)}</span><strong>${inline(title(i+1))}</strong>
    <code>${symbols[i]}</code><span aria-hidden="true">→</span></a></li>`).join("")}</ol></section>`;
}

function introLab() {
  const stages = [
    [t("初始版","Seed"), t("两个任务都失败了。词频题过早结束，表格题收到无效动作。你会先改哪一处？",
       "Both tasks fail. The word counter stops too early and the table converter gets an invalid action. Which fix would you try first?")],
    [t("第一轮","Round 1"), t("两组都学会在结束前提醒一次，救回词频题。自改组还从表格题的失败中改了下一轮的提案规则。",
       "Both agents now prompt once before stopping. Only the adaptive group uses the table failure to revise its next proposal rule.")],
    [t("第二轮","Round 2"), t("固定组沿用核查策略。自改组又学会了提议重试，补交了表格。要是文件写错了，重试还管用吗？",
       "Only the adaptive group proposes and adopts retry, recovering the table. Would retry help if the file existed but its contents were wrong?")]
  ];
  const graph = document.querySelector("#preview");
  const arrow = '<svg class="branch" viewBox="0 0 94 26" aria-hidden="true"><path d="M2 25 C20 25 14 3 40 3 H53 C78 3 75 25 92 25 M46 0 L51 3 L46 7"/></svg>';
  const lane = (style,desc,branch=false)=>`<span class="cell ${style}"><span class="node">${branch?arrow:""}</span><span class="desc">${desc}</span></span>`;
  graph.innerHTML = `<figcaption><strong>${t("同一份失败记录，两条改进路径","One failure record, two paths")}</strong>
    <span>${t("练习模拟 · 训练题通过数","Simulation · Training passes")}</span></figcaption>
    <div class="track overview">
      <div class="col"><span class="axis">${t("提案规则","Proposer")}</span>
        <span class="cell lane">${t("固定组","Fixed")}<small>${t("规则不变","Same rules")}</small></span>
        <span class="cell lane">${t("自改组","Adaptive")}<small>${t("规则可改","Rules can change")}</small></span>
      </div>
      ${stages.map(([name],i)=>`<button type="button" class="col gen" data-stage="${i}" aria-label="${name}">
        <span class="axis">${name}</span>
        ${lane("fixed"+(i===1?" adopt":""),["seed","verify","verify"][i])}
        ${lane("live"+(i>0?" adopt":""),["seed","verify","verify + retry"][i],i===1)}
      </button>`).join("")}
      <div class="col"><span class="axis">${t("通过","Passed")}</span>
        ${lane("fixed finish","") }${lane("live finish","")}
      </div>
    </div>
    <div class="footline"><span>${t("实心表示执行策略更新，弯线表示提案规则改写。","A solid dot marks a policy update. The arc marks a proposal rule change.")}</span>
    <fieldset class="seg" aria-label="${t("切换轮次","Select round")}">${stages.map(([name],i)=>`<label><input type="radio" name="stage" value="${i}">${name}</label>`).join("")}</fieldset></div>`;
  const buttons = [...graph.querySelectorAll("[data-stage]")];
  const picks = [...graph.querySelectorAll("input")];
  const totals = graph.querySelectorAll(".finish .desc");
  function select(i) {
    buttons.forEach((b,j)=>{
      b.classList.toggle("selected",i===j);
      b.classList.toggle("pending",j>i);
      b.setAttribute("aria-pressed",i===j);
    });
    picks[i].checked = true;
    totals[0].textContent = Math.min(i,1) + "/2";
    totals[1].textContent = i + "/2";
    document.querySelector("#previewNote").textContent = stages[i][1];
  }
  buttons.forEach((b,i)=>b.onclick=()=>select(i));
  picks.forEach((r,i)=>r.onchange=()=>select(i));
  select(2);
}

function courseHome() {
  const heading = t("从零写一个会自我改进的智能体","Build an agent that improves itself");
  document.title = heading + " · nanoRSI";
  page.innerHTML = `<h1>${english ? heading : "从零写一个<wbr>会自我改进的智能体"}</h1>
    <p class="intro">${t("模型权重不变，智能体怎样从失败中学习？用十课写出你的第一个递归自我改进（RSI）系统，再换一批任务试试。",
      "What can an agent learn when the model stays fixed? Build a recursive self-improvement (RSI) experiment and test whether your changes transfer.")}</p>
    <div class="fileline"><a class="primary" href="${link(1)}">${t("开始第一课","Start lesson one")} →</a>
    <span class="meta">${t("Python 3.11+ 与 Bash · 无需 API Key 或 Docker","Python 3.11+ and Bash · No API key or Docker")}</span></div>
    <figure id="preview"></figure><p id="previewNote" aria-live="polite"></p>
    ${menu()}
    <section><h2>${t("从第一次失败开始","Start with a failure")}</h2>
    <div class="work"><div><p>${t("下载练习包并解压，在 lab 目录打开终端。执行这两行，第一次检查会提示你补完 run。以后只编辑 my_rsi.py。","Extract the lab kit and open a terminal in lab. The first check asks you to implement run. Keep your work in my_rsi.py.")}</p>
    <div class="fileline">${kit(t("下载练习包","Download the lab"))}</div></div>
    ${codeBox("python3 check.py 1 --jump\npython3 check.py 1", "bash")}</div>
    <p>${t("课程的预设动作能复现实验机制。想看真实模型会提出什么改动，请先阅读安全说明，再从仓库新建隔离工作区。",
    "The exercises use scripted actions. For real proposals, read the security guidance and start an isolated workspace from the checkout.")}</p>
    <div class="fileline"><a href="${repo}/blob/main/SECURITY.md">${t("安全说明","Security")}</a>
    <a href="${live()}">${t("接入自己的模型","Use your own model")} ↗</a>
    <a href="${repo}/tree/main/examples/results/terminal-bench-v0.7">${t("查看真实实验","Inspect a real experiment")} ↗</a></div></section>`;
  introLab();
}

function renderLesson(n) {
  const [intro, body] = chapters()[n-1].split("<!-- lab -->");
  const heading = title(n);
  document.title = heading + " · nanoRSI";
  const functions = n===9 ? [8,9,10] : [n===10 ? 11 : n-1];
  const listing = key => functions.map(idx=>BOOK[key][idx]).join("\n\n\n");
  const exercise = n===1 ? t("从第一行开始","Getting started") : t("在练习目录跟做","In your lab folder");
  const hint = n===1 ? t("使用课程包里的 lab 目录，或下载下方练习包并解压。按讲义建立 my_rsi.py，此后十课都在同一个文件里完成。",
      "Extract the lab kit, open lab and follow the instructions below to create my_rsi.py. Keep all ten lessons in that file.")
    :t("在 lab 目录继续编辑 my_rsi.py。想从这里跳读？在一份新练习包中执行下面的命令，它只补齐前面的课，遇到已有作业会停止。",
       "Keep editing my_rsi.py inside lab. To start here in a fresh lab, run this command. It supplies only earlier solutions and refuses to overwrite your file.");
  page.innerHTML=`<article><div class="pager">
    <a href="${path("course")}">← ${t("全部课程","All lessons")}</a>
    <label><span class="meta">${t("第","Lesson")} ${number(n)} / 10</span>
    <select id="jump" aria-label="${t("跳到另一课","Jump to lesson")}">${chapters().map((_,i)=>`<option value="${i+1}" ${i+1===n?"selected":""}>${number(i+1)}  ${symbols[i]}</option>`).join("")}</select></label>
    </div>
    <h1>${inline(heading)}</h1><div class="intro">${article(intro.split("\n").slice(1).join("\n"))}</div>
    <div id="exercise" class="${n===9?"historic":"illustration"}"></div>
    <div class="reading">
    <div class="helpdesk"><h3>${exercise} · <code>${symbols[n-1]}</code></h3>
      <p>${n===1?hint:t("继续编辑 lab/my_rsi.py。检查会重跑本课和前面各课。","Continue editing lab/my_rsi.py. Checks include all earlier lessons.")}</p>
      <div class="fileline">${kit(t("下载练习包","Download lab"))}
      <a href="#assignment" data-local="assignment">${t("检查与参考解","Checks and solution")} ↓</a></div>
      ${n===1?"":`<details><summary>${t("第一次打开这门课？","Starting here?")}</summary><p>${hint}</p>${codeBox("python3 check.py "+n+" --jump","bash")}</details>`}
    </div>
    ${article(body)}
    <h2 id="assignment">${t("检查自己的实现","Check your implementation")}</h2>
    <p>${t("先用自己的代码通过检查，再换一份没见过的输入。看懂第一条失败提示后，回到对应的函数修改。","Use your own code first, then try a fresh input. The first failure names the function to revisit.")}</p>
    ${codeBox("python3 check.py "+n,"bash")}
    <details><summary>${t("核对起步函数和接口","Review the starter interface")}</summary>${codeBox(listing("starts"),"python")}</details>
    <details><summary>${t("独立作答后再看参考实现","Reveal the reference after trying")}</summary>${codeBox(listing("solutions"),"python")}
      <p>${t("也可以用这条命令单独验证参考解，保留自己的代码。","Verify the reference separately, without replacing your work.")}</p>
      ${codeBox("python3 check.py "+n+" --reference","bash")}</details>
    </div>
    <div class="turn"><a href="${n===1?path("home"):link(n-1)}">← ${n===1?t("首页","Home"):t("上一课","Previous")}</a>
    <a class="primary" href="${n===10?path("course"):link(n+1)}">${n===10?t("回到课程目录","Return to lessons"):t("下一课","Next lesson")+" · "+number(n+1)} →</a></div>
    </article>`;
  const root=document.querySelector("#exercise");
  document.querySelector("#jump").onchange=e=>{location.hash=link(+e.target.value)};
  if(n<=5) basics(n,english,root);
  else if(n===9) historyLab(english,root);
  else advanced(n,english,root);
}

function render() {
  const hash = decodeURIComponent(location.hash.slice(1));
  english = hash==="en"||hash.startsWith("en-");
  const route = hash.replace(/^en-?/,"") || "home";
  const match=/^lesson-(10|[1-9])$/.exec(route);
  lesson=match ? Number(match[1]) : 0;
  shell(route);
  if(lesson) renderLesson(lesson);
  else if (route==="course" || route==="tutorial") courseHome();
  else {
    const heading = t("让智能体从失败中改进自己", "An agent that edits its own harness");
    document.title = heading + " · nanoRSI";
    page.innerHTML = `<article class="project"><h1>${heading}</h1>${article(BOOK.project[t("zh","en")])}</article>`;
  }
  const destination = document.getElementById(route);
  if (destination && !lesson) destination.scrollIntoView();
  else window.scrollTo(0,0);
}

page.addEventListener("click",async e=>{
  const local=e.target.closest("[data-local]");
  if(local){
    e.preventDefault();
    document.getElementById(local.dataset.local).scrollIntoView();
    return;
  }
  const b=e.target.closest("button[data-copy]");
  if(!b) return;
  const code=b.closest(".snippet").querySelector("code");
  try{
    await navigator.clipboard.writeText(code.textContent);
    b.textContent=t("已复制","Copied");
  }catch{
    const range=document.createRange();
    range.selectNodeContents(code);
    const selection=window.getSelection();
    selection.removeAllRanges();
    selection.addRange(range);
    b.textContent=t("已选中，请手动复制","Selected. Copy manually");
  }
  setTimeout(()=>b.textContent=t("复制","Copy"),2200);
});
window.addEventListener("hashchange",render);
render();
