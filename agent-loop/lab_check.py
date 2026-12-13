"""The check harness for the agent loop lab. The page loads this file into Python after the simulator and scenarios.

lab_check(src, code, answer) runs the learner's main.py, then runs the task's check (src) against the real objects.
It returns JSON: {"ok": true, "msg": "..."} or {"ok": false, "hint": "..."}. {{text}} marks inline code in a message.
Checks for tasks 5 to 7 call mark(i, cond) once per behaviour they test, then read REQS[i]; the result also carries
"reqs": [true|false|null, ...] (the shared UI shows it only for tasks that list requirements, and none do here).
"""
import ast, contextlib, io, json, re, textwrap, traceback
from types import SimpleNamespace as NS
import anthropic
import claude_sim
from claude_sim.validate import validate_messages_request

MODEL = "claude-opus-5-5"
KNOWN_TOOLS = ("get_exam_info", "days_until_exam")
_PASS_TOOL_RE = re.compile(r"pass|score", re.I)
_WORDS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split())}


class _Fail(Exception): pass
class _Pass(Exception): pass


def _need(cond, hint):
    if not cond:
        raise _Fail(hint)


def _ok(msg):
    raise _Pass(msg)


def _short(x, n=170):
    s = str(x).replace("\n", " ").replace("{", "(").replace("}", ")")
    return s if len(s) <= n else s[:n] + "..."


def _fmt_err(e):
    if isinstance(e, SyntaxError):
        return "SyntaxError: %s (main.py, line %s)" % (e.msg, e.lineno)
    line = None
    for f in reversed(traceback.extract_tb(e.__traceback__)):
        if f.filename == "main.py":
            line = f.lineno
            break
    text = "%s: %s%s" % (type(e).__name__, e, " (main.py, line %s)" % line if line else "")
    return text.replace("{", "(").replace("}", ")")


def _explain(text):
    """A plain-English cause for the errors a learner of this lab is likeliest to meet. Returns None if there is none."""
    t = str(text or "")
    if "Lab safety stop" in t:
        return "Your agent kept asking for tools until the lab stopped it at the 20th request. A real API would not stop it. Add a turn limit from 3 to 10 to the loop in {{run_agent}} (task 6), and return a message when it is reached."
    if "unexpected `tool_use_id`" in t:
        return "The {{tool_use_id}} in your tool_result does not match the {{id}} of Claude's tool_use block. Use {{block.id}} (or {{tool_use.id}}) exactly."
    if "without `tool_result` blocks" in t:
        return "Claude asked for tools, and your next message did not answer every one. Send one {{tool_result}} for each {{tool_use}} block, all in the same user message, even when a tool fails."
    if "at least one content block" in t:
        return "Your loop sent a user message with no content. That happens when the loop keeps going after a reply that asked for no tool. Stop the loop whenever {{stop_reason}} is not {{tool_use}}."
    if "roles must alternate" in t:
        return "Two messages in a row have the same role. Add Claude's reply to {{messages}} as an assistant message before the tool_result."
    if "Unknown exam code" in t:
        return "A tool raised an error and nothing caught it, so the whole program stopped. Catch the error and send it back as a {{tool_result}} with {{is_error}} (task 5)."
    if "NameError" in t:
        return "A name is not defined yet. Did you type the code of the earlier tasks, and spell the name the same way?"
    if "IndentationError" in t or "SyntaxError" in t:
        return "Python cares about indentation and brackets. Each level is 4 spaces, and every opening bracket needs its closing bracket."
    return None


def _tip(e):
    s = str(e)
    if isinstance(e, TypeError) and "Missing required arguments" in s:
        return " Every request needs model, max_tokens and messages."
    if isinstance(e, AttributeError) and "'text'" in s:
        return " That block is not a text block. Use {{get_text(response)}}, or keep only the blocks whose type is 'text'."
    if isinstance(e, anthropic.BadRequestError):
        return " " + (_explain(s) or "The API refused the request. Read the message above and compare it with the code in the task.")
    return " " + (_explain("%s: %s" % (type(e).__name__, s)) or "")


def _num(x):
    """'3', ' 3 ', '3.' and 'three' all give 3. Anything else gives None."""
    t = str(x).strip().lower().strip(".")
    if t.isdigit():
        return int(t)
    return _WORDS.get(t)


def _name(x):
    """'get_exam_info', '`get_exam_info`' and 'get_exam_info()' all give get_exam_info."""
    t = str(x).strip().strip("`'\"").strip()
    while t.endswith("()"):
        t = t[:-2]
    return t.strip("`'\" ").lower()


def _uses(entry):
    """The tool_use blocks of one logged response."""
    return [b for b in ((entry or {}).get("response") or {}).get("content") or [] if isinstance(b, dict) and b.get("type") == "tool_use"]


def _results(entry):
    """The tool_result blocks in the last message of one logged request."""
    msgs = ((entry or {}).get("request") or {}).get("messages") or []
    c = msgs[-1].get("content") if msgs else None
    return [b for b in c if isinstance(b, dict) and b.get("type") == "tool_result"] if isinstance(c, list) else []


def _rtext(block):
    """The content of a tool_result as text (a string, or a list of text blocks)."""
    c = (block or {}).get("content", "")
    if isinstance(c, list):
        return " ".join(str(x.get("text", "")) for x in c if isinstance(x, dict))
    return str(c)


def _pass_tool(tools):
    """(name, property) of the tool the learner added for passing scores, found the way the simulator finds it."""
    for t in tools or []:
        if not isinstance(t, dict) or t.get("name") in KNOWN_TOOLS:
            continue
        if _PASS_TOOL_RE.search("%s %s" % (t.get("name", ""), t.get("description", ""))):
            schema = t.get("input_schema") or {}
            props = list((schema.get("properties") or {}).keys()) if isinstance(schema, dict) else []
            required = [p for p in (schema.get("required") or []) if isinstance(p, str)] if isinstance(schema, dict) else []
            return t["name"], (required or props or ["code"])[0]
    return None


BOOM = "The exam service is down."


def _boom(*a, **k):
    raise RuntimeError("The exam service is down.")   # a constant: this code object runs with the learner's globals


@contextlib.contextmanager
def _breaks(fn):
    """Make the Python function fn raise RuntimeError(BOOM) for a moment, however the learner's code reaches it."""
    old = getattr(fn, "__code__", None)
    if old is not None:
        fn.__code__ = _boom.__code__
    try:
        yield
    finally:
        if old is not None:
            fn.__code__ = old


def _run(code):
    claude_sim.reset()   # the same request IDs as the run in the terminal
    out = io.StringIO()
    ns = {"__name__": "__main__", "__file__": "main.py"}
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        exec(compile(code, "main.py", "exec"), ns)
    return ns, out.getvalue()


def _call(fn, *a):
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            return fn(*a), None
    except BaseException as e:
        return None, "%s: %s" % (type(e).__name__, e)


def lab_check(src, code, answer):
    try:
        ns, out = _run(code)
    except BaseException as e:
        return json.dumps({"ok": False, "hint": "Your program stops with an error, so I cannot check it yet: {{" + _fmt_err(e) + "}}." + _tip(e)})
    log = claude_sim.log
    REQS = []

    def mark(i, cond):
        while len(REQS) <= i:
            REQS.append(None)
        REQS[i] = bool(cond)
        return cond

    def get(name, hint):
        _need(name in ns, hint)
        return ns[name]

    def explain(exc):
        return _explain(exc) if exc is not None else None

    env = dict(ns=ns, CODE=code, ANSWER=answer or "", OUT=out, log=log, LOG=log, sim=claude_sim, anthropic=anthropic, ast=ast, re=re, json=json, NS=NS,
               need=_need, ok=_ok, get=get, mark=mark, REQS=REQS, fresh=claude_sim.reset, short=_short, explain=explain, call=_call, num=_num, name=_name,
               uses=_uses, results=_results, rtext=_rtext, pass_tool=_pass_tool, breaks=_breaks, BOOM=BOOM, KNOWN_TOOLS=KNOWN_TOOLS,
               validate_messages_request=validate_messages_request, MODEL_ID=ns.get("MODEL", MODEL), DEFAULT_KEY=claude_sim.DEFAULT_API_KEY)
    exec("def __chk():\n" + textwrap.indent(src, "    "), env)

    def reply(d):
        if any(r is not None for r in REQS):
            d["reqs"] = REQS
        return json.dumps(d)

    try:
        env["__chk"]()
        return reply({"ok": True, "msg": "Done."})
    except _Pass as p:
        return reply({"ok": True, "msg": str(p)})
    except _Fail as f:
        return reply({"ok": False, "hint": str(f)})
    except Exception as e:
        return reply({"ok": False, "hint": "The check hit an error: {{" + _fmt_err(e) + "}}"})


def lab_expected(code):
    """Task 4: the last 4 characters of the tool_use_id that asked for CLF-C02 in the parallel reply."""
    try:
        _run(code)
    except BaseException:
        return ""
    for e in claude_sim.log:
        us = _uses(e)
        if len(us) >= 2:
            for u in us:
                if (u.get("input") or {}).get("code") == "CLF-C02":
                    return u["id"][-4:]
    return ""
