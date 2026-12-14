/* Editor for the labs: CodeMirror 6 (self-hosted in shared/vendor/codemirror), with a plain textarea as the fallback.
   The learner must type the code, so paste and drop are blocked here (undo, redo and shortcuts still work). */

const PY_WORDS = ("and as assert async await break class continue def del elif else except finally for from global if import in is lambda None nonlocal not or pass raise return try while with yield True False " +
  "print len range list dict set tuple str int float bool isinstance enumerate zip sorted open repr type json self match case anthropic client messages response").split(" ");

let cmPromise = null;
export function loadCodeMirror() {
  if (cmPromise) return cmPromise;
  cmPromise = (async () => {
    try {
      const m = await import("../vendor/codemirror/cm.js");   // self-hosted bundle (tools/vendor-codemirror.mjs), works offline
      return { S: m.state, W: m.view, L: m.language, C: m.commands, P: m.python, H: m.highlight, A: m.autocomplete };
    } catch (e) { console.warn("CodeMirror did not load, using a plain editor.", e); return null; }
  })();
  return cmPromise;
}

const PASTE_TEXT = "Type it out. It's how it sticks.";

/**
 * @param {object} o
 * @param {HTMLElement} o.host        element that holds the editor
 * @param {HTMLTextAreaElement} o.fallback  textarea used when CodeMirror cannot load
 * @param {(text:string, file:string)=>void} o.onChange
 * @param {(line:number, col:number)=>void} o.onCursor
 * @param {()=>void} o.onPasteBlocked
 * @param {string[]} [o.words]        extra words for autocomplete
 */
export function createEditor(o) {
  const api = { fallback: true, file: null };
  const files = new Map();            // file -> {text, readOnly, lang}
  const states = new Map();           // file -> EditorState (CodeMirror) so undo history survives tab switches
  let cm = null, view = null, tabEscape = false, errState = null;
  const words = o.words || [];

  const ready = (async () => {
    cm = await loadCodeMirror();
    if (cm) { api.fallback = false; o.fallback.hidden = true; }
  })();
  api.ready = ready;

  /* ---------- CodeMirror pieces ---------- */
  let ERR = null, TODO = null, autoCloseComp = null;
  function kits() {
    if (ERR) return;
    const { S, W } = cm;
    const fx = S.StateEffect.define();
    class ErrMsg extends W.WidgetType {
      constructor(m) { super(); this.m = m; }
      eq(x) { return x.m === this.m; }
      toDOM() { const d = document.createElement("div"); d.className = "cm-errmsg"; d.setAttribute("role", "alert"); d.textContent = this.m; return d; }
    }
    class Mark extends W.GutterMarker { toDOM() { const s = document.createElement("span"); s.className = "cm-errmark"; s.textContent = "!"; s.title = "Error on this line"; return s; } }
    const mark = new Mark();
    const build = (doc, e) => {
      if (!e || e.line < 1 || e.line > doc.lines) return { pos: -1, deco: W.Decoration.none };
      const ln = doc.line(e.line);
      return { pos: ln.from, deco: W.Decoration.set([W.Decoration.line({ class: "cm-errline" }).range(ln.from), W.Decoration.widget({ widget: new ErrMsg(e.msg), block: true, side: 1 }).range(ln.to)], true) };
    };
    const field = S.StateField.define({
      create: () => build(null, null),
      update(v, tr) { for (const e of tr.effects) if (e.is(fx)) return build(tr.state.doc, e.value); return tr.docChanged ? build(tr.state.doc, null) : v; },
      provide: f => W.EditorView.decorations.from(f, v => v.deco)
    });
    const gutter = W.gutter({ class: "cm-errgutter", lineMarker: (v, line) => v.state.field(field).pos === line.from ? mark : null, initialSpacer: () => mark });
    ERR = { fx, field, gutter };

    /* the "type here" marker: every "# TODO n" line gets a tint and a flag in the gutter */
    const RE = /^\s*# TODO \d/;
    class Flag extends W.GutterMarker {
      toDOM() { const s = document.createElementNS("http://www.w3.org/2000/svg", "svg"); s.setAttribute("viewBox", "0 0 24 24"); s.setAttribute("class", "i cm-todoflag"); s.setAttribute("aria-hidden", "true");
        s.innerHTML = '<path d="M4 22V4"/><path d="M4 4h13l-2.5 4.5L17 13H4"/>'; return s; }
    }
    const flag = new Flag();
    const lineDeco = W.Decoration.line({ class: "cm-todo-line" });
    const plugin = W.ViewPlugin.fromClass(class {
      constructor(v) { this.deco = this.mk(v); }
      update(u) { if (u.docChanged || u.viewportChanged) this.deco = this.mk(u.view); }
      mk(v) { const r = []; for (const { from, to } of v.visibleRanges) { for (let pos = from; pos <= to;) { const l = v.state.doc.lineAt(pos); if (RE.test(l.text)) r.push(lineDeco.range(l.from)); pos = l.to + 1; } } return W.Decoration.set(r); }
    }, { decorations: p => p.deco });
    const tg = W.gutter({ class: "cm-todo-gutter", lineMarker: (v, line) => RE.test(v.state.doc.sliceString(line.from, line.to)) ? flag : null, lineMarkerChange: u => u.docChanged, initialSpacer: () => flag });
    TODO = { plugin, gutter: tg };
  }

  /* Tab: indent the selected lines, or type spaces up to the next multiple of 4 */
  function tabKey(v) {
    const sel = v.state.selection;
    if (sel.ranges.some(r => !r.empty)) return cm.C.indentMore(v);
    const head = sel.main.head, col = head - v.state.doc.lineAt(head).from;
    v.dispatch(v.state.replaceSelection(" ".repeat(4 - (col % 4))), { scrollIntoView: true, userEvent: "input" }); return true;
  }
  function makeState(file, text, readOnly, lang) {
    const { S, W, L, C, P, H, A } = cm, t = H.tags; kits();
    /* syntax on navy, in the lab family's signal colours: blue keywords, mint strings, amber numbers, violet names */
    const hl = L.HighlightStyle.define([
      { tag: [t.keyword, t.controlKeyword, t.definitionKeyword, t.operatorKeyword, t.moduleKeyword], color: "#ffffff", fontWeight: "600" },
      { tag: [t.string, t.special(t.string)], color: "#a9b8cc" },
      { tag: [t.number], color: "#e2e8f0" },
      { tag: [t.bool, t.null, t.atom], color: "#ffffff", fontWeight: "600" },
      { tag: [t.comment], color: "#7f8ea3", fontStyle: "italic" },
      { tag: [t.meta], color: "#cbd5e1" },
      { tag: [t.function(t.variableName), t.definition(t.variableName), t.className], color: "#ffffff", fontWeight: "500" },
      { tag: [t.self, t.standard(t.variableName)], color: "#cbd5e1" },
      { tag: [t.propertyName], color: "#e2e8f0" },
      { tag: [t.operator, t.punctuation], color: "#94a3b8" }
    ]);
    const theme = W.EditorView.theme({ "&": { height: "100%" } }, { dark: true });
    const pasteBlock = ev => { if (api.pasteAllowed && !readOnly) return false; ev.preventDefault(); if (!readOnly) o.onPasteBlocked(); return true; };
    const completion = [];
    if (A && !readOnly) {
      const source = ctx => {
        const w = ctx.matchBefore(/[A-Za-z_][A-Za-z0-9_]*/);
        if (!w || (w.from === w.to && !ctx.explicit) || w.text.length < 2) return null;
        const seen = new Set(), opts = [];
        const add = x => { if (x !== w.text && !seen.has(x) && x.startsWith(w.text.slice(0, 1)) ) { seen.add(x); opts.push({ label: x, type: "text" }); } };
        for (const m of ctx.state.doc.toString().matchAll(/[A-Za-z_][A-Za-z0-9_]{2,}/g)) add(m[0]);
        PY_WORDS.forEach(add); words.forEach(add);
        return { from: w.from, options: opts, validFor: /^\w*$/ };
      };
      completion.push(A.autocompletion({ override: [source], activateOnTyping: true, icons: false, defaultKeymap: false, maxRenderedOptions: 8 }),
        W.keymap.of(A.completionKeymap.filter(k => k.key !== "Enter")));
    }
    const keys = W.keymap.of([
      { key: "Escape", run: () => { tabEscape = true; return true; } },
      { key: "Tab", run: v => { if (tabEscape) { tabEscape = false; return false; } if (A && A.completionStatus(v.state) === "active") return A.acceptCompletion(v); return tabKey(v); } },
      { key: "Shift-Tab", run: v => { if (tabEscape) { tabEscape = false; return false; } return C.indentLess(v); } },
      { key: "Mod-/", run: C.toggleComment },
      ...C.defaultKeymap, ...C.historyKeymap]);
    autoCloseComp = autoCloseComp || new S.Compartment();
    const ext = [
      ERR.gutter, ERR.field, TODO.gutter, TODO.plugin, W.lineNumbers(), W.highlightActiveLineGutter(), W.highlightActiveLine(), W.drawSelection(),
      W.EditorView.lineWrapping, C.history(), L.indentOnInput(), L.bracketMatching(), L.indentUnit.of("    "), S.EditorState.tabSize.of(4),
      lang === "py" ? P.python() : [], L.syntaxHighlighting(hl), theme, ...completion, keys,
      autoCloseComp.of(api.autoClose && A ? [A.closeBrackets(), W.keymap.of(A.closeBracketsKeymap)] : []),
      S.EditorState.readOnly.of(!!readOnly),
      W.EditorView.contentAttributes.of({ "aria-label": `${file}${readOnly ? ", read-only" : ""}. Press Escape then Tab to leave the editor.`, autocapitalize: "off", autocorrect: "off", spellcheck: "false", "data-gramm": "false" }),
      W.EditorView.domEventHandlers({
        paste: pasteBlock, drop: pasteBlock,
        beforeinput: ev => /^insertFrom(Paste|Drop|Yank)/.test(ev.inputType) ? pasteBlock(ev) : false,
        keydown: e => { if (e.key !== "Escape" && e.key !== "Tab") tabEscape = false; }, blur: () => { tabEscape = false; }
      }),
      W.EditorView.updateListener.of(u => {
        if (u.docChanged && !readOnly) o.onChange(u.state.doc.toString(), file);
        if (u.selectionSet || u.docChanged) { const h = u.state.selection.main.head, l = u.state.doc.lineAt(h); o.onCursor(l.number, h - l.from + 1); }
      })
    ];
    return S.EditorState.create({ doc: text, extensions: ext });
  }

  /* ---------- plain textarea fallback ---------- */
  const FB = o.fallback;
  function fbPos() { const v = FB.value.slice(0, FB.selectionStart).split("\n"); o.onCursor(v.length, v[v.length - 1].length + 1); }
  FB.addEventListener("input", () => { if (!files.get(api.file)?.readOnly) o.onChange(FB.value, api.file); fbPos(); });
  FB.addEventListener("keyup", fbPos); FB.addEventListener("click", fbPos);
  FB.addEventListener("paste", e => { if (api.pasteAllowed) return; e.preventDefault(); o.onPasteBlocked(); });
  FB.addEventListener("drop", e => { if (api.pasteAllowed) return; e.preventDefault(); o.onPasteBlocked(); });
  FB.addEventListener("beforeinput", e => { if (!api.pasteAllowed && /^insertFrom(Paste|Drop|Yank)/.test(e.inputType)) { e.preventDefault(); o.onPasteBlocked(); } });
  FB.addEventListener("keydown", e => {
    if (e.key === "Escape") { tabEscape = true; return; }
    if (e.key === "Tab" && !e.shiftKey) { if (tabEscape) { tabEscape = false; return; } e.preventDefault(); api.insertText("    "); return; }
    tabEscape = false;
    if (e.key === "Enter" && !e.ctrlKey && !e.metaKey && !e.shiftKey) {
      e.preventDefault();
      const before = FB.value.slice(0, FB.selectionStart), line = before.slice(before.lastIndexOf("\n") + 1), ind = /^\s*/.exec(line)[0];
      api.insertText("\n" + ind + (/:\s*$/.test(line) ? "    " : ""));
    }
  });

  /* ---------- API ---------- */
  api.autoClose = false;
  api.pasteAllowed = false;   /* guided_type tasks: paste is off. open_edit tasks turn it on (lab.js sets this per task) */
  api.setPasteAllowed = on => { api.pasteAllowed = !!on; };
  api.setAutoClose = on => {
    api.autoClose = !!on;
    if (view && cm && cm.A) view.dispatch({ effects: autoCloseComp.reconfigure(on ? [cm.A.closeBrackets(), cm.W.keymap.of(cm.A.closeBracketsKeymap)] : []) });
  };
  api.define = (file, text, opts = {}) => { files.set(file, { text, readOnly: !!opts.readOnly, lang: opts.lang || (file.endsWith(".py") ? "py" : "txt") }); };
  api.open = async file => {
    await ready;
    const f = files.get(file); if (!f) return;
    if (api.file && files.has(api.file)) {
      if (view) states.set(api.file, view.state); else files.get(api.file).text = FB.value;
    }
    api.file = file;
    if (cm) {
      let st = states.get(file);
      if (!st) { st = makeState(file, f.text, f.readOnly, f.lang); states.set(file, st); }
      if (!view) view = new cm.W.EditorView({ parent: o.host, state: st }); else view.setState(st);
    } else { FB.value = f.text; FB.readOnly = f.readOnly; FB.setAttribute("aria-label", `${file}. Press Escape then Tab to leave the editor.`); }
  };
  api.value = () => view ? view.state.doc.toString() : FB.value;
  api.setValue = text => {   // replace the current document (restore, reset)
    if (view) view.dispatch({ changes: { from: 0, to: view.state.doc.length, insert: text }, selection: { anchor: Math.min(text.length, view.state.selection.main.head) } });
    else { FB.value = text; o.onChange(text, api.file); }
  };
  api.setFileText = (file, text) => {   // update a file that is not open
    const f = files.get(file); if (f) { f.text = text; states.delete(file); }
  };
  api.focus = () => { if (view) view.focus(); else FB.focus(); };
  api.goLine = n => {
    if (view) { const d = view.state.doc, l = d.line(Math.min(Math.max(n, 1), d.lines)); view.dispatch({ selection: { anchor: l.to }, effects: cm.W.EditorView.scrollIntoView(l.from, { y: "center" }) }); view.focus(); }
    else { const lines = FB.value.split("\n"); let p = 0; for (let i = 0; i < Math.min(n, lines.length); i++) p += lines[i].length + (i < n - 1 ? 1 : 0); FB.focus(); FB.setSelectionRange(p, p); }
  };
  api.goEnd = () => { if (view) { const e = view.state.doc.length; view.dispatch({ selection: { anchor: e }, effects: cm.W.EditorView.scrollIntoView(e, { y: "end" }) }); view.focus(); } else { FB.focus(); FB.setSelectionRange(FB.value.length, FB.value.length); } };
  api.insertText = text => {   // typing, used by the on-screen key row
    if (view) { if (text === "\t") { tabKey(view); } else view.dispatch(view.state.replaceSelection(text), { userEvent: "input.type", scrollIntoView: true }); view.focus(); }
    else { FB.setRangeText(text === "\t" ? "    " : text, FB.selectionStart, FB.selectionEnd, "end"); FB.dispatchEvent(new Event("input")); FB.focus(); }
  };
  api.markError = (line, msg) => { errState = { line, msg }; if (view && ERR && !files.get(api.file)?.readOnly) view.dispatch({ effects: ERR.fx.of(errState) }); };
  api.clearError = () => { if (!errState) return; errState = null; if (view && ERR && view.state.field(ERR.field).pos >= 0) view.dispatch({ effects: ERR.fx.of(null) }); };
  api.view = () => view;
  api.undoKeys = () => !!view;
  return api;
}
