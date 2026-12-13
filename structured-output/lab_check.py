"""The check harness for the "Structured output you can trust" lab. The page loads this file into Python after the simulator and scenarios.

lab_check(src, code, answer) runs the learner's main.py like `import main` (the `if __name__ == "__main__":` blocks do not run),
then runs the task's check (src) against the real functions and objects.
It returns JSON: {"ok": true, "msg": "..."} or {"ok": false, "hint": "..."}. {{text}} marks inline code in a message.
"""
import ast, contextlib, io, json, re, textwrap, traceback
import anthropic
import claude_sim
import scenarios


# BaseException, so a check raised inside the learner's function (for example a request counter) is not swallowed by their "except Exception".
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
    if isinstance(e, NameError):
        return " A name is not defined. Did you type the code of the earlier tasks, and spell the name the same way?"
    if isinstance(e, IndentationError):
        return " Python cares about indentation. Each level is 4 spaces."
    if isinstance(e, SyntaxError):
        return " Compare your line with the code in the task. A bracket, a quote or a colon may be missing."
    return ""


def _run(code):
    """Run main.py like `import main`: the main blocks do not run."""
    claude_sim.reset()   # the same request IDs as the run in the terminal
    out = io.StringIO()
    ns = {"__name__": "lab_check", "__file__": "main.py"}
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        exec(compile(code, "main.py", "exec"), ns)
    return ns, out.getvalue()


def _traced(fn, *a, **k):
    """Call fn and return (result, log entries made during the call, error or None)."""
    n = len(claude_sim.log)
    try:
        return fn(*a, **k), claude_sim.log[n:], None
    except Exception as e:
        return None, claude_sim.log[n:], e


def _run_main(code):
    """Run main.py like `python main.py`. Returns (output, error or None)."""
    out = io.StringIO()
    ns = {"__name__": "__main__", "__file__": "main.py"}
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            exec(compile(code, "main.py", "exec"), ns)
        return out.getvalue(), None
    except Exception as e:
        return out.getvalue(), e


def _api_msg(err):
    body = getattr(err, "body", None)
    if isinstance(body, dict):
        inner = body.get("error")
        if isinstance(inner, dict) and inner.get("message"):
            return str(inner["message"])
    return getattr(err, "message", None) or str(err)


def _block_text(content):
    """The text of an assistant turn: a string, or a list of blocks (the thinking block has no text)."""
    if isinstance(content, str):
        return content
    return "".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text")


def _message(d):
    """A real anthropic.types.Message from plain JSON, for checks that feed the learner's code their own replies."""
    base = {"id": "msg_check", "type": "message", "role": "assistant", "model": "claude-opus-5-5", "stop_reason": "end_turn",
            "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1}}
    return anthropic.types.Message.model_validate({**base, **d})


def lab_check(src, code, answer):
    try:
        ns, out = _run(code)
    except BaseException as e:
        return json.dumps({"ok": False, "hint": "Your code stops with an error, so I cannot check it yet: {{" + _fmt_err(e) + "}}." + _tip(e)})
    # Requirement ticks for open_edit tasks: mark(i, cond) sets REQS[i] and returns cond. Checks call it for every requirement first.
    REQS = []

    def mark(i, cond):
        while len(REQS) <= i:
            REQS.append(None)
        REQS[i] = bool(cond)
        return cond

    env = dict(ns=ns, CODE=code, ANSWER=answer or "", OUT=out, LOG=claude_sim.log, anthropic=anthropic, claude_sim=claude_sim, scenarios=scenarios,
               ast=ast, re=re, json=json, io=io, contextlib=contextlib, need=_need, ok=_ok, traced=_traced, api_msg=_api_msg, block_text=_block_text,
               run_main=lambda: _run_main(code), mark=mark, REQS=REQS, message=_message)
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
