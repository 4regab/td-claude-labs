# Test and debug a Claude feature

This lab lives in `eval-debugging/`. See the repo root `README.md` and `LABS.md` for the other labs and the shared contract.

The learner tests a support-ticket classifier built with the real Anthropic SDK (JSON with `category`, `priority` and a short `reason`). They build a golden-set eval and format checks, read failing traces to tell an integration failure from a model output failure, measure consistency, calibrate an LLM judge against human labels, add a regression test for a prompt change, and fix a failure at its cause. Exam: **Claude Certified Developer, Foundations**. Exam domain: **Eval, Testing, and Debugging, 10%**, from Anthropic's official exam guide, version 1.1, effective 7 December 2026: https://cc.sj-cdn.net/instructor/6nizmqk8tpzpfjvt6qmmav7rh/public/1794946771/Claude_Certified_Developer_-_Foundations_Exam_Guide_Updated_Dec_7.pdf

Objectives taught: **Evaluation Design** (golden set, code grading, behavioural checks, LLM-as-judge calibrated against human labels, regression tests) and **Failure-Mode Diagnosis** (trace reading, integration layer versus model output, format drift, inconsistent output, hallucinated reasons, fixing the cause rather than the symptom). It also touches Prompt Revision and planning for model releases with regression evals.

## Run it
Serve the repo root over http (for example `python -m http.server 8000`) and open http://localhost:8000/eval-debugging/. Python loads in about 25 to 35 seconds the first time. The task text is readable straight away.

## Files
- `index.html`: the lab data (tasks, checks, test probes, quiz) on the shared UI (`shared/lab-ui/lab.js`). No UI code.
- `scenarios.py`: the simulated classifier and judge. Read-only tab in the lab, so the learner can see every staged rule.
- `lab_check.py`: `lab_check(src, code, answer)` runs `main.py` like `python main.py` after `claude_sim.reset()`, then the task's check. Helpers: `traced(fn, ...)` (result, log entries, error), `text_of`, `user_text`, `grade` (the lab's own exact-match grader), `find(dict, phrase)`, `close(a, b)`, plus `scenarios` for the judge's rule.
- `lab_solution.py`: the finished `main.py` after task 7 (= `SOL(7)`).

## Simulated behaviour (staged on purpose, said so in the lab text)
- "money back" ticket: wrong category (account, expected billing). Model output failure.
- "colour theme" ticket: JSON wrapped in a sentence. Format drift, model output failure.
- "reports page" ticket: a long `reason`, so the starting `MAX_TOKENS = 48` cuts it (the simulator engine does the cut, `stop_reason: "max_tokens"`, `output_tokens == max_tokens`). Integration failure. 48 tokens leave 160 characters after the simulator's 8 thinking tokens; the other replies are 85 to 125 characters.
- Prompt rules: a prompt that says money back / refund is billing fixes the money-back ticket; a prompt that says "blocks" means high priority raises the sign-in ticket to high (the regression in task 6).
- Ambiguous ticket ("... can't log in to cancel it"): billing, account, billing, ... The label is the count of earlier requests with this ticket in `claude_sim.log`, which `reset()` clears before every run, so runs and checks are deterministic.
- Judge (request with `<rubric>`, `<ticket>`, `<reason>` tags): a vague rubric gives every reason 5; a rubric that says the reason may only state facts from the ticket (`scenarios.is_strict`) compares the reason's words with the ticket and gives 5 or 1.
- Tickets containing `ZZZ-CUTOFF` (sent only by the task 7 check) always come back cut off.

## Tasks (PRIMM)
| # | Stage | Learner types | Check asserts (real objects) |
|---|---|---|---|
| 1 | Predict, run | `GOLDEN` (6 cases), `grade_exact`, the eval loop, `accuracy` | GOLDEN shape and allowed labels; `grade_exact` on 5 probe replies (match, wrong label, prose, cut JSON, no crash); `results` holds Messages; `accuracy` equals the lab's own grading of those replies; all requests use claude-opus-5-5. Predict: accuracy (50%). |
| 2 | Predict, run | `check_format`, `format_failures` | `check_format` on 7 probes (good, prose, cut, bad category, bad priority, missing key, JSON list); `format_failures` equals the real count (2). Predict: how many fail format (2: the wrong label passes). |
| 3 | Investigate | a loop that prints `stop_reason`, output tokens and text of failing replies | a golden reply really stopped with `max_tokens`; the TRACE output was printed; radio answer `integration` (MAX_TOKENS too small) out of 4. |
| 4 | Investigate | 5 runs of the ambiguous ticket, `labels`, `consistency` | 5 requests with that ticket in the log; labels are allowed values and differ; `consistency` = share of the mode (60%); radio answer `variation`. |
| 5 | Modify | two rubrics, `HUMAN_LABELS`, `judge`, `judge_agreement` | detailed rubric names the failure rule; `judge` sends rubric and tagged ticket/reason with opus-5-5 and max_tokens >= 1024 and returns a dict with an int score 1 to 5; `judge_agreement` is right for both rubrics (50% / 100%) and again after the check swaps in its own 5 human labels; radio answer `calibrate`. test: 1 alt, 4 bad. |
| 6 | Modify, make | `PROMPT_V2`, `run_eval`, `find_regressions`, `safe_to_ship` | `v1`/`v2` cover every golden ticket; v1 passes sign-in and fails money-back, v2 the reverse; both functions right on 4 crafted before/after pairs (same score with a break, better, identical, worse); radio answer `regression`. test: 1 alt, 4 bad (accuracy-only gate, `>` gate, reversed regressions). |
| 7 | Make (final) | `MAX_TOKENS = 1024`, `classify_checked` with a `stop_reason` guard, re-run eval | guard raises on an always-cut reply; reports page ticket returns a complete `end_turn` Message with max_tokens >= 1024; `fixed` passes it; no v1 pass broke; no API key in code; radio answer `raise`. test: 1 alt, 5 bad (no limit change, no guard, retry loop, bracket-closing parser). |

## Quiz (exam practice, 5 items)
1. Evaluation Design: judge agrees with humans on 58%, gate next week? Best: rewrite rubric and re-measure against the labels (position 2).
2. Evaluation Design: aggregate-only release gate shipped a prompt that broke refund tickets. Best: per-case regression check (position 4).
3. Failure-Mode Diagnosis, code defect: `resp.content[0].text` and `AttributeError: 'ThinkingBlock'...`. Best: integration bug, read text blocks by type (position 1).
4. Failure-Mode Diagnosis: `stop_reason: "max_tokens"`, `output_tokens == max_tokens`, JSON cut. Best: raise max_tokens and check stop_reason (position 3).
5. Failure-Mode Diagnosis: ambiguous ticket flips labels, teammate suggests temperature=0. Best: definitions and a tie-break rule, re-measure over repeated runs (position 2).

## Facts and sources (checked 2026-12-14)
- Good success criteria are specific, measurable, achievable and relevant; most use cases need multidimensional evaluation; example metrics include accuracy, precision, recall, F1. https://platform.claude.com/docs/en/test-and-evaluate/define-success
- Eval design: be task-specific and "factor in edge cases"; automate when possible; "Prioritize volume over quality". Edge cases include "Ambiguous test cases where even humans would find it hard to reach an assessment consensus". https://platform.claude.com/docs/en/test-and-evaluate/develop-tests
- Grading: code-based grading is "Fastest and most reliable", for example exact match `output == golden_answer`; human grading is "slow and expensive"; LLM-based grading: "Test to ensure reliability first, then scale." Tips: "Have detailed, clear rubrics", "Be empirical or specific" (correct/incorrect or a 1 to 5 scale), "Encourage reasoning" (a grader with thinking on). The examples' comment: "Generally best practice to evaluate with a different model from the one used to generate the evaluated output" (the lab keeps one model ID per LABS.md and says so). Consistency as a criterion: similar inputs should get semantically similar answers. Same URL.
- `max_tokens` stop reason: "Claude stopped because it reached the `max_tokens` limit specified in your request."; what to do: "Raise `max_tokens` or continue the response."; `end_turn`: Claude "completed its response naturally". https://platform.claude.com/docs/en/build-with-claude/handling-stop-reasons
- Structured outputs guarantee schema-valid JSON in most cases, but with `stop_reason: "max_tokens"` "The output might be incomplete and not match your schema" and you should "Retry with a higher `max_tokens` value". https://platform.claude.com/docs/en/build-with-claude/structured-outputs
- Consistency: for guaranteed schema conformance use structured outputs; specify the output format; constrain with examples; prefill is not supported on Claude 4.6 and later. https://platform.claude.com/docs/en/test-and-evaluate/strengthen-guardrails/increase-consistency
- Hallucinations: allow "I don't know", ground in direct quotes, verify with citations; best-of-N verification: "Run Claude through the same prompt multiple times and compare the outputs." https://platform.claude.com/docs/en/test-and-evaluate/strengthen-guardrails/reduce-hallucinations
- Claude Opus 5.5: "Omit `temperature`, `top_p`, and `top_k`"; "If you were using `temperature = 0` for determinism, note that it never guaranteed identical outputs on prior models."; run a fresh effort sweep "on your own evals" and re-evaluate model-specific prompt instructions when you migrate. https://platform.claude.com/docs/en/models/opus-5-5/migration-guide
- Thinking on Opus 5.5 can put a thinking block first; thinking tokens count toward `max_tokens`; read text by block type: LABS.md section 1 (simulator contract, from the same docs).

## Test
Without a browser (what the lab worker ran): a Node script extracts `cfg` from `index.html` with stubbed `lab.js` imports, and CPython runs every task's check on its solution (twice, for determinism), every wrong radio option, every `test.alt` and every `test.bad`, and validates the quiz. Result: 7/7 solutions pass, 3/3 alt pass, 13/13 bad fail with a hint, 15/15 wrong radio answers fail, all checks deterministic. In a browser:
```
cd <folder with puppeteer-core> && node <repo>/tools/test/labs-worker.mjs eval-debugging
```
