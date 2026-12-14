# Tutorials Dojo hands-on labs for CCDV-F (proposal demo)

Guided, in-browser labs for the Claude Certified Developer, Foundations (CCDV-F) exam. Each lab is a cloud-lab style workspace: one task at a time on the left, and on the right an editor, a terminal and automatic checks. Everything runs in the browser tab. No account, no API key.

Live: https://4regab.github.io/td-claude-labs/

Every lab follows PRIMM over 7 tasks: predict and run (guided typing), investigate (real output and requests), then modify and make (guided typing of the new code, each with a multiple-choice question, checked by what the code does). The task panel and the workspace are split by a draggable divider.

| Lab | Folder | Exam domain (weight from 7 Dec 2026) | Status |
|---|---|---|---|
| Your first Claude Messages API call | `messages-api/` | Applications and Integration, 20% | ready |
| Build an agent loop by hand | `agent-loop/` | Agents and Workflows, 17% | ready |
| Structured output you can trust | `structured-output/` | Prompt and Context Engineering, 15% | ready |
| Build your first MCP server with Python | `mcp-server/` | Tools and MCP, 10% | ready |
| Cut the cost of a Claude app | `model-cost/` | Model Selection and Optimization, 12% | ready |
| Test and debug a Claude feature | `eval-debugging/` | Eval, Testing, and Debugging, 10% | ready |
| Defend an agent against prompt injection | `security-guardrails/` | Security and Safety, 8% | ready |

## Run it
Serve the repo root over http and open the landing page. The new labs use an ES module, which browsers do not load from `file://`.

```
python -m http.server 8000
```
Then open http://localhost:8000/. (`mcp-server/index.html` also works from `file://`. `serve.ps1` does the same as the command above.) The first load needs the internet (Pyodide from cdn.jsdelivr.net, packages from PyPI, CodeMirror from esm.sh, fonts from Google Fonts) and takes 15 to 30 seconds. The task text is readable straight away.

## What is in the repo
- `index.html`: the landing page. One card per lab. A card's `data-status` attribute (`soon` or `ready`) switches its badge and link.
- `LABS.md`: the contract for building a lab. It starts with the simulator API.
- `EXAM-MAP.md`: which lab task or exam-practice question covers each objective in the CCDV-F exam guide, and the gaps that remain.
- `mcp-server/`: the finished MCP lab (real `fastmcp` on Pyodide). Its own README explains it.
- `shared/claude_sim/`: a Claude Messages API simulator for the Claude labs (see below).
- `shared/pyodide-boot.js`: the loader every Claude lab uses (Pyodide 0.29.3, progress, `anthropic` install, simulator, a runner for the learner's file).
- `shared/sim-smoke.html`: a small page that boots all of that and prints one simulated response. `shared/sim-smoke-proof.txt` is the headless run.
- `screenshots/landing/`: landing page captures at 1440x900, 1280x800 and 390x844.
- Local only (git-ignored): `index_v1.html`, `index_v3.html`, `screenshots/v2/` and old captures.

## The Claude simulator (honest version)
The Claude labs use the **real `anthropic` Python SDK 2.20.0**, installed with micropip in Pyodide 0.29.3 (Python 3.13). The SDK's HTTP client gets a mock transport (`httpx2.MockTransport`, the SDK 2.x HTTP library) that answers with JSON in the shape of the real Messages API. So learners write normal code, `client = anthropic.Anthropic()` then `client.messages.create(...)`, and read real response objects. The same file runs against the real API with a key, because `claude_sim.install()` is only called inside the browser.

- Requests are checked like the real API (missing `max_tokens`, bad roles, `tool_result` without `tool_use`, unknown model, and so on) and errors have the real JSON shape and HTTP status.
- The default answer is a deterministic echo. Each lab registers its own behaviour with `claude_sim.register(name, handler)` in its `scenarios.py`.
- Token counts are approximate: one token per 4 characters.
- Every request and response is logged and sent to the page, for the labs' "Requests" tab.
- Also simulated: prompt caching (breakpoints, cache writes and reads in `usage`, 5-minute and 1-hour TTLs), effort levels, and Message Batches (create, poll, results by `custom_id`). Not simulated: streaming and files. Two known differences from the real API are listed in `LABS.md`.
- Tests: `shared/claude_sim/tests/` (85 tests, run in CPython and in Pyodide; output saved in `pyodide-test-output.txt`). Run `python shared/claude_sim/tests/run_tests.py` after `pip install anthropic==2.20.0`.

## Versions and facts (checked while building)
- Model IDs and stop reasons from the Claude API docs (platform.claude.com/docs): `end_turn`, `max_tokens`, `stop_sequence`, `tool_use`, `pause_turn`, `refusal`, `model_context_window_exceeded`. Current models: `claude-fable-5-2`, `claude-opus-5-5`, `claude-sonnet-5-5`, `claude-haiku-5-5`.
- Exam weights, item count (70, of which 60 are scored), time limit (120 minutes) and pass mark (scaled 720 of 1,000) are from Anthropic's official CCDV-F exam guide, version 1.1, effective 7 December 2026: https://cc.sj-cdn.net/instructor/6nizmqk8tpzpfjvt6qmmav7rh/public/1794946771/Claude_Certified_Developer_-_Foundations_Exam_Guide_Updated_Dec_7.pdf . The v1.0 weights for exams before that date differ (for example Applications and Integration was 33.1%).
- Newer Pyodide 314.x failed with `cryptography` in the MCP lab, so every lab pins Pyodide 0.29.3.

## Brand
The labs use the design system of the Tutorials Dojo lab family (TD SystemDesign Lab, TD MergeLab): Geist and Geist Mono, TD Blue `#0984e3` as the one accent, slate paper, a navy editor and terminal, and the four-state progress mark. The logo is the official Tutorials Dojo PNG. Rules and tokens: `shared/brand/BRAND.md` and `shared/lab-ui/tokens.css`.
