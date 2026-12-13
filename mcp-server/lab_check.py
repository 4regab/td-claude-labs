"""The Python side of the MCP lab. The page loads this file into Pyodide after fastmcp is ready.

It does four jobs:
  1. Browser stand-ins that FastMCP needs (sync tools run inline, no threads in a tab).
  2. A message tap: every JSON-RPC message between the client and your server is copied into LAB.log (the Messages tab).
  3. One long-lived client session that the MCP Inspector tab uses (lab_start, lab_stop, lab_rpc, lab_drain, lab_inspect).
  4. lab_check(src, code, answer): runs the learner's server.py, connects a real fastmcp Client and runs the task's check.
It returns JSON: {"ok": true, "msg": "..."} or {"ok": false, "hint": "..."}. {{text}} marks inline code in a message.
Checks of open_edit tasks call mark(i, cond) for each requirement first. Then the JSON also has "reqs": [true|false|null, ...],
which ticks the requirement checklist in the task panel.
"""
import asyncio, ast, contextlib, contextvars, io, json, re, sys, textwrap, time, traceback, types

# The shared page calls claude_sim.reset() before every file it runs. This lab has no Claude simulator, so give it a stand-in.
if "claude_sim" not in sys.modules:
    _cs = types.ModuleType("claude_sim")
    _cs.log = []
    _cs.reset = lambda *a, **k: None
    sys.modules["claude_sim"] = _cs

import fastmcp
from fastmcp import FastMCP, Client
from fastmcp.utilities import async_utils
from fastmcp.utilities.inspect import inspect_fastmcp
import fastmcp.client.transports.memory as _mem

# Browsers have no threads. FastMCP runs sync tools in a thread pool, so run them inline here.
async def _inline(fn, *a, **k):
    return fn(*a, **k)
async_utils.run_sync_in_threadpool = _inline

_LOGGING = contextvars.ContextVar("lab_logging", default=False)


class _Lab:
    def __init__(self):
        self.log = []
        self.sent = 0
        self.session = None
        self.running_code = None
        self.mcp = None


LAB = _Lab()


def _d(x):
    try:
        return x.model_dump(mode="json", by_alias=True, exclude_none=True)
    except Exception:
        return {"raw": repr(x)}


# Copy every JSON-RPC message that crosses the in-memory connection into LAB.log.
class _Tap:
    def __init__(self, s, direction):
        self._s, self._d = s, direction

    async def send(self, item):
        if _LOGGING.get():
            m = getattr(item, "message", item)
            LAB.log.append({"i": len(LAB.log) + 1, "dir": self._d, "t": time.time(), "msg": _d(m)})
        return await self._s.send(item)

    def __getattr__(self, n):
        return getattr(self._s, n)

    def __aiter__(self):
        return self._s.__aiter__()

    async def __aenter__(self):
        await self._s.__aenter__()
        return self

    async def __aexit__(self, *a):
        return await self._s.__aexit__(*a)


_orig_streams = _mem.create_client_server_memory_streams


@contextlib.asynccontextmanager
async def _tapped_streams():
    async with _orig_streams() as (c, s):
        yield (c[0], _Tap(c[1], "client->server")), (s[0], _Tap(s[1], "server->client"))


_mem.create_client_server_memory_streams = _tapped_streams


class _Session:
    """One long-lived client connection, like the Inspector keeps open."""

    def __init__(self, server):
        self.server = server
        self.alive = False
        self.q = asyncio.Queue()
        self.ready = asyncio.get_running_loop().create_future()
        self.task = asyncio.ensure_future(self._run())

    async def _run(self):
        _LOGGING.set(True)
        try:
            async with Client(self.server) as c:
                self.alive = True
                self.ready.set_result(True)
                while True:
                    job = await self.q.get()
                    if job is None:
                        break
                    fn, fut = job
                    try:
                        fut.set_result(await fn(c))
                    except Exception as e:
                        fut.set_exception(e)
        except Exception as e:
            if not self.ready.done():
                self.ready.set_exception(e)
        finally:
            self.alive = False

    async def do(self, fn):
        fut = asyncio.get_running_loop().create_future()
        await self.q.put((fn, fut))
        return await fut

    async def close(self):
        await self.q.put(None)
        try:
            await self.task
        except BaseException:
            pass


def _fmt_err(e):
    """One line for a hint: the error and the line of server.py it came from."""
    if isinstance(e, SyntaxError):
        return ("SyntaxError: %s (server.py, line %s)" % (e.msg, e.lineno)).replace("{", "(").replace("}", ")")
    line = None
    for f in reversed(traceback.extract_tb(e.__traceback__)):
        if f.filename == "server.py":
            line = f.lineno
            break
    text = "%s: %s%s" % (type(e).__name__, e, " (server.py, line %s)" % line if line else "")
    return text.replace("{", "(").replace("}", ")")


def _tb_text(e, code):
    """The error as a Python traceback, for the lab terminal. File "server.py", line N becomes a link to that line."""
    src = code.splitlines()
    out = []
    if isinstance(e, SyntaxError):
        out.append("Traceback (most recent call last):")
        out.append('  File "server.py", line %s' % e.lineno)
        if e.lineno and 0 < e.lineno <= len(src):
            out.append("    " + src[e.lineno - 1].strip())
        out.append("SyntaxError: %s" % e.msg)
        return "\n".join(out)
    out.append("Traceback (most recent call last):")
    for f in traceback.extract_tb(e.__traceback__):
        if f.filename == "server.py":
            out.append('  File "server.py", line %s, in %s' % (f.lineno, f.name))
            if 0 < f.lineno <= len(src):
                out.append("    " + src[f.lineno - 1].strip())
    out.append("".join(traceback.format_exception_only(type(e), e)).rstrip())
    return "\n".join(out)


def _load_user(code, out):
    ns = {"__name__": "server", "__file__": "server.py"}
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        exec(compile(code, "server.py", "exec"), ns)
    server = ns.get("mcp")
    if not isinstance(server, FastMCP):
        server = next((v for v in ns.values() if isinstance(v, FastMCP)), None)
    return ns, server


_NO_SERVER = 'No FastMCP server found. Create one with: mcp = FastMCP("Study Helper")'


def _is_main(n):
    """True for the block: if __name__ == "__main__": ... .run()"""
    if not isinstance(n, ast.If):
        return False
    s = ast.dump(n.test)
    return "__name__" in s and "__main__" in s and any(
        isinstance(b, ast.Expr) and isinstance(b.value, ast.Call) and getattr(b.value.func, "attr", "") == "run" for b in n.body)


def _has_main_block(code):
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return True   # let lab_start report the syntax error, like python server.py would
    return any(_is_main(n) for n in tree.body)


def _main_last(code):
    """The main block is the last statement of the file."""
    try:
        body = ast.parse(code).body
    except SyntaxError:
        return False
    return bool(body) and _is_main(body[-1])


def lab_has_main(code):
    return _has_main_block(code)


async def lab_stop():
    s = LAB.session
    LAB.session = None
    LAB.running_code = None
    if s is not None:
        await s.close()
    return "ok"


async def lab_start(code):
    out = io.StringIO()
    try:
        await lab_stop()
        LAB.log.clear()
        LAB.sent = 0
        ns, server = _load_user(code, out)
        if server is None:
            return json.dumps({"ok": False, "out": out.getvalue(), "error": _NO_SERVER})
        LAB.mcp = server
        s = _Session(server)
        LAB.session = s
        await s.ready
        LAB.running_code = code.strip()
        tools = await s.do(lambda c: c.list_tools())
        return json.dumps({"ok": True, "out": out.getvalue(), "name": server.name, "version": fastmcp.__version__, "tools": [_d(t) for t in tools]})
    except Exception as e:
        LAB.session = None
        LAB.running_code = None
        return json.dumps({"ok": False, "out": out.getvalue(), "error": _tb_text(e, code), "line": _err_line(e)})


def _err_line(e):
    if isinstance(e, SyntaxError):
        return e.lineno
    for f in reversed(traceback.extract_tb(e.__traceback__)):
        if f.filename == "server.py":
            return f.lineno
    return None


def lab_drain():
    new = LAB.log[LAB.sent:]
    LAB.sent = len(LAB.log)
    return json.dumps(new)


async def lab_rpc(kind, payload):
    p = json.loads(payload or "{}")
    s = LAB.session
    if s is None or not s.alive:
        return json.dumps({"ok": False, "error": "The server is not running. In the terminal, run: fastmcp run server.py"})
    try:
        if kind == "tools":
            r = [_d(t) for t in await s.do(lambda c: c.list_tools())]
        elif kind == "resources":
            r = [_d(t) for t in await s.do(lambda c: c.list_resources())]
        elif kind == "templates":
            r = [_d(t) for t in await s.do(lambda c: c.list_resource_templates())]
        elif kind == "prompts":
            r = [_d(t) for t in await s.do(lambda c: c.list_prompts())]
        elif kind == "call":
            async def f(c):
                try:
                    res = await c.call_tool(p["name"], p.get("arguments") or {}, raise_on_error=False)
                except Exception as e:
                    return {"isError": True, "content": [{"type": "text", "text": str(e)}]}
                return {"isError": res.is_error, "content": [_d(x) for x in res.content], "structuredContent": res.structured_content}
            r = await s.do(f)
        elif kind == "read":
            r = [_d(x) for x in await s.do(lambda c: c.read_resource(p["uri"]))]
        elif kind == "prompt":
            r = _d(await s.do(lambda c: c.get_prompt(p["name"], p.get("arguments") or {})))
        else:
            return json.dumps({"ok": False, "error": "Unknown request " + kind})
        return json.dumps({"ok": True, "result": r})
    except Exception as e:
        return json.dumps({"ok": False, "error": str(e)})


# Same summary data that "fastmcp inspect server.py" prints on a real machine.
async def lab_inspect(code):
    out = io.StringIO()
    try:
        ns, server = _load_user(code, out)
        if server is None:
            return json.dumps({"ok": False, "out": out.getvalue(), "error": _NO_SERVER})
        info = await inspect_fastmcp(server)
        return json.dumps({"ok": True, "out": out.getvalue(), "name": info.name, "version": info.version, "generation": info.server_generation,
                           "tools": len(info.tools), "prompts": len(info.prompts), "resources": len(info.resources), "templates": len(info.templates),
                           "fastmcp": info.fastmcp_version, "mcp": info.mcp_version})
    except Exception as e:
        return json.dumps({"ok": False, "out": out.getvalue(), "error": _tb_text(e, code), "line": _err_line(e)})


# ---------- step checks: real Python run against the learner's server ----------
class _Fail(Exception): pass
class _Pass(Exception): pass


def _need(cond, hint):
    if not cond:
        raise _Fail(hint)


def _ok(msg):
    raise _Pass(msg)


async def lab_check(src, code, answer):
    out = io.StringIO()
    try:
        ns, server = _load_user(code, out)
    except Exception as e:
        return json.dumps({"ok": False, "hint": "Your code stops with an error, so I cannot check it yet: {{" + _fmt_err(e) + "}}." + _tip(e)})

    async def tools():
        if server is None: return {}
        async with Client(server) as c:
            return {t.name: _d(t) for t in await c.list_tools()}

    async def resources():
        if server is None: return []
        async with Client(server) as c:
            return [_d(t) for t in await c.list_resources()]

    async def templates():
        if server is None: return []
        async with Client(server) as c:
            return [_d(t) for t in await c.list_resource_templates()]

    async def prompts():
        if server is None: return []
        async with Client(server) as c:
            return [_d(t) for t in await c.list_prompts()]

    async def call(name, args):
        async with Client(server) as c:
            try:
                r = await c.call_tool(name, args, raise_on_error=False)
            except Exception as e:
                return {"isError": True, "text": str(e), "data": None}
        text = " ".join(getattr(x, "text", "") or "" for x in r.content)
        sc = r.structured_content
        if isinstance(sc, dict) and set(sc) == {"result"}:
            val = sc["result"]
        elif sc is not None:
            val = sc
        else:
            try: val = json.loads(text)
            except Exception: val = text
        return {"isError": r.is_error, "text": text, "data": val}

    async def read(uri):
        async with Client(server) as c:
            return [_d(x) for x in await c.read_resource(uri)]

    async def render(name, args):
        async with Client(server) as c:
            return _d(await c.get_prompt(name, args))

    reqs = []   # one entry per requirement of an open_edit task: True (met), False (not met) or None (not checked)

    def mark(i, cond):
        while len(reqs) <= i:
            reqs.append(None)
        reqs[i] = bool(cond)
        return cond

    env = dict(mcp=server, ns=ns, CODE=code, ANSWER=answer or "", LAB=LAB, ast=ast, re=re, json=json,
               tools=tools, resources=resources, templates=templates, prompts=prompts, call=call, read=read, render=render,
               need=_need, ok=_ok, mark=mark, REQS=reqs, has_main=_has_main_block, main_last=_main_last)

    def out(d):
        if any(r is not None for r in reqs):
            d["reqs"] = reqs
        return json.dumps(d)

    exec("async def __chk():\n" + textwrap.indent(src, "    "), env)
    try:
        await env["__chk"]()
        return out({"ok": True, "msg": "Done."})
    except _Pass as p:
        return out({"ok": True, "msg": str(p)})
    except _Fail as f:
        return out({"ok": False, "hint": str(f)})
    except Exception as e:
        return out({"ok": False, "hint": "The check hit an error: " + _fmt_err(e)})


# ---------- async calls from the page ----------
# The shared runtime's callPython cannot wait for an async function. So the page starts one with lab_submit and asks for the
# answer with lab_poll (a quick synchronous call). The answer is always a JSON string. "" means "not finished yet".
_JOBS = {}
_NEXT = [1]
_ASYNC = {"lab_check": lambda: lab_check, "lab_start": lambda: lab_start, "lab_stop": lambda: lab_stop,
          "lab_rpc": lambda: lab_rpc, "lab_inspect": lambda: lab_inspect}


async def _job(i, name, args):
    try:
        r = await _ASYNC[name]()(*args)
    except BaseException as e:  # never leave a job without an answer
        r = json.dumps({"ok": False, "error": "%s: %s" % (type(e).__name__, e), "hint": "The lab hit an error: %s: %s" % (type(e).__name__, e)})
    _JOBS[i] = r if isinstance(r, str) else json.dumps(r)


def lab_submit(name, args_json):
    i = _NEXT[0]
    _NEXT[0] += 1
    asyncio.ensure_future(_job(i, name, json.loads(args_json)))
    return i


def lab_poll(i):
    return _JOBS.pop(i, "")


def _tip(e):
    if isinstance(e, NameError):
        return " A name is not defined. Did you type the code of the earlier tasks, and spell the name the same way?"
    if isinstance(e, IndentationError):
        return " Python cares about indentation. Each level is 4 spaces."
    if isinstance(e, SyntaxError):
        return " Compare the line with the code in the task. A missing bracket, quote or colon is the usual cause."
    return ""


"python ready"
