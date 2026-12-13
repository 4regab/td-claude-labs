# Build your first MCP server with Python (FastMCP)

This lab lives in `mcp-server/`. See the repo root `README.md` and `LABS.md` for the other labs and the shared contract.

The learner builds a real FastMCP server in the browser, runs it from a lab terminal, and calls it from an MCP Inspector with a raw JSON-RPC **Messages** view. Exam domain: **Tools and MCP (10%)**.

## Run it
Serve the repo root over http (for example `python -m http.server 8000`) and open http://localhost:8000/mcp-server/. Loading Python and fastmcp takes about 25 seconds the first time. The task text is readable straight away.

## Files
- `index.html`: the lab data (tasks, checks, test probes) on the shared UI (`shared/lab-ui/lab.js`), plus what only this lab adds: the Inspector and Messages panes, the `fastmcp` terminal commands, the Stop server button, and the code that keeps each later TODO above the main block.
- `lab_check.py`: the Python side. Browser stand-ins for FastMCP, a tap that copies every JSON-RPC message into the Messages log, one long-lived client session for the Inspector (`lab_start`, `lab_stop`, `lab_rpc`, `lab_drain`, `lab_inspect`), and `lab_check(src, code, answer)`, which runs the learner's `server.py` and the task's check against a real fastmcp `Client`. Checks get `tools()`, `resources()`, `templates()`, `call()`, `read()`, `LAB.log` (the running server's messages), `has_main(CODE)`, `main_last(CODE)` and `mark(i, cond)` for requirement ticks.
- `lab_solution.py`: the finished `server.py` after task 7.

## Tasks (PRIMM: Predict, Run, Investigate, Modify, Make)
| # | Stage | Mode | What the learner does | Predict |
|---|---|---|---|---|
| 1 | Predict, run | guided_type | Types `mcp = FastMCP("Study Helper")` and the tool `get_exam_info`, runs `fastmcp run server.py`. | Where the tool's `description` in `tools/list` comes from (the docstring). |
| 2 | Predict, run | guided_type | Types the tool `days_until_exam`, the resource `exam://codes` and the main block, reads the input schema and the resource in the Inspector. | What the schema says for a `str` hinted date (`{"type": "string"}`). |
| 3 | Investigate | guided_type | Reads the handshake in Messages and answers which capabilities the server advertises (logging, prompts, resources, tools). | The first method of a session (`server/discover`; `initialize` up to 2025-11-25). |
| 4 | Investigate | guided_type | Calls tools in the Inspector with good and bad input, reads a resource, and answers which call came back with `isError: true`. | What `get_exam_info("XYZ")` returns (a normal result with `isError: false`). Revealed by that Inspector call. |
| 5 | Modify | open_edit | Starter: a teammate's `check_score` under `# TODO 5`. Makes it raise `ToolError` for an unknown code and a score outside 100 to 1000, while good input still works. | What the starter returns for score 5000 (`passed: true`: a type hint checks the type, not the value). Revealed by that Inspector call. |
| 6 | Make | open_edit | Writes the tool `add_note(code, note) -> int` from requirements only. | none |
| 7 | Make (final) | open_edit | Writes the resource template `notes://{code}` that reads the notes, from requirements only. | none |

Running it on a real machine (`pip install fastmcp`, the official Inspector, Claude Desktop) is on the finish screen, not a task.

### How the checks judge open_edit tasks
Tasks 5 to 7 are judged by behaviour through real fastmcp, never by source lines: the check lists tools and templates, reads schemas, calls the tools with its own good and bad input (`XYZ-999`, scores 5000, 50, 100, 1000 and the passing score, blank notes), and reads `notes://SAA-C03`, `notes://AIF-C01` and `notes://XYZ-999`. Each task has `test.alt` (other correct solutions, for example `ValueError` instead of `ToolError`, pydantic `Field(ge=100, le=1000)`, a `defaultdict`, a list-returning resource) and `test.bad` (the untouched start of the task and near misses such as returning an error dict, an off-by-one range, saving blank notes, a wrong URI). `tools/test/labs-worker.mjs` proves every `alt` passes and every `bad` fails.

### Lab-specific behaviour on top of the shared engine
- **TODO above the main block.** From task 2 on the main block must stay last. The shared UI appends a TODO line (and task 5's starter) at the end of the file when a task opens and on Reset task. `moveTodo` moves the TODO line and everything under it above the main block and its comment. "Go to the TODO line" puts the cursor under the TODO, or at the end of the code there, never inside the main block.
- **Predictions revealed by the Inspector.** The shared terminal reveals a prediction on `fastmcp ...` or `python ...`. Inspector calls also reveal it (`lab.revealPredict()`). Tasks 4 and 5 use this lab's own `predict.revealOn: "inspector"` with a `revealIf(kind, name, args, result)` test: only the matching Inspector call (or a passing check) reveals them, and starting the server in the terminal does not.

## Runtime
Real `fastmcp` 4.2.9 (MCP protocol 2026-07-28) runs in Pyodide 0.29.3 (Python 3.13), installed with `micropip`. Three stand-ins, none visible in the learner's code: a mock `watchfiles` (no browser build), an empty `fcntl` (stdio only), and sync tools run inline (browsers have no threads). `fastmcp run` and `python server.py` cannot open stdio in a tab, so they connect FastMCP's own in-memory client; the Inspector and Messages use that connection. Real stdio and HTTP transports run only on the learner's machine.

Facts the tasks rely on, all seen in the real messages: the session starts with `server/discover` (no `initialize` in 2026-07-28); the reply advertises `logging`, `prompts`, `resources` and `tools` capabilities even without prompts; `tools/list` gives `name` from the function, `title` from the name, `description` from the docstring, `inputSchema` from the type hints; a returned error dict is `isError: false`; an exception is `isError: true`; an unknown resource is a JSON-RPC `error` (code -32602).

## Exam data (sample data in the lab)
From the aws.amazon.com/certification pages: SAA-C03 65 questions, 130 min, pass 720; CLF-C02 65 questions, 90 min, pass 700; AIF-C01 65 questions, 90 min, pass 700 (scaled scores 100 to 1000). Labelled sample data in the code. Re-check before publishing.

## Test
```
cd <folder with puppeteer-core> && node <repo>/tools/test/labs-worker.mjs mcp-server
```
