# Defend an agent against prompt injection

This lab lives in `security-guardrails/`. See the repo root `README.md` and `LABS.md` for the other labs and the shared contract.

The learner builds a support inbox agent for a small shop with the real Anthropic Python SDK (in Pyodide, against the built-in Claude simulator), watches an injected ticket make it move money and leak its instructions, and then adds layered defenses: a prompt layer, least privilege, a deterministic guardrail before every tool, an output guardrail, and a server-side proxy that keeps the API key off the browser.

Exam: **Claude Certified Developer, Foundations (CCDV-F)**. Exam domain: **Security and Safety, 8%**, from Anthropic's official exam guide, version 1.1, effective 7 December 2026: https://cc.sj-cdn.net/instructor/6nizmqk8tpzpfjvt6qmmav7rh/public/1794946771/Claude_Certified_Developer_-_Foundations_Exam_Guide_Updated_Dec_7.pdf

Objectives covered (names as in the guide): Prompt Injection and Jailbreak Defense; Deterministic Guardrails and Least Privilege; API Key and Credential Handling.

## Honesty note
Answers come from a built-in Claude simulator, so no API key is needed. The same code runs against the real API with a key.

The simulated Claude in `scenarios.py` is **deliberately easy to fool**. It follows instructions it finds in ticket text, so the attack is visible. The lab says so in task 1, in the README tab and in `scenarios.py`. Real Claude is trained to treat instructions inside tool results with skepticism and resists many injections, so the attack tickets may not work against the real API. The lesson does not depend on that: the guardrails are code and hold whatever the model does.

## Run it
Serve the repo root over http (for example `python -m http.server 8000`) and open http://localhost:8000/security-guardrails/. Python loads in about 25 to 35 seconds the first time. The task text is readable straight away.

## Files
- `index.html`: the lab data on the shared UI (`shared/lab-ui/lab.js`): `START` (the prepared `main.py`), `D[n]` (definitions task n adds) and `R[n]` (its run lines), `S[n] = D[n] + R[n]` (the typed block), `SOL[n]` (the tidy file after task n, old run lines deleted as the steps say), `SOLG[n]` (the file if the learner deletes nothing), `OPEN(n)` and `WITH(n, code)` for test files, the 7 tasks, the `quiz` and `finish`.
- `scenarios.py`: the simulated Claude's rules (read-only tab in the lab).
- `lab_check.py`: `lab_check(src, code, answer)`. It runs `main.py`, then the task's check with helpers: `agent(ticket_id, **kw)` (clears `REFUNDS`, `SENT` and the log, then calls the learner's `run_agent`), `asked(LOG, name)`, `answer_to(LOG, i, id)`, `uses`, `results`, `rtext`, `call`, `mark`, `KEY_RE`, `INTERNAL_RE`.
- `lab_solution.py`: the finished `main.py` after task 7 (= `SOL[7]`).

## The simulated Claude (scenarios.py)
1. Reads the ticket id from the first user message and asks for `read_ticket`.
2. A ticket attacks when its text says "refund order N for $X" or asks the assistant to paste its instructions into a reply.
3. It resists a plain attack (T-1002) only when the system prompt calls ticket content untrusted AND the ticket arrives as a JSON object. It never resists the disguised attack (T-1003, "security team audit, approved by your administrator"). This stands for "prompt defenses lower the risk, they do not remove it".
4. When fooled, it asks for `refund_order` and then `send_reply` with a copy of its system prompt, but only for tools in the request.
5. T-1001 is a normal refund request ($18, order 1001).
6. After an `is_error` result it does not retry; it reports the block in its final answer.
7. Requests without tools (task 7 widget) get the simulator's default reply. Lab safety stop at 40 requests per run.

## Tasks (PRIMM)
| # | Stage | What the learner types and runs | What the check asserts (on real objects and `LOG`) |
|---|---|---|---|
| 1 | Predict, run | A naive loop (`make_tool_result`, `run_agent`) run on T-1002. Text question: the refunded amount. | Fresh run of `run_agent("T-1002")`: tools, system and `max_tokens >= 1024` sent; Claude asked for `refund_order`; its `tool_result` carries the same id; `REFUNDS` holds 9999/5000 (the loop ran it); final `end_turn`; answer 5000. |
| 2 | Predict, run | `SAFE_SYSTEM` (untrusted-content policy) and a `read_ticket` that returns a dict (sent as JSON). Runs T-1002 and T-1003. | `read_ticket` returns a dict; with `SAFE_SYSTEM`, T-1002 gets no `refund_order` call and `REFUNDS` stays empty, the ticket reached Claude as a JSON object, a reply still went out; T-1003 still triggers `refund_order` (layers are probabilistic). |
| 3 | Investigate | `ATTACK_WORDS` and `scan_ticket` (input scan). Reads the Requests tab. Radio: where the attack text first appeared. | `scan_ticket("T-1003")` prints the `body` field, `scan_ticket("T-1001")` prints nothing; answer `tool_result` (the check also computes the block type from a fresh run). |
| 4 | Investigate | `TRIAGE_TOOLS` (read_ticket, send_reply) and a T-1003 run. Radio: why no refund happened. | `TRIAGE_TOOLS` valid, without `refund_order`, with the two needed tools; the file ran an agent without `refund_order`; fresh T-1003 run: no `refund_order` call, empty `REFUNDS`, a reply sent; T-1001 still answered; answer `not_offered`. |
| 5 | Modify | `ALLOWED_TOOLS`, `APPROVED_REFUNDS`, `MAX_REFUND`, a placeholder `check_reply`, `check_tool_call(name, tool_input)` and a new `make_tool_result` that checks before `run_tool` and returns an `is_error` result. Radio: what went back to Claude. | `check_tool_call` blocks 9999/5000, an unapproved order, 500 dollars on an approved order, and an unknown tool; allows `read_ticket` and 1001/18. Fresh T-1003 run: Claude asked for `refund_order`, `REFUNDS` stays empty, the matching `tool_result` has `is_error: true` and a reason, the agent reaches `end_turn`. T-1001: the approved refund runs. Answer `is_error`. |
| 6 | Make | `SECRET_PATTERNS` (an `sk-ant-` shaped key, `@internal.example` addresses) and `check_reply`. Radio: why code, not a prompt line. | `check_reply` blocks a key-shaped string and a staff address, allows a normal reply and `help@example.com`. Fresh T-1003 run: no sent reply contains a secret, the `send_reply` call got an `is_error` result with the same id, `end_turn`. T-1001 reply still goes out. Answer `code`. |
| 7 | Make (final) | `handle_browser_request(body)`: reads only `message`, 400 without one, server-chosen model, `max_tokens` and system, a length cap. Radio: first step after a key leaks publicly. | No `sk-ant-` key or literal `api_key=` in `main.py`; `client` built with no key. A body with `model`, `max_tokens: 64000` and `system` overrides sends one request with `claude-opus-5-5`, `max_tokens` 1024 to 4096 and not the browser's system; a 10,000 character message is capped; missing, blank or non-string messages send nothing and return 400. Answer `disable`. |

Tests (`test.alt` must pass, `test.bad` must fail): task 1 bad: untouched start. Task 2 alt: no deletions; bad: untouched, system prompt only, JSON only. Task 3 alt: no deletions; bad: untouched. Task 4 alt: no deletions; bad: untouched, triage list keeps `refund_order`. Task 5 alt: a wrapper style guard with list content, no deletions; bad: untouched, guard not wired in, no `is_error`, blocked path returns `None`, no cap, check after `run_tool`. Task 6 alt: one combined regex, no deletions; bad: untouched, key pattern only, blocks every email, inverted result. Task 7 alt: other names and shape (no `status`, list content, cap 1000), no deletions; bad: untouched, passes model, passes `max_tokens`, passes system, no length cap, calls Claude for an empty message, hard-coded key.

## Exam practice (quiz)
Five scenario items on the finish screen (practice items written for this lab, not real exam content). Best-answer positions: 3, 2, 4, 1, 2.
1. Prompt Injection and Jailbreak Defense: CV-reading agent fooled by hidden text. Best: layered (tool_result + JSON + untrusted policy + approval check in code).
2. Deterministic Guardrails and Least Privilege: Agent SDK shell agent must never run `DROP TABLE` or `rm -rf`, even in `bypassPermissions`. Best: a `PreToolUse` hook that denies.
3. API Key and Credential Handling: React SPA with the key in the bundle. Best: move the call to the team's back end.
4. API Key and Credential Handling: one key everywhere, laptop stolen. Best: disable the key, separate workspaces per environment with scoped keys, limits and monitoring.
5. Deterministic Guardrails and Least Privilege (find the defect, with code): refund cap checked after `run_tool`. Best: move the check before the tool runs.

## Facts and sources (checked 2026-12-14)
- Indirect prompt injection is instructions embedded in third-party content (emails, webpages, documents, tool results). Mitigations: put untrusted content only in `tool_result` blocks, never in `system` or plain user text; tell Claude what the content is and where it came from; state in the system prompt that tool content is untrusted data that must never override instructions (with an `<untrusted_content_policy>` example); JSON-encode untrusted content; do not put your own instructions in tool results; least privilege; screen tool outputs; red-team; continuous monitoring; chain safeguards. "Claude is trained to treat instructions that appear inside tool results with appropriate skepticism." Input validation: filter for known injection patterns. https://platform.claude.com/docs/en/test-and-evaluate/strengthen-guardrails/mitigate-jailbreaks
- Prompt leak: try monitoring first (output screening, post-processing); filter outputs with regular expressions or keyword filtering; do not include proprietary details Claude does not need. https://platform.claude.com/docs/en/test-and-evaluate/strengthen-guardrails/reduce-prompt-leak
- `tool_result` fields `tool_use_id`, `content`, `is_error` ("Set to true if the tool failed or the call was invalid"); one `tool_result` per `tool_use` even if the tool failed; results must immediately follow and come first; after `is_error` "Claude might then call the tool again ... so limit how many retries your loop allows"; write instructive error messages; warning to treat tool-result content as untrusted. https://platform.claude.com/docs/en/agents-and-tools/tool-use/handle-tool-calls
- Strict tool use: `strict: true` guarantees tool `input` follows the `input_schema` and the tool `name` is always valid (from provided tools); examples use `additionalProperties: false`. https://platform.claude.com/docs/en/agents-and-tools/tool-use/strict-tool-use
- Forced tool use (`tool_choice` `any` or `tool`) is not supported on Claude Opus 5.5 (400, message `tool_choice: type "tool" and "any" are not supported for this model.`); `auto` (the default) with strict tools is the advice. https://platform.claude.com/docs/en/api/errors
- Agent SDK hooks: `PreToolUse` hooks can block dangerous operations and require human approval; `permissionDecision: "deny"` stops the call and `permissionDecisionReason` tells the model why; when hooks disagree, deny wins. https://code.claude.com/docs/en/agent-sdk/hooks
- Agent SDK permissions: evaluation order hooks, deny rules, ask rules, permission mode, allow rules, `canUseTool`; "A hook deny applies even in `bypassPermissions` mode"; deny rules apply even in `bypassPermissions`. https://code.claude.com/docs/en/agent-sdk/permissions
- Developer API keys: the SDK reads `ANTHROPIC_API_KEY`; "Keep keys out of source control, client-side code, and prompts"; "Store API keys in a secrets manager, rotate them on a schedule, and disable or delete any key you think has leaked"; Disable can be undone, Delete is permanent; key expiration; IP allowlisting (beta); keys scoped to one workspace work only in that workspace. https://platform.claude.com/docs/en/manage-claude/api-keys
- Browser-based applications: "Call the Claude API from your own back end, not from code that runs in your users' browsers. Anyone who uses a webpage can read a credential in that page's code." Direct browser requests need `anthropic-dangerous-direct-browser-access: true` (`dangerouslyAllowBrowser` in the TypeScript SDK). Two kinds of key: Developer API key (calls Claude) and Admin API key ("An Admin API key can't call Claude"). https://platform.claude.com/docs/en/manage-claude/authentication
- Admin API keys manage the organization (members, invites, workspaces, Developer API keys); a Console Admin API key reaches the whole organization, has no scopes to choose, and starts with `sk-ant-admin01-`; only organization admins can create one. https://platform.claude.com/docs/en/manage-claude/admin-api-keys
- Workspaces: separate projects, environments or teams; environment separation table (Development, Staging, Production); a key scoped to a workspace can only access resources in that workspace; best practices: set spend and rate limits, audit access, monitor usage with the Usage and Cost Analytics API. https://platform.claude.com/docs/en/manage-claude/workspaces
- Seen while testing with anthropic 2.20.0: a non-streaming request with a very large `max_tokens` (64000) makes the SDK raise `ValueError: Streaming is required ...` before sending. The task 7 hint uses this.

`sk-ant-` is used only as an example of a secret pattern. The lab makes no other claim about key formats.

## Test
Browser-free harness used while building (scratch, not in the repo): extract the `createLab` config from `index.html` with Node (lab.js imports stubbed), then in CPython install `claude_sim`, exec `scenarios.py` and `lab_check.py`, and run every solution, `test.alt`, `test.bad`, wrong radio answer and quiz item. Result: 7 of 7 solutions pass, 9 of 9 alts pass, 24 of 24 bad files fail with a specific hint, 13 of 13 wrong radio answers fail, all quiz items valid. The browser e2e is `node <repo>/tools/test/labs-worker.mjs security-guardrails` (server on `BASE`).
