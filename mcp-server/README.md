# Guided MCP lab demo (proposal)

This lab lives in `mcp-server/`. See the repo root `README.md` for the other labs.

A proposal demo of a guided, in-browser hands-on lab: **Build Your First MCP Server with Python (FastMCP)**. It is built like a cloud lab (KodeKloud and PlayCloud style): one task at a time on the left, and on the right a cloud-IDE workspace with a file explorer, a CodeMirror editor, a real terminal, an MCP Inspector window and a Messages log.

## Run it
- Open `index.html` in Chrome. It works from `file://`, so no web server is needed.
- If your browser blocks `file://`, run `./serve.ps1` from the repo root and open http://localhost:8000/mcp-server/.
- Needs internet on first load (Pyodide from cdn.jsdelivr.net, `fastmcp` from PyPI, CodeMirror 6 from esm.sh, Inter and JetBrains Mono from Google Fonts). Loading takes about 25 seconds. The task text is readable straight away.

## Files
- `index.html`: the whole lab (inline CSS and JS, plus the Python runtime code). This is version 2.
- `index_v1.html`: the first version (accordion layout), kept as a backup.
- `index_v3.html`: the lab before the task 6 rewrite (backup).
- `lab.py`: the finished `server.py` a learner ends up with: 2 tools, the `exam://codes` resource from task 6 and the optional bonus prompt. The same resource and prompt code was run on the real `fastmcp 4.2.9` in the browser runtime (the test reads the resource and renders the prompt).

## Task 6 (beginner version)
Task 6 is now "Add a resource". It shows the full code to paste. The **Insert into server.py** button replaces the `# TODO 6` comment above the main block with the code and highlights the new lines (pressing it again does not add it twice). The learner restarts the server, reads `exam://codes` in the Inspector and answers how many codes it lists (3). The check passes when the `exam://codes` resource exists, returns non-empty text and the answer is right. The prompt is an optional "Bonus (not checked)" box with its own Insert button. Tasks 2 and 5 now also show the exact three lines (`@mcp.tool`, the `def` line, the docstring) to put in place of the old `def` line.
- `screenshots/`: captures of the current version (1440x900, 1280x800, 390x844) with the check proofs (`check-proof*.txt`) and keyboard tests (`keyboard-test*.txt`). `move-e2e.txt` shows the lab still loads and passes tasks 1 and 2 after moving to `mcp-server/`.

## Layout (v2)
- **Top bar:** TD mark, lab title, lab timer, "Task 2 of 7" (opens a task list; later tasks stay locked until the one before passes), progress, runtime status, End lab (asks first, then shows a summary).
- **Left, task panel (about 32%):** one task at a time. Short context, an Instructions card with a numbered checklist, a question when the task has one, Take hint (inline), Show solution (asks once per task, then loads the solution into `server.py`), and a footer with the **Check** button (primary), the pass or fail message, Previous and Next.
- **Right, workspace:** tabs for **Editor and terminal**, **MCP Inspector** and **Messages**. The editor view has an explorer (`server.py`, plus `lab.py` and `README.md` which are read-only), CodeMirror 6 with Python highlighting, and an integrated terminal under it (drag the bar between them, or use the arrow keys on it).
- **Terminal commands:** `fastmcp run server.py` starts the server (Ctrl+C or the Stop button stops it). `fastmcp inspect server.py` prints real `inspect_fastmcp` data in the CLI layout. Also `fastmcp version`, `python server.py` (starts the server only if the file has a main block), `ls`, `cat`, `pwd`, `echo`, `clear` and `help`. Tab completes file names and Up/Down browse the history. The small **Run** button above the editor types `fastmcp run server.py` for you.
- **Inspector:** a Tools, Resources and Prompts switch, a dropdown, a form built from the JSON Schema, a result card and the input schema. **Messages:** the JSON-RPC log, with a badge for new messages.
- **Below 1024px:** one column with tabs Task, Editor, Terminal and Inspector (Messages sits inside Inspector). The Check button and the result stay at the bottom on every tab.
- **Keys:** Ctrl+Enter (Cmd on Mac) = Check. Ctrl+Shift+Enter = run the server. Ctrl+` = focus the terminal. In the editor press Esc, then Tab to leave it.

## Runtime (honest version)
This is the **real `fastmcp` package**, not a stand-in. It runs in Pyodide 0.29.3 (Python 3.13) and is installed with `micropip.install("fastmcp==4.2.9")`. Newer Pyodide 314.x failed: its `cryptography` build crashes on import, so the page pins 0.29.3.

Three small workarounds, none visible in the learner's code (the first is shown in the read-only `lab.py` tab):
1. `watchfiles` has no browser build, so a mock package is registered (FastMCP uses it only for a dev file watcher).
2. `fcntl` (Unix only, used by stdio) gets an empty module.
3. Browsers have no threads, so `fastmcp.utilities.async_utils.run_sync_in_threadpool` is replaced with an inline call. Sync tools run on the main thread.

The terminal is a small command interpreter written for this page, not a real shell. `fastmcp run` and `python server.py` do not open stdio (a browser tab has no pipes). They start FastMCP's own in-memory client against your server, and the Inspector and the Messages log use that connection. An HTTP transport option is explained in the terminal but not run.

Step checks are real Python: the page runs the learner's file, connects a client, lists tools, resources and prompts, calls them and asserts on the results (`lab_check` in `index.html`). Some steps also read the log or parse the file with `ast`. In v2 only the wording of some hints changed (they now say to run `fastmcp run server.py` in the terminal, and to use the Messages tab). The check logic is the same.

## Versions and syntax used (checked against gofastmcp.com and modelcontextprotocol.io)
- FastMCP 4.2.9 (PyPI latest, needs Python 3.11 or newer), MCP SDK 2.3.0.
- `@mcp.tool`, `@mcp.resource("uri")` and `@mcp.prompt` work **without parentheses** (`@mcp.tool(...)` is only for options).
- Current MCP protocol version is `2026-07-28`. It has no `initialize` handshake. The client sends `server/discover` first (the lab text says this). Versions up to `2025-11-25` used `initialize`.
- Commands in task 7: `pip install fastmcp`, `fastmcp run server.py`, the HTTP option `--transport http --port 8000`, `fastmcp install claude-desktop server.py` (needs `uv`), and `npx @modelcontextprotocol/inspector fastmcp run server.py`.
- Next step link: Amazon Bedrock AgentCore Gateway docs.

## Exam data (sample data in the lab)
From the aws.amazon.com/certification pages, read while building this demo: SAA-C03 65 questions, 130 min; CLF-C02 65 questions, 90 min; AIF-C01 65 questions, 90 min. The exam codes were not printed on every page, so the data is labelled sample data in the code. Re-check before publishing.

## Brand (what was matched)
Read from the live CSS of tutorialsdojo.com and portal.tutorialsdojo.com:
- Orange `#f09a3e` (main site primary color) is used for fills and borders only (Check button, checklist numbers, progress, TD mark), always with navy text on top.
- Navy `#122b46` for the top bar and headings. Blue `#0063cc` for links and focus rings. Green and red are darkened for text contrast.
- Fonts: Inter for the interface and JetBrains Mono for code (the brief asked for these two, so the Roboto look of v1 is gone).
- The "TD" mark and wordmark are placeholders, not the official logo.
- I could not open the logged-in PlayCloud lab itself, so the layout follows the idea of a cloud lab (task panel, IDE, terminal), not its exact UI.

## Accessibility
Real buttons, labels on every input, visible focus rings, `role="progressbar"`, `role="timer"`, live regions for check results, roving-focus tabs with arrow keys (workspace tabs, mobile tabs, editor tabs, Inspector switch), locked tasks marked `aria-disabled`, reduced-motion support. In the editor press Esc then Tab to leave it.

## Known gaps
- No saved progress: a reload starts over.
- The terminal knows only the commands listed above.
- CodeMirror and fonts load from the internet. If CodeMirror fails, a plain text area takes over.
- Not tested on Safari or Firefox, and not on a real phone (only Chrome with a 390px viewport).
