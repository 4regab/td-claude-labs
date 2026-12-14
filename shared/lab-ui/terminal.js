/* The lab terminal: history, Tab completion, friendly errors, no paste. */

const esc = s => String(s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
function dist(a, b) {
  const d = Array.from({ length: a.length + 1 }, (_, i) => [i, ...Array(b.length).fill(0)]);
  for (let j = 1; j <= b.length; j++) d[0][j] = j;
  for (let i = 1; i <= a.length; i++) for (let j = 1; j <= b.length; j++) d[i][j] = Math.min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
  return d[a.length][b.length];
}

/**
 * @param {object} o
 * @param {HTMLElement} o.out @param {HTMLElement} o.body @param {HTMLInputElement} o.input @param {HTMLElement} o.msg
 * @param {()=>string[]} o.files                 names of the files in the lab folder
 * @param {(name:string)=>string|null} o.cat     file text, or null
 * @param {(name:string)=>Promise<{ok:boolean,stdout:string,stderr:string}|null>} o.runFile   run a .py file (null = not ready)
 * @param {(line:number)=>void} o.onGoLine
 * @param {(line:string)=>void} [o.onRan]        called after every command that ran
 * @param {string} [o.mainFile]
 * @param {string} [o.storageKey]
 */
export function createTerminal(o) {
  const main = o.mainFile || "main.py";
  const T = { busy: false, hist: [], hi: 0 };
  try { T.hist = JSON.parse(localStorage.getItem(o.storageKey || "tdlab:hist") || "[]").slice(-50); } catch (e) { /* storage may be blocked */ }
  T.hi = T.hist.length;
  const CMDS = ["python", "python3", "ls", "cat", "pwd", "echo", "clear", "help", "history", "pip", "whoami"];
  const HELP = `Commands:
  python ${main}     run your file
  ls                 list the files
  cat <file>         show a file
  pwd, echo, whoami  look around
  history            show what you ran
  pip install ...    install a package (anthropic is ready)
  clear              clear the screen (Ctrl+L)
  help               show this list
Tab completes names. Up and Down repeat old commands.`;

  const scroll = () => { o.body.scrollTop = o.body.scrollHeight; };
  T.write = (text, cls) => {
    for (const line of String(text).replace(/\s+$/, "").split("\n")) {
      const d = document.createElement("span"); d.className = "ln " + (cls || "");
      const m = cls === "err" && new RegExp(`^(.*File "${main.replace(".", "\\.")}", line )(\\d+)(.*)$`).exec(line);
      if (m) { const b = document.createElement("button"); b.type = "button"; b.className = "tlink"; b.textContent = m[2]; b.addEventListener("click", () => o.onGoLine(+m[2])); d.append(m[1], b, m[3]); }
      else d.textContent = line || " ";
      o.out.appendChild(d);
    }
    scroll();
  };
  T.echo = line => { const d = document.createElement("span"); d.className = "ln"; d.innerHTML = `<span class="ps1"><span class="ps1-host">learner@lab:</span><b>${esc(o.cwd || "~/lab")}</b>$</span> ${esc(line)}`; o.out.appendChild(d); };
  /* a lab note under the program output, with one button (for example: open the Requests tab) */
  T.link = (text, label, onClick) => { const d = document.createElement("span"); d.className = "ln dim lab-note"; const b = document.createElement("button"); b.type = "button"; b.className = "tlink"; b.textContent = label; b.addEventListener("click", onClick); d.append(text, b, "."); o.out.appendChild(d); scroll(); };
  T.clear = () => { o.out.textContent = ""; };
  T.focus = () => o.input.focus({ preventScroll: true });
  T.setPlaceholder = t => { o.input.placeholder = t; };

  let msgTimer = 0;
  T.flash = text => { o.msg.textContent = text; o.msg.dataset.show = "true"; clearTimeout(msgTimer); msgTimer = setTimeout(() => { o.msg.dataset.show = "false"; }, 2600); };

  function suggest(word) {
    if (/^(\.\/)?main\.py$/.test(word)) return `python ${main}`;
    if (/^py(t|h|th|ton|hon|thon|3)?$/i.test(word) || dist(word, "python") <= 2) return `python ${main}`;
    let best = null, bd = 3;
    for (const c of CMDS) { const x = dist(word, c); if (x < bd) { bd = x; best = c; } }
    return best;
  }

  async function exec(raw) {
    const line = raw.trim();
    if (!line) return;
    const [cmd, ...args] = line.split(/\s+/);
    const files = o.files();
    switch (cmd) {
      case "clear": T.clear(); return;
      case "help": T.write(HELP, "dim"); return;
      case "pwd": T.write("/home/learner/" + (o.cwd || "lab").replace("~/", "")); return;
      case "whoami": T.write("learner"); return;
      case "echo": T.write(line.slice(4).trim().replace(/^(["'])(.*)\1$/, "$2")); return;
      case "history": T.hist.forEach((h, i) => T.write(`${String(i + 1).padStart(3)}  ${h}`, "dim")); return;
      case "ls": T.write(files.join("  ")); return;
      case "cat": {
        if (!args[0]) { T.write("cat: type a file name, for example: cat " + main, "err"); return; }
        const t = o.cat(args[0].replace(/^\.\//, ""));
        if (t == null) T.write(`cat: ${args[0]}: No such file. Files here: ${files.join(", ")}`, "err"); else T.write(t.replace(/\n$/, ""));
        return;
      }
      case "pip": case "pip3":
        if (args[0] === "install") T.write(args.slice(1).some(a => /anthropic/.test(a)) ? "Requirement already satisfied: anthropic" : "This lab has no network installs. The anthropic SDK is ready.", "dim");
        else T.write("Try: pip install anthropic", "dim");
        return;
      case "python": case "python3": {
        const file = (args[0] || "").replace(/^\.\//, "");
        if (!file) { T.write(`Type the file to run: python ${main}`, "warn"); return; }
        if (!files.includes(file) || !file.endsWith(".py")) { T.write(`python: can't open file '${file}': No such file or directory. Files here: ${files.join(", ")}`, "err"); return; }
        const r = await o.runFile(file);
        if (r === null) { T.write("The lab is still loading Python. Try again in a moment.", "warn"); return; }
        if (r.stdout) T.write(r.stdout);
        if (r.stderr) T.write(r.stderr, "err");
        o.afterRun && o.afterRun(file, r);
        return;
      }
      default: {
        const s = suggest(cmd);
        T.write(`${cmd}: command not found.` + (s ? ` Did you mean ${s}?` : "") + " Type help to see the commands.", "err");
      }
    }
  }
  T.exec = async line => {
    if (T.busy) return;
    T.busy = true; o.input.setAttribute("aria-busy", "true");
    try { T.echo(line); if (line.trim()) { if (T.hist[T.hist.length - 1] !== line) T.hist.push(line); T.hist = T.hist.slice(-50); try { localStorage.setItem(o.storageKey || "tdlab:hist", JSON.stringify(T.hist)); } catch (e) { /* ignore */ } } T.hi = T.hist.length; await exec(line); if (line.trim()) o.onRan && o.onRan(line.trim()); }
    catch (e) { T.write("Internal error: " + (e && e.message || e), "err"); }
    finally { T.busy = false; o.input.removeAttribute("aria-busy"); scroll(); }
  };

  const inp = o.input;
  inp.addEventListener("keydown", e => {
    if (e.key === "Enter") { e.preventDefault(); const v = inp.value; inp.value = ""; T.exec(v); }
    else if (e.key === "ArrowUp") { e.preventDefault(); if (T.hi > 0) { T.hi--; inp.value = T.hist[T.hi]; inp.setSelectionRange(inp.value.length, inp.value.length); } }
    else if (e.key === "ArrowDown") { e.preventDefault(); if (T.hi < T.hist.length - 1) { T.hi++; inp.value = T.hist[T.hi]; } else { T.hi = T.hist.length; inp.value = ""; } }
    else if (e.key === "Tab" && !e.shiftKey) {
      const v = inp.value, parts = v.split(/\s+/), last = parts[parts.length - 1];
      if (v === "" ) return;   // let Tab leave the terminal
      e.preventDefault();
      const pool = parts.length <= 1 ? CMDS : o.files();
      const hits = pool.filter(x => x.startsWith(last));
      let common = hits[0] || ""; for (const h of hits) while (!h.startsWith(common)) common = common.slice(0, -1);   // longest shared start, like a shell
      if (hits.length === 1 || (hits.length > 1 && common.length > last.length)) { parts[parts.length - 1] = common; inp.value = parts.join(" ") + (parts.length <= 1 && common === "python" ? " " : ""); }
      else if (hits.length > 1) { T.echo(v); T.write(hits.join("  "), "dim"); }
    }
    else if (e.ctrlKey && (e.key === "l" || e.key === "L")) { e.preventDefault(); T.clear(); }
    else if (e.ctrlKey && (e.key === "c" || e.key === "C") && inp.selectionStart === inp.selectionEnd) { e.preventDefault(); T.write(`${inp.value}^C`, "dim"); inp.value = ""; }
  });
  T.allowPaste = false;   /* lab.js turns this on for open_edit tasks */
  const block = e => { if (T.allowPaste) return; e.preventDefault(); T.flash("Type it out. It's how it sticks."); if (o.onPasteBlocked) o.onPasteBlocked(); };
  inp.addEventListener("paste", block); inp.addEventListener("drop", block); inp.addEventListener("dragover", e => { if (!T.allowPaste) e.preventDefault(); });
  inp.addEventListener("beforeinput", e => { if (/^insertFrom(Paste|Drop|Yank)/.test(e.inputType)) block(e); });
  o.body.addEventListener("click", e => { if (!window.getSelection().toString() && !e.target.closest("button")) T.focus(); });
  return T;
}
