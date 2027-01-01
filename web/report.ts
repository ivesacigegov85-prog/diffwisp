/* The standalone report is intentionally dependency-free. Treat all payload strings as data. */
(() => {
  type Status = "new" | "existing" | "resolved" | "unverified";
  type Severity = "error" | "warning" | "info";
  type Tab = "findings" | "changes" | "score";
  type Language = "en" | "zh";
  type Side = "before" | "after" | "metric";
  type Metric = {before: number | null; after: number | null; delta: number | null;
    added?: string[] | null; removed?: string[] | null};
  type Finding = {
    rule: string; title: string; path: string; line: number; side: Side; category: string;
    severity: Severity; status: Status; confirmed: boolean; confidence: number; evidence: string; evidence_zh: string;
    fix: string; acceptance: string; deduction: number; previous_line: number | null;
  };
  type Line = {kind: "add" | "delete" | "context"; old: number | null; new: number | null; text: string};
  type Hunk = {old_start: number; new_start: number; lines: Line[]};
  type Change = {path: string; old_path: string | null; kind: string; additions: number; deletions: number;
    hunks: Hunk[]; language: string; skipped: string; truncated: boolean; diff_available: boolean; counts_available: boolean};
  type Dimension = {status: string; weight: number; earned: number | null;
    deductions: {rule: string; reason: string; reason_zh: string; capped: boolean; path: string; line: number; cost: number; confidence: number; deducted: number}[]};
  type Score = {total: number | null; assessed_weight: number; earned: number | null; categories: Record<string, Dimension>};
  type Report = {repository: string; mode: string; base: string; head: string; version: string;
    scores: {before: Score; after: Score; delta: number | null}; policy: Record<string, unknown>;
    changes: Change[]; findings: Finding[]; metrics: Record<string, Metric>; warnings: string[]};
  type Documents = {intro: string; tasks: string[]; markdown: string; summary: string};
  type Bundle = Documents & {report: Report; live: string; language: Language; sarif: object;
    zh: Documents & {labels: Record<string,string>; guidance: Record<string, [string,string,string]>}};

  const byId = (id: string) => document.getElementById(id)!;
  const bundle = JSON.parse(byId("payload").textContent!) as Bundle;
  const r = bundle.report;
  const state = {tab: "findings" as Tab, lang: bundle.language, dark: false, selected: 0, file: 0,
    status: r.findings.some(f => f.status === "new") ? "new" : "all", severity: "all", query: "", confirmed: false};
  const translations = bundle.zh.labels;
  const documents = () => state.lang === "zh" ? bundle.zh : bundle;
  const t = (en: string, zh: string) => state.lang === "zh" ? zh : en;
  const label = (s: string) => t(s.charAt(0).toUpperCase()+s.slice(1), translations[s] ?? s);
  const title = (f: Finding) => t(f.title, bundle.zh.guidance[f.rule]?.[0] ?? f.title);
  const escape = (s: unknown): string => String(s).replace(/[&<>"']/g, c =>
    ({"&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&#39;"}[c] || c))
    .replace(/[\u0000-\u0008\u000b-\u001f\u007f\u202a-\u202e\u2066-\u2069]/g, "�");
  const e = escape;
  const na = () => t("Unassessed", "未评估");
  const num = (n: number | null, suffix="") => n === null ? na() : e(n)+suffix;
  const signed = (n: number | null) => n === null ? "—" : (n>0?"+":"")+n;
  const ref = (s: string) => e(/^[a-f0-9]{40,64}$/.test(s) ? s.slice(0,9) : t(s,translations[s] ?? s));
  const counts = (s: string) => r.findings.filter(f => f.status === s || s === "all").length;
  const confirmed = r.findings.filter(f => f.status === "new" && f.confirmed);
  const iconPaths: Record<string,string> = {
    branch:"M6 4v11m0 0a3 3 0 1 0 0 6 3 3 0 0 0 0-6Zm0 0c7 0 12-2 12-7m0 0a3 3 0 1 0 0-6 3 3 0 0 0 0 6Z",
    book:"M5 20a2 2 0 0 1 0-4h14V3H5a2 2 0 0 0-2 2v13m2 2h14v-4M8 3v8l3-2 3 2V3",
    down:"m6 9 6 6 6-6", next:"m9 5 7 7-7 7", arrow:"M4 12h16m-6-6 6 6-6 6",
    lock:"M6 10h12a2 2 0 0 1 2 2v7a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2v-7a2 2 0 0 1 2-2Zm2 0V7a4 4 0 0 1 8 0v3m-4 4v3",
    globe:"M22 12A10 10 0 1 1 2 12a10 10 0 1 1 20 0ZM2 12h20M12 2Q4 12 12 22Q20 12 12 2Z",
    moon:"M20 15.5A9 9 0 0 1 8.5 4 9 9 0 1 0 20 15.5Z",
    sun:"M17 12a5 5 0 1 1-10 0 5 5 0 0 1 10 0ZM12 1v2m0 18v2M1 12h2m18 0h2M4 4l1.5 1.5m13 13L20 20M4 20l1.5-1.5m13-13L20 4",
    copy:"M9 8h10q2 0 2 2v9q0 2-2 2H9q-2 0-2-2v-9q0-2 2-2ZM16 5V4q0-2-2-2H5Q3 2 3 4v10q0 2 2 2",
    export:"M12 3v12m-5-5 5 5 5-5M4 15v4q0 2 2 2h12q2 0 2-2v-4",
    refresh:"M3 11a9 9 0 0 1 15-6l2 2m0-5v6h-6m7 5a9 9 0 0 1-15 6l-2-2m0 5v-6h6",
    search:"M17 10.5a6.5 6.5 0 1 1-13 0 6.5 6.5 0 1 1 13 0ZM15.5 15.5 21 21",
    filter:"M3 6h4m4 0h10M3 18h10m4 0h4M11 6a2 2 0 1 1-4 0 2 2 0 1 1 4 0ZM17 18a2 2 0 1 1-4 0 2 2 0 1 1 4 0Z",
    alert:"M21 12A9 9 0 1 1 3 12a9 9 0 1 1 18 0ZM12 7v6m0 3v.2",
    warning:"M10.3 4.5 2 18q-.8 2 1.6 2h16.8q2.4 0 1.6-2L13.7 4.5q-1.7-2.5-3.4 0ZM12 9v4m0 3v.2",
    info:"M21 12A9 9 0 1 1 3 12a9 9 0 1 1 18 0ZM12 11v5m0-8v.2",
    check:"m5 12 4 4L19 6", done:"M21 12A9 9 0 1 1 3 12a9 9 0 1 1 18 0ZM8 12l3 3 5-6",
    findings:"M8 5h13M8 12h13M8 19h13M3 5h.2M3 12h.2M3 19h.2",
    files:"M14 2H6Q4 2 4 4v16q0 2 2 2h12q2 0 2-2V8Zm0 0v6h6m-8 3v6m-3-3h6",
    score:"M4 20v-6m5 6V8m5 12v-9m5 9V4", code:"m7 7-5 5 5 5m10-10 5 5-5 5M14 3l-4 18",
    fix:"M15 4a5 5 0 0 0-6 6L3 16a3 3 0 0 0 5 5l6-6a6 6 0 0 0 7-7l-4 4-4-4 4-4Z",
    target:"M20 12a8 8 0 1 1-8-8m4 8a4 4 0 1 1-4-4m0 4 8-8m-4 0v4h4",
    close:"M5 5l14 14M19 5 5 19", minus:"M5 12h14", plus:"M5 12h14M12 5v14",
    trend:"M3 6l7 7 4-4 7 8m-6 0h6v-6", up:"M3 18l7-7 4 4 7-8m-6 0h6v6",
  };
  function icon(name: string, size=17): string {
    return `<svg class="icon" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="${iconPaths[name] ?? ""}" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
  }
  const brand = `<svg aria-hidden="true" width="33" height="33" viewBox="0 0 36 36"><path fill="#6555ef" d="M4 5h14a13 13 0 0 1 0 26H4l6-8h8a5 5 0 0 0 0-10h-8Z"/><path fill="#b3a8ff" d="m4 5 6 8h8l-6-8Z"/><path fill="#4739c9" d="m4 31 6-8h8l-6 8Z"/><path fill="#7866ff" d="m1 15 4 3-4 3h12l4-3-4-3Z"/></svg>`;
  const button = (action: string, content: string, cls="", attrs="") =>
    `<button type="button" class="${cls}" data-action="${action}" ${attrs}>${content}</button>`;
  const ctrl = (action: string, glyph: string, desc: string) =>
    button(action, icon(glyph,18), "icon-btn", `title="${e(desc)}" aria-label="${e(desc)}"`);

  function chrome() {
    document.documentElement.lang = state.lang;
    document.documentElement.classList.toggle("dark", state.dark);
    byId("header").innerHTML = `<div class="shell topbar">
      <div class="brand">${brand}Diffwisp</div><span class="divider"></span>
      <div class="repo">${icon("book")}<bdi>${e(r.repository)}</bdi></div>
      <div class="spacer"></div>
      <span class="local">${icon("lock",15)}${t("Local review","本地审查")}</span>
      <span class="divider small"></span>
      ${button("language", icon("globe")+t("中文","EN"),"quiet lang")}
      ${ctrl("theme",state.dark?"sun":"moon",t("Toggle color theme","切换明暗主题"))}
    </div>`;
    const exported = [["markdown", "Markdown", ".md"],["json","JSON",".json"],["sarif","SARIF 2.1.0",".sarif"],
      ["summary", t("PR summary","PR 摘要"),".md"],["prompt", t("Fix prompt","修复提示词"),".md"]];
    byId("hero").innerHTML = `<div class="title-block"><div class="title-row">
      <h1>${t("Change review","变更审查")}</h1>
      ${r.mode==="example"?`<span class="demo">${t("Sample","示例")}</span>`:""}
      ${r.mode.startsWith("PR #") ? `<span class="demo">${e(r.mode)}</span>`:""}</div>
      <div class="refs">${icon("branch",15)}<bdi title="${e(r.base)}">${ref(r.base)}</bdi>
      ${icon("arrow",16)}<bdi title="${e(r.head)}">${ref(r.head)}</bdi>
      <span class="muted">·</span><span>${r.changes.length} ${t(r.changes.length===1?"file":"files","个文件")}</span>
      <b class="good">+${r.changes.reduce((n,c)=>n+c.additions,0)}</b>
      <b class="bad">−${r.changes.reduce((n,c)=>n+c.deletions,0)}</b>
      ${r.changes.some(c=>!c.counts_available)?`<span class="muted">${t("partial","部分统计")}</span>`:""}</div></div>
      <div class="actions">${bundle.live?button("rescan",icon("refresh")+t("Rescan","重新扫描"),"btn"):""}
        <details id="export"><summary class="btn">${icon("export")}${t("Export","导出")}${icon("down",14)}</summary>
        <div class="menu">${bundle.live?`<a href="report.html" download>HTML <span>.html</span></a>`:""}
          ${exported.map(([k,name,ext])=>button("export",`${name}<span>${ext}</span>`,"",`data-kind="${k}"`)).join("")}
        </div></details>
        ${button("copy", icon("copy")+t("Copy fix prompt","复制修复提示词")+`<b>${confirmed.length}</b>`,
          "btn primary", (confirmed.length?"":"disabled ")+`title="${t("Only new confirmed observations","仅含新增且确认的问题")}"`)}
      </div>`;
    byId("notices").innerHTML = r.warnings.length ? `<details class="notices"><summary>${icon("info")}${t("Scope notes","评估范围说明")} (${r.warnings.length}) ${icon("down",14)}</summary>${r.warnings.map(w=>`<p>${e(w)}</p>`).join("")}</details>` : "";
    byId("foot").innerHTML = `<span>Diffwisp v${e(r.version)} · ${t("Local analysis","本地分析")}</span><span>${r.mode==="example" ? t("Synthetic example · Illustrative coverage","示例代码与模拟覆盖率") : t("Review evidence before making changes.","修改前请核对判断依据。")}</span>`;
  }

  function overview() {
    const {after, before, delta} = r.scores;
    const n = after.total;
    const meter = `<div class="meter"><svg viewBox="0 0 112 112" aria-hidden="true">
      <circle cx="56" cy="56" r="48" class="track" pathLength="100"/>
      <circle cx="56" cy="56" r="48" class="progress" pathLength="100" stroke-dasharray="${n||0} 100"/>
      </svg><strong>${n ?? "—"}</strong><span>/ 100</span></div>`;
    const metrics = [["complexity",t("Complexity","复杂度")],["coverage",t("Line coverage","行覆盖率")],
      ["dependencies",t("Dependencies","依赖数")]];
    const metricRows = metrics.map(([key,name])=>{
      const m = r.metrics[key];
      const suffix = key==="coverage"?"%":"";
      const color = key==="coverage" && m.delta ? (m.delta<0?"bad":"good") : "";
      return `<div class="metric"><span>${name}</span>${m.before===null&&m.after===null?
        `<span class="na">${na()}</span>`:`<s>${m.before===null?"—":num(m.before,suffix)}</s>${icon("arrow",14)}
        <strong class="${color}">${m.after===null?"—":num(m.after,suffix)}</strong>`}</div>`;
    }).join("");
    const statusBar = (s: Severity) => r.findings.filter(f=>f.status==="new" && f.severity===s).length;
    const severities: Severity[] = ["error","warning","info"];
    byId("overview").innerHTML = `<div class="summary">
      <div class="scorebox">${meter}<div><div class="subtitle">${t("Quality score","质量评分")}</div>
        <div class="compare">${delta===null ? `<span>${n===null?na():after.assessed_weight+t("/100 assessed","/100 已评估")}</span>` :
          `<b class="chip ${delta<0?"negative":delta>0?"positive":""}">${icon(delta<0?"trend":delta>0?"up":"minus",15)}${signed(delta)}</b>
          <span>${t("from ","原为 ")}${num(before.total)}</span>`}</div>
        ${button("score",t("View breakdown","查看扣分明细")+icon("next",13),"link")}
      </div></div>
      <div class="issuesbox"><div class="stat-head"><span>${counts("new")} ${t(counts("new")===1?"new finding":"new findings","个新增问题")}</span>
        ${button("resolved",icon("done",15)+counts("resolved")+" "+t("resolved","已解决"),"resolved")}</div>
        <div class="bar">${severities.map(s=>statusBar(s)?`<i class="${s}" style="flex:${statusBar(s)}"></i>`:"").join("")}</div>
        <div class="legend">${severities.map(s=>button("filter",`<i class="${s}"></i><b>${statusBar(s)}</b> ${label(s)}${t(statusBar(s)!==1&&s!=="info"?"s":"","")}`,"",`data-severity="${s}"`)).join("")}</div>
      </div>
      <div class="metricsbox">${metricRows}</div>
    </div>`;
  }

  function tabs() {
    const sections = [["findings",t("Findings","问题"),counts("all")],["changes",t("Changes","代码变更"),r.changes.length],
      ["score",t("Scorecard","评分明细"),null]] as const;
    byId("tabs").innerHTML = sections.map(([id,name,count]) => button("tab", icon(id==="changes"?"files":id)+name+
      (count===null?"":`<b>${count}</b>`), id===state.tab?"active":"",
      `aria-pressed="${id===state.tab}" data-tab="${id}"`)).join("");
  }

  function choices(items: string[], current: string, id: string, all: string) {
    return `<label class="select">${id==="severity"?icon("filter",15):""}<select id="${id}" aria-label="${all}">${
      items.map(x=>`<option value="${x}" ${x===current?"selected":""}>${x==="all"?all:label(x)}${id==="status"?" ("+counts(x)+")":""}</option>`).join("")
    }</select>${icon("down",14)}</label>`;
  }

  function controls() {
    const placeholder=t("Search files, rules, evidence…","搜索文件、规则和证据…");
    return `<div class="filters"><label class="search">${icon("search",16)}
      <input id="query" type="search" aria-label="${placeholder}" placeholder="${placeholder}" value="${e(state.query)}"><kbd>/</kbd></label>
      ${choices(["all","new","existing","resolved","unverified"],state.status,"status",t("All statuses","所有状态"))}
      ${choices(["all","error","warning","info"],state.severity,"severity",t("All severities","所有等级"))}
      <label class="checkbox"><input id="confirmed" type="checkbox" ${state.confirmed?"checked":""}>${t("Confirmed only","仅已确认")}</label>
      <span class="spacer"></span><span id="matches"></span></div>`;
  }

  const matched = () => r.findings.map((f,i)=>({f,i})).filter(({f})=>
    (state.status==="all" || f.status===state.status) && (state.severity==="all" || f.severity===state.severity) &&
    (!state.confirmed || f.confirmed) && [title(f),f.title,f.path,f.rule,f.evidence,f.evidence_zh,label(f.category),f.category]
      .join(" ").toLowerCase().includes(state.query.trim().toLowerCase()));
  const severity = (f: Finding) => f.status==="resolved"?"done":f.severity==="error"?"alert":f.severity;
  const loc = (f: Finding) => f.side==="metric" ? t("Coverage reports","覆盖率报告") :
    e(f.path)+":"+f.line+(f.side==="before" ? t(" · before"," · 修改前"):"");
  const certainty = (f: Finding) => f.confirmed ? t("Confirmed","已确认") :
    Math.round(f.confidence*100)+"% "+t("confidence","置信度");
  const empty = (heading: string, explanation: string, action="") =>
    `<div class="empty">${icon("info",24)}<strong>${heading}</strong><span>${explanation}</span>${action}</div>`;

  function findingList() {
    const entries = matched();
    byId("matches").textContent = `${entries.length} ${t("of","/")} ${r.findings.length} ${t("findings","个问题")}`;
    if (!entries.some(x=>x.i===state.selected)) state.selected = entries[0]?.i ?? -1;
    const container = byId("panels");
    if (!entries.length) {
      container.innerHTML = r.findings.length ? empty(t("No matching findings","没有匹配的问题"),
        t("Try a different status, severity or search term.","请调整状态、严重程度或关键词。"),
        button("reset",t("Clear filters","清除筛选"),"btn")) :
        empty(r.changes.length?t("No findings in the assessed scope","已评估范围内没有发现问题"):t("No changes","没有变更"),
          t("Check the reviewed scope and any unassessed dimensions.","请同时查阅检查范围和未评估的维度。"),
          button("score",t("View scorecard","查看评分明细"),"btn"));
      return;
    }
    container.innerHTML = `<div class="list card" id="list">${entries.map(({f,i})=>{
      const isActive = i===state.selected;
      return button("select",`<span class="symbol ${f.status==="resolved"?"green":f.severity}">${icon(severity(f),19)}</span>
        <span class="row-text"><strong>${e(title(f))}</strong><span class="row-path">${loc(f)}</span>
        <span class="row-meta"><span class="rule">${e(f.rule)}</span><span>·</span>
        <span class="${f.confirmed?"cert":""}">${f.confirmed?icon("check",13):""}${certainty(f)}</span>
        ${state.status==="all"?`<span>·</span>${label(f.status)}`:""}</span></span>${icon("next",15)}`,
        "finding"+(isActive?" selected":""),`data-id="${i}" aria-pressed="${isActive}"`);
    }).join("")}</div><article class="card" id="detail"></article>`;
    detail();
  }

  function lineRow(row: Line, active=false) {
    const sign = row.kind==="add"?"+":row.kind==="delete"?"−":" ";
    return `<div class="code-row ${row.kind}${active?" focus":""}"><s>${row.old??""}</s><s>${row.new??""}</s><i>${sign}</i><code>${e(row.text) || " "}</code></div>`;
  }
  function lineStats(c: Change) {
    if (!c.counts_available) return `<span class="muted">—</span>`;
    return `<b class="good">+${c.additions}</b><b class="bad">−${c.deletions}</b>`;
  }
  function fileHeader(c: Change, link: boolean) {
    return `<div class="file-head">${icon("code",16)}<bdi>${e(c.path)}</bdi><span class="spacer"></span>
      ${link ? button("open-file",t("Full diff","全部差异")+icon("next",13),"link",`data-id="${r.changes.indexOf(c)}"`) :
      lineStats(c)}</div>`;
  }
  function snippet(f: Finding) {
    const c = r.changes.find(change=>(f.side==="before"?change.old_path:change.path)===f.path);
    if (!c || !c.diff_available) return "";
    const field = f.side==="before" ? "old" : "new";
    for (const hunk of c.hunks) {
      const index = hunk.lines.findIndex(row=>row[field]===f.line);
      if (index===-1) continue;
      return `<div class="code-box">${fileHeader(c,true)}<div class="code-scroll"><div class="code-wrap">${
        hunk.lines.slice(Math.max(0,index-3), index+4).map(row=>lineRow(row,row[field]===f.line)).join("")
      }</div></div></div>`;
    }
    return "";
  }

  function detail() {
    const f = r.findings[state.selected];
    if (!f) return;
    const path = loc(f);
    byId("detail").innerHTML = `<div class="detail-top">
      <span class="badge ${f.severity}">${icon(f.severity==="error"?"alert":f.severity,14)} ${label(f.severity)}</span>
      <span class="rule">${e(f.rule)}</span> <span class="dim">${e(label(f.category))}</span>
      <span class="spacer"></span><span class="loss">−${f.deduction} ${t("pts","分")}</span></div>
      <h2>${e(title(f))}</h2>
      <div class="path">${icon("files",15)}<bdi>${path}</bdi>
        ${ctrl("copy-path","copy",t("Copy location","复制文件位置"))}</div>
      <p class="evidence">${e(t(f.evidence, f.evidence_zh || f.evidence))}</p>
      ${snippet(f)}
      <div class="advice"><h3>${icon("fix")}${t("Suggested change","修复建议")}</h3><p>${e(t(f.fix, bundle.zh.guidance[f.rule]?.[1] ?? f.fix))}</p></div>
      <div class="advice"><h3>${icon("target")}${t("Acceptance criteria","验收条件")}</h3><p>${e(t(f.acceptance, bundle.zh.guidance[f.rule]?.[2] ?? f.acceptance))}</p></div>
      <div class="detail-foot">${f.confirmed && f.status==="new" ?
        button("copy-one",icon("copy",15)+t("Copy this prompt","复制此条提示词"),"btn small-btn") :
        `<span>${icon("info",15)}${f.status!=="new"?t("Only new observations enter fix prompts.","提示词仅包含新增问题。"):t("Verify this signal before acting.","此项需人工复核，未加入提示词。")}</span>`}
        <span class="spacer"></span>${button("prev", "↑", "step",`aria-label="${t("Previous","上一项")}"`)}${button("next", "↓", "step",`aria-label="${t("Next","下一项")}"`)}
      </div>`;
  }

  function changes() {
    if (!r.changes.length) return empty(t("No file changes","没有文件变更"), t("The two views match.","两个快照一致。"));
    const c=r.changes[state.file];
    const heading = c.kind==="renamed" ? `<p>${e(c.old_path)} → ${e(c.path)}</p>` : "";
    const source = c.hunks.map(h=>`<div class="hunk">@@ −${h.old_start} +${h.new_start} @@</div>${
      h.lines.map(line=>lineRow(line)).join("")}`).join("");
    const note = !c.diff_available && !c.skipped ? t("Source preview unavailable","源码预览不可用") :
                 !source && !c.skipped ? t("No textual changes","没有文本变化") : "";
    return `<div class="panels diff-layout"><div class="card list">${r.changes.map((ch,i)=>
      button("open-file",`${icon("files")}<span class="row-text"><strong>${e(ch.path)}</strong>
        <span class="row-meta">${label(ch.kind)} · ${e(ch.language)}
        ${ch.skipped?icon("info",14):""}</span></span>${lineStats(ch)}`,
        "file"+(state.file===i?" selected":""), `data-id="${i}" aria-pressed="${state.file===i}"`)).join("")}
      </div><div class="card full-file">${fileHeader(c,false)}${heading}
      ${c.skipped||note?`<p>${e(c.skipped||note)}</p>`:""}
      <div class="code-scroll"><div class="code-wrap">${source}</div></div>
      ${c.truncated?`<p>${t("Preview limited. Inspect the complete file in Git.","预览已截断，请在 Git 中查看完整文件。")}</p>`:""}
      </div></div>`;
  }

  function scorecard() {
    const {before:a,after:b} = r.scores;
    const fmt = (d: Dimension) => d.status==="disabled"?label("disabled"):num(d.earned);
    const breakdown = (d: Dimension, side: string) => `<div><h4>${side}</h4>${d.deductions.map(item=>
      `<p><b>${e(item.rule)} · −${item.deducted}</b> (${item.cost} × ${Math.round(item.confidence*100)}%${item.capped?t(", capped","，已封顶"):""})<br>
        ${e(item.path)}:${item.line} · ${e(t(item.reason,item.reason_zh || item.reason))}</p>`).join("")||
        `<p>${d.earned===null?fmt(d):t("No deductions","没有扣分")}</p>`}</div>`;
    const old=t("Before","修改前"), now=t("After","修改后");
    return `<section class="card scorecard"><h2>${t("How the score changed","分数如何变化")}</h2>
      <p>${t("Points lost = rule cost × confidence, capped at the remaining dimension weight. The score is earned points divided by assessed weight, scaled to 100. Expand any dimension to audit its deductions.",
      "每条扣分等于规则分值乘以置信度，最多扣完该维度的剩余分值。总分为所得分数除以已评估权重再乘以 100。展开维度可核对每一笔扣分。")}</p>
      <div class="srow heading"><span>${t("Dimension","维度")}</span><span>${t("Weight","权重")}</span><span>${old}</span><span>${now}</span></div>
      ${Object.entries(b.categories).map(([key,d])=>{
        const prev=a.categories[key];
        return `<details><summary class="srow"><b>${icon("next",14)}${e(label(key))}</b><span>${d.weight}</span>
          <span>${fmt(prev)}</span><b>${fmt(d)}</b></summary>
          <div class="deductions">${breakdown(prev,old)}${breakdown(d,now)}</div></details>`;
      }).join("")}
      <div class="srow total"><b>${t("Earned / assessed","实得分 / 已评估权重")}</b><span></span>
        <b>${num(a.earned)} / ${a.assessed_weight}</b><b>${num(b.earned)} / ${b.assessed_weight}</b></div>
      <div class="srow total"><b>${t("Normalized score","百分制得分")}</b><span>100</span>
        <b>${num(a.total)}</b><b>${num(b.total)}</b></div>
      <h2>${t("Measurements","测量结果")}</h2>
      <p>${t("Complexity and test counts refer to changed files. Dependencies cover scanned manifests. Line coverage comes from supplied reports. Performance signals are structural checks, not runtime measurements.",
      "复杂度和测试数覆盖变更文件。依赖数来自已扫描的清单，行覆盖率来自提供的报告。性能维度只检查代码结构，未测量运行速度。")}</p>
      <div class="srow heading"><span>${t("Metric","指标")}</span><span>${t("Change","变化")}</span><span>${old}</span><span>${now}</span></div>
      ${Object.entries(r.metrics).map(([key,m])=>{
        const names: Record<string,string> = {coverage:t("Line coverage","行覆盖率"), tests:t("Test cases","测试用例"),
          complexity:t("Complexity","复杂度"),dependencies:t("Dependencies","依赖项")};
        const suffix=key==="coverage"?"%":"";
        return `<div class="srow"><b>${names[key]}</b><span>${signed(m.delta)}${suffix&&m.delta!==null?t(" pp"," 个百分点"):""}</span><span>${num(m.before,suffix)}</span><b>${num(m.after,suffix)}</b></div>
          ${m.added?.length?`<p class="good">+ ${e(m.added.join(", "))}</p>`:""}
          ${m.removed?.length?`<p class="bad">− ${e(m.removed.join(", "))}</p>`:""}`;
      }).join("")}
      <details class="policy"><summary>${icon("next",14)}${t("Effective settings","生效配置")}</summary><pre>${e(JSON.stringify(r.policy,null,2))}</pre></details>
    </section>`;
  }

  function body() {
    tabs();
    byId("content").innerHTML = state.tab==="findings" ?
      controls()+`<div id="panels" class="panels"></div>` : state.tab==="changes"?changes():scorecard();
    if(state.tab==="findings") findingList();
  }
  function render() { chrome(); overview(); body(); }

  function choose(index: number, focus=false) {
    const next = document.querySelector<HTMLButtonElement>(`.finding[data-id="${index}"]`);
    if(!next) return;
    state.selected=index;
    for(const row of document.querySelectorAll(".finding")) {
      row.classList.toggle("selected",row===next);
      row.setAttribute("aria-pressed",String(row===next));
    }
    detail();
    if(focus) {
      next.focus({preventScroll:true});
      next.scrollIntoView({block:"nearest"});
    } else if(matchMedia("(max-width: 850px)").matches) {
      byId("detail").scrollIntoView({block:"start"});
    }
  }

  function move(inc: number) {
    const entries = matched();
    if(!entries.length) return;
    const i=entries.findIndex(x=>x.i===state.selected);
    choose(entries[(i+inc+entries.length)%entries.length].i,true);
  }
  function reset() {
    Object.assign(state,{status:"all",severity:"all",query:"",confirmed:false,tab:"findings"});
  }
  const tasks = () => r.findings.flatMap((f,i)=> f.status==="new" && f.confirmed ? [documents().tasks[i]]:[]);
  const promptFor = (items: string[]) => items.length ?
    [documents().intro,...items].join("\n\n")+"\n": t("No newly confirmed observations.","没有已确认的新增问题。");
  let toasting: number|undefined;
  async function copy(content: string) {
    try {
      await navigator.clipboard.writeText(content);
      window.clearTimeout(toasting);
      const toast=byId("toast");
      toast.innerHTML = icon("done")+t("Copied to clipboard","已复制到剪贴板");
      toast.classList.add("show");
      toasting=window.setTimeout(()=>toast.classList.remove("show"),2400);
    } catch {
      const dialog=byId("manual") as HTMLDialogElement;
      dialog.innerHTML = `<h3>${t("Select and copy","请选择并复制")}</h3>
        <textarea readonly aria-label="${t("Text to copy","待复制内容")}"></textarea>
        ${button("close",t("Close","关闭"),"btn")}`;
      const area=dialog.querySelector("textarea")!;
      area.value=content;
      dialog.showModal();
      area.select();
    }
  }

  function download(key: string) {
    const files: Record<string,[string,string]> = {
      summary:["summary.md",documents().summary], markdown:["report.md",documents().markdown],
      sarif:["report.sarif",JSON.stringify(bundle.sarif,null,2)+"\n"],
      json:["report.json",JSON.stringify(r,null,2)+"\n"], prompt:["fix-prompt.md",promptFor(tasks())]
    };
    const [filename,content]=files[key];
    const url=URL.createObjectURL(new Blob([content],{type:"text/plain;charset=utf-8"}));
    const a=document.createElement("a");
    a.href=url;
    a.download=filename;
    a.click();
    setTimeout(()=>URL.revokeObjectURL(url),5000);
  }

  document.addEventListener("input",event=>{
    const el=event.target as HTMLInputElement;
    if(el.id==="query") { state.query=el.value; findingList(); }
  });
  document.addEventListener("change",event=>{
    const el=event.target as HTMLInputElement;
    if(el.id==="status" || el.id==="severity") state[el.id]=el.value;
    else if(el.id==="confirmed") state.confirmed=el.checked;
    else return;
    findingList();
  });
  document.addEventListener("keydown",event=>{
    if(event.key==="Escape") byId("export").removeAttribute("open");
    if(event.altKey || event.metaKey || event.ctrlKey || state.tab!=="findings" ||
      /INPUT|TEXTAREA|SELECT/.test((event.target as HTMLElement).tagName) ||
      (byId("manual") as HTMLDialogElement).open) return;
    if(event.key==="/") { event.preventDefault(); byId("query").focus(); }
    if(event.key==="j" || event.key==="k") move(event.key==="j"?1:-1);
  });
  function copyLocation() {
    const f = r.findings[state.selected];
    void copy(f.side === "metric" ? "coverage" : f.path + ":" + f.line);
  }

  const actions: Record<string, (data: DOMStringMap) => void> = {
    language: () => { state.lang = state.lang === "en" ? "zh" : "en"; render(); },
    theme: () => { state.dark = !state.dark; chrome(); },
    export: ({kind}) => download(kind!),
    rescan: () => location.reload(),
    copy: () => void copy(promptFor(tasks())),
    "copy-one": () => void copy(promptFor([documents().tasks[state.selected]])),
    "copy-path": copyLocation,
    close: () => (byId("manual") as HTMLDialogElement).close(),
    tab: ({tab}) => { state.tab = tab as Tab; body(); },
    select: ({id}) => choose(Number(id)),
    prev: () => move(-1),
    next: () => move(1),
    "open-file": ({id}) => { state.tab = "changes"; state.file = Number(id); body(); },
    filter: ({severity}) => { reset(); state.severity = severity!; state.status = "new"; body(); },
    reset: () => { reset(); body(); },
    resolved: () => { reset(); state.status = "resolved"; body(); },
    score: () => { state.tab = "score"; body(); }
  };

  document.addEventListener("click", event => {
    const target = event.target as HTMLElement;
    if (!target.closest("#export") || target.closest("[data-kind]")) byId("export").removeAttribute("open");
    const button = target.closest<HTMLElement>("[data-action]");
    if (!button) return;
    const action = button.dataset.action!;
    if (Object.prototype.hasOwnProperty.call(actions, action)) actions[action](button.dataset);
  });
  render();
})();
