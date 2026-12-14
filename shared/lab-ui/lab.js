/* Shared lab UI for the Tutorials Dojo Claude labs.
 *
 *   import { createLab, typeBlock, typeCmd, copyCmd, link } from "../shared/lab-ui/lab.js";
 *   createLab({ id, title, tasks: [...], start, setup, ... });      // see LABS.md section 3
 *
 * The page supplies data (tasks, starter file, Python checks, scenarios). This file owns the look and all behaviour:
 * task flow, typing guidance, editor, terminal, Requests tab, saved progress, tour, finish screen.
 */
import { createEditor } from "./editor.js";
import { createTerminal } from "./terminal.js";
import * as bootMod from "../pyodide-boot.js";

const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
export const esc = s => String(s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const sleep = ms => new Promise(r => setTimeout(r, ms));
const REDUCED = matchMedia("(prefers-reduced-motion: reduce)").matches;
const MAC = /Mac|iPhone|iPad/.test(navigator.platform || "");
const MOD = MAC ? "Cmd" : "Ctrl";
const ic = (n, cls = "") => `<svg class="i ${cls}" aria-hidden="true"><use href="#i-${n}"/></svg>`;
const SPRITE = `<svg width="0" height="0" style="position:absolute" aria-hidden="true" focusable="false">
<symbol id="i-check" viewBox="0 0 24 24"><path d="M20 6 9 17l-5-5"/></symbol>
<symbol id="i-circle-check" viewBox="0 0 24 24"><circle cx="12" cy="12" r="10"/><path d="m9 12 2 2 4-4"/></symbol>
<symbol id="i-circle-alert" viewBox="0 0 24 24"><circle cx="12" cy="12" r="10"/><line x1="12" x2="12" y1="8" y2="12"/><line x1="12" x2="12.01" y1="16" y2="16"/></symbol>
<symbol id="i-info" viewBox="0 0 24 24"><circle cx="12" cy="12" r="10"/><path d="M12 16v-4"/><path d="M12 8h.01"/></symbol>
<symbol id="i-reset" viewBox="0 0 24 24"><path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/><path d="M3 3v5h5"/></symbol>
<symbol id="i-bulb" viewBox="0 0 24 24"><path d="M15 14c.2-1 .7-1.7 1.5-2.5 1-.9 1.5-2.2 1.5-3.5A6 6 0 0 0 6 8c0 1 .2 2.2 1.5 3.5.7.7 1.3 1.5 1.5 2.5"/><path d="M9 18h6"/><path d="M10 22h4"/></symbol>
<symbol id="i-eye" viewBox="0 0 24 24"><path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7-10-7-10-7Z"/><circle cx="12" cy="12" r="3"/></symbol>
<symbol id="i-code" viewBox="0 0 24 24"><polyline points="16 18 22 12 16 6"/><polyline points="8 6 2 12 8 18"/></symbol>
<symbol id="i-left" viewBox="0 0 24 24"><path d="m15 18-6-6 6-6"/></symbol>
<symbol id="i-right" viewBox="0 0 24 24"><path d="m9 18 6-6-6-6"/></symbol>
<symbol id="i-down" viewBox="0 0 24 24"><path d="m6 9 6 6 6-6"/></symbol>
<symbol id="i-x" viewBox="0 0 24 24"><path d="M18 6 6 18"/><path d="m6 6 12 12"/></symbol>
<symbol id="i-term" viewBox="0 0 24 24"><polyline points="4 17 10 11 4 5"/><line x1="12" x2="20" y1="19" y2="19"/></symbol>
<symbol id="i-copy" viewBox="0 0 24 24"><rect width="14" height="14" x="8" y="8" rx="2" ry="2"/><path d="M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2"/></symbol>
<symbol id="i-download" viewBox="0 0 24 24"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" x2="12" y1="15" y2="3"/></symbol>
<symbol id="i-ext" viewBox="0 0 24 24"><path d="M15 3h6v6"/><path d="M10 14 21 3"/><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/></symbol>
<symbol id="i-clock" viewBox="0 0 24 24"><circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/></symbol>
<symbol id="i-power" viewBox="0 0 24 24"><path d="M12 2v10"/><path d="M18.4 6.6a9 9 0 1 1-12.77.04"/></symbol>
<symbol id="i-file" viewBox="0 0 24 24"><path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z"/><path d="M14 2v4a2 2 0 0 0 2 2h4"/></symbol>
<symbol id="i-doc" viewBox="0 0 24 24"><path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z"/><path d="M14 2v4a2 2 0 0 0 2 2h4"/><path d="M8 13h8M8 17h5"/></symbol>
<symbol id="i-circle" viewBox="0 0 24 24"><circle cx="12" cy="12" r="10"/></symbol>
<symbol id="i-list" viewBox="0 0 24 24"><path d="M10 6h11M10 12h11M10 18h11"/><path d="m3 6 1.5 1.5L7 5M3 12l1.5 1.5L7 11"/><path d="M4 18h.01"/></symbol>
<symbol id="i-lock" viewBox="0 0 24 24"><rect width="18" height="11" x="3" y="11" rx="2" ry="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/></symbol>
<symbol id="i-trash" viewBox="0 0 24 24"><path d="M3 6h18"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6"/><path d="M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/></symbol>
<symbol id="i-flag" viewBox="0 0 24 24"><path d="M4 22V4"/><path d="M4 4h13l-2.5 4.5L17 13H4"/></symbol>
<symbol id="i-keyboard" viewBox="0 0 24 24"><rect width="20" height="14" x="2" y="5" rx="2"/><path d="M6 9h.01M10 9h.01M14 9h.01M18 9h.01M7 15h10"/></symbol>
<symbol id="i-swap" viewBox="0 0 24 24"><path d="M4 8h14"/><path d="m14 4 4 4-4 4"/><path d="M20 16H6"/><path d="m10 12-4 4 4 4"/></symbol>
</svg>`;

/* ======================= helpers for lab pages ======================= */
export const link = (href, label) => `<a href="${href}" target="_blank" rel="noopener">${label}${ic("ext", "link-out")}</a>`;
const KW = new Set("and as assert async await break case class continue def del elif else except finally for from global if import in is lambda match nonlocal not or pass raise return try while with yield".split(" "));
const CONSTS = new Set(["None", "True", "False"]);
function hlPy(line) {
  let out = "", prevKw = "";
  const re = /(#.*$)|("""[\s\S]*?"""|'''[\s\S]*?'''|[fFrRbB]?"(?:\\.|[^"\\])*"|[fFrRbB]?'(?:\\.|[^'\\])*')|(\b\d+(?:\.\d+)?\b)|([A-Za-z_]\w*)|([\s\S])/g;
  for (const m of line.matchAll(re)) {
    if (m[1]) out += `<span class="tc">${esc(m[1])}</span>`;
    else if (m[2]) out += `<span class="ts">${esc(m[2])}</span>`;
    else if (m[3]) out += `<span class="tn">${m[3]}</span>`;
    else if (m[4]) {
      const w = m[4], rest = line.slice(m.index + w.length);
      if (KW.has(w) || CONSTS.has(w)) { out += `<span class="tk">${w}</span>`; prevKw = w; continue; }
      out += (prevKw === "def" || prevKw === "class" || /^\(/.test(rest)) ? `<span class="tf">${w}</span>` : esc(w);
    } else out += esc(m[5]);
    if (!(m[5] && /\s/.test(m[5]))) prevKw = "";
  }
  return out;
}
const norm = s => s.trim();
const isOpt = s => !s.trim() || /^\s*#/.test(s);

/** Reference code the learner types. Lines are checked off in the page as they appear in the editor. */
export function typeBlock(code, o = {}) {
  const lines = code.replace(/^\n+|\s+$/g, "").split("\n");
  const req = lines.filter(l => !isOpt(l)).length;
  const file = o.file || "main.py";
  return `<div class="typeblock" data-total="${req}" data-goto="${o.goto === false ? "0" : "1"}" data-code="${esc(lines.join("\n"))}">
  <div class="tb-head"><span class="lbl">${ic("keyboard")}Type this in <code>${esc(file)}</code></span><span class="sp"></span><button class="tb-ib" type="button" data-act="tbcopy" aria-label="Copy this code" aria-expanded="false" title="Copy this code">${ic("copy")}</button>${o.goto === false ? "" : `<button class="tb-ib" type="button" data-act="goto" aria-label="Go to the TODO line" title="Go to the TODO line">${ic("flag")}</button>`}</div>
  <div class="tb-ask" role="group" aria-label="Copy the code?" hidden><p><strong>Typing it is what makes it stick.</strong> Are you sure you want to copy it? Paste turns on for this task.</p><div class="tb-ask-b"><button class="btn btn-secondary btn-sm" type="button" data-act="tbkeep">Keep typing</button><button class="btn btn-primary btn-sm" type="button" data-act="tbyes">${ic("copy")}Yes, copy it</button></div></div>
  <div class="tb-meter"><i></i></div>
  <pre class="tb-body" aria-label="Code to type, ${req} lines">${lines.map(l => `<div class="tl" data-st="todo" data-opt="${isOpt(l)}" data-norm="${esc(norm(l))}"><span class="mk">${ic("check")}<span class="sr-only"></span></span><span class="tx">${l ? hlPy(l) : " "}</span></div>`).join("")}</pre>
  <div class="tb-foot">${ic("circle-check")}All lines typed</div>
</div>`;
}
/** A command the learner types in the lab terminal. */
export const typeCmd = c => `<div class="tcmd" data-cmd="${esc(c)}"><span class="ps" aria-hidden="true">$</span><code>${esc(c)}</code><span class="ran">${ic("check")}You ran it</span></div>`;
/** A command for the learner's own machine. Copy is fine here. */
export const copyCmd = c => `<div class="cmd"><code>${esc(c)}</code><button class="btn btn-ghost btn-sm copy" type="button" data-copy="${esc(c)}" aria-label="Copy: ${esc(c)}">${ic("copy")}<span>Copy</span></button></div>`;

const fmt = s => esc(s).replace(/\{\{([\s\S]*?)\}\}/g, (_, c) => `<code>${c}</code>`);
const pad = n => String(n).padStart(2, "0");
const clock = ms => { const s = Math.floor(ms / 1000); return `${pad(Math.floor(s / 3600))}:${pad(Math.floor(s / 60) % 60)}:${pad(s % 60)}`; };

/* The Claude Labs mark, in the family's three blues: a console window in front of a second one. The gap takes the paper colour. */
export const LAB_MARK = `<svg class="lab-mark" viewBox="0 0 64 64" aria-hidden="true"><rect x="22" y="7" width="35" height="29" rx="7" fill="#74b9ff"/><rect x="7" y="21" width="42" height="36" rx="8" fill="#0984e3" stroke="var(--bg)" stroke-width="3"/><path d="M18 33l7 6-7 6" fill="none" stroke="#fff" stroke-width="4.5" stroke-linecap="round" stroke-linejoin="round"/><path d="M30 46h9" stroke="#fff" stroke-width="4.5" stroke-linecap="round"/></svg>`;
/* Lab numbers, in the order of the landing page (exam weight within the first four, then the newer labs) */
const LAB_ORDER = ["messages-api", "agent-loop", "structured-output", "mcp-server", "model-cost", "eval-debugging", "security-guardrails"];

/* ======================= the lab ======================= */
export function createLab(cfg) {
  const tasks = cfg.tasks, TOTAL = tasks.length, MAIN = cfg.mainFile || "main.py";
  const LAB_NO = LAB_ORDER.indexOf(cfg.id) + 1 || 0;
  const KEY = `tdlab:${cfg.id}:v2`, TOUR_KEY = "tdlab:tour:v1";   /* v2: the PRIMM task lists. Old v1 progress no longer matches the tasks or files, so it is dropped */
  try { localStorage.removeItem(`tdlab:${cfg.id}:v1`); } catch (e) { /* ignore */ }
  const base = new URL(cfg.rootPath || "../", location.href);          // the repo root, for the logo
  const logo = new URL("shared/brand/td-logo-blue.png", base).href;
  const sideFiles = cfg.files || {};                                   // name -> {url}, read-only
  const fileNames = [MAIN, ...Object.keys(sideFiles), "README.md"];
  document.title = `${cfg.title} | Tutorials Dojo`;
  for (const [rel, file, extra] of [["icon", "favicon-32.png", { type: "image/png", sizes: "32x32" }], ["apple-touch-icon", "apple-touch-icon.png", {}]]) {   // so no page asks for /favicon.ico and gets a 404
    if (!document.head.querySelector(`link[rel="${rel}"]`)) { const l = document.createElement("link"); l.rel = rel; l.href = new URL("shared/brand/" + file, base).href; Object.assign(l, extra); document.head.appendChild(l); }
  }
  for (const href of ["tokens.css", "lab.css"]) if (!document.head.querySelector(`link[href$="${href}"]`)) { const l = document.createElement("link"); l.rel = "stylesheet"; l.href = new URL("./" + href, import.meta.url).href; document.head.appendChild(l); }

  /* ---------- saved progress ---------- */
  let saved = null;
  try { saved = JSON.parse(localStorage.getItem(KEY) || "null"); } catch (e) { saved = null; }
  const state = {
    current: Math.min(Math.max(saved?.current || 1, 1), TOTAL), passed: new Set(saved?.passed || []), answers: saved?.answers || {}, msgs: saved?.msgs || {},
    hint: new Set(saved?.hint || []), pred: saved?.pred || {}, reqs: saved?.reqs || {}, quiz: saved?.quiz || {}, elapsedBase: saved?.elapsed || 0, runStart: Date.now(), timerOn: true,
    ready: false, checking: false, finished: false, view: "task", res: null, err: null, boot: { percent: 0, text: "Starting" }, sol: false, autoClose: !!saved?.autoClose
  };
  let mainText = saved?.files?.[MAIN] ?? cfg.start;
  const sideText = {}; let rt = null, saveT = 0, ranCmds = new Set();
  const elapsed = () => state.elapsedBase + (state.timerOn ? Date.now() - state.runStart : 0);
  const saveNow = () => {
    clearTimeout(saveT); if (window.__labResetting) return;
    try { localStorage.setItem(KEY, JSON.stringify({ v: 1, total: TOTAL, current: state.current, passed: [...state.passed], answers: state.answers, msgs: state.msgs, hint: [...state.hint], pred: state.pred, reqs: state.reqs, quiz: state.quiz, elapsed: elapsed(), files: { [MAIN]: getMain() }, autoClose: state.autoClose })); } catch (e) { /* storage blocked */ }
  };
  const save = () => { clearTimeout(saveT); saveT = setTimeout(saveNow, 350); };
  addEventListener("pagehide", saveNow); document.addEventListener("visibilitychange", () => { if (document.hidden) saveNow(); });

  /* ---------- shell ---------- */
  document.body.innerHTML = SPRITE + `
<div class="app" id="app" data-keys="off">
  <a class="skip" href="#taskScroll">Skip to the task</a>
  <header class="topbar">
    <a class="brand" href="${esc(new URL("./", base).href)}" title="All labs"><img class="logo" src="${logo}" alt="Tutorials Dojo" width="108" height="36"><span class="hair" aria-hidden="true"></span>${LAB_MARK}<span class="sr-only">Claude Labs home</span></a>
    ${LAB_NO ? `<span class="lab-id">Lab ${LAB_NO}</span>` : ""}<p class="lab-title"><span>${esc(cfg.title)}</span></p>
    <div class="tb-group">
      <div class="timer" role="timer" aria-label="Lab time">${ic("clock")}<span id="timerTxt" class="tnum">00:00:00</span></div>
      <div class="taskmenu">
        <button class="taskbtn" id="taskBtn" type="button" aria-expanded="false" aria-controls="taskPop"><span id="taskLabel" class="tnum">Task 1 of ${TOTAL}</span>${ic("down")}</button>
        <div class="pop" id="taskPop" data-open="false"><ul class="tasklist" id="taskList"></ul></div>
      </div>
      <div class="pips" id="pips" role="progressbar" aria-label="Lab progress" aria-valuemin="0" aria-valuemax="100" aria-valuenow="0">${tasks.map(() => "<i></i>").join("")}</div>
      <span class="progress-txt tnum" id="progTxt">0%</span>
      <div class="chip" id="chip" role="status"><span class="dot busy" id="chipDot" aria-hidden="true"></span><span class="ct" id="chipTxt">Python loading</span></div>
      <div class="taskmenu">
        <button class="btn btn-secondary btn-sm" id="endBtn" type="button" aria-label="End lab" aria-haspopup="dialog" aria-expanded="false" aria-controls="endPop">${ic("power")}<span class="endlab-txt">End lab</span></button>
        <div class="pop right endpop" id="endPop" role="dialog" aria-labelledby="endTitle" data-open="false">
          <h2 id="endTitle">End this lab?</h2>
          <p>You see a summary of what you finished. Your progress and code are saved in this browser.</p>
          <div class="row"><button class="btn btn-secondary btn-sm" id="endCancel" type="button">Keep working</button><button class="btn btn-primary btn-sm" id="endConfirm" type="button">End lab</button></div>
          <hr>
          <p id="resetTxt">Want a clean slate? This erases your code, answers and timer.</p>
          <div class="row"><button class="btn btn-ghost btn-sm" id="resetLab" type="button">${ic("reset")}Reset lab</button><button class="btn btn-danger btn-sm" id="resetYes" type="button" hidden>Yes, erase it</button><button class="btn btn-secondary btn-sm" id="resetNo" type="button" hidden>Cancel</button></div>
        </div>
      </div>
    </div>
    <div class="mprog" aria-hidden="true"><i id="mprogFill"></i></div>
  </header>
  <nav class="mtabs" role="tablist" aria-label="Lab sections" id="mtabs">
    <button class="mtab" role="tab" data-m="task" aria-selected="true" type="button">Task</button>
    <button class="mtab" role="tab" data-m="editor" aria-selected="false" tabindex="-1" type="button">Editor</button>
    <button class="mtab" role="tab" data-m="terminal" aria-selected="false" tabindex="-1" type="button">Terminal</button>
    ${cfg.inspector ? `<button class="mtab" role="tab" data-m="requests" aria-selected="false" tabindex="-1" type="button">${cfg.inspector.short ? `<span aria-hidden="true">${esc(cfg.inspector.short)}</span><span class="sr-only">${esc(cfg.inspector.title)}</span>` : esc(cfg.inspector.title || "Requests")}<span class="badge" id="mbadge" hidden></span></button>` : ""}
  </nav>
  <main class="main" id="main" data-m="task">
    <section class="task" aria-label="Task">
      <div class="task-scroll" id="taskScroll" tabindex="-1"></div>
      <div class="sr-only" id="liveMsg" role="status" aria-live="polite" aria-atomic="true"></div>
      <div class="task-foot">
        <div class="foot-row" id="footRow" data-done="false">
          <button class="btn btn-primary btn-check" id="checkBtn" type="button" aria-keyshortcuts="Control+Enter" aria-describedby="footNote">${ic("circle-check")}<span id="checkLabel">Check</span><kbd class="kh" aria-hidden="true">${MOD}+Enter</kbd></button>
          <button class="btn btn-secondary btn-icon" id="prevBtn" type="button" aria-label="Previous task">${ic("left")}</button>
          <button class="btn btn-secondary" id="nextBtn" type="button" aria-label="Next task"><span id="nextLabel">Next</span>${ic("right")}</button>
        </div>
        <p class="foot-note" id="footNote"></p>
      </div>
    </section>
    <div class="vsplit" id="vsplit" role="separator" tabindex="0" aria-orientation="vertical" aria-controls="taskScroll" aria-label="Resize the task panel. Left and right arrow keys move it, Home and End go to the limits, Enter resets it." aria-valuemin="0" aria-valuemax="100" aria-valuenow="37" title="Drag to resize. Double-click to reset."><span class="grip" aria-hidden="true"></span></div>
    <section class="ws dark" aria-label="Lab workspace">
      <div class="ws-tabs" role="tablist" aria-label="Workspace" id="wsTabs">
        <button class="ws-tab" role="tab" data-ws="editor" aria-selected="true" type="button">${ic("code")}Editor and terminal</button>
        ${cfg.inspector ? `<button class="ws-tab" role="tab" data-ws="requests" aria-selected="false" tabindex="-1" type="button">${ic("swap")}${esc(cfg.inspector.title || "Requests")}<span class="badge" id="rqBadge" hidden>0</span></button>` : ""}
        ${cfg.honesty ? `<span class="ws-note" tabindex="0" role="note" aria-label="${esc(cfg.honesty)}">${ic("info")}<span>${esc(cfg.honestyShort || "How this lab runs")}</span><span class="ws-tip" aria-hidden="true">${esc(cfg.honesty)}</span></span>` : ""}
      </div>
      <div class="panels">
        <div class="panel" id="panel-editor" data-active="true">
          <div class="ide" id="ide">
            <div class="ide-top">
              <div class="etab-row"><div class="etabs" id="etabs" role="tablist" aria-label="Files in ${esc(cfg.folder || "the lab")}"></div><div class="etab-actions"><button class="btn btn-dark btn-sm" id="resetTask" type="button" data-confirm="false" title="Put ${esc(MAIN)} back to how it was before this task" aria-label="Reset task">${ic("reset")}<span id="resetTaskLbl">Reset task</span></button></div></div>
              <div class="rt" id="rt" data-show="true" data-kind="busy"><div><div class="rt-in"><span class="spin" aria-hidden="true"></span><div class="rt-txt"><span id="rtTxt" role="status">Starting Python</span><small id="rtSub">Under a minute the first time, faster after that. You can read and type while it loads.</small></div><span class="rt-bar" id="rtBar" role="progressbar" aria-label="Python setup" aria-valuemin="0" aria-valuemax="100" aria-valuenow="0"><i id="rtFill"></i></span><span class="rt-pct tnum" id="rtPct">0%</span><button class="btn btn-dark btn-sm" id="rtRetry" type="button" hidden>Reload</button></div></div></div>
              <div class="editor-host" id="editorHost"><textarea id="fallback" aria-label="Python code. Press Escape then Tab to leave the editor." spellcheck="false" autocapitalize="off" autocorrect="off"></textarea><div class="paste-msg" id="pasteMsg" data-show="false" role="status"></div></div>
              <div class="statusbar" id="statusbar" aria-label="Editor status"><span id="sbFile">${esc(MAIN)}</span><span id="sbPos" class="tnum">Ln 1, Col 1</span><span class="sb-sp">Spaces: 4</span><span class="sb-mode" id="sbMode"></span><button id="sbAuto" type="button" aria-pressed="false" title="Type a bracket or quote and the closing one appears">Auto-close: off</button><span class="sp"></span><button class="sb-err" id="sbErr" type="button" hidden></button><span id="sbSdk"></span></div>
            </div>
            <div class="gutter" id="gutter" role="separator" aria-orientation="horizontal" aria-label="Resize terminal. Use the up and down arrow keys." tabindex="0"></div>
            <div class="term" id="term" aria-label="Terminal">
              <div class="term-head">${ic("term")}<span>Terminal</span><span class="sp"></span><button class="btn btn-ghost btn-sm btn-icon" id="clearBtn" type="button" aria-label="Clear terminal">${ic("trash")}</button></div>
              <div class="term-body" id="termBody">
                <div class="term-msg" id="termMsg" data-show="false" role="status"></div>
                <div class="tout" id="tout" role="log" aria-live="polite" aria-label="Terminal output"></div>
                <div class="prompt-row" id="promptRow"><span class="ps1"><span class="ps1-host">learner@lab:</span><b>${esc(cfg.cwd || "~/lab")}</b>$</span><span class="tin-wrap"><input class="tin" id="tin" type="text" spellcheck="false" autocomplete="off" autocapitalize="off" autocorrect="off" enterkeyhint="go" aria-label="Terminal input. Type help to list commands." placeholder="Type help to start"><span class="cursor-idle" aria-hidden="true"></span></span></div>
              </div>
            </div>
          </div>
        </div>
        ${cfg.inspector ? `<div class="panel win dark-win" id="panel-requests" data-active="false">
          <div class="win-bar"><h2>${esc(cfg.inspector.title || "Requests")}</h2><span class="pill" id="rqCount">0 requests</span><span class="sp"></span><button class="btn btn-ghost btn-sm" id="rqToggle" type="button">Expand all</button><button class="btn btn-ghost btn-sm" id="rqClear" type="button">Clear</button></div>
          <p class="simnote">${esc(cfg.honesty || "")}</p>
          <div class="win-body" id="rqBody" role="log" aria-label="Requests"></div></div>` : ""}
      </div>
      <div class="keyrow" id="keyrow" role="toolbar" aria-label="Typing keys"></div>
    </section>
  </main>
  <div class="toast" id="toast" role="status" hidden><span id="toastTxt"></span><button class="btn btn-secondary btn-sm" id="toastGo" type="button">View task</button></div>
  <section class="finish" id="finish" hidden aria-labelledby="finTitle"></section>
</div>`;

  const taskScroll = $("#taskScroll"), app = $("#app"), mainEl = $("#main");

  /* ---------- editor ---------- */
  const readme = cfg.readme || `# ${cfg.title}\n\nYour code lives in ${MAIN}. Run it in the terminal with:\n\n    python ${MAIN}\n`;
  const ed = createEditor({
    host: $("#editorHost"), fallback: $("#fallback"), words: cfg.words,
    onChange: (text, file) => { if (file === MAIN) { mainText = text; if (state.err) { state.err = null; ed.clearError(); updateStatus(); } track(); save(); updateUi(); } },
    onCursor: (l, c) => { $("#sbPos").textContent = `Ln ${l}, Col ${c}`; },
    onPasteBlocked: () => { const m = $("#pasteMsg"); m.textContent = "Type it out. It's how it sticks."; m.dataset.show = "true"; $("#liveMsg").textContent = "Paste is turned off. Type the code yourself."; clearTimeout(m._t); m._t = setTimeout(() => { m.dataset.show = "false"; }, 2600); }
  });
  ed.autoClose = state.autoClose;
  ed.define(MAIN, mainText);
  ed.define("README.md", readme, { readOnly: true, lang: "txt" });
  for (const f of Object.keys(sideFiles)) ed.define(f, "# loading...\n", { readOnly: true });
  const getMain = () => ed.file === MAIN ? ed.value() : mainText;
  const setMain = text => { mainText = text; if (ed.file === MAIN) ed.setValue(text); else ed.setFileText(MAIN, text); track(); save(); };

  /* Every file in the lab folder is a tab: the learner's file first, then the read-only ones. No separate file explorer. */
  async function showFile(f) {
    if (ed.file === MAIN) mainText = ed.value();
    await ed.open(f); renderTabs(); updateStatus();
  }
  const roFile = f => f !== MAIN;
  const tabFiles = () => [...fileNames, ...(state.sol ? ["solution.py"] : [])];
  function renderTabs() {
    const host = $("#etabs"), hadFocus = host.contains(document.activeElement), cur = ed.file || MAIN;
    host.innerHTML = tabFiles().map(f => {
      const on = f === cur, ro = roFile(f), sol = f === "solution.py";
      return `<span class="etab-wrap" data-on="${on}"><button class="etab" role="tab" type="button" data-file="${esc(f)}" data-ro="${ro}" data-sol="${sol}" aria-selected="${on}" tabindex="${on ? 0 : -1}"${ro ? ` title="${esc(f)} is read-only"` : ""}>${ic(f.endsWith(".py") ? "file" : "doc", "ft")}<span class="fn">${esc(f)}</span>${ro ? `${ic("lock", "lk")}<span class="sr-only">, read-only</span>` : ""}</button>${sol ? `<button class="etab-x" type="button" data-close="solution.py" aria-label="Close solution.py" title="Close">${ic("x")}</button>` : ""}</span>`;
    }).join("");
    if (hadFocus) host.querySelector('.etab[aria-selected="true"]')?.focus({ preventScroll: true });
    const sel = host.querySelector('.etab-wrap[data-on="true"]');
    if (sel) { const l = sel.offsetLeft, r = l + sel.offsetWidth; if (l < host.scrollLeft) host.scrollLeft = l; else if (r > host.scrollLeft + host.clientWidth) host.scrollLeft = r - host.clientWidth; }   /* keep the open tab in view, without scrolling the page */
    tabFade();
  }
  function tabFade() { const h = $("#etabs"); h.dataset.more = String(h.scrollLeft + h.clientWidth < h.scrollWidth - 2); }
  $("#etabs").addEventListener("scroll", tabFade, { passive: true }); new ResizeObserver(tabFade).observe($("#etabs"));
  function updateStatus() {
    const cf = ed.file || MAIN; $("#sbFile").textContent = cf + (roFile(cf) ? " (read-only)" : "");
    const e = $("#sbErr"), has = state.err && ed.file === MAIN; e.hidden = !has; if (has) e.textContent = `1 error, line ${state.err.line}`;
    const a = $("#sbAuto"); a.textContent = "Auto-close: " + (state.autoClose ? "on" : "off"); a.setAttribute("aria-pressed", String(state.autoClose));
  }
  $("#sbAuto").addEventListener("click", () => { state.autoClose = !state.autoClose; ed.setAutoClose(state.autoClose); updateStatus(); save(); });
  $("#sbErr").addEventListener("click", () => state.err && goLine(state.err.line));
  function markErr(line, msg) { state.err = { line, msg }; ed.markError(line, msg); updateStatus(); }
  function goLine(n) { setView(isNarrow() ? "editor" : "editor"); if (ed.file !== MAIN) showFile(MAIN).then(() => ed.goLine(n)); else ed.goLine(n); }
  /* the learner types under the TODO line: put the cursor on the line after it */
  async function goTodo() {
    setView("editor"); if (ed.file !== MAIN) await showFile(MAIN);
    const t = tasks[state.current - 1], lines = getMain().split("\n"), i = t.todo ? lines.findIndex(l => l.trim() === t.todo.trim()) : -1;
    if (i < 0) { ed.goEnd(); return; }
    let k = lines.length - 1; while (k > i && lines[k].trim() === "") k--;       /* the marker is the last thing in the file, so everything under it is the learner's typed code */
    if (i === lines.length - 1) setMain(getMain() + "\n");                         /* the marker is the last line: add a fresh line under it */
    ed.goLine(k === i ? i + 2 : k + 1);                                            /* fresh line under the marker, or the end of the code typed there. Never inside the marker */
  }
  $("#etabs").addEventListener("click", e => {
    const c = e.target.closest("[data-close]"); if (c) { state.sol = false; showFile(MAIN).then(paintSolution); return; }
    const b = e.target.closest(".etab"); if (b && b.dataset.file !== ed.file) showFile(b.dataset.file);
  });

  /* ---------- typing guidance: tick off reference lines as they appear in main.py ---------- */
  let trackRaf = 0;
  function track() { cancelAnimationFrame(trackRaf); trackRaf = requestAnimationFrame(trackNow); }
  function trackNow() {
    const lines = getMain().split("\n").map(norm), t = tasks[state.current - 1];
    let start = t.todo ? lines.findIndex(l => l === t.todo.trim()) : -1; if (start < 0) start = 0;
    $$(".typeblock", taskScroll).forEach(block => {
      let ptr = start, done = 0, total = +block.dataset.total;
      $$(".tl", block).forEach(row => {
        const want = row.dataset.norm; let hit = -1;
        if (want !== "") for (let i = ptr; i < lines.length; i++) if (lines[i] === want) { hit = i; break; }
        const ok = hit >= 0; if (ok) ptr = hit + 1;
        const st = ok ? "done" : "todo"; if (row.dataset.st !== st) { row.dataset.st = st; row.querySelector(".sr-only").textContent = ok ? "typed" : ""; }
        if (ok && row.dataset.opt !== "true") done++;
      });
      block.querySelector(".tb-meter i").style.transform = `scaleX(${total ? done / total : 0})`;
      const complete = total > 0 && done === total; if ((block.dataset.complete === "true") !== complete) { block.dataset.complete = String(complete); if (complete) $("#liveMsg").textContent = "All lines typed. Run it in the terminal."; }
    });
  }

  /* ---------- terminal ---------- */
  const term = createTerminal({
    out: $("#tout"), body: $("#termBody"), input: $("#tin"), msg: $("#termMsg"), cwd: cfg.cwd || "~/lab", mainFile: MAIN, storageKey: `tdlab:${cfg.id}:hist`,
    files: () => fileNames, cat: f => f === MAIN ? getMain() : f === "README.md" ? readme : sideText[f] ?? null,
    runFile: f => runFile(f), onGoLine: goLine,
    afterRun: () => { if (cfg.inspector && RQ.n) term.link(`${RQ.n} request${RQ.n === 1 ? "" : "s"} sent. Every request and response, with all ids, is in the `, `${cfg.inspector.title || "Requests"} tab`, () => setView("requests")); },
    onRan: line => { ranCmds.add(line.replace(/\s+/g, " ")); markRan(); $("#tin").placeholder = ""; if (/^(python3?|fastmcp)\s/.test(line) && (tasks[state.current - 1].predict?.revealOn || "run") === "run") revealPredict(); }
  });
  function markRan() { $$(".tcmd", taskScroll).forEach(c => c.dataset.ran = String(ranCmds.has(c.dataset.cmd))); }
  async function runFile(file) {
    if (!state.ready) return null;
    const code = file === MAIN ? getMain() : sideText[file] || "";
    ed.clearError(); state.err = null; updateStatus();
    await rt.simReset(); if (cfg.inspector) rqClear();
    await sleep(20);
    const r = await rt.runUserCode(code, file);
    if (file === MAIN && r.stderr) { const lines = r.stderr.split("\n").filter(l => l.trim()); let ln = null; for (const l of lines) { const m = new RegExp(`File "${MAIN.replace(".", "\\.")}", line (\\d+)`).exec(l); if (m) ln = +m[1]; } if (ln) markErr(ln, lines[lines.length - 1].trim().slice(0, 300)); }
    return r;
  }
  $("#clearBtn").addEventListener("click", () => { term.clear(); term.focus(); });

  /* ---------- requests tab ---------- */
  const RQ = { n: 0, unseen: 0, open: false };
  const RQ_EMPTY = `<p class="rq-empty">${esc(cfg.inspector?.empty || "Nothing yet. Run your file in the terminal and every request the SDK sends shows up here.")}</p>`;
  function rqClear() { RQ.n = 0; RQ.unseen = 0; const b = $("#rqBody"); if (b) b.innerHTML = RQ_EMPTY; if ($("#rqCount")) $("#rqCount").textContent = "0 requests"; badges(); }
  function badges() { for (const el of [$("#rqBadge"), $("#mbadge")]) if (el) { el.hidden = !RQ.unseen; el.textContent = RQ.unseen; } }
  /* pretty JSON with tool ids marked, so a tool_use id and the tool_result that answers it are easy to spot */
  const rqJson = o => esc(JSON.stringify(o, null, 2)).replace(/(&quot;(?:id|tool_use_id)&quot;: &quot;)(toolu_[^&]+)(&quot;)/g, '$1<mark class="idv">$2</mark>$3');
  function onSimEntry(e) {
    if (state.checking || !cfg.inspector) return;
    const body = $("#rqBody"); if (!RQ.n) body.innerHTML = "";
    RQ.n++; const req = e.request || {}, res = e.response || {}, msgs = req.messages || [];
    const last = msgs.length ? msgs[msgs.length - 1].role : "none";
    const sum = e.ok ? `${req.model || ""} · ${msgs.length} message${msgs.length === 1 ? "" : "s"}, last: ${last} · ${res.stop_reason || ""}` : `${msgs.length} message${msgs.length === 1 ? "" : "s"}, last: ${last} · ${(res.error && res.error.type) || "error"}`;
    const d = document.createElement("div"); d.className = "rq"; d.dataset.open = "false"; d.dataset.new = String(state.view !== "requests");
    d.innerHTML = `<button class="rq-h" type="button" aria-expanded="false"><span class="m">#${RQ.n} POST ${esc(e.path || "/v1/messages")}</span><span class="st ${e.ok ? "ok" : "bad"}">${e.status}</span><span class="sum">${esc(sum)}</span></button>
      <div class="rq-b"><div><h3>Request</h3><pre>${rqJson(req)}</pre></div><div><h3>Response</h3><pre>${rqJson(res)}</pre></div></div>`;
    body.append(d);   /* oldest first, like a browser's network panel: card #1 is at the top, where the task text sends you */
    $("#rqCount").textContent = `${RQ.n} request${RQ.n === 1 ? "" : "s"}`;
    if (state.view !== "requests") { RQ.unseen++; badges(); }
  }
  if (cfg.inspector) {
    $("#rqBody").addEventListener("click", e => { const h = e.target.closest(".rq-h"); if (!h) return; const c = h.parentElement, open = c.dataset.open !== "true"; c.dataset.open = String(open); c.dataset.new = "false"; h.setAttribute("aria-expanded", String(open)); if (open && h.querySelector(".st.bad")) { const p = c.querySelector(".rq-b pre"); if (p) p.scrollTop = p.scrollHeight; } });
    $("#rqClear").addEventListener("click", rqClear);
    $("#rqToggle").addEventListener("click", () => { RQ.open = !RQ.open; $$(".rq").forEach(c => { c.dataset.open = String(RQ.open); c.querySelector(".rq-h").setAttribute("aria-expanded", String(RQ.open)); }); $("#rqToggle").textContent = RQ.open ? "Collapse all" : "Expand all"; });
    rqClear();
  }

  /* ---------- views (desktop tabs and mobile panes) ---------- */
  const isNarrow = () => matchMedia("(max-width:1023px)").matches;
  function setView(v) {
    if (v === "requests" && !cfg.inspector) v = "editor";
    state.view = v; mainEl.dataset.m = v;
    $$(".mtab").forEach(b => { const on = b.dataset.m === v; b.setAttribute("aria-selected", String(on)); b.tabIndex = on ? 0 : -1; });
    const wsv = v === "requests" ? "requests" : "editor";
    $$(".ws-tab").forEach(b => { const on = b.dataset.ws === wsv; b.setAttribute("aria-selected", String(on)); b.tabIndex = on ? 0 : -1; });
    $("#panel-editor").dataset.active = String(wsv === "editor"); if (cfg.inspector) $("#panel-requests").dataset.active = String(wsv === "requests");
    if (v === "requests") { RQ.unseen = 0; badges(); }
    app.dataset.keys = ((v === "editor" || v === "terminal") && (isNarrow() || matchMedia("(pointer: coarse)").matches)) ? "on" : "off";
  }
  $("#mtabs").addEventListener("click", e => { const b = e.target.closest(".mtab"); if (b) setView(b.dataset.m); });
  $("#wsTabs").addEventListener("click", e => { const b = e.target.closest(".ws-tab"); if (b) setView(b.dataset.ws); });
  function arrows(container, sel, act) {
    container.addEventListener("keydown", e => {
      if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(e.key)) return;
      const items = $$(sel, container).filter(b => b.offsetParent !== null), i = items.indexOf(document.activeElement); if (i < 0) return;
      e.preventDefault(); const n = e.key === "Home" ? 0 : e.key === "End" ? items.length - 1 : (i + (e.key === "ArrowRight" ? 1 : -1) + items.length) % items.length;
      items[n].focus(); act(items[n]);
    });
  }
  arrows($("#mtabs"), ".mtab", b => setView(b.dataset.m)); arrows($("#wsTabs"), ".ws-tab", b => setView(b.dataset.ws));
  arrows($("#etabs"), ".etab", b => { if (b.dataset.file !== ed.file) showFile(b.dataset.file); });

  /* terminal height */
  const gut = $("#gutter"), ide = $("#ide");
  function setTermH(px) { const h = ide.getBoundingClientRect().height; px = Math.min(Math.max(px, 110), h - 140); ide.style.setProperty("--term-h", px + "px"); }
  gut.addEventListener("pointerdown", e => { try { gut.setPointerCapture(e.pointerId); } catch (er) { /* synthetic or already released pointer */ } const move = ev => setTermH(ide.getBoundingClientRect().bottom - ev.clientY); const up = () => { gut.removeEventListener("pointermove", move); gut.removeEventListener("pointerup", up); }; gut.addEventListener("pointermove", move); gut.addEventListener("pointerup", up); });
  gut.addEventListener("keydown", e => { if (e.key === "ArrowUp" || e.key === "ArrowDown") { e.preventDefault(); setTermH($("#term").getBoundingClientRect().height + (e.key === "ArrowUp" ? 40 : -40)); } });

  /* ---------- resizable split between the task panel and the workspace (wide screens) ----------
     The ratio is saved once for every lab (tdlab:split:v1), so it carries across tasks and labs. Each pane keeps at least SPLIT_MIN px. */
  const SPLIT_KEY = "tdlab:split:v1", SPLIT_MIN = 280, SPLIT_DEFAULT = 0.37, vs = $("#vsplit");
  let splitRatio = SPLIT_DEFAULT, splitFiring = false, splitRaf = 0;
  try { const v = parseFloat(localStorage.getItem(SPLIT_KEY)); if (v > 0 && v < 1) splitRatio = v; } catch (e) { /* storage blocked */ }
  function applySplit(ratio, persist) {
    if (isNarrow()) { mainEl.style.removeProperty("--split"); return; }
    const w = mainEl.getBoundingClientRect().width; if (!w) return;
    const px = Math.round(Math.min(Math.max(ratio * w, SPLIT_MIN), Math.max(SPLIT_MIN, w - SPLIT_MIN)));
    mainEl.style.setProperty("--split", px + "px");
    const pct = Math.round(px / w * 100); vs.setAttribute("aria-valuenow", String(pct)); vs.setAttribute("aria-valuetext", `Task panel ${pct}% of the width`);
    if (persist) { splitRatio = px / w; try { localStorage.setItem(SPLIT_KEY, splitRatio.toFixed(4)); } catch (e) { /* ignore */ } }
    relayout();
  }
  function relayout() { cancelAnimationFrame(splitRaf); splitRaf = requestAnimationFrame(() => { ed.view()?.requestMeasure(); tabFade(); dispatchEvent(new CustomEvent("lab:resize")); }); }
  function fireResize() { splitFiring = true; dispatchEvent(new Event("resize")); splitFiring = false; }   /* so anything sized on window resize (tour, lab panes) reflows too */
  function splitBy(dx) { const w = mainEl.getBoundingClientRect().width, cur = $(".task").getBoundingClientRect().width; applySplit((cur + dx) / w, true); fireResize(); }
  vs.addEventListener("pointerdown", e => {
    if (e.pointerType === "mouse" && e.button !== 0) return;
    e.preventDefault(); try { vs.setPointerCapture(e.pointerId); } catch (er) { /* synthetic or already released pointer */ } app.dataset.resizing = "true";
    const r = mainEl.getBoundingClientRect(); let pending = null, raf = 0;
    const move = ev => { pending = (ev.clientX - r.left) / r.width; if (!raf) raf = requestAnimationFrame(() => { raf = 0; if (pending != null) applySplit(pending, false); }); };
    const up = () => {
      cancelAnimationFrame(raf); if (pending != null) applySplit(pending, false);
      vs.removeEventListener("pointermove", move); vs.removeEventListener("pointerup", up); vs.removeEventListener("pointercancel", up);
      app.dataset.resizing = "false"; applySplit($(".task").getBoundingClientRect().width / r.width, true); fireResize();
    };
    vs.addEventListener("pointermove", move); vs.addEventListener("pointerup", up); vs.addEventListener("pointercancel", up);
  });
  vs.addEventListener("dblclick", () => { applySplit(SPLIT_DEFAULT, true); fireResize(); });
  vs.addEventListener("keydown", e => {
    const step = e.shiftKey ? 96 : 24, w = mainEl.getBoundingClientRect().width;
    if (e.key === "ArrowLeft" || e.key === "ArrowRight") { e.preventDefault(); splitBy(e.key === "ArrowRight" ? step : -step); }
    else if (e.key === "Home") { e.preventDefault(); applySplit(SPLIT_MIN / w, true); fireResize(); }
    else if (e.key === "End") { e.preventDefault(); applySplit(1, true); fireResize(); }
    else if (e.key === "Enter") { e.preventDefault(); applySplit(SPLIT_DEFAULT, true); fireResize(); }
  });
  addEventListener("resize", () => { if (!splitFiring) applySplit(splitRatio, false); });
  addEventListener("storage", e => { if (e.key === SPLIT_KEY && e.newValue) { const v = parseFloat(e.newValue); if (v > 0 && v < 1) { splitRatio = v; applySplit(v, false); } } });   /* another lab tab moved it */

  /* ---------- header, menus ---------- */
  const maxUnlocked = () => Math.min(TOTAL, Math.max(0, ...state.passed) + 1);
  function renderTopbar() {
    const done = state.passed.size, pct = Math.round(done / TOTAL * 100);
    $$("#pips i").forEach((p, i) => { p.dataset.done = String(state.passed.has(i + 1)); p.dataset.cur = String(state.current === i + 1); });
    $("#pips").setAttribute("aria-valuenow", pct); $("#progTxt").textContent = pct + "%";
    $("#mprogFill").style.transform = `scaleX(${done / TOTAL})`;
    $("#taskLabel").textContent = `Task ${state.current} of ${TOTAL}`;
    const unlocked = maxUnlocked();
    $("#taskList").innerHTML = tasks.map((t, i) => { const n = i + 1, d = state.passed.has(n), lock = n > unlocked;
      return `<li><button type="button" data-n="${n}" data-done="${d}" aria-current="${n === state.current ? "step" : "false"}" ${lock ? `disabled title="Finish task ${unlocked} first"` : ""}><span class="num">${d ? ic("check") : n}</span><span class="tl-t">${esc(t.title)}</span>${lock ? `${ic("lock", "tl-lock")}<span class="sr-only">, locked until task ${unlocked} is done</span>` : d ? '<span class="sr-only">, done</span>' : ""}</button></li>`; }).join("");
  }
  function setPop(btn, pop, open) { btn.setAttribute("aria-expanded", String(open)); pop.dataset.open = String(open); }
  function closePops(except) { $$(".taskmenu").forEach(m => { const b = m.querySelector("button"), p = m.querySelector(".pop"); if (p !== except) setPop(b, p, false); }); }
  $$(".taskmenu > button").forEach(b => b.addEventListener("click", e => {
    e.stopPropagation(); const p = b.parentElement.querySelector(".pop"), open = p.dataset.open !== "true"; closePops(p); setPop(b, p, open);
    if (open) requestAnimationFrame(() => (p.querySelector('[aria-current="step"]') || p.querySelector("#endCancel"))?.focus({ preventScroll: true }));   /* move focus into what just opened */
  }));
  $("#taskList").addEventListener("keydown", e => {   /* up and down move through the tasks, like a list */
    if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return; e.preventDefault();
    const items = $$("#taskList button:not([disabled])"), i = items.indexOf(document.activeElement);
    items[(i + (e.key === "ArrowDown" ? 1 : -1) + items.length) % items.length]?.focus();
  });
  document.addEventListener("click", e => { if (!e.target.closest(".taskmenu")) closePops(); });
  document.addEventListener("keydown", e => { if (e.key === "Escape") { const o = $$(".pop").find(p => p.dataset.open === "true"); if (o) { closePops(); o.parentElement.querySelector("button").focus(); } } });
  $("#taskList").addEventListener("click", e => { const b = e.target.closest("button[data-n]"); if (!b) return; closePops(); gotoStep(+b.dataset.n, { focus: true }); });
  $("#endCancel").addEventListener("click", () => { setPop($("#endBtn"), $("#endPop"), false); $("#endBtn").focus(); });
  $("#endConfirm").addEventListener("click", () => { setPop($("#endBtn"), $("#endPop"), false); showFinish(true); });
  const resetUi = on => { $("#resetLab").hidden = on; $("#resetYes").hidden = !on; $("#resetNo").hidden = !on; $("#resetTxt").textContent = on ? "This erases your code, answers and timer in this browser. It cannot be undone." : "Want a clean slate? This erases your code, answers and timer."; };
  $("#resetLab").addEventListener("click", () => resetUi(true)); $("#resetNo").addEventListener("click", () => resetUi(false));
  $("#resetYes").addEventListener("click", () => { try { localStorage.removeItem(KEY); localStorage.removeItem(`tdlab:${cfg.id}:hist`); } catch (e) { /* ignore */ } window.__labResetting = true; location.reload(); });
  function tick() { $("#timerTxt").textContent = clock(elapsed()); }
  setInterval(tick, 1000);

  /* ---------- task panel ---------- */
  const currentAnswer = n => { const q = tasks[n - 1].question; if (!q) return ""; if (q.type === "radio") { const r = document.querySelector(`input[name=q${n}]:checked`); return r ? r.value : (state.answers[n] || ""); } const i = $(`#q${n}`); return i ? i.value : (state.answers[n] || ""); };
  function questionHtml(n, q) {
    if (!q) return "";
    const v = state.answers[n] || "";
    if (q.type === "radio") return `<div class="q"><fieldset><legend>${esc(q.legend)}</legend><div class="opts">${q.options.map(([val, label]) => `<label class="opt"><input type="radio" name="q${n}" value="${esc(val)}" ${v === val ? "checked" : ""}><span>${esc(label)}</span></label>`).join("")}</div></fieldset></div>`;
    return `<div class="q"><label class="qlabel" for="q${n}" style="display:block;font-weight:700;color:var(--ink-900);margin-bottom:10px">${esc(q.legend)}</label><input class="txt" id="q${n}" type="text" autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="${esc(q.placeholder || "")}" value="${esc(v)}"></div>`;
  }
  /* ---------- PRIMM: Predict, Run, Investigate, Modify, Make ----------
     task.stage  "predict" | "run" | "investigate" | "modify" | "make", or an array of them
     task.mode   "guided_type" (default: type the reference code, paste off) | "open_edit" (requirements, paste on, checked by behaviour)
     task.predict { type: "radio"|"text", legend, options: [[value, labelHtml]], answer: value | [values], explain: html, revealOn: "run"|"lock"|other (a lab-defined value: only the lab calls lab.revealPredict()) }
     task.requirements [html, ...]   task.starter  code placed under the TODO line of an open_edit task */
  const STAGES = [["predict", "Predict"], ["run", "Run"], ["investigate", "Investigate"], ["modify", "Modify"], ["make", "Make"]];
  const STAGE_NAME = Object.fromEntries(STAGES);
  const stagesOf = t => [].concat(t.stage || []).filter(s => STAGE_NAME[s]);
  const isOpen = t => t.mode === "open_edit";
  const stageText = t => { const s = stagesOf(t).map(k => STAGE_NAME[k]); return s.length > 1 ? s.slice(0, -1).join(", ") + " and " + s[s.length - 1].toLowerCase() : s[0] || ""; };
  const normAns = v => String(v ?? "").trim().replace(/^["'`]+|["'`]+$/g, "").replace(/\s+/g, " ").toLowerCase();
  const predRight = (p, v) => [].concat(p.answer).some(a => normAns(a) === normAns(v));
  function predictHtml(n, t) {
    const p = t.predict; if (!p) return "";
    const st = state.pred[n] || {}, locked = st.v != null, rev = locked && st.rev, right = rev && predRight(p, st.v);
    const field = p.type === "text"
      ? `<input class="txt" id="pv${n}" type="text" autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="${esc(p.placeholder || "Your prediction")}" value="${esc(locked ? st.v : "")}" ${locked ? "disabled" : ""}>`
      : `<div class="opts">${p.options.map(([val, label]) => `<label class="opt" data-pick="${locked && st.v === val}" data-right="${!!rev && predRight(p, val)}"><input type="radio" name="pv${n}" value="${esc(val)}" ${locked && st.v === val ? "checked" : ""} ${locked ? "disabled" : ""}><span>${label}</span>${rev && predRight(p, val) ? `<span class="opt-tag ok">${ic("check")}What happened</span>` : locked && st.v === val ? '<span class="opt-tag">Your prediction</span>' : ""}</label>`).join("")}</div>`;
    const foot = !locked
      ? `<button class="btn btn-primary btn-sm" id="pvLock" type="button">${ic("flag")}Lock in my prediction</button><span class="pv-note">Commit before you run it. A wrong guess costs nothing.</span>`
      : !rev ? `<p class="pv-state" role="status">${ic("clock")}Locked in. Now run it and compare.</p>`
      : `<div class="pv-reveal" data-ok="${right}" role="status">${ic(right ? "circle-check" : "info")}<div><strong>${right ? "You called it." : "Not what happened, and that is the useful part."}</strong>${p.type === "text" ? ` You said <code>${esc(st.v)}</code>. It was <code>${esc([].concat(p.answer)[0])}</code>.` : ""} ${p.explain || ""}</div></div>`;
    return `<section class="predict" id="predict" data-locked="${locked}" data-rev="${!!rev}" aria-labelledby="pvH"><h2 class="pv-h" id="pvH">${ic("bulb")}Predict first</h2><fieldset${locked ? " disabled" : ""}><legend class="pv-q">${p.legend}</legend>${p.type === "text" ? `<label class="sr-only" for="pv${n}">Your prediction</label>` : ""}${field}</fieldset><div class="pv-foot">${foot}</div></section>`;
  }
  function paintPredict() { const el = $("#predict"); if (el) el.outerHTML = predictHtml(state.current, tasks[state.current - 1]); }
  function lockPredict(n, v) {
    const t = tasks[n - 1]; if (!t.predict || v == null || !String(v).trim()) return false;
    state.pred[n] = { v: String(v), rev: t.predict.revealOn === "lock" }; save();
    if (n === state.current) { paintPredict(); $("#liveMsg").textContent = t.predict.revealOn === "lock" ? "Prediction locked in." : "Prediction locked in. Now run the code and compare."; updateUi(); }
    return true;
  }
  function revealPredict(n = state.current) {
    const t = tasks[n - 1], st = state.pred[n]; if (!t || !t.predict || !st || st.rev) return;
    st.rev = true; save();
    if (n === state.current) { paintPredict(); $("#liveMsg").textContent = predRight(t.predict, st.v) ? "Your prediction was right." : "Your prediction was not what happened. Read why in the Predict box."; }
  }
  function reqsHtml(n, t) {
    if (!t.requirements || !t.requirements.length) return "";
    const st = state.reqs[n] || [], k = i => st[i] === true ? "ok" : st[i] === false ? "bad" : "todo";
    return `<div class="reqs" id="reqs"><div class="rq-head"><span class="lbl">${ic("list")}Requirements</span><span class="sp"></span>${t.todo ? `<button class="tb-ib" type="button" data-act="goto" aria-label="Go to the TODO line" title="Go to the TODO line">${ic("flag")}</button>` : ""}</div>
      <ul>${t.requirements.map((r, i) => `<li data-st="${k(i)}"><span class="mk">${ic(k(i) === "ok" ? "circle-check" : k(i) === "bad" ? "circle-alert" : "circle")}</span><span>${r}${k(i) === "ok" ? '<span class="sr-only"> (met)</span>' : k(i) === "bad" ? '<span class="sr-only"> (not met yet)</span>' : ""}</span></li>`).join("")}</ul>
      <p class="rq-foot">${ic("code")}Write it your way. ${t.paste === false ? "" : "Paste is on for this task. "}The check runs your code and looks at what it does, not at the exact lines.</p></div>`;
  }
  function paintReqs() { const el = $("#reqs"); if (el) el.outerHTML = reqsHtml(state.current, tasks[state.current - 1]); }
  const copyOk = new Set();   /* guided tasks where the learner confirmed "Yes, copy it": paste is on for that task */
  function applyMode() {
    const t = tasks[state.current - 1], paste = (isOpen(t) && t.paste !== false) || copyOk.has(state.current);
    ed.setPasteAllowed(paste); term.allowPaste = paste;
    $("#sbMode").textContent = `${isOpen(t) ? "Free editing" : "Guided typing"}, paste ${paste ? "on" : "off"}`;
    $("#sbMode").dataset.mode = isOpen(t) ? "open" : "guided";
  }

  function renderTask(opts = {}) {
    const n = state.current, t = tasks[n - 1], done = state.passed.has(n), st = stageText(t);
    taskScroll.innerHTML = `<div class="task-body" id="taskBody" data-mode="${isOpen(t) ? "open_edit" : "guided_type"}" data-enter="${opts.animate ? "true" : "false"}">
      <p class="eyebrow"><span><span class="n">Task ${n} of ${TOTAL}</span>${st ? ` · ${esc(st)}` : ""}${t.minutes ? ` · about ${t.minutes} min` : ""}</span>${done ? `<span class="done-tag">${ic("check")}Done</span>` : ""}</p>
      <h1 class="task-title" id="taskTitle" tabindex="-1">${esc(t.title)}</h1>
      <div class="ctx">${t.ctx}</div>
      ${predictHtml(n, t)}
      <h2 class="sec-h">What to do</h2>
      ${reqsHtml(n, t)}
      <ol class="steps">${t.steps.map(s => `<li>${s}</li>`).join("")}</ol>
      ${questionHtml(n, t.question)}
      <div class="help-row">
        <button class="btn btn-secondary btn-sm" id="hintBtn" type="button" aria-expanded="false" aria-controls="hintWrap">${ic("bulb")}<span>Hint</span></button>
        ${t.solution ? `<button class="btn btn-secondary btn-sm" id="solBtn" type="button" aria-expanded="false" aria-controls="solWrap">${ic("eye")}<span>Show solution</span></button>` : ""}
      </div>
      <div class="reveal" id="hintWrap" data-open="false"><div><div class="panel-card" id="hintBody">${t.hint || ""}</div></div></div>
      <div class="reveal" id="solWrap" data-open="false"><div><div class="panel-card sol" id="solBody"></div></div></div>
      <div id="resultHost" aria-live="off"></div>
    </div>`;
    taskScroll.scrollTop = 0;
    if (cfg.inspector) {   /* a bold "Requests" in the task text opens that tab, so nobody has to hunt for it */
      const title = cfg.inspector.title || "Requests";
      $$("strong", taskScroll).forEach(s => { if (s.textContent.trim() !== title) return; const b = document.createElement("button"); b.type = "button"; b.className = "go-tab"; b.innerHTML = `${ic("swap")}<span>${esc(title)}</span>`; b.title = `Open the ${title} tab`; b.addEventListener("click", () => setView("requests")); s.replaceWith(b); });
    }
    setHint(state.hint.has(n)); paintSolution(); paintResult(false); trackNow(); markRan(); applyMode();
  }
  function setHint(open) { const n = state.current; $("#hintWrap").dataset.open = String(open); $("#hintBtn").setAttribute("aria-expanded", String(open)); $("#hintBtn span").textContent = open ? "Hide hint" : "Hint"; if (open) state.hint.add(n); else state.hint.delete(n); }
  /* a radio answer is stored as the option value (what the check reads); show its label instead */
  const radioLabel = (t, v) => { const o = (t.question.options || []).find(([val, label]) => val === v || label === v); return (o ? String(o[1]).replace(/<[^>]*>/g, "") : String(v || "")).replace(/\.$/, ""); };
  function paintSolution() {
    const t = tasks[state.current - 1], wrap = $("#solWrap"); if (!wrap) return;
    const open = state.sol && ed.file === "solution.py";
    wrap.dataset.open = String(open); const b = $("#solBtn"); if (b) { b.setAttribute("aria-expanded", String(open)); $("span", b).textContent = open ? "Hide solution" : "Show solution"; }
    $("#solBody").innerHTML = open ? `<p><strong>Read it, then type it.</strong> The full file for this task is open in the read-only <code>solution.py</code> tab. Your <code>${esc(MAIN)}</code> did not change.${t.question ? ` The answer to the question is ${t.question.type === "radio" ? `<strong>${esc(radioLabel(t, state.solAnswer))}</strong>` : `<code>${esc(state.solAnswer || "")}</code>`}.` : ""}</p>` : "";
  }
  async function toggleSolution() {
    const t = tasks[state.current - 1];
    if (state.sol && ed.file === "solution.py") { state.sol = false; await showFile(MAIN); paintSolution(); return; }
    if (typeof t.answer === "string") state.solAnswer = t.answer; else if (t.answerFromSolution && state.ready) { state.checking = true; try { state.solAnswer = await rt.callPython(cfg.expectedFn || "lab_expected", t.solution); } finally { state.checking = false; } }
    ed.define("solution.py", t.solution, { readOnly: true }); ed.setFileText("solution.py", t.solution);
    state.sol = true; setView("editor"); await showFile("solution.py"); paintSolution();
  }
  taskScroll.addEventListener("click", e => {
    if (e.target.closest("#hintBtn")) { setHint($("#hintWrap").dataset.open !== "true"); save(); return; }
    if (e.target.closest("#solBtn")) { toggleSolution(); return; }
    if (e.target.closest("[data-act=goto]")) { goTodo(); return; }
    const tbAct = e.target.closest("[data-act=tbcopy], [data-act=tbkeep], [data-act=tbyes]");
    if (tbAct) { copyFlow(tbAct.closest(".typeblock"), tbAct.dataset.act); return; }
    if (e.target.closest("#pvLock")) {
      const n = state.current, p = tasks[n - 1].predict;
      const v = p.type === "text" ? $(`#pv${n}`).value : document.querySelector(`input[name=pv${n}]:checked`)?.value;
      if (!lockPredict(n, v)) { const f = $("#predict .pv-note"); if (f) { f.textContent = p.type === "text" ? "Type your prediction first." : "Pick an answer first."; f.dataset.warn = "true"; } $("#liveMsg").textContent = "Make a prediction first."; }
      else $("#predict .pv-state, #predict .pv-reveal")?.focus?.();
      return;
    }
    const cp = e.target.closest(".copy");
    if (cp) { const label = cp.lastElementChild; (navigator.clipboard ? navigator.clipboard.writeText(cp.dataset.copy) : Promise.reject()).then(() => { label.textContent = "Copied"; setTimeout(() => label.textContent = "Copy", 1500); }, () => { label.textContent = "Select and copy"; }); }
    if (e.target.closest("#dlBtn")) downloadMain();
  });
  /* Copy a typeBlock: typing is the point, so the learner confirms first. Yes copies the code and turns paste on for this task. */
  function copyFlow(block, act) {
    const ask = $(".tb-ask", block), btn = $("[data-act=tbcopy]", block), open = v => { ask.hidden = !v; btn.setAttribute("aria-expanded", String(v)); };
    if (act === "tbcopy") { const v = ask.hidden; open(v); if (v) $("[data-act=tbkeep]", ask).focus(); return; }
    open(false); btn.focus();
    if (act !== "tbyes") return;
    copyOk.add(state.current); applyMode();
    const done = okCopy => { btn.dataset.copied = String(okCopy); btn.innerHTML = ic(okCopy ? "check" : "copy"); $("#liveMsg").textContent = okCopy ? "Code copied. Paste is on in the editor for this task." : "Copy did not work here. Select the code and copy it. Paste is on for this task."; setTimeout(() => { btn.innerHTML = ic("copy"); delete btn.dataset.copied; }, 1600); };
    (navigator.clipboard ? navigator.clipboard.writeText(block.dataset.code) : Promise.reject()).then(() => done(true), () => done(false));
  }
  taskScroll.addEventListener("keydown", e => { if (e.key === "Escape" && e.target.closest(".tb-ask")) { e.stopPropagation(); copyFlow(e.target.closest(".typeblock"), "tbkeep"); } });
  taskScroll.addEventListener("input", e => { if (e.target.id && /^q\d+$/.test(e.target.id)) answerChanged(+e.target.id.slice(1), e.target.value); });
  taskScroll.addEventListener("change", e => { if (e.target.name && /^q\d+$/.test(e.target.name)) answerChanged(+e.target.name.slice(1), e.target.value); });
  taskScroll.addEventListener("keydown", e => {
    if (e.key !== "Enter" || !e.target.classList || !e.target.classList.contains("txt")) return;
    e.preventDefault(); if (/^pv\d+$/.test(e.target.id)) $("#pvLock")?.click(); else runCheck();   /* Enter in the prediction box locks it in */
  });
  function answerChanged(n, v) { state.answers[n] = v; if (state.res && state.res.kind !== "pass") { state.res = null; paintResult(false); } save(); updateUi(); }

  /* result */
  function setResult(kind, title, msg) { state.res = { kind, title, msg, n: state.current }; paintResult(true); $("#liveMsg").textContent = `${title}. ${msg.replace(/\{\{|\}\}/g, "")}`; updateUi(); }
  function paintResult(fresh) {
    const host = $("#resultHost"); if (!host) return;
    let r = state.res && state.res.n === state.current ? state.res : null;
    if (!r && state.passed.has(state.current) && state.msgs[state.current]) r = { kind: "pass", title: "Task complete", msg: state.msgs[state.current], n: state.current };
    if (!r) { host.innerHTML = ""; return; }
    host.innerHTML = `<div class="result" data-k="${r.kind}">${ic(r.kind === "pass" ? "circle-check" : r.kind === "fail" ? "circle-alert" : "info")}<h2>${esc(r.title)}</h2><p>${fmt(r.msg)}</p></div>`;
    if (fresh) { const el = host.firstChild; if (REDUCED) el.style.animation = "none"; requestAnimationFrame(() => el.scrollIntoView({ block: "nearest", behavior: REDUCED ? "auto" : "smooth" })); }
  }

  /* footer */
  function checkBlock() {
    const n = state.current, t = tasks[n - 1];
    if (state.checking) return "Checking your work";
    if (!state.ready) return `Check turns on when Python has loaded (${state.boot.percent}%)`;
    if (t.predict && state.pred[n]?.v == null) return "Lock in your prediction to turn on Check";
    if (t.question && !currentAnswer(n).trim()) return t.question.type === "radio" ? "Pick an answer to turn on Check" : "Type your answer to turn on Check";
    return "";
  }
  function updateUi() {
    const n = state.current, t = tasks[n - 1], why = checkBlock(), chk = $("#checkBtn"), done = state.passed.has(n);
    chk.setAttribute("aria-disabled", why ? "true" : "false"); $("#footNote").textContent = why;
    $("#checkLabel").textContent = t.final ? "Finish lab" : done ? "Check again" : "Check";
    $("#footRow").dataset.done = String(done);
    const prev = $("#prevBtn"), next = $("#nextBtn");
    prev.setAttribute("aria-disabled", String(n === 1));
    const nextOk = n < maxUnlocked() || (n === TOTAL && done);
    next.setAttribute("aria-disabled", String(!nextOk));
    $("#nextLabel").textContent = n === TOTAL ? "Summary" : "Next";
    next.className = "btn " + (done && nextOk ? "btn-primary" : "btn-secondary");
    renderTopbar();
  }
  function gotoStep(n, o = {}) {
    n = Math.min(Math.max(n, 1), Math.min(TOTAL, maxUnlocked())); if (n === state.current && !o.force) return;
    if (state.sol) { state.sol = false; if (ed.file === "solution.py") showFile(MAIN); else renderTabs(); }   /* the solution belongs to one task */
    state.current = n; state.res = null; ranCmds = new Set(); ensureTodo(n);
    renderTask({ animate: !REDUCED }); updateUi(); save();
    if (o.focus) $("#taskTitle").focus({ preventScroll: true });
  }
  function ensureTodo(n) {
    const t = tasks[n - 1]; if (!t.todo || state.passed.has(n)) return;
    const txt = getMain(); if (txt.split("\n").some(l => l.trim() === t.todo.trim())) return;
    setMain(txt.replace(/\s*$/, "") + todoBlock(t));
  }
  /* the TODO line, plus the starter code of an open_edit task under it */
  const todoBlock = t => "\n\n\n" + t.todo + "\n" + (t.starter ? t.starter.replace(/^\n+|\s+$/g, "") + "\n" : "");
  function dropTodo(n) {
    const t = tasks[n - 1]; if (!t.todo) return;
    const lines = getMain().split("\n"), i = lines.findIndex(l => l.trim() === t.todo.trim()); if (i < 0) return;
    lines.splice(i, 1); setMain(lines.join("\n").replace(/\n{4,}/g, "\n\n\n"));
  }
  $("#checkBtn").addEventListener("click", () => runCheck());
  const guard = (btn, fn) => btn.addEventListener("click", () => { if (btn.getAttribute("aria-disabled") === "true") return; fn(); });
  guard($("#prevBtn"), () => gotoStep(state.current - 1, { focus: true }));
  guard($("#nextBtn"), () => { if (state.current === TOTAL) showFinish(false); else gotoStep(state.current + 1, { focus: true }); });
  $("#toastGo").addEventListener("click", () => { $("#toast").hidden = true; setView("task"); });

  /* reset task: main.py goes back to the end of the previous task, plus this task's TODO */
  let rtConfirm = 0;
  $("#resetTask").addEventListener("click", () => {
    const b = $("#resetTaskLbl"), btn = $("#resetTask");
    const arm = on => { b.textContent = on ? "Sure? Click again" : "Reset task"; btn.dataset.confirm = String(on); btn.setAttribute("aria-label", on ? "Sure? Press again to reset the task" : "Reset task"); };
    if (!rtConfirm) { arm(true); $("#liveMsg").textContent = `Press Reset task again to put ${MAIN} back to where this task starts.`; rtConfirm = setTimeout(() => { rtConfirm = 0; arm(false); }, 2500); return; }
    clearTimeout(rtConfirm); rtConfirm = 0; arm(false);
    const n = state.current, t = tasks[n - 1], prev = n === 1 ? cfg.start : (tasks[n - 2].solution || cfg.start);
    setMain(t.todo && !state.passed.has(n) ? prev.replace(/\s*$/, "") + todoBlock(t) : prev);
    $("#liveMsg").textContent = "Reset. main.py is back to where this task starts.";
  });

  /* check */
  async function runCheck() {
    const n = state.current, t = tasks[n - 1];
    if (state.checking) return;
    const why = checkBlock();
    if (why) {
      const msg = !state.ready ? `Check turns on in a moment (${state.boot.percent}%). You can keep typing.` : t.predict && state.pred[n]?.v == null ? "Lock in your prediction in the Predict box first. Then run the code and check." : t.question ? "Answer the question above, then check again." : why;
      setResult(state.ready ? "fail" : "info", state.ready ? "Not yet" : "Python is still loading", msg); return;
    }
    const code = getMain(), answer = currentAnswer(n); state.answers[n] = answer;
    if (t.final) { const miss = tasks.filter(x => !x.final).map((_, i) => i + 1).filter(k => !state.passed.has(k)); if (miss.length) { setResult("fail", "Not yet", `Finish task ${miss[0]} first. Tasks not done yet: ${miss.join(", ")}.`); return; } }
    state.checking = true; updateUi();
    try {
      await sleep(30);
      const r = JSON.parse(await rt.callPython(cfg.checkFn || "lab_check", t.check, code, answer));
      /* open_edit checks may return reqs: [true|false|null, ...], one per requirement, so the checklist shows what is met */
      if (t.requirements) { state.reqs[n] = r.ok ? t.requirements.map(() => true) : Array.isArray(r.reqs) ? r.reqs : state.reqs[n]; paintReqs(); }
      if (r.ok) {
        state.passed.add(n); state.msgs[n] = r.msg; dropTodo(n); revealPredict(n); setResult("pass", t.final ? "Lab complete" : "Task complete", r.msg);
        $(".eyebrow", taskScroll).insertAdjacentHTML("beforeend", $(".done-tag", taskScroll) ? "" : `<span class="done-tag">${ic("check")}Done</span>`); trackNow();
        if (t.final) showFinish(false);
      } else setResult("fail", "Not yet", r.hint);
    } catch (e) { setResult("fail", "Not yet", "The check could not run: " + (e && e.message || e)); }
    finally { state.checking = false; updateUi(); save(); }
  }

  /* shortcuts */
  document.addEventListener("keydown", e => {
    const mod = e.ctrlKey || e.metaKey;
    if (mod && e.key === "Enter") { e.preventDefault(); e.stopPropagation(); if (e.shiftKey) { setView(isNarrow() ? "terminal" : "editor"); term.exec(`python ${MAIN}`); } else runCheck(); }
    else if (mod && e.key === "`") { e.preventDefault(); setView(isNarrow() ? "terminal" : "editor"); setTimeout(() => term.focus(), 0); }
  }, true);

  /* ---------- on-screen key row (touch) ---------- */
  const KEYS = ["Tab", "(", ")", "[", "]", "{", "}", ":", '"', "'", "=", "_", ",", ".", "#"];
  let keyTarget = "editor";
  $("#keyrow").innerHTML = KEYS.map(k => `<button type="button" data-k="${esc(k)}" class="${k === "Tab" ? "wide" : ""}" aria-label="${k === "Tab" ? "Tab" : "Type " + esc(k)}">${esc(k)}</button>`).join("");
  $("#keyrow").addEventListener("pointerdown", e => { if (e.target.closest("button")) e.preventDefault(); });
  $("#keyrow").addEventListener("click", e => {
    const b = e.target.closest("button"); if (!b) return; const k = b.dataset.k;
    if (keyTarget === "term" || state.view === "terminal") {
      const i = $("#tin"); i.focus({ preventScroll: true });
      if (k === "Tab") i.dispatchEvent(new KeyboardEvent("keydown", { key: "Tab", bubbles: true, cancelable: true }));
      else i.setRangeText(k, i.selectionStart, i.selectionEnd, "end");
    } else ed.insertText(k === "Tab" ? "\t" : k);
  });
  document.addEventListener("focusin", e => { keyTarget = e.target.closest("#term") ? "term" : e.target.closest("#editorHost") ? "editor" : keyTarget; });

  /* ---------- tour ---------- */
  const TOUR = cfg.tour || [
    { sel: ".task", view: "task", title: "Read the task here", text: "Each task shows the code to type. Lines get a check mark as you type them. Press Check when you are done." },
    { sel: ".ide-top", view: "editor", title: "Type the code in the editor", text: "Paste is turned off on purpose. The blue flag marks the TODO line. Type your code under it. The editor indents for you, so press Backspace to go back a level. The other tabs are read-only files you can open and read." },
    { sel: ".term", view: "terminal", title: "Run it in the terminal", text: `Type the command shown in the task, for example python ${MAIN}, and press Enter. Then press Check, or ${MOD}+Enter.` }
  ];
  let tourI = -1;
  function tourShow(i) {
    tourI = i; document.querySelector(".tour")?.remove(); document.querySelector(".tour-ring")?.remove();
    if (i >= TOUR.length) { try { localStorage.setItem(TOUR_KEY, "1"); } catch (e) { /* ignore */ } setView("task"); const t = $("#taskTitle"); if (t) t.focus({ preventScroll: true }); return; }
    const s = TOUR[i]; setView(isNarrow() ? s.view : (s.view === "task" ? "task" : "editor"));
    const target = $(s.sel), r = target.getBoundingClientRect();
    const ring = document.createElement("div"); ring.className = "tour-ring"; Object.assign(ring.style, { left: r.left + 4 + "px", top: r.top + 4 + "px", width: r.width - 8 + "px", height: r.height - 8 + "px" }); document.body.appendChild(ring);
    const card = document.createElement("div"); card.className = "tour"; card.setAttribute("role", "dialog"); card.setAttribute("aria-labelledby", "tourT"); card.setAttribute("aria-label", "Quick tour");
    card.innerHTML = `<h2 id="tourT">${esc(s.title)}</h2><p>${esc(s.text)}</p><div class="dots" aria-hidden="true">${TOUR.map((_, k) => `<i data-on="${k === i}"></i>`).join("")}</div><div class="row"><button class="btn btn-ghost btn-sm" type="button" data-t="skip">Skip tour</button><span class="sp"></span>${i ? '<button class="btn btn-secondary btn-sm" type="button" data-t="back">Back</button>' : ""}<button class="btn btn-primary btn-sm" type="button" data-t="next">${i === TOUR.length - 1 ? "Start" : "Next"}</button></div>`;
    document.body.appendChild(card);
    if (!isNarrow()) { const w = 340, x = Math.min(innerWidth - w - 12, i === 0 ? r.right + 16 : r.left + 28), y = Math.max(12, Math.min(innerHeight - 230, i === 0 ? r.top + 90 : r.top + 56)); card.style.left = x + "px"; card.style.top = y + "px"; }
    card.querySelector("[data-t=next]").focus();
    card.addEventListener("click", e => { const b = e.target.closest("[data-t]"); if (!b) return; if (b.dataset.t === "skip") tourShow(TOUR.length); else tourShow(i + (b.dataset.t === "next" ? 1 : -1)); });
    card.addEventListener("keydown", e => { if (e.key === "Escape") tourShow(TOUR.length); });
  }
  addEventListener("resize", () => { if (tourI >= 0 && tourI < TOUR.length && document.querySelector(".tour")) tourShow(tourI); });

  /* ---------- finish ---------- */
  const forReal = c => cfg.finish?.forRealApi ? cfg.finish.forRealApi(c) : c;
  function downloadMain() { const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([forReal(getMain())], { type: "text/x-python" })); a.download = MAIN; a.click(); URL.revokeObjectURL(a.href); }
  function predStat() {   /* how many predictions came true. Shown only when the lab has Predict prompts */
    const ps = tasks.map((t, i) => [t, state.pred[i + 1]]).filter(([t]) => t.predict);
    if (!ps.length) return "";
    const made = ps.filter(([, s]) => s && s.rev), right = made.filter(([t, s]) => predRight(t.predict, s.v)).length;
    return `<div><b>${right} of ${ps.length}</b>Predictions right</div>`;
  }
  /* ---------- exam practice: scenario questions written like the exam's, on the finish screen ----------
     cfg.quiz = { intro, items: [{ domain, skill, q (html), code (text, optional), ask (html, optional), options: [[value, html], ...], answer, why (html) }] } */
  const QZ = cfg.quiz && Array.isArray(cfg.quiz.items) && cfg.quiz.items.length ? cfg.quiz : null;
  function quizScore() {
    let done = 0, right = 0;
    (QZ ? QZ.items : []).forEach((it, i) => { const s = state.quiz[i]; if (s && s.done) { done++; if (s.v === it.answer) right++; } });
    return { done, right, total: QZ ? QZ.items.length : 0 };
  }
  function quizItemHtml(it, i) {
    const s = state.quiz[i] || {}, done = !!s.done, good = done && s.v === it.answer;
    const opts = it.options.map(([val, label]) => {
      const pick = s.v === val, right = done && val === it.answer, wrong = done && pick && !right;
      return `<label class="opt" data-right="${right}" data-wrong="${wrong}"><input type="radio" name="qz${i}" value="${esc(val)}" ${pick ? "checked" : ""} ${done ? "disabled" : ""}><span>${label}</span>${right ? `<span class="opt-tag ok">${ic("circle-check")}Best answer</span>` : wrong ? `<span class="opt-tag bad">Your pick</span>` : ""}</label>`;
    }).join("");
    return `<fieldset class="qz-item" data-i="${i}" data-done="${done}">
      <legend class="qz-meta"><span class="n">Question ${i + 1} of ${QZ.items.length}</span>${it.domain ? ` · ${esc(it.domain)}` : ""}${it.skill ? ` · ${esc(it.skill)}` : ""}</legend>
      <div class="qz-q">${it.q}</div>${it.code ? `<pre class="qz-code"><code>${esc(it.code)}</code></pre>` : ""}${it.ask ? `<p class="qz-ask">${it.ask}</p>` : ""}
      <div class="opts">${opts}</div>
      ${done ? `<div class="pv-reveal qz-why" data-ok="${good}" role="status">${ic(good ? "circle-check" : "info")}<div><strong>${good ? "Correct." : "Not quite."}</strong> ${it.why}</div></div>`
        : `<div class="qz-foot"><button class="btn btn-secondary btn-sm qz-check" type="button" ${s.v ? "" : "disabled"}>Check answer</button></div>`}
    </fieldset>`;
  }
  function quizHtml() {
    if (!QZ) return "";
    const sc = quizScore();
    return `<section class="qz" id="quiz" aria-labelledby="qzTitle"><div class="qz-head"><h2 id="qzTitle">Exam practice</h2><span class="qz-score" id="qzScore" aria-live="polite">${sc.done ? `${sc.right} of ${sc.total} right` : `${sc.total} questions`}</span></div>
      <p class="qz-intro">${QZ.intro || "These scenario questions follow the style of the CCDV-F exam: pick the best answer, then read why. They are practice items written for this lab, not real exam questions."}</p>
      <div class="qz-list">${QZ.items.map(quizItemHtml).join("")}</div>
      ${sc.done ? `<button class="btn btn-ghost btn-sm" id="qzReset" type="button">Clear my answers</button>` : ""}</section>`;
  }
  function bindQuiz(root) {
    if (!QZ) return;
    const repaint = () => {
      const host = $("#quiz", root); if (!host) return;
      host.outerHTML = quizHtml(); bindQuiz(root);
      const st = $("#finStatQuiz", root), sc = quizScore(); if (st) st.innerHTML = `<b>${sc.right} of ${sc.total}</b>Exam questions right`;
    };
    $$(".qz-item", root).forEach(fs => {
      const i = +fs.dataset.i;
      $$("input", fs).forEach(inp => inp.addEventListener("change", () => { state.quiz[i] = { v: inp.value }; const b = $(".qz-check", fs); if (b) b.disabled = false; save(); }));
      const b = $(".qz-check", fs);
      if (b) b.addEventListener("click", () => {
        const s = state.quiz[i]; if (!s || !s.v) return;
        s.done = true; saveNow(); repaint();
        const w = $(`.qz-item[data-i="${i}"] .qz-why`, root); if (w) { w.tabIndex = -1; w.focus({ preventScroll: true }); w.scrollIntoView({ block: "nearest" }); }
      });
    });
    const r = $("#qzReset", root); if (r) r.addEventListener("click", () => { state.quiz = {}; saveNow(); repaint(); const t = $("#qzTitle", root); if (t) { t.tabIndex = -1; t.focus(); } });
  }
  function hideFinish() { if (!state.finished) return; state.finished = false; $("#finish").hidden = true; if (state.passed.size < TOTAL) { state.runStart = Date.now(); state.timerOn = true; } }
  function showFinish(ended) {
    state.elapsedBase = elapsed(); state.timerOn = false; state.finished = true;
    const done = state.passed.size, complete = done === TOTAL, code = forReal(getMain()), F = cfg.finish || {};
    const item = (ok, t) => `<li data-done="${ok}">${ic(ok ? "circle-check" : "circle")}<span>${t}${ok ? "" : '<span class="sr-only"> (not done yet)</span>'}</span></li>`;
    const seal = complete ? `<div class="fin-seal" aria-hidden="true"><svg viewBox="0 0 64 64"><circle class="ring" cx="32" cy="32" r="29"/><path class="tick" d="M20 33.5 28 41l16-17"/></svg></div>` : "";
    $("#finish").innerHTML = `<div class="fin" data-complete="${complete}">
      <div class="fin-brand"><img src="${logo}" alt="Tutorials Dojo" height="30"></div>
      ${seal}<p class="eyebrow">${complete ? "Lab complete" : "Lab ended"}</p>
      <h1 id="finTitle" tabindex="-1">${complete ? esc(F.completeTitle || "You finished the lab") : `You finished ${done} of ${TOTAL} tasks`}</h1>
      <p class="lead">${complete ? esc(F.completeLead || "Here is what you built and how to run it on your own machine.") : "You can go back and finish the rest, or take what you have so far."}</p>
      <div class="note" style="max-width:62ch"><strong>Remember:</strong> ${esc(cfg.honesty || "")}</div>
      <div class="stats"><div><b class="tnum">${clock(state.elapsedBase)}</b>Lab time</div><div><b>${done} of ${TOTAL}</b>Tasks completed</div>${predStat()}${QZ ? `<div id="finStatQuiz"><b>${quizScore().right} of ${QZ.items.length}</b>Exam questions right</div>` : ""}<div><b>${code.split("\n").length} lines</b>in ${esc(MAIN)}</div></div>
      ${quizHtml()}
      <div class="fin-grid"><div>
        <section><h2>What you built</h2><ul class="built">${(F.built || []).map((h, i) => item(state.passed.has(i + 1), h)).join("")}</ul></section>
        <section><h2>Run it on your machine</h2>${(F.local || []).map(copyCmd).join("")}${F.localNote ? `<p style="font-size:14px;color:var(--ink-500);margin-top:8px">${esc(F.localNote)}</p>` : ""}</section>
      </div><div>
        <section><div class="codeblock"><header><span>${esc(MAIN)}</span><span class="sp"></span><button class="btn btn-ghost btn-sm copy" type="button" data-copy="${esc(code)}">${ic("copy")}<span>Copy</span></button></header><pre><code>${esc(code)}</code></pre></div></section>
        <section><h2>What to learn next</h2><ul class="next-links">${(F.links || []).map(l => `<li><a href="${esc(l[0])}" target="_blank" rel="noopener"><div>${esc(l[1])}<span>${esc(l[2] || "")}</span></div>${ic("ext")}</a></li>`).join("")}</ul></section>
      </div></div>
      <div class="actions"><button class="btn btn-primary" id="finDl" type="button">${ic("download")}Download ${esc(MAIN)}</button><button class="btn btn-secondary" id="finBack" type="button">${complete ? "Review the tasks" : "Back to the lab"}</button><a class="btn btn-secondary" href="${esc(new URL("./", base).href)}">All labs</a></div></div>`;
    $("#finish").hidden = false; $("#finTitle").focus({ preventScroll: true });
    bindQuiz($("#finish")); $("#finDl").onclick = downloadMain; $("#finBack").onclick = () => { hideFinish(); $("#taskTitle").focus({ preventScroll: true }); };
    $$(".copy", $("#finish")).forEach(b => b.addEventListener("click", () => { const l = b.lastElementChild; (navigator.clipboard ? navigator.clipboard.writeText(b.dataset.copy) : Promise.reject()).then(() => { l.textContent = "Copied"; setTimeout(() => l.textContent = "Copy", 1500); }, () => { l.textContent = "Select and copy"; }); }));
    saveNow();
  }

  /* ---------- runtime banner and boot ---------- */
  function setChip(kind, text, tip) { $("#chipDot").className = "dot " + kind; $("#chipTxt").textContent = text; $("#chip").title = tip || ""; }
  let bootT0 = Date.now(), secT = 0;
  function setBanner(kind, text, retry) {
    const rtEl = $("#rt"); rtEl.dataset.kind = kind; rtEl.dataset.show = kind === "ready" ? "false" : "true";
    $("#rtTxt").textContent = text; $("#rtRetry").hidden = !retry;
    if (kind === "error") $("#rtSub").textContent = "Check your connection, then reload. Your code is saved.";
  }
  $("#rtRetry").addEventListener("click", () => location.reload());

  async function boot() {
    const o = cfg.boot || {};
    secT = setInterval(() => { if (!state.ready) $("#rtSub").textContent = `${Math.round((Date.now() - bootT0) / 1000)} s so far. Under a minute the first time, faster after that. You can read and type while it loads.`; }, 1000);
    const texts = Object.fromEntries(await Promise.all(Object.entries(sideFiles).map(async ([f, v]) => { const r = await fetch(v.url); if (!r.ok) throw new Error(`Could not load ${f} (HTTP ${r.status})`); return [f, await r.text()]; })));
    for (const [f, t] of Object.entries(texts)) { sideText[f] = t; ed.setFileText(f, t); ed.define(f, t, { readOnly: true }); }
    rt = await bootMod.bootPyodide({
      ...o,
      onProgress: p => {
        state.boot = { percent: p.percent, text: p.text };
        setBanner("busy", p.text); $("#rtFill").style.transform = `scaleX(${p.percent / 100})`; $("#rtPct").textContent = p.percent + "%"; $("#rtBar").setAttribute("aria-valuenow", p.percent);
        setChip("busy", `Python ${p.percent}%`, p.text); updateUi();
      },
      onStdout: () => {}, onStderr: () => {}
    });
    for (const [f, t] of Object.entries(texts)) await rt.writeFile(f, t);
    if (cfg.setup) await cfg.setup(rt, { fetchText: async u => { const r = await fetch(u); if (!r.ok) throw new Error(`Could not load ${u} (HTTP ${r.status})`); return r.text(); } });
    rt.onSimLog(onSimEntry);
    state.ready = true; clearInterval(secT);
    const sdk = bootMod.ANTHROPIC_VERSION ? `anthropic ${bootMod.ANTHROPIC_VERSION}` : "Python";
    $("#sbSdk").textContent = sdk;
    $("#rtFill").style.transform = "scaleX(1)"; $("#rtPct").textContent = "100%";
    setChip("ready", `Ready: ${sdk}`, `The real ${sdk} SDK runs in this browser tab.`); setBanner("ready", "Ready");
    term.write(`lab> Ready. ${bootMod.ANTHROPIC_VERSION ? `The real anthropic SDK ${bootMod.ANTHROPIC_VERSION} runs in this tab.` : ""}`, "good");
    if (cfg.honesty) term.write("lab> " + cfg.honesty, "dim");
    term.write("Type help to see the commands.", "dim");
    updateUi();
  }

  /* ---------- start ---------- */
  renderTabs(); renderTopbar(); tick(); applySplit(splitRatio, false);
  ensureTodo(state.current); renderTask(); updateUi(); setView("task"); updateStatus();
  term.write("lab> Starting Python in the background. You can read the task and type while it loads.", "dim");
  { const fb = $("#fallback"); fb.value = mainText; fb.readOnly = true; fb.setAttribute("aria-label", "Editor is loading"); }
  ed.ready.then(async () => { $("#fallback").readOnly = false; ed.setAutoClose(state.autoClose); await ed.open(MAIN); renderTabs(); updateStatus(); track(); });
  boot().catch(err => {
    console.error(err); const m = String(err && err.message || err);
    setChip("error", "Python failed to start", m); setBanner("error", m + " Check your connection to cdn.jsdelivr.net and pypi.org, then reload.", true);
    term.write("lab> Python could not start: " + m.slice(-300), "err"); updateUi();
  });
  let tourDone = false; try { tourDone = localStorage.getItem(TOUR_KEY) === "1"; } catch (e) { /* ignore */ }
  if (!tourDone && !cfg.noTour) setTimeout(() => tourShow(0), 400);

  /* hooks for the headless tests */
  const lab = { state, tasks, ed, term, cfg, runCheck, gotoStep, showFinish, setView, goTodo, track: trackNow, rt: () => rt, RQ, saveNow, showFile, getMain, setMain, toggleSolution, KEY,
    lockPredict, revealPredict, applySplit, splitKey: SPLIT_KEY };   /* labs whose run command does not go through the shared terminal call lab.revealPredict() after a run */
  window.__lab = lab;
  return lab;
}
