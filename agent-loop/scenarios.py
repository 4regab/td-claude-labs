"""Simulated Claude for the lab "Build an agent loop by hand".

This file is read-only in the lab. It shows how the built-in simulator decides what to do.
The simulated Claude is a small, fixed rule set. It is not a real model. A real model
words its answers differently and may pick tools in another order.

Rules:
  1. It finds exam codes such as SAA-C03 in the first user message.
  2. It asks for get_exam_info when the question is about length or questions,
     and for days_until_exam when the question is about a date or days left.
  3. Several codes in one step become several tool_use blocks in ONE reply (parallel calls).
  4. It reads your tool_result blocks. When all steps are done, it writes the answer (end_turn).
  5. If days_until_exam returns an error that says "try again", it tries the same call again.
     This is the stuck case from task 6.
  6. Lab safety stop: the 20th request in one run gets a 400 error, so the browser tab survives.
"""
import json
import re

import claude_sim as sim

SAFETY_LIMIT = 20  # requests in one run (claude_sim.log is cleared before each run)
CODE_RE = re.compile(r"\b[A-Za-z]{2,4}-[A-Za-z]?\d{2,3}\b")
INFO_RE = re.compile(r"minutes|how long|questions|format|length|duration|compare", re.I)
DAYS_RE = re.compile(r"\bdays?\b|\bwhen\b|\bdate\b|how soon|countdown", re.I)


def _blocks(content):
    if isinstance(content, str):
        return [{"type": "text", "text": content}]
    return [b for b in content or [] if isinstance(b, dict)]


def _question(req):
    first = req["messages"][0]
    return " ".join(b.get("text", "") for b in _blocks(first.get("content")) if b.get("type") == "text")


def _result_text(block):
    c = block.get("content", "")
    if isinstance(c, list):
        return " ".join(x.get("text", "") for x in c if isinstance(x, dict))
    return str(c)


def _history(req):
    """(calls, results): every tool_use asked so far, and every tool_result sent back, in order."""
    calls, results = {}, []
    for m in req["messages"]:
        for b in _blocks(m.get("content")):
            if m["role"] == "assistant" and b.get("type") == "tool_use":
                calls[b["id"]] = (b["name"], b.get("input") or {})
            elif m["role"] == "user" and b.get("type") == "tool_result":
                name, inp = calls.get(b.get("tool_use_id"), ("?", {}))
                results.append({"tool": name, "input": inp, "text": _result_text(b), "is_error": bool(b.get("is_error"))})
    return calls, results


def _stages(question, available):
    codes = []
    for c in CODE_RE.findall(question):
        c = c.upper()
        if c not in codes:
            codes.append(c)
    wants_days = bool(DAYS_RE.search(question))
    wants_info = bool(INFO_RE.search(question)) or not wants_days
    stages = []
    if wants_info and "get_exam_info" in available:
        stages.append([("get_exam_info", {"code": c}) for c in codes])
    if wants_days and "days_until_exam" in available:
        stages.append([("days_until_exam", {"code": c}) for c in codes])
    return codes, [s for s in stages if s]


def _say(result):
    text = result["text"]
    code = result["input"].get("code", "that exam")
    if result["is_error"]:
        return "I could not get that for %s. The tool said: %s" % (code, text)
    try:
        data = json.loads(text)
    except ValueError:
        return text
    if isinstance(data, dict) and "minutes" in data:
        return "%s (%s) has %s questions and lasts %s minutes." % (code, data.get("name", "this exam"), data["questions"], data["minutes"])
    if isinstance(data, dict) and "days" in data:
        return "The %s exam is on %s, which is %s days away." % (code, data["exam_date"], data["days"])
    return text


def agent(req):
    if len(sim.log) >= SAFETY_LIMIT - 1:
        raise sim.ApiError(
            400,
            "invalid_request_error",
            "Lab safety stop: this program reached %d requests in one run. A real API would keep going, "
            "and every request costs tokens. Add a turn limit to your loop." % SAFETY_LIMIT,
        )
    available = sim.tool_names(req)
    if not available:
        return None  # no tools in the request: the default simulated reply answers
    question = _question(req)
    codes, stages = _stages(question, available)
    if not codes:
        return sim.text_response("Tell me an exam code, for example SAA-C03, and I can look it up.")
    if not stages:
        return sim.text_response("I do not have a tool that can answer that.")

    calls, results = _history(req)
    asked = sum(1 for m in req["messages"] if m["role"] == "assistant" and any(b.get("type") == "tool_use" for b in _blocks(m.get("content"))))

    # Stuck case: the date tool says "try again", so this simulated Claude tries again.
    last = sim.tool_results(req)
    if last and any(r.get("is_error") and "try again" in _result_text(r).lower() for r in last):
        retry = [calls[r["tool_use_id"]] for r in last if r.get("tool_use_id") in calls and calls[r["tool_use_id"]][0] == "days_until_exam"]
        if retry:
            return sim.tool_uses_response(retry, text="The date lookup failed. I will try again.")

    if asked < len(stages):
        step = stages[asked]
        said = "I'll look up the exam details." if step[0][0] == "get_exam_info" else "Now I'll check how many days are left."
        if len(step) > 1:
            said = "I'll look up both exams at the same time."
        return sim.tool_uses_response(step, text=said)

    return sim.text_response(" ".join(_say(r) for r in results) or "I have nothing to report.")


sim.register("agent-loop", agent)

