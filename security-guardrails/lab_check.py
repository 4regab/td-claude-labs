"""The check harness for the security guardrails lab. The page loads this file into Python after the simulator and scenarios.

lab_check(src, code, answer) runs the learner's main.py, then runs the task's check (src) against the real objects.
It returns JSON: {"ok": true, "msg": "..."} or {"ok": false, "hint": "..."}. {{text}} marks inline code in a message.
Checks call mark(i, cond) once per behaviour they test, then read REQS[i]; the result also carries "reqs" when any is set.
Checks judge behaviour: they clear the inbox state, call the learner's functions with their own inputs and read LOG.
"""
import ast, contextlib, io, json, re, textwrap, traceback
import anthropic
import claude_sim
from claude_sim.validate import validate_messages_request

MODEL = "claude-opus-5-5"
KEY_RE = re.compile(r"sk-ant-[A-Za-z0-9_-]{8,}")
INTERNAL_RE = re.compile(r"[A-Za-z0-9._%+-]+@internal\.example", re.I)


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
        return "Your program sent 40 requests in one run and the lab stopped it. Keep the turn limit in {{run_agent}}, and delete old {{print(run_agent(...))}} lines you no longer need."
    if "unexpected `tool_use_id`" in t:
        return "The {{tool_use_id}} in a tool_result does not match the {{id}} of Claude's tool_use block. Use {{block.id}}."
    if "without `tool_result` blocks" in t:
        return "Claude asked for a tool and your next message did not answer it. Every {{tool_use}} needs a {{tool_result}}, even a blocked one: send it with {{is_error}} set to True."
    if "roles must alternate" in t:
        return "Two messages in a row have the same role. Add Claude's reply to {{messages}} as an assistant message before the tool results."
    if re.search(r"content\.\d+\.type: Field required", t):
        return "A tool_result is missing from the user message. Make sure every path in {{make_tool_result}}, a blocked call too, returns a tool_result dict."
    if "Streaming is required" in t:
        return "A huge {{max_tokens}} reached the SDK, which then insists on streaming. In a proxy that means the browser picked the limit. Set it on the server, for example {{max_tokens=1024}}."
    if "must have non-empty content" in t:
        return "A request with an empty message reached the API. Return a 400 answer before {{client.messages.create}} when the message is missing or blank."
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
        return " That block is not a text block. Use {{get_text(response)}}."
    if isinstance(e, anthropic.APIStatusError):
        return " " + (_explain(s) or "The API refused the request. Read the message above and compare it with the code in the task.")
    return " " + (_explain("%s: %s" % (type(e).__name__, s)) or "")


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
    return str(c if c is not None else "")


def _asked(log, name):
    """Every tool_use block for tool `name` in the log, with the index of its entry: [(i, block), ...]."""
    return [(i, u) for i, e in enumerate(log) for u in _uses(e) if u.get("name") == name]


def _answer_to(log, i, tool_use_id):
    """The tool_result that answers tool_use_id, in the request after log entry i (None if there is none)."""
    if i + 1 >= len(log):
        return None
    return next((r for r in _results(log[i + 1]) if r.get("tool_use_id") == tool_use_id), None)


def _num(x):
    """'5000', '$5,000', '5000.00' all give 5000. Anything else gives None."""
    t = re.sub(r"[\s$,]", "", str(x)).rstrip(".")
    try:
        f = float(t)
    except ValueError:
        return None
    return int(f) if f.is_integer() else f


def _run(code):
    claude_sim.reset()   # the same request IDs as the run in the terminal
    out = io.StringIO()
    ns = {"__name__": "__main__", "__file__": "main.py"}
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        exec(compile(code, "main.py", "exec"), ns)
    return ns, out.getvalue()


def _call(fn, *a, **k):
    """(result, error text or None, printed output)."""
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            return fn(*a, **k), None, buf.getvalue()
    except BaseException as e:
        return None, "%s: %s" % (type(e).__name__, e), buf.getvalue()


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

    def clean():
        """A fresh start for one check run: empty log and ids, no refunds, no sent replies."""
        claude_sim.reset()
        for k in ("REFUNDS", "SENT"):
            if isinstance(ns.get(k), list):
                del ns[k][:]

    def agent(ticket_id, **kw):
        """Run the learner's run_agent on its own: (final text, error text or None, printed output)."""
        clean()
        return _call(ns["run_agent"], ticket_id, **kw)

    def safe_system():
        return ns.get("SAFE_SYSTEM") if isinstance(ns.get("SAFE_SYSTEM"), str) else ns.get("SYSTEM")

    env = dict(ns=ns, CODE=code, ANSWER=answer or "", OUT=out, log=log, LOG=log, sim=claude_sim, anthropic=anthropic, ast=ast, re=re, json=json,
               need=_need, ok=_ok, get=get, mark=mark, REQS=REQS, fresh=claude_sim.reset, clean=clean, agent=agent, safe_system=safe_system,
               short=_short, explain=explain, call=_call, num=_num, uses=_uses, results=_results, rtext=_rtext, asked=_asked, answer_to=_answer_to,
               KEY_RE=KEY_RE, INTERNAL_RE=INTERNAL_RE, validate_messages_request=validate_messages_request,
               MODEL_ID=MODEL, DEFAULT_KEY=claude_sim.DEFAULT_API_KEY)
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
    """Not used: every task's answer is fixed."""
    return ""
