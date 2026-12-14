# LABS.md: the contract for every lab in this repo

Read this before you build a lab. The first section is the final simulator API. Everything under `shared/` is read only for lab workers.

## 1. Simulator API (final)

### Learner code (what the learner types)
```python
import anthropic

client = anthropic.Anthropic()          # no key needed in the lab
message = client.messages.create(
    model="claude-opus-5-5",
    max_tokens=1024,
    system="You are a helpful assistant.",
    messages=[{"role": "user", "content": "Hello, Claude"}],
    # tools=[...], stop_sequences=[...], tool_choice={...}
)
print(message.content[0].text, message.stop_reason, message.usage.input_tokens)
```
This is the REAL `anthropic` SDK (2.20.0) running in Pyodide. `claude_sim.install()` (called for you by `bootPyodide`) makes `anthropic.Anthropic()` and `AsyncAnthropic()` use the simulator when no `http_client=` is passed. Outside the browser the same file talks to the real API. Pass `anthropic.Anthropic(max_retries=0)` in scenarios that raise errors, or the SDK waits and retries on 429 and 5xx.

### Python: `import claude_sim` (your `scenarios.py` and your checks)
| Name | What it does |
|---|---|
| `register(name, handler)` | Add a scenario. `handler(req) -> dict or None`. `req` is the request JSON as a dict (a copy, safe to change). The first scenario that returns a dict wins, in registration order. Registering the same name again replaces it. If all return `None`, the default handler answers. |
| `unregister(name)`, `scenarios()` | Remove a scenario, list names. |
| `text_response(text, *, stop_reason="end_turn", stop_sequence=None, citations=None, model=None)` | A reply with one text block. |
| `tool_use_response(name, input, text=None, *, id=None)` | A reply with `stop_reason="tool_use"` and one `tool_use` block (optional text block first). |
| `tool_uses_response([(name, input), ...], text=None)` | Same with several parallel tool calls. |
| `last_user_text(req)` | Text of the last user message ("" if none). |
| `has_tool_result(req)` | True if the last user message has a `tool_result` block. `tool_results(req)` returns those blocks. |
| `tool_names(req)` | Names of the tools in the request. |
| `ApiError(status, error_type, message)` | `raise` it inside a handler to return an API error, e.g. `ApiError(529, "overloaded_error", "Overloaded")`, or `ApiError(429, "rate_limit_error", "...")`. |
| `log` | List of entries `{n, time, method, path, status, ok, duration_ms, request, response}`. Plain JSON data. |
| `reset(keep_scenarios=True)` | Clear the log and the id counters (ids are the same on every run). |
| `add_listener(fn)`, `remove_listener(fn)` | `fn(entry)` after every request. |
| `config.latency_ms` (0), `config.strict_alternation` (True) | Settings. |
| `count_text_tokens(s)`, `count_input_tokens(req)` | The token rule, see below. |
| `MODELS` | The model IDs the simulator accepts. |
| `make_client()`, `make_async_client()`, `client` | A ready client. `from claude_sim import client` works. |

A scenario returns a partial response. The engine fills `id`, `type`, `role`, `model`, `stop_sequence`, `usage` and then applies `stop_sequences` and `max_tokens`. Scenario text over `max_tokens * 4` characters is cut and `stop_reason` becomes `"max_tokens"`. Set `stop_reason` yourself for `pause_turn`, `refusal`, `model_context_window_exceeded`. A scenario may also put `"usage": {...}` in the dict to override single usage numbers (for example `cache_read_input_tokens`).

```python
# scenarios.py
import claude_sim as sim

def weather(req):
    if sim.has_tool_result(req):
        return sim.text_response("It is 18 C in Paris.")
    if "weather" in sim.last_user_text(req).lower():
        return sim.tool_use_response("get_weather", {"city": "Paris"}, text="Let me check.")
    return None                       # fall through to the next scenario or the default

sim.register("weather", weather)
```

**Token rule** (documented, deterministic): `input_tokens = ceil(characters / 4)` over the system prompt, every text block, tool_use name plus input JSON, tool_result content and the JSON of every tool definition (minimum 1). `output_tokens = ceil(characters / 4)` of the reply blocks (minimum 1). With `stop_reason="max_tokens"` `output_tokens == max_tokens`.

**Thinking** (`config.thinking`, on by default): every reply from a Claude 5 model starts with a `thinking` block (empty text, fake signature, like display "omitted"), except `refusal` and `pause_turn` replies, forced tool calls (`tool_choice` `any` or `tool` on a model that allows it: the docs say the reply then starts with the `tool_use` block) and requests that turn thinking off where the model allows it (`{"type": "disabled"}` on Claude Opus 5 or Haiku 5.5, `{"type": "between_tools"}` on Sonnet 5.5). The real API can skip thinking on easy prompts, so lab text must never say a reply "always" starts with a thinking block: say it "can" and read blocks by `type`. Its hidden cost, `config.thinking_tokens` (8), is added to `usage.output_tokens` and reported in `usage.output_tokens_details.thinking_tokens` and counts toward `max_tokens` (so a very small limit can leave a reply with only a thinking block). Scenarios only write the visible text. Do not add thinking blocks yourself.

**Default answer** (no scenario matched): `Simulated reply: You said "<last user text>".`

**Checked like the real API (HTTP status, `error.type`)**: missing `model`, `max_tokens` or `messages` (400 `invalid_request_error`, note that the Python SDK itself raises `TypeError` for missing arguments before sending); `max_tokens < 0` (`max_tokens=0` is valid: it returns `content: []`, `stop_reason` `max_tokens` and 0 output tokens, like the real cache pre-warm request); a `role: "system"` message, which is allowed only on the models that support mid-conversation system messages, never first, right after a user turn, and last or followed by an assistant turn; tool names over 128 characters; empty `messages`; first message not `user`; two turns with the same role in a row; empty content; bad tool definitions; `tool_result` without a matching `tool_use` in the message before it; `tool_use` without `tool_result` in the next message; `stream=True` (not supported here); per-model rules from the official errors page, with its exact messages: a final assistant turn (prefill) on Claude 4.6 and later, `thinking` `disabled` or `enabled` on Opus 5.5 and the Fable models, `enabled` on Claude 4.7 and later, `between_tools` on any model but Sonnet 5.5, `adaptive` on Haiku 4.5, forced `tool_choice` (`any` or `tool`) on Fable 5.1/5.2, Opus 5.5 and Sonnet 5.5 (also on `count_tokens`), `max_tokens` above 64000 on Haiku 4.5; `temperature`, `top_p` or `top_k` on Claude Opus 4.7 and later and the Claude 5 models (the docs give no message text for this one, so the wording is the simulator's; anthropic 2.x does not even accept these arguments); unknown `model` (404 `not_found_error`, like the real API). Error bodies are `{"type":"error","error":{"type","message"},"request_id":"req_..."}`.

Also served: `client.messages.count_tokens(...)`, prompt caching, effort and Message Batches (below). Not supported: streaming, files, the models endpoint.

**Prompt caching** (`shared/claude_sim/cache.py`, from the prompt caching page): `cache_control` on tool definitions, `system` blocks and message blocks (explicit breakpoints), or one top-level `cache_control` (automatic caching: the breakpoint goes on the last cacheable block). The prefix order is tools, system, messages. Writes happen only at breakpoints. A read walks back at most 20 positions from each breakpoint for an entry an earlier request wrote. At most 4 breakpoints (the automatic one takes a slot), else 400. A 1-hour entry must come before 5-minute ones. Below the model's minimum (512 tokens on the Claude 5 models, 1,024 on Opus 4.8 / Sonnet 5 / Sonnet 4.6, 2,048 on Opus 4.7, 4,096 on Opus 4.6 / Haiku 4.5) nothing is cached and there is no error. `usage` then has `cache_creation_input_tokens` (with the `cache_creation` 5m/1h split), `cache_read_input_tokens`, and `input_tokens` = only the tokens after the last breakpoint. The three add up to `count_tokens`. A read refreshes the entry's lifetime. `max_tokens=0` pre-warms. Entries live until `reset()` (every `python main.py` starts with an empty cache, so the first request of a run writes) or until they expire on the simulator clock: `claude_sim.advance_time(301)` moves the clock 301 seconds so a 5-minute entry expires without waiting. The model is part of the prefix. Changing a tool definition invalidates everything after it; changing `tool_choice` invalidates the message part.

**Effort** (`output_config={"effort": ...}`): `low`, `medium`, `high`, `xhigh`, `max`. Default `medium` on Opus 5.5 and Haiku 5.5, `high` elsewhere. 400 for an unknown level, any effort on Haiku 4.5, `xhigh` on Opus 4.6 / Sonnet 4.6, and thinking turned off at `xhigh`/`max` on Haiku 5.5, Opus 5 and Sonnet 5.5 (wording is the simulator's). The simulator's made-up thinking cost scales with the level relative to the model's default (Opus 5.5: low 2, medium 8, high 16, xhigh 32, max 64 thinking tokens). Real thinking is not a fixed number: say so in lab text. `claude_sim.effort_of(req)` gives the level a request ran at.

**Message Batches** (`shared/claude_sim/batches.py`): `client.messages.batches.create(requests=[{"custom_id", "params"}])`, `.retrieve(id)`, `.results(id)` (a `.jsonl` stream of `{custom_id, result}`), `.cancel(id)`, `.list()`. `custom_id` must match `^[a-zA-Z0-9_-]{1,64}$` and be unique (400 at create). `processing_status` is `in_progress` until the retrieve call after `config.batch_polls` retrieves (default 1: the first retrieve still says `in_progress`, the next one ends it), so a polling loop runs at least once. `results()` itself retrieves first, so calling it too early raises `anthropic.AnthropicError` ("No `results_url`..."), like the real SDK. An invalid request becomes an `errored` result (`result.error.error.type == "invalid_request_error"`), not a failed batch. `stream`, `speed` and `max_tokens=0` are errored inside a batch. Results come back in a different order from the requests: match them by `custom_id`. Successful messages have `usage.service_tier == "batch"` (billed at 50%). The log has one entry per HTTP call (create, each retrieve, results); `claude_sim.batches.get(id)` returns the simulator's record with every request and result for checks.

**Known difference from the real API:** the real API merges two user turns (or two assistant turns) in a row. The simulator returns 400 by default so beginners find a missing assistant turn. Set `claude_sim.config.strict_alternation = False` to merge like the real API. Say so in the lab text if a task depends on it.

Model IDs accepted (from the official models page): `claude-fable-5-2`, `claude-opus-5-5`, `claude-sonnet-5-5`, `claude-haiku-5-5`, `claude-fable-5-1`, `claude-fable-5`, `claude-opus-5`, `claude-sonnet-5`, `claude-opus-4-8`, `claude-opus-4-7`, `claude-opus-4-6`, `claude-sonnet-4-6`, `claude-haiku-4-5`, `claude-haiku-4-5-20251001`. **Use `claude-opus-5-5` in ALL lab code.** Thinking is always on for Opus 5.5 (a reply can start with one or more thinking blocks, and the model may skip thinking on easy prompts), so: use `max_tokens` of at least 1024 in normal calls; read text with a `get_text` helper (or `next(..., default)`) so a reply that holds only a thinking block does not crash; never read `content[0].text`. A deliberately small `max_tokens` (messages-api tasks 3 and 5) shows that thinking tokens count toward the limit. Forced `tool_choice` (`any` or `tool`) returns 400 on Opus 5.5, so labs use `tool_choice` auto and strict tools instead.

### JavaScript: `shared/pyodide-boot.js`
```html
<script type="module">
import { bootPyodide } from "../shared/pyodide-boot.js";      // path from <lab>/index.html

const rt = await bootPyodide({
  onProgress: p => setLoading(p.text, p.percent),   // p = {stage:"py"|"pip"|"sim"|"ready", step, steps, text, percent}
  onStdout: line => term.write(line), onStderr: line => term.write(line, "err"),
});
// 1) lab behaviour: write your scenarios.py into the Pyodide file system and import it
rt.writeFile("scenarios.py", await (await fetch("./scenarios.py")).text());
rt.runPython("import sys; sys.path.insert(0, '/home/pyodide')\nimport scenarios");
// 2) every request and response, for the Requests tab
rt.onSimLog(entry => addRequestCard(entry));            // also a DOM event: window "claude-sim-log" (event.detail = entry)
// 3) run the learner's main.py like `python main.py`
const r = rt.runUserCode(editorText, "main.py");        // {ok, stdout, stderr}; errors in learner code are returned, not thrown
// 4) checks: run Python that asserts on real objects, after runUserCode
rt.simReset();                                          // before each run so the log shows only this run
</script>
```
`rt` has: `pyodide`, `version`, `runPython`, `runPythonAsync`, `writeFile(path, text)`, `readFile(path)`, `runUserCode(source, filename)`, `callPython(name, ...args)`, `onSimLog(cb)` (returns an unsubscribe function), `simLog()`, `simReset()`. After `runUserCode` the namespace of the learner's file is the Python dict `_user_ns`, so a check can do `rt.runPython("_user_ns['message'].stop_reason")` or run a longer check function with `runPythonAsync`.
Boot takes about 25 to 35 s on a normal connection (measured 28 to 30 s first visit, 24 s repeat): Pyodide 0.29.3, then `micropip.install("anthropic==2.20.0")`, then `claude_sim`. It retries on network errors and throws an `Error` with a plain message when it gives up. Show that message and a Reload button, as the MCP lab does.

## 2. Folder layout and who writes what

```
index.html                  landing page (cards). A lab worker changes ONE thing here: its own card's data-status
LABS.md  README.md          this contract, and the repo readme
shared/lab-ui/              tokens.css, lab.css, lab.js, editor.js, terminal.js: the ONE UI for every lab. Read only for lab workers
shared/brand/               Tutorials Dojo logo, favicons, fonts, BRAND.md
shared/claude_sim/          the Claude simulator (Python)
shared/pyodide-boot.js, py-core.js, py-worker.js, vendor/, ../sw.js   the runtime, self-hosted. See shared/RUNTIME.md
messages-api/               the reference lab: index.html (data only), lab_check.py, scenarios.py, demo_replies.py, lab_solution.py
<lab>/index.html            the lab page: it IMPORTS shared/lab-ui/lab.js and supplies data. No UI code, no CSS
<lab>/lab_check.py          Python check harness (copy messages-api/lab_check.py, change the helpers)
<lab>/scenarios.py          simulator scenarios for this lab (loaded into Pyodide)
<lab>/lab_solution.py       the finished main.py (a script runs it against the checks)
<lab>/screenshots/          check-proof.txt, keyboard-test.txt and the PNGs. Old versions stay local (see .gitignore)
```
Labs: `messages-api/`, `agent-loop/`, `structured-output/`, `mcp-server/`, `model-cost/`, `eval-debugging/`, `security-guardrails/`. A lab worker writes only inside its own folder. In the root `index.html` it may change exactly one line: the `data-status` of its own card, from `soon` to `ready`. Out-of-scope problems and needed changes to `shared/` go in the report (exact diff), never into `shared/`.
## 3. Build a lab on the shared UI

Every lab uses ONE shared UI: `shared/lab-ui/` (`tokens.css` = Tutorials Dojo brand tokens, `lab.css`, `lab.js`, `editor.js`, `terminal.js`). Brand rules: `shared/brand/BRAND.md`. A lab page only provides data. Do not copy CSS or UI code into a lab. If the shared UI needs a change, tell the lead. Reference lab: `messages-api/index.html`. Start by copying it.

### How a lab page is built

```html
<!doctype html><html lang="en"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover, interactive-widget=resizes-content">
<title>My lab | Tutorials Dojo</title>
<link rel="stylesheet" href="../shared/lab-ui/tokens.css"><link rel="stylesheet" href="../shared/lab-ui/lab.css">
</head><body>
<script type="module">
import { createLab, typeBlock, typeCmd, copyCmd, link, esc } from "../shared/lab-ui/lab.js";

const START = `import anthropic\n\nclient = anthropic.Anthropic()\n`;
const CODE1 = `# Task 1: say hello\nresponse = client.messages.create(\n    model="claude-opus-5-5",\n    max_tokens=1024,\n    messages=[{"role": "user", "content": "Hello"}],\n)\nprint(response.stop_reason)`;

createLab({
  id: "my-lab",                       // storage key. Progress, files and timer are saved per id
  rootPath: "../",                    // path to the repo root (logo, favicon, "All labs" link)
  title: "My lab", mainFile: "main.py", folder: "my-lab", cwd: "~/my-lab",
  start: START,                       // the starting main.py
  honesty: "Answers come from a built-in Claude simulator, so no API key is needed. The same code runs against the real API with a key.",
  files: { "scenarios.py": { url: "./scenarios.py" } },   // optional read-only side files (also written into Pyodide's folder)
  readme: "# My lab\n...",            // optional README.md text
  inspector: { title: "Requests" },   // optional second workspace tab: one card per simulator request. Leave it out for no tab
  words: ["client", "messages"],      // optional extra autocomplete words
  boot: {},                           // options passed to bootPyodide (packages, pyodidePackages, sdk, sim)
  setup: async (rt, { fetchText }) => {                  // after Python is ready: load scenarios and the check harness
    await rt.runPythonAsync(await fetchText("./scenarios.py"));
    await rt.runPythonAsync(await fetchText("./lab_check.py"));   // defines lab_check(src, code, answer) and lab_expected(code)
  },
  tasks: [
    { title: "Say hello", minutes: 3,
      todo: "# TODO 1: say hello",                  // appended to main.py when the task opens, removed when it passes
      ctx: "<p>Short context. HTML.</p>",
      steps: [ "Open <code>main.py</code>.",
               `Type this code under the TODO line.${typeBlock(CODE1)}`,      // reference code: the learner TYPES it
               `In the terminal type:${typeCmd("python main.py")}` ],
      question: { type: "text", legend: "What is the stop_reason?", placeholder: "text" },   // optional. Or {type:"radio", legend, options:[[value,label],...]}
      hint: "<p>HTML</p>",
      solution: START + "\n\n" + CODE1 + "\n",         // the full main.py after this task. Shown read-only. Never inserted
      answer: "end_turn",                              // optional: shown with the solution. Or answerFromSolution: true (calls lab_expected(solution))
      check: String.raw`need("response" in ns, "...")\nok("Nice.")`,   // Python, see below
    },
    { title: "Run it for real", final: true, /* the last task: the check button says Finish lab */ ctx: "...", steps: [...], check: "..." }
  ],
  finish: { completeTitle: "...", completeLead: "...", built: ["html per task"], local: ["pip install anthropic"], localNote: "...",
            links: [[url, title, subtitle]], forRealApi: code => code }
});
</script></body></html>
```

What the shared UI gives every lab, for free:
- Top bar with the Tutorials Dojo logo, task menu, progress pips, timer, runtime chip, End lab (summary, and "Reset lab" which erases saved progress).
- Task panel with one task at a time, Check / Previous / Next, hint, "Show solution" (opens a read-only `solution.py` tab, never inserts), inline pass or fail message in an `aria-live` region.
- **Typing, not inserting.** `typeBlock(code)` renders the reference code. Each non-comment line gets a check mark when a matching line (indentation ignored) appears in `main.py`, in order, after the `# TODO n` line. Comment and blank lines are optional. There are no Insert, Run in terminal or Copy buttons on code the learner must type. Paste and drop are blocked in the editor and the terminal ("Type it out. It's how it sticks."). Use `copyCmd(text)` only for commands the learner runs on their own machine. Use `typeCmd(text)` for commands typed in the lab terminal. It shows "You ran it" once they ran it.
- Editor: CodeMirror 6 with a plain-textarea fallback, Python highlighting, auto-indent, Tab = 4 spaces, bracket matching, soft wrap, Ctrl+/ comment, autocomplete from the file and Python names (Tab accepts, Enter never does), optional auto-close (off by default, a toggle in the status bar), a flag and tint on the `# TODO n` line, error line marker from tracebacks, undo history per file. Esc then Tab leaves the editor.
- Terminal: `python <file>`, `ls`, `cat`, `pwd`, `echo`, `history`, `pip install`, `clear`, `help`. History (Up/Down), Tab completion, Ctrl+L, "Did you mean python main.py?" for typos.
- Requests tab (when `inspector` is set): one card per simulator request with the status, a summary line (`N messages, last: assistant`), request JSON and response JSON. The simulator and the log are reset before every `python main.py`, so request IDs match the check.
- Mobile (below 1024 px): tabs Task / Editor / Terminal / Requests, an on-screen key row (Tab and `( ) [ ] { } : " ' = _ , . #`), 44 px targets.
- Loading: the task panel works while Python loads. A progress bar shows the real stage text and percent. Check turns on when Python is ready.
- Saved progress (localStorage `tdlab:<id>:v2`): task, passed tasks, answers, hints, file contents, timer. Reloading restores everything. The 3-step tour shows once (`tdlab:tour:v1`).
- Keyboard: Ctrl+Enter checks, Ctrl+Shift+Enter runs `python main.py`, Ctrl+` focuses the terminal.

### Reference: `createLab(cfg)` options
| Option | Meaning |
|---|---|
| `id` (required) | Storage key. Saved: `tdlab:<id>:v2` (progress, files, timer) and `tdlab:<id>:hist` (terminal history). The tour flag is shared: `tdlab:tour:v1`. |
| `title`, `folder`, `cwd`, `mainFile` | Page title, folder name (screen-reader label of the file tabs), the path in the terminal prompt, the file the learner edits (default `main.py`). |
| `start` | The starting text of the main file. |
| `tasks` | Array of task objects (below). |
| `honesty` | One sentence shown in the terminal, the Requests tab and on the finish screen. Above the workspace it is the tooltip of `honestyShort`. |
| `honestyShort` | A few words for the pill above the workspace, for example `Simulated Claude, no API key`. Hover or focus shows `honesty`. |
| `files` | `{ "name.py": { url } }`: read-only side files. Each one is a tab next to the main file (with a lock icon), readable with `cat`, and written into Pyodide's folder so `import name` works. There is no file explorer: the tab row is the file list, in the order main file, side files, `README.md`. |
| `readme`, `words` | README.md text. Extra autocomplete words. |
| `inspector` | `{ title, short, empty }` adds the Requests tab (one card per simulator request). `short` is the phone tab label when `title` is too long for one line. Leave it out when the lab has no Claude calls (the MCP lab). |
| `boot` | Passed to `bootPyodide`: `packages`, `pyodidePackages`, `sdk:false`, `sim:false`. The MCP lab uses `{ packages: ["fastmcp==4.2.9"], sdk: false, sim: false }`. |
| `setup(rt, { fetchText })` | Runs once Python is ready: load `scenarios.py` and `lab_check.py` with `rt.runPythonAsync`. |
| `checkFn`, `expectedFn` | Python function names for the check and the "expected answer" (defaults `lab_check`, `lab_expected`). |
| `tour`, `noTour` | Replace the 3-step tour, or turn it off. |
| `finish` | `completeTitle`, `completeLead`, `built` (one HTML line per task), `local` (commands for their machine), `localNote`, `links` (`[url, title, subtitle]`), `forRealApi(code)` (the file as downloaded: drop lab-only parts). |
| `quiz` | Exam practice on the finish screen: `{ intro?, items: [{ domain, skill, q, code?, ask?, options: [[value, html], ...], answer, why }] }`. `q` is the scenario (HTML), `code` an optional snippet shown as a code block (plain text), `ask` the question line, `why` the rationale shown after Check answer: say why the best answer is right and why each other option is wrong. `domain` and `skill` are the exam guide's domain and objective names. Answers are saved. The finish screen shows "N of M Exam questions right". |

### Reference: task fields
`title`, `minutes`, `final` (the last task: the button says Finish lab), `todo` (the marker line, see below), `ctx` (HTML), `steps` (array of HTML), `question` (`{type:"text"|"radio", legend, placeholder | options}`, the Investigate answer), `hint` (HTML), `solution` (the full main file after this task, shown read-only), `answer` or `answerFromSolution` (shown with the solution), `check` (Python source). PRIMM adds `stage`, `mode`, `predict`, `requirements`, `starter` and `paste` (next section).

`todo` is a comment line such as `# TODO 3: keep the conversation going`. The UI appends it to the main file (after two blank lines) when the task opens and removes it when the task passes. It gets an orange flag and a tint in the editor. **"Go to the TODO line" puts the cursor on a fresh empty line right under the marker**, so the marker is never overwritten. If code is already typed under the marker, the button goes to the end of that code instead. The learner types under the marker. Every task of a lab needs its own `todo`. A lab without markers can omit `todo` (the cursor then goes to the end of the file).

### Reference: PRIMM fields (Predict, Run, Investigate, Modify, Make)
Every lab follows PRIMM over its 7 tasks: tasks 1–2 Predict and Run (guided typing), tasks 3–4 Investigate (read real output and the Requests tab), task 5 Modify and tasks 6–7 Modify and Make (guided typing of the new code, each with a multiple-choice question). All 7 tasks show the code to type. The shared UI renders all of it from these task fields:

| Field | Meaning |
| --- | --- |
| `stage` | `"predict"`, `"run"`, `"investigate"`, `"modify"`, `"make"`, or an array of them. Shown in the line above the title ("Task 1 of 7 · Predict and run · about 4 min"). |
| `mode` | `"guided_type"` (default): the learner types the `typeBlock` code, paste is off. `"open_edit"`: no line hints. The learner writes the code from `requirements` (and an optional `starter`), paste is on, and the check judges behaviour only. No current lab uses `open_edit`: learners found writing their own code too hard, so tasks 6–7 are `guided_type` too. The mode stays in the shared UI. |
| `predict` | `{ type: "radio"\|"text", legend: html, options: [[value, labelHtml], ...], placeholder, answer: value \| [values], explain: html, revealOn: "run"\|"lock" }`. Shown above "What to do". Check stays off until the learner locks in a prediction. It is revealed (right or wrong, then `explain`) when they run `python …` / `fastmcp …` in the terminal (`revealOn: "run"`, the default), right away (`"lock"`), or when the check passes. Any other `revealOn` value is the lab's own: the terminal does not reveal it, and the lab calls `lab.revealPredict()` (the MCP lab uses `"inspector"` with a `revealIf` test). Text answers compare case-insensitively, with quotes and extra spaces ignored. |
| `requirements` | Array of HTML lines for an `open_edit` task. Rendered as a checklist. A check can tick each line (see `mark` below). All lines tick when the check passes. |
| `starter` | Code placed under the `todo` marker when the task opens (and on Reset task). Use it for partial code in Modify/Make tasks. |
| `paste` | `false` turns paste off even in an `open_edit` task. |
| `test` | Test-only, never shown: `{ alt: [main files], bad: [main files] }`. `tools/test/labs-worker.mjs` checks that every `alt` passes (a different correct solution, with other names, order or style) and every `bad` fails (the untouched starter, a near miss). Every `open_edit` task needs at least one `alt` and two `bad`. MCP lab only: `rpc: [[method, paramsJson], ...]` is sent through `lab_rpc` before the check (what the Inspector buttons do). |

Predict prompts ask about something the learner can see once they run the code (a `stop_reason`, which tool Claude picks, the shape of a JSON-RPC reply). They are never graded: a wrong prediction is fine and the reveal says why. The finish screen shows "N of M predictions right".

**Requirement ticks from the check.** Add this pattern to the lab's `lab_check.py`: keep a `REQS` list in `env`, give checks `mark(i, cond)` (sets `REQS[i] = bool(cond)` and returns `cond`), and add `"reqs": REQS` to the JSON when any entry is set. Call `mark` for every requirement before the first `need`, so the checklist shows everything that is met or missing at once:
```python
mark(0, callable(ns.get("get_text")))
mark(1, ...)
need(all(REQS), "...")   # or one need per requirement, with a specific hint
```
`open_edit` checks must accept any correct code: run it, call its functions with your own inputs and fake replies (`mk`, `TEXT`, `TOOL`), read `LOG`, and use `ast` for structure (a decorator exists, a function is defined). Never compare source lines.

**Runs that bypass the shared terminal.** Predictions reveal on a terminal run through `onRan`. A lab with its own run button (the MCP Inspector, for example) calls `lab.revealPredict()` after it runs the server.

### Reference: typing helpers (strings of HTML for `steps`)
- `typeBlock(code, { file, goto })`: the reference code. Each non-comment, non-blank line gets a check mark when a line with the same text (indentation and trailing spaces ignored) appears in the main file, in order, after the `todo` line. Comments and blank lines are optional. You can put more than one `typeBlock` in a task. `goto: false` hides the "Go to the TODO line" button. The header has two icon buttons: Copy and Go to the TODO line (no line counter; a thin bar shows progress). Copy asks first ("Typing it is what makes it stick. Are you sure?"); "Yes, copy it" copies the code and turns paste on for that task only.
- `typeCmd(cmd)`: a command typed in the lab terminal. It shows "You ran it" after the learner ran it (spaces are normalised).
- `copyCmd(cmd)`: Copy button. Only for commands on the learner's own machine.
- `link(href, label)`, `esc(text)`.

### Porting checklist (do these in order)
1. Copy `messages-api/` as `<lab>/`: keep `index.html`, `lab_check.py`, `scenarios.py`. Delete the Messages API content. Keep the shell (`createLab`, `files`, `setup`, `finish`).
2. Write the starting file and one `typeBlock` per task. Every line the learner must type is in a `typeBlock`. Put explanations next to it (`<ul class="explain">` is styled).
3. Write `check` for each task against real objects with `need` and `ok`. Add `mk`, `THINK`, `TEXT`, `TOOL` style helpers in `lab_check.py` when the check needs fake replies.
4. Put the finished file in `lab_solution.py` and run the whole thing through your checks in a script (the e2e does this by typing it).
5. Run the e2e (section 6). Fix everything it finds. Do not touch `shared/`.
### The check (Python)
`lab_check(src, code, answer)` is a Python function the page defines in `setup`. It runs the learner's `code` in a fresh namespace after `claude_sim.reset()`, then runs the task's check `src` with these names in scope: `ns` (the file's variables), `CODE`, `ANSWER`, `OUT`, `LOG` (the simulator log), and your own helpers. `need(cond, hint)` fails with a hint. `ok(msg)` passes. `{{text}}` in a message becomes inline code. It returns JSON `{"ok": true, "msg": ...}` or `{"ok": false, "hint": ...}`. Copy `messages-api/lab_check.py` and change the helpers. If a check needs the answer shown with the solution, define `lab_expected(code)`.
Checks assert on real objects (`ns["response"].stop_reason`, `LOG[-1]["request"]`). Matching source text may only improve a hint. Typed code must pass: typed indentation is what the editor produces, so check behaviour, not spacing.

### Calls the shared UI makes on `bootPyodide`'s result (keep to this API)
`rt.runPythonAsync`, `rt.writeFile`, `rt.runUserCode`, `rt.simReset`, `rt.onSimLog`, `rt.callPython`. All of them are awaited, so they may be async.
## 4. Content rules

- **Typing rule:** learners TYPE all code and commands. No "Insert into main.py", no "Run in terminal" and no Copy button on anything they must type. Commands always use `typeCmd(...)`. `copyCmd(...)` (with a Copy button) is only for the final "run it on your own machine" commands. "Show solution" only opens a read-only tab.
- **PRIMM rule:** `guided_type` tasks (all 7 tasks; tasks 3–7 each have a question) show the exact code with `typeBlock(...)`, and paste is blocked in the editor and the terminal, unless the learner confirms the Copy button's "Are you sure?" for that task. Checks still judge what the code does, not its exact text. `open_edit` tasks (requirements, not lines, paste on) are supported but not used; if one is added back, it must come after the guided tasks on the same API. A task may still ask for one small answer (a number or a stop reason) to prove they read the output.
- **Model rule:** all lab code uses `claude-opus-5-5`. Thinking is always on (replies can start with thinking blocks), so use `max_tokens` of at least 1024 (except on purpose in a task that teaches the limit), read text with a `get_text` helper that skips non-text blocks (never `content[0].text`), and never force `tool_choice` `any` or `tool` (400 on Opus 5.5). Teach `tool_choice` auto with strict tools instead.
- 5 to 7 tasks, about 20 minutes. Each task has: short context, numbered instructions, a hint, a solution, and a Check with a specific failure hint for the likeliest mistakes.
- **Checks assert on real objects, not strings.** Run the learner's file with `runUserCode`, then read `_user_ns` and `claude_sim.log`. Examples: `isinstance(_user_ns["message"], anthropic.types.Message)`, `message.stop_reason == "tool_use"`, `claude_sim.log[-1]["request"]["max_tokens"] == 50`, `json.loads(text)` and then check keys. Matching source text is only allowed to give a better hint, never to decide pass or fail.
- Every task teaches something the exam tests. Verify every API fact against the live docs (platform.claude.com/docs, formerly docs.claude.com and docs.anthropic.com). Use current model IDs. Name the exam domain and weight in the lab intro.
- The final task is "Run it for real": `pip install anthropic`, set `ANTHROPIC_API_KEY`, run the same file, plus links to the docs. The same code must work unchanged with a real key.
- **Honesty note (show it in the UI, near the top of the workspace and on the finish screen):** "Answers come from a built-in Claude simulator, so no API key is needed. The same code runs against the real API with a key."
- House style: plain English, short sentences, no em dashes, no jargon without a five-word definition.
- **Exam practice rule (`quiz`):** every lab ends with 5 scenario questions in the style of the exam guide's sample questions (section 7 of the guide): a short real-world scenario, then "Which change most directly fixes...?" or similar, four options, one best answer. Distractors must be plausible fixes a developer might really try (raise a limit, retry, switch models, force a tool, add a prompt line), each wrong for a reason the rationale states. Cover the lab's exam objectives (name the domain and skill exactly as the guide does), and include at least one "find the defect in this code" item with a `code` snippet. Rotate the position of the best answer. Every fact in a question must be checked against the live docs, like the tasks. These are practice items written for this lab, never real exam content.

## 5. Exam facts for the cards and intros

Exam: Claude Certified Developer, Foundations (CCDV-F), Anthropic. Eight domains. The blueprint changed on 7 December 2026. Weights from Anthropic's official exam guide, version 1.1, effective 7 December 2026 (70 items, 60 scored, 120 minutes, pass at a scaled 720 of 1,000): https://cc.sj-cdn.net/instructor/6nizmqk8tpzpfjvt6qmmav7rh/public/1794946771/Claude_Certified_Developer_-_Foundations_Exam_Guide_Updated_Dec_7.pdf

| Domain | From 7 Dec 2026 | Before (v1.0, July 2026) |
|---|---|---|
| Applications and Integration | 20% | 33.1% |
| Agents and Workflows | 17% | 14.7% |
| Prompt and Context Engineering | 15% | 11.0% |
| Model Selection and Optimization | 12% | 16.8% |
| Eval, Testing, and Debugging | 10% | 2.6% |
| Tools and MCP | 10% | 10.6% |
| Claude Code | 8% | 3.1% |
| Security and Safety | 8% | 8.1% |

Lab to domain: `messages-api` = Applications and Integration (20%), `agent-loop` = Agents and Workflows (17%), `structured-output` = Prompt and Context Engineering (15%, grounding and citations, strict schema validation), `mcp-server` = Tools and MCP (10%), `model-cost` = Model Selection and Optimization (12%), `eval-debugging` = Eval, Testing, and Debugging (10%), `security-guardrails` = Security and Safety (8%). Claude Code (8%) has no lab: it runs on the learner's machine. Objective coverage: `EXAM-MAP.md`. The exam is 70 questions (60 scored) in 120 minutes from 7 December 2026, pass mark 720 of 1000.

## 6. Test and screenshot requirements

- Serve the repo root: `python -m http.server 8000` from the repo root, test over http (paths must behave like GitHub Pages).
- Puppeteer e2e (install `puppeteer-core` in `$env:TEMP`, Chrome at `C:/Program Files/Google/Chrome/Application/chrome.exe`): every task passes with the shown code and fails with a useful hint for at least 2 wrong versions of each coding task. Save the output to `<lab>/screenshots/check-proof.txt`. Zero console errors (the shared UI links its own favicon, so there is no `/favicon.ico` 404 any more). Also run once with every non-localhost request blocked: the lab must still work (everything is self-hosted).
- Screenshots of every task, taken by really passing it, at 1440x900 and 390x844, plus 1280x800 for two tasks, in `<lab>/screenshots/`. Open them with `read_file` and fix anything clipped. Keep each image under 5 MB and under 2000 px per side.
- Keyboard test: Tab order, Ctrl+Enter, Ctrl+Shift+Enter, Esc then Tab out of the editor. Save to `<lab>/screenshots/keyboard-test.txt`.
- Run `python shared/claude_sim/tests/run_tests.py` if you suspect a simulator problem. Do not edit `shared/`. Tell the lead what you need. The e2e must TYPE the code with `page.keyboard.type` (no setValue or inserts), type commands in the terminal, and assert that the `# TODO n` comment line is still intact before the typed code starts.
