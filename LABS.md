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

**Default answer** (no scenario matched): `Simulated reply: You said "<last user text>".`

**Checked like the real API (HTTP status, `error.type`)**: missing `model`, `max_tokens` or `messages` (400 `invalid_request_error`, note that the Python SDK itself raises `TypeError` for missing arguments before sending); `max_tokens < 1`; empty `messages`; first message not `user`; two turns with the same role in a row; empty content; bad tool definitions; `tool_result` without a matching `tool_use` in the message before it; `tool_use` without `tool_result` in the next message; `stream=True` (not supported here); unknown `model` (404 `not_found_error`, like the real API). Error bodies are `{"type":"error","error":{"type","message"},"request_id":"req_..."}`.

Also served: `client.messages.count_tokens(...)`. Not supported: streaming, batches, files, the models endpoint, prompt caching effects (usage cache fields are 0 unless a scenario sets them).

**Known difference from the real API:** the real API merges two user turns (or two assistant turns) in a row. The simulator returns 400 by default so beginners find a missing assistant turn. Set `claude_sim.config.strict_alternation = False` to merge like the real API. Say so in the lab text if a task depends on it.

Model IDs accepted (from the official models page): `claude-fable-5-2`, `claude-opus-5-5`, `claude-sonnet-5-5`, `claude-haiku-5-5`, `claude-fable-5-1`, `claude-fable-5`, `claude-opus-5`, `claude-sonnet-5`, `claude-opus-4-8`, `claude-opus-4-7`, `claude-opus-4-6`, `claude-sonnet-4-6`, `claude-haiku-4-5`, `claude-haiku-4-5-20251001`. Use `claude-sonnet-5-5` or `claude-haiku-5-5` in lab code unless the task is about model choice.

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
Boot takes about 15 to 25 s on a normal connection: Pyodide 0.29.3, then `micropip.install("anthropic==2.20.0")`, then `claude_sim`. It retries on network errors and throws an `Error` with a plain message when it gives up. Show that message and a Reload button, as the MCP lab does.

## 2. Folder layout and who writes what

```
index.html                  landing page (foundation worker). A lab worker changes ONE thing here: its own card status
LABS.md  README.md          foundation worker
shared/                     claude_sim/, pyodide-boot.js, sim-smoke.html. Read only for lab workers
mcp-server/                 the finished MCP lab (index.html, lab.py, screenshots/). Do not change
<lab>/index.html            the whole lab UI (inline CSS and JS, like the MCP lab)
<lab>/lab_solution.py       the finished main.py
<lab>/scenarios.py          the simulator scenarios for this lab (loaded into Pyodide)
<lab>/screenshots/          check-proof.txt, keyboard-test.txt and the PNGs. Old versions stay local (see .gitignore)
```
Labs: `messages-api/`, `agent-loop/`, `structured-output/`. A lab worker writes only inside its own folder. In the root `index.html` it may change exactly one line: the `data-status` attribute of its own card, from `soon` to `ready` (the card is `<article class="card" data-lab="<folder>" data-status="soon">`). Out-of-scope problems go in the report.

## 3. Start from the MCP lab

Copy `mcp-server/index.html` to `<lab>/index.html` and change it. Keep identical: the look (colors, fonts, spacing, radii), top bar (TD mark, title, timer, "Task n of N" menu, progress, runtime chip, End lab), the task panel (context, Instructions card, question, hint, solution, fixed footer with Check / Previous / Next, inline pass or fail message), the workspace (explorer, CodeMirror editor, terminal, status bar), mobile tabs below 1024 px, code blocks with Copy and Insert buttons, the finish screen, ARIA, and the keyboard shortcuts: Ctrl+Enter checks, Ctrl+Shift+Enter runs `python main.py`, Ctrl+` focuses the terminal.

What to replace:
- File `server.py` becomes `main.py`. Read-only side files may show `scenarios.py` (so learners see how answers are made) and `README.md`.
- The MCP Inspector tab becomes a **Requests** tab: one card per simulator request, newest first, with `POST /v1/messages`, the HTTP status badge, and the request JSON and response JSON pretty printed (collapsible). Keep a badge for new entries. The Messages tab can go.
- Terminal commands: `python main.py` (runs the editor file with `runUserCode`, prints stdout, prints errors like Python does), `ls`, `cat <file>`, `clear`, `help`. Up and Down history and Tab completion stay.
- The runtime banner steps: use `p.text` from `bootPyodide` ("Step 1 of 3: Loading Python...").
- The `py-install`, `py-lab`, `py-extra` scripts and the `fastmcp` workarounds: delete them. Boot with `bootPyodide`.
- The check: keep the `lab_check` idea. It is Python that runs after the learner's file, builds results from real objects and returns a pass message or a specific failure hint.
- Update paths: `../shared/pyodide-boot.js`, `./scenarios.py`, `./lab_solution.py`.

## 4. Content rules

- **Beginner rule:** every task shows the exact code to type, with **Copy** and **Insert into main.py** buttons (Insert replaces a `# TODO n` marker and highlights the new lines, and pressing it twice does not add it twice). No task asks the learner to invent code. A task may ask for one small answer (a number or a stop reason) to prove they read the output.
- 5 to 7 tasks, about 20 minutes. Each task has: short context, numbered instructions, a hint, a solution, and a Check with a specific failure hint for the likeliest mistakes.
- **Checks assert on real objects, not strings.** Run the learner's file with `runUserCode`, then read `_user_ns` and `claude_sim.log`. Examples: `isinstance(_user_ns["message"], anthropic.types.Message)`, `message.stop_reason == "tool_use"`, `claude_sim.log[-1]["request"]["max_tokens"] == 50`, `json.loads(text)` and then check keys. Matching source text is only allowed to give a better hint, never to decide pass or fail.
- Every task teaches something the exam tests. Verify every API fact against the live docs (platform.claude.com/docs, formerly docs.claude.com and docs.anthropic.com). Use current model IDs. Name the exam domain and weight in the lab intro.
- The final task is "Run it for real": `pip install anthropic`, set `ANTHROPIC_API_KEY`, run the same file, plus links to the docs. The same code must work unchanged with a real key.
- **Honesty note (show it in the UI, near the top of the workspace and on the finish screen):** "Answers come from a built-in Claude simulator, so no API key is needed. The same code runs against the real API with a key."
- House style: plain English, short sentences, no em dashes, no jargon without a five-word definition.

## 5. Exam facts for the cards and intros

Exam: Claude Certified Developer, Foundations (CCDV-F), Anthropic. Eight domains. The blueprint changed on 7 December 2026. Weights from the 7 December guide (third-party summary of the two official guides, check against the official PDF in the Anthropic Partner Academy before publishing):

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

Lab to domain: `messages-api` = Applications and Integration (20%), `agent-loop` = Agents and Workflows (17%), `structured-output` = Prompt and Context Engineering (15%, grounding and citations, strict schema validation), `mcp-server` = Tools and MCP (10%). The exam is 70 questions (60 scored) in 120 minutes from 7 December 2026, pass mark 720 of 1000.

## 6. Test and screenshot requirements

- Serve the repo root: `python -m http.server 8000` from the repo root, test over http (paths must behave like GitHub Pages).
- Puppeteer e2e (install `puppeteer-core` in `$env:TEMP`, Chrome at `C:/Program Files/Google/Chrome/Application/chrome.exe`): every task passes with the shown code and fails with a useful hint for at least 2 wrong versions of each coding task. Save the output to `<lab>/screenshots/check-proof.txt`. No console errors (a 404 for `/favicon.ico` is fine).
- Screenshots of every task, taken by really passing it, at 1440x900 and 390x844, plus 1280x800 for two tasks, in `<lab>/screenshots/`. Open them with `read_file` and fix anything clipped. Keep each image under 5 MB and under 2000 px per side.
- Keyboard test: Tab order, Ctrl+Enter, Ctrl+Shift+Enter, Esc then Tab out of the editor. Save to `<lab>/screenshots/keyboard-test.txt`.
- Run `python shared/claude_sim/tests/run_tests.py` if you suspect a simulator problem. Do not edit `shared/`. Tell the lead what you need.
