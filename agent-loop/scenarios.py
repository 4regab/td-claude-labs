"""Simulated Claude for the lab "Build an agent loop by hand".

This file is read-only in the lab. It shows how the built-in simulator decides what to do.
The simulated Claude is a small, fixed rule set. It is not a real model. A real model
words its answers differently and may pick tools in another order.

Rules:
  1. It finds exam codes such as SAA-C03 in the first user message.
  2. It asks for get_exam_info when the question is about length or questions,
     and for days_until_exam when the question is about a date or days left.
  3. For a question about the passing score it looks through the tools you sent for one
     whose name or description talks about a pass mark or a score (task 7). It sends the
     exam code in the first required property of that tool's input_schema.
  4. Several codes in one step become several tool_use blocks in ONE reply (parallel calls).
  5. It reads your tool_result blocks. When all steps are done, it writes the answer (end_turn).
  6. If days_until_exam comes back with is_error, it tries the same call again.
     This is the stuck case from task 6.
  7. A question that asks for a study plan gets an answer longer than max_tokens allows,
     so the reply is cut off with stop_reason max_tokens (task 6).
  8. Lab safety stop: the 20th request in one run gets a 400 error, so the browser tab survives.

The simulator (shared/claude_sim) puts a thinking block first in every reply, so this file only writes
the visible text and the tool calls. Real claude-opus-5-5 has thinking always on, but it may skip thinking
on a turn, so a real reply does not always start with a thinking block. Real Claude may also call both tools
in one reply. This simulated Claude asks for them one after the other.
"""
import json
import re

import claude_sim as sim

SAFETY_LIMIT = 20  # requests in one run (claude_sim.log is cleared before each run)
KNOWN_TOOLS = ("get_exam_info", "days_until_exam")
CODE_RE = re.compile(r"\b[A-Za-z]{2,4}-[A-Za-z]?\d{2,3}\b")
INFO_RE = re.compile(r"minutes|how long|questions|format|length|duration|compare", re.I)
DAYS_RE = re.compile(r"\bdays?\b|\bwhen\b|\bdate\b|how soon|countdown", re.I)
PASS_RE = re.compile(r"\bpass(es|ing)?\b|pass mark|score", re.I)
PASS_TOOL_RE = re.compile(r"pass|score", re.I)
PLAN_RE = re.compile(r"study plan", re.I)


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


def pass_tool(tools):
    """(name, property) of the first tool you added whose name or description is about a pass mark or score."""
    for t in tools or []:
        if not isinstance(t, dict) or t.get("name") in KNOWN_TOOLS:
            continue
        if PASS_TOOL_RE.search("%s %s" % (t.get("name", ""), t.get("description", ""))):
            schema = t.get("input_schema") or {}
            props = list((schema.get("properties") or {}).keys())
            required = [p for p in schema.get("required") or [] if isinstance(p, str)]
            return t["name"], (required or props or ["code"])[0]
    return None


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


def _stages(question, req):
    available = sim.tool_names(req)
    codes = []
    for c in CODE_RE.findall(question):
        c = c.upper()
        if c not in codes:
            codes.append(c)
    wants_days = bool(DAYS_RE.search(question))
    wants_pass = bool(PASS_RE.search(question))
    wants_info = bool(INFO_RE.search(question)) or not (wants_days or wants_pass)
    stages = []
    if wants_info and "get_exam_info" in available:
        stages.append([("get_exam_info", {"code": c}) for c in codes])
    if wants_days and "days_until_exam" in available:
        stages.append([("days_until_exam", {"code": c}) for c in codes])
    if wants_pass:
        found = pass_tool(req.get("tools"))
        if found:
            stages.append([(found[0], {found[1]: c}) for c in codes])
    return codes, [s for s in stages if s], wants_pass


def _number(data):
    if isinstance(data, bool):
        return None
    if isinstance(data, (int, float)):
        return data
    if isinstance(data, dict):
        for v in data.values():
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                return v
    return None


def _say(result):
    text = result["text"]
    code = result["input"].get("code") or next(iter(result["input"].values()), "that exam")
    if result["is_error"]:
        return "I could not get that for %s. The tool said: %s" % (code, text)
    try:
        data = json.loads(text)
    except ValueError:
        data = None
    if result["tool"] not in KNOWN_TOOLS:
        n = _number(data)
        if n is not None:
            return "You need a score of %s to pass %s." % (n, code)
        return "The %s tool says: %s" % (result["tool"], text)
    if isinstance(data, dict) and "minutes" in data:
        return "%s (%s) has %s questions and lasts %s minutes." % (code, data.get("name", "this exam"), data["questions"], data["minutes"])
    if isinstance(data, dict) and "days" in data:
        return "The %s exam is on %s, which is %s days away." % (code, data["exam_date"], data["days"])
    return text


def _plan(code, max_tokens):
    """A study plan that is longer than max_tokens allows, so the simulator cuts it off."""
    lines, day = [], 1
    while sum(len(x) + 1 for x in lines) < max_tokens * 4 + 400:
        lines.append("Day %d: read one %s domain, do 20 practice questions and review every wrong answer." % (day, code))
        day += 1
    return "Here is a study plan.\n" + "\n".join(lines)


def agent(req):
    if len(sim.log) >= SAFETY_LIMIT - 1:
        raise sim.ApiError(
            400,
            "invalid_request_error",
            "Lab safety stop: this program reached %d requests in one run. A real API would keep going, "
            "and every request costs tokens. Add a turn limit to your loop." % SAFETY_LIMIT,
        )
    if not sim.tool_names(req):
        return None  # no tools in the request: the default simulated reply answers
    question = _question(req)
    codes, stages, wants_pass = _stages(question, req)
    if not codes:
        return sim.text_response("Tell me an exam code, for example SAA-C03, and I can look it up.")
    if PLAN_RE.search(question):
        # stop_reason "end_turn" here, but the text is too long, so the simulator returns "max_tokens"
        return sim.text_response(_plan(codes[0], int(req.get("max_tokens") or 1024)))
    if wants_pass and not any(s[0][0] not in KNOWN_TOOLS for s in stages):
        return sim.text_response("I do not have a tool that knows passing scores, so I cannot answer that.")
    if not stages:
        return sim.text_response("I do not have a tool that can answer that.")

    calls, results = _history(req)
    asked = sum(1 for m in req["messages"] if m["role"] == "assistant" and any(b.get("type") == "tool_use" for b in _blocks(m.get("content"))))

    # Stuck case: the date tool failed, so this simulated Claude tries the same call again.
    last = sim.tool_results(req)
    retry = [calls[r["tool_use_id"]] for r in last
             if r.get("is_error") and r.get("tool_use_id") in calls and calls[r["tool_use_id"]][0] == "days_until_exam"]
    if retry:
        return sim.tool_uses_response(retry, text="The date lookup failed. I will try again.")

    if asked < len(stages):
        step = stages[asked]
        tool = step[0][0]
        said = ("I'll look up the exam details." if tool == "get_exam_info"
                else "Now I'll check how many days are left." if tool == "days_until_exam"
                else "I'll look up the passing score.")
        if len(step) > 1:
            said = "I'll look up both exams at the same time."
        return sim.tool_uses_response(step, text=said)

    return sim.text_response(" ".join(_say(r) for r in results) or "I have nothing to report.")


sim.register("agent-loop", agent)
