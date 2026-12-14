# Exam map: CCDV-F objectives to labs

How the seven labs cover the objectives in the Claude Certified Developer – Foundations exam guide (v1.1, from 7 December 2026). The guide has 8 domains and 24 objectives. Claude Code (2 objectives, 8%) is out of scope on purpose: it runs on the learner's own machine, so it does not fit a browser lab. That leaves 22 objectives and 92% of the exam weight.

- **Tasks** are the hands-on steps (T1 to T7) in each lab.
- **Quiz** is the "Exam practice" section on each lab's finish screen: 5 scenario questions per lab, 35 in all. Q1 to Q5 refers to that lab's quiz.
- **Coverage:** *Hands-on* means a task makes you write or run code for it. *Quiz only* means only exam-style questions cover it. *Partial* means part of the objective is covered and the rest is listed under Gaps.

## Domain 1: Agents and Workflows (17%), lab `agent-loop/`

| Objective | Tasks | Quiz | Coverage |
|---|---|---|---|
| Architecture and Runtime Selection | none | agent-loop Q4 (workflow or agent) | Quiz only |
| Agent SDK Construction and Hooks | agent-loop T1 to T7 (a custom agent loop by hand) | agent-loop Q5 (PostToolUse hook); security-guardrails Q2 (PreToolUse deny) | Partial: the loop is hands-on, Agent SDK hooks are quiz only |
| Agent Pattern Diagnosis | agent-loop T2, T4, T6 (loop until done, match tool_results, stop a runaway loop) | agent-loop Q1, Q2, Q3 | Hands-on |

## Domain 2: Applications and Integration (20%), lab `messages-api/`

| Objective | Tasks | Quiz | Coverage |
|---|---|---|---|
| Messages API Mechanics | messages-api T1 to T7; structured-output T2, T3; agent-loop T1, T3; model-cost T2 to T6 (caching, batches) | messages-api Q1, Q2, Q5 | Hands-on |
| Application Boundary and Surface Behavior | messages-api T4 (history is resent each turn: the API is stateless); security-guardrails T7 (what the browser may send) | none | Partial |
| Configuration and SDLC Integration | none | messages-api Q4 (prompt versioning and CI) | Quiz only |
| Integration Resilience | messages-api T5 (a reply that hits max_tokens) | messages-api Q3 (retry logic that retries a 400) | Partial |

## Domain 3: Claude Code (8%)

Out of scope at the course owner's request. No lab and no quiz items.

## Domain 4: Eval, Testing, and Debugging (10%), lab `eval-debugging/`

| Objective | Tasks | Quiz | Coverage |
|---|---|---|---|
| Evaluation Design | eval-debugging T1, T2, T4, T5, T6 (golden set, format check, consistency, judge calibration, regression test) | eval-debugging Q1, Q2 | Hands-on |
| Failure-Mode Diagnosis | eval-debugging T3, T7 (integration or model; fix the cause, not the symptom) | eval-debugging Q3, Q4, Q5 | Hands-on |

## Domain 5: Model Selection and Optimization (12%), lab `model-cost/`

| Objective | Tasks | Quiz | Coverage |
|---|---|---|---|
| Generation Mechanics and Model Options | model-cost T7 (effort level); messages-api T3, T5 (usage, max_tokens) | model-cost Q3 | Hands-on |
| Model Tier Selection and Release Planning | model-cost T7 (pick the cheapest tier that meets accuracy and budget) | model-cost Q4, Q5 | Hands-on |
| Cost Diagnosis and Optimization | model-cost T1 to T6 (price a request, single and layered breakpoints, cache pricing, batch) | model-cost Q1, Q2 | Hands-on |

## Domain 6: Prompt and Context Engineering (15%), lab `structured-output/`

| Objective | Tasks | Quiz | Coverage |
|---|---|---|---|
| Context Management for Long-Running Sessions | none | structured-output Q5 (prune, compact or use a subagent) | Quiz only |
| Prompt Revision | structured-output T1 (ask for JSON in plain words); eval-debugging T5 (a vague rubric against a detailed one) | structured-output Q4 | Partial |
| Structured Output and Defensive Parsing | structured-output T2, T3, T5, T6 | structured-output Q1 | Hands-on |
| Grounding and Source Citation | structured-output T4, T7 (citation spans, keep only grounded claims) | structured-output Q2, Q3 | Hands-on |

## Domain 7: Security and Safety (8%), lab `security-guardrails/`

| Objective | Tasks | Quiz | Coverage |
|---|---|---|---|
| Prompt Injection and Jailbreak Defense | security-guardrails T1, T2, T3 | security-guardrails Q1 | Hands-on |
| Deterministic Guardrails and Least Privilege | security-guardrails T4, T5, T6 (fewer tools, a check before every tool, an output check) | security-guardrails Q2, Q5 | Hands-on |
| API Key and Credential Handling | security-guardrails T7 (key on the server, a proxy that fixes model and limits) | security-guardrails Q3, Q4 | Hands-on |

## Domain 8: Tools and MCP (10%), lab `mcp-server/`

| Objective | Tasks | Quiz | Coverage |
|---|---|---|---|
| Tool Design and Response Shaping | mcp-server T1, T4, T5, T6; agent-loop T1, T5, T7 | mcp-server Q1, Q5 | Hands-on |
| MCP Server Development and Integration | mcp-server T1 to T7 (stdio, tools, a resource) | mcp-server Q2 (Streamable HTTP and OAuth), Q3 | Partial: HTTP transport and auth are quiz only |
| Capability Mechanism Selection | none | mcp-server Q4 | Quiz only |

## Summary

| | Objectives |
|---|---|
| Hands-on | 13 |
| Partial | 5 |
| Quiz only | 4 |
| Not covered (Claude Code, out of scope) | 2 |

Every in-scope objective has at least one task or quiz item.

## Gaps worth closing next

These parts of the guide have no hands-on task yet, in order of exam weight:

1. **Applications and Integration (20%).** Integration Resilience: streaming events and terminal-event handling, and Files API ingestion. Configuration and SDLC Integration: model version pinning and prompt versioning in CI. Application Boundary and Surface Behavior has no quiz item yet.
2. **Agents and Workflows (17%).** Agent SDK agent definitions and hooks, and the choice between a self-hosted harness and a managed agent runtime.
3. **Prompt and Context Engineering (15%).** Context management in a long session: compaction, pruning tool output, subagent isolation.
4. **Tools and MCP (10%).** MCP over HTTP with authentication, and choosing between built-in tools, custom tools, Skills and MCP.
