"""The check harness for the Messages API lab. The page loads this file into Python after the simulator and scenarios.

lab_check(src, code, answer) runs the learner's main.py, then runs the task's check (src) against the real objects.
It returns JSON: {"ok": true, "msg": "..."} or {"ok": false, "hint": "..."}. {{text}} marks inline code in a message.
"""
import ast, contextlib, io, json, re, textwrap, traceback
import anthropic
import claude_sim
from anthropic.types import Message, Usage, TextBlock, ThinkingBlock, ToolUseBlock

MODEL = "claude-opus-5-5"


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
    if isinstance(e, AttributeError) and "'text'" in s:
        return " That block is not a text block. Loop over message.content and keep the blocks whose type is 'text'."
    if isinstance(e, anthropic.BadRequestError) and "end with a user message" in s:
        return " Add your new question as a user turn after Claude's reply. The conversation must end with a user message."
    if isinstance(e, anthropic.BadRequestError) and ".role" in s:
        return " The first message must be a user message. Put the system prompt in the system parameter."
    if isinstance(e, anthropic.BadRequestError):
        return " The API refused the request. Read the message above and compare it with the code in the task."
    if isinstance(e, NameError):
        return " A name is not defined. Did you type the code of the earlier tasks, and spell the name the same way?"
    if isinstance(e, ModuleNotFoundError):
        return " That module is not available in the lab."
    if isinstance(e, IndentationError):
        return " Python cares about indentation. Each level is 4 spaces."
    if isinstance(e, EOFError):
        return " input() ran out of lines. In the lab it reads cli_inputs.txt, and the last line is quit. Stop the loop when the user types quit."
    return ""


def _mk(reason, *content):
    """A real anthropic.types.Message with the given stop_reason."""
    blocks = list(content) if (content or reason == "refusal") else [TextBlock(type="text", text="ok", citations=None)]
    return Message(id="msg_check", type="message", role="assistant", model=MODEL, content=blocks,
                   stop_reason=reason, stop_sequence=None, usage=Usage(input_tokens=1, output_tokens=1))


def _mk_unknown():
    return Message.model_construct(id="msg_check", type="message", role="assistant", model=MODEL, content=[],
                                   stop_reason="a_reason_from_the_future", stop_sequence=None, usage=Usage(input_tokens=1, output_tokens=1))


def _text(t):
    return TextBlock(type="text", text=t, citations=None)


def _think():
    return ThinkingBlock(type="thinking", thinking="", signature="c2ln")


def _tool(name="get_exam_info"):
    return ToolUseBlock(type="tool_use", id="toolu_check", name=name, input={})


def _exec(code, ns, out):
    """Run main.py like `python main.py`. sys.exit() or sys.exit(0) is a normal end, as in a real terminal."""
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


def _vis_text(content):
    """Visible text of a reply: the text blocks joined. Works on SDK blocks, dicts and plain strings."""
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


def _cli_run(code, lines):
    """Run main.py again with these lines fed to input(). Returns (output, log entries, error or None, lines read)."""
    _cli_set_lines(lines)    # defined in scenarios.py, which the page loads first
    out, err = io.StringIO(), None
    try:
        claude_sim.reset()
        _exec(code, {"__name__": "__main__", "__file__": "main.py"}, out)
    except BaseException as e:
        err = e
    finally:
        reads = _cli_reads()
        _cli_set_lines(None)
    return out.getvalue(), list(claude_sim.log), err, reads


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
    env = dict(ns=ns, CODE=code, ANSWER=answer or "", OUT=out, LOG=claude_sim.log, anthropic=anthropic, ast=ast, re=re, json=json,
               need=_need, ok=_ok, mark=_mark, REQS=REQS, mk=_mk, mk_unknown=_mk_unknown, TEXT=_text, THINK=_think, TOOL=_tool,
               Message=Message, vis_text=_vis_text, req_of=_req_of, cli_run=lambda lines: _cli_run(code, lines), fmt_err=_fmt_err)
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
    """The input token count of the follow-up request (task 4), to show the answer when the solution is shown."""
    ns, _ = _run(code)
    return str(ns["follow_up"].usage.input_tokens)
