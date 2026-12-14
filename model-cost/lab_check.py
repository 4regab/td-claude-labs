"""The check harness for the model cost lab. The page loads this file into Python after the simulator and scenarios.

lab_check(src, code, answer) runs the learner's main.py, then runs the task's check (src) against the real objects.
It returns JSON: {"ok": true, "msg": "..."} or {"ok": false, "hint": "..."}. {{text}} marks inline code in a message.
"""
import ast, contextlib, io, json, math, re, textwrap, traceback
import anthropic
import claude_sim
from anthropic.types import Message, Usage

MODEL = "claude-opus-5-5"
HAIKU = "claude-haiku-5-5"
# Reference prices (US dollars per million tokens) from https://platform.claude.com/docs/en/about-claude/pricing,
# checked 2026-12-14: (base input, output, cache read multiplier). 5-minute cache write = 1.25 x base input.
# Haiku 5.5 prices are for prompts up to 100,000 tokens. Every prompt in this lab is far below that.
REF = {MODEL: (4.00, 20.00, 0.05), HAIKU: (0.10, 0.50, 0.10)}
WRITE_5M = 1.25


class _Fail(Exception): pass
class _Pass(Exception): pass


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
    if isinstance(e, TypeError) and "Missing required arguments" in s:
        return " Every request needs model, max_tokens and messages."
    if isinstance(e, TypeError) and "unexpected keyword argument 'effort'" in s:
        return " Effort is not its own argument. Pass output_config={\"effort\": effort}."
    if isinstance(e, AttributeError) and "'text'" in s:
        return " That block is not a text block. Use get_text(message), which keeps only the text blocks."
    if isinstance(e, anthropic.AnthropicError) and "results_url" in s:
        return " The batch has not ended yet. Retrieve it in a loop until processing_status is \"ended\", then read the results."
    if isinstance(e, anthropic.BadRequestError) and "cache_control" in s:
        return " Check your cache_control blocks: at most 4, and each one is {\"type\": \"ephemeral\"}."
    if isinstance(e, anthropic.BadRequestError):
        return " The API refused the request. Read the message above and compare it with the code in the task."
    if isinstance(e, KeyError):
        return " A key is missing from a dict. Check the spelling of the model ID and the customer names."
    if isinstance(e, NameError):
        return " A name is not defined. Did you type the code of the earlier tasks, and spell the name the same way?"
    if isinstance(e, IndentationError):
        return " Python cares about indentation. Each level is 4 spaces."
    return ""


def _exec(code, ns, out):
    """Run main.py like `python main.py`. sys.exit() or sys.exit(0) is a normal end, as in a real terminal."""
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        try:
            exec(compile(code, "main.py", "exec"), ns)
        except SystemExit as e:
            if e.code not in (None, 0):
                raise


def _run(code):
    claude_sim.reset()   # the same request IDs as the run in the terminal, and an empty prompt cache
    out = io.StringIO()
    ns = {"__name__": "__main__", "__file__": "main.py"}
    _exec(code, ns, out)
    return ns, out.getvalue()


def _vis_text(content):
    """Visible text of a reply: the text blocks joined. Works on SDK objects, dicts and plain strings."""
    if isinstance(content, str):
        return content
    if hasattr(content, "content"):
        content = content.content
    if isinstance(content, dict):
        content = content.get("content", [])
    parts = []
    for b in content or []:
        t = b.get("type") if isinstance(b, dict) else getattr(b, "type", None)
        if t == "text":
            parts.append(b.get("text", "") if isinstance(b, dict) else b.text)
    return "".join(parts)


def _req_of(m):
    """The request whose reply is the Message m (looked up in the simulator log by the message id)."""
    mid = getattr(m, "id", None)
    return next((e["request"] for e in claude_sim.log if isinstance(e.get("response"), dict) and e["response"].get("id") == mid), {})


def _sys_text(req):
    s = (req or {}).get("system")
    if isinstance(s, str):
        return s
    if isinstance(s, list):
        return "\n".join(b.get("text", "") for b in s if isinstance(b, dict))
    return ""


def _bps(req):
    """Where the request's cache breakpoints are, for example ['system.0', 'system.1'] ([] when none or invalid)."""
    try:
        pos, bps = claude_sim.cache.breakpoints(req or {})
    except ValueError:
        return []
    return [pos[k]["where"] for k, _ in bps]


def _bp_on_question(req):
    """True when a breakpoint sits on the last user message (the question, which changes on every request)."""
    msgs = (req or {}).get("messages") or []
    last = "messages.%d" % (len(msgs) - 1)
    return any(w == last or w.startswith(last + ".") for w in _bps(req))


def _u(input_tokens=0, output_tokens=0, write=0, read=0):
    return Usage(input_tokens=int(input_tokens), output_tokens=int(output_tokens),
                 cache_creation_input_tokens=int(write), cache_read_input_tokens=int(read))


def _ug(usage, name):
    v = usage.get(name) if isinstance(usage, dict) else getattr(usage, name, 0)
    return v or 0


def _ref_cost(usage, model=MODEL, cached=True):
    """Reference dollar cost of one request (usage object or dict). cached=False prices every input token at base."""
    pin, pout, read = REF[model]
    i, o = _ug(usage, "input_tokens"), _ug(usage, "output_tokens")
    w, r = _ug(usage, "cache_creation_input_tokens"), _ug(usage, "cache_read_input_tokens")
    if not cached:
        return ((i + w + r) * pin + o * pout) / 1e6
    return (i * pin + w * pin * WRITE_5M + r * pin * read + o * pout) / 1e6


def _close(a, b):
    try:
        return math.isclose(float(a), float(b), rel_tol=1e-6, abs_tol=1e-12)
    except (TypeError, ValueError):
        return False


def _call(fn, *args):
    """(result, error) of fn(*args), so a check can report the learner's error instead of crashing."""
    try:
        return fn(*args), None
    except Exception as e:
        return None, e


REQS = []


def _mark(i, cond):
    """Tick (True) or cross (False) requirement i of an open_edit task. Returns cond."""
    while len(REQS) <= i:
        REQS.append(None)
    REQS[i] = bool(cond)
    return cond


def _result(d):
    if any(r is not None for r in REQS):
        d["reqs"] = list(REQS)
    return json.dumps(d)


def lab_check(src, code, answer):
    del REQS[:]
    try:
        ns, out = _run(code)
    except BaseException as e:
        return json.dumps({"ok": False, "hint": "Your code stops with an error, so I cannot check it yet: {{" + _fmt_err(e) + "}}." + _tip(e)})
    import review_data
    env = dict(ns=ns, CODE=code, ANSWER=answer or "", OUT=out, LOG=claude_sim.log, anthropic=anthropic, claude_sim=claude_sim,
               ast=ast, re=re, json=json, math=math, need=_need, ok=_ok, mark=_mark, REQS=REQS, Message=Message,
               vis_text=_vis_text, req_of=_req_of, sys_text=_sys_text, bps=_bps, bp_on_question=_bp_on_question,
               U=_u, ref_cost=_ref_cost, close=_close, call=_call, fmt_err=_fmt_err, MODEL=MODEL, HAIKU=HAIKU,
               RULES=review_data.RULES, POLICIES=review_data.POLICIES, QUESTIONS=review_data.QUESTIONS,
               TICKET_SYSTEM=review_data.TICKET_SYSTEM, LABELLED_TICKETS=review_data.LABELLED_TICKETS)
    exec("def __chk():\n" + textwrap.indent(src, "    "), env)
    try:
        env["__chk"]()
        return _result({"ok": True, "msg": "Done."})
    except _Pass as p:
        return _result({"ok": True, "msg": str(p)})
    except _Fail as f:
        return _result({"ok": False, "hint": str(f)})
    except Exception as e:
        return _result({"ok": False, "hint": "The check hit an error: {{" + _fmt_err(e) + "}}"})


def lab_expected(code):
    """Not used: every question in this lab is multiple choice."""
    return ""
