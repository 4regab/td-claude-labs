"""The check harness for the "Test and debug a Claude feature" lab. The page loads this file into Python after the simulator and scenarios.

lab_check(src, code, answer) runs the learner's main.py like `python main.py`, then runs the task's check (src) against the real objects.
It returns JSON: {"ok": true, "msg": "..."} or {"ok": false, "hint": "..."}. {{text}} marks inline code in a message.
"""
import ast, contextlib, io, json, re, textwrap, traceback
import anthropic
import claude_sim
import scenarios
from anthropic.types import Message

MODEL = "claude-opus-5-5"


# BaseException, so a check raised inside the learner's code is not swallowed by their "except Exception".
class _Fail(BaseException): pass
class _Pass(BaseException): pass


def _need(cond, hint):
    if not cond:
        raise _Fail(hint)


def _ok(msg):
    raise _Pass(msg)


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


def _tip(e):
    s = str(e)
    if isinstance(e, RuntimeError) and "max_tokens" in s:
        return " Your guard works: it stopped a reply that was cut off. Now fix the cause too: set {{MAX_TOKENS = 1024}}."
    if isinstance(e, json.JSONDecodeError):
        return " json.loads got text that is not JSON. Was the reply cut off, or wrapped in a sentence? Print it and look."
    if isinstance(e, AttributeError) and "'text'" in s:
        return " That block is not a text block. Read the text with {{get_text(resp)}}, never {{content[0].text}}."
    if isinstance(e, TypeError) and "unexpected keyword argument" in s and "temperature" in s:
        return " Claude Opus 5.5 does not accept temperature. Remove it."
    if isinstance(e, anthropic.BadRequestError):
        return " The API refused the request. Read the message above and compare it with the code in the task."
    if isinstance(e, NameError):
        return " A name is not defined. Did you type the code of the earlier tasks, and spell the name the same way?"
    if isinstance(e, KeyError):
        return " A key is missing from a dict. Compare the key names with the code in the task."
    if isinstance(e, IndentationError):
        return " Python cares about indentation. Each level is 4 spaces."
    if isinstance(e, SyntaxError):
        return " Compare your line with the code in the task. A bracket, a quote or a colon may be missing."
    return ""


def _exec(code, ns, out):
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        try:
            exec(compile(code, "main.py", "exec"), ns)
        except SystemExit as e:
            if e.code not in (None, 0):
                raise


def _run(code):
    claude_sim.reset()   # the same request IDs as the run in the terminal
    out = io.StringIO()
    ns = {"__name__": "__main__", "__file__": "main.py"}
    _exec(code, ns, out)
    return ns, out.getvalue()


def _traced(fn, *a, **k):
    """Call fn and return (result, log entries made during the call, error or None)."""
    n = len(claude_sim.log)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            return fn(*a, **k), claude_sim.log[n:], None
    except (_Fail, _Pass):
        raise
    except Exception as e:
        return None, claude_sim.log[n:], e


def _text_of(resp):
    """Visible text of a Message (or of a response dict from the log)."""
    content = resp.get("content", []) if isinstance(resp, dict) else getattr(resp, "content", [])
    out = []
    for b in content or []:
        t = b.get("type") if isinstance(b, dict) else getattr(b, "type", None)
        if t == "text":
            out.append(b.get("text", "") if isinstance(b, dict) else b.text)
    return "".join(out)


def _user_text(entry):
    req = entry.get("request") if isinstance(entry, dict) else None
    return claude_sim.last_user_text(req) if isinstance(req, dict) else ""


def _grade(text, case):
    """The lab's own exact-match grader, to compare with the learner's numbers."""
    try:
        got = json.loads(text)
    except ValueError:
        return False
    return isinstance(got, dict) and got.get("category") == case.get("category") and got.get("priority") == case.get("priority")


def _find(d, phrase):
    """The key of dict d (a ticket) that contains phrase, or None."""
    if not isinstance(d, dict):
        return None
    return next((k for k in d if isinstance(k, str) and phrase in k.lower()), None)


def _close(a, b):
    try:
        return abs(float(a) - float(b)) < 1e-9
    except (TypeError, ValueError):
        return False


def lab_check(src, code, answer):
    try:
        ns, out = _run(code)
    except BaseException as e:
        return json.dumps({"ok": False, "hint": "Your code stops with an error, so I cannot check it yet: {{" + _fmt_err(e) + "}}." + _tip(e)})
    REQS = []

    def mark(i, cond):
        while len(REQS) <= i:
            REQS.append(None)
        REQS[i] = bool(cond)
        return cond

    env = dict(ns=ns, CODE=code, ANSWER=(answer or "").strip(), OUT=out, LOG=claude_sim.log, anthropic=anthropic, claude_sim=claude_sim,
               scenarios=scenarios, Message=Message, ast=ast, re=re, json=json, need=_need, ok=_ok, mark=mark, REQS=REQS,
               traced=_traced, text_of=_text_of, user_text=_user_text, grade=_grade, find=_find, close=_close, fmt_err=_fmt_err, MODEL=MODEL)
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
