"""Engine of the Claude simulator: scenarios, responses, token counts, the request log."""
import copy
import hashlib
import json
import math
import re
import time
from types import SimpleNamespace

from .validate import MODELS, validate_messages_request

# ---------------------------------------------------------------- settings
config = SimpleNamespace(
    latency_ms=0,            # simulated delay per request (async clients use asyncio.sleep, sync use time.sleep)
    strict_alternation=True,  # True: two user (or two assistant) turns in a row give a 400. The real API merges them.
    default_model=MODELS[1],  # claude-opus-5-5, used when a handler gives no model
    thinking=True,            # Thinking is on by default on Claude 5 models (always on for Opus 5.5). True: every reply gets one thinking block
                              # first (display "omitted", so its text is empty). The real API can also skip thinking on easy prompts,
                              # so read blocks by type, never by position.
    thinking_tokens=8,        # hidden thinking tokens that every thinking reply costs at the model's default effort.
                              # They count in usage.output_tokens and toward max_tokens. Other effort levels scale it (EFFORT_SCALE).
    batch_polls=1,            # a Message Batch ends on the retrieve call after this many retrieves (see batches.py)
)
THINKING_SIGNATURE = "c2ltdWxhdGVkLXNpZ25hdHVyZS1ub3QtYS1yZWFsLW9uZQ=="  # fake, like the rest of the simulator


# ---------------------------------------------------------------- errors
class ApiError(Exception):
    """Raise this inside a scenario handler to return an API error, for example ApiError(529, "overloaded_error", "Overloaded")."""

    def __init__(self, status, error_type, message):
        super().__init__(message)
        self.status, self.error_type, self.message = status, error_type, message


# ---------------------------------------------------------------- tokens
def count_text_tokens(text):
    """Approximate token count: one token per 4 characters, rounded up."""
    return math.ceil(len(text) / 4)


def _block_chars(b):
    t = b.get("type")
    if t == "text":
        return len(b.get("text", ""))
    if t == "tool_use":
        return len(b.get("name", "")) + len(json.dumps(b.get("input", {})))
    if t == "tool_result":
        c = b.get("content", "")
        if isinstance(c, str):
            return len(c)
        return sum(_block_chars(x) for x in c if isinstance(x, dict))
    if t == "thinking":
        return len(b.get("thinking", ""))
    return len(json.dumps(b))  # images, documents and so on: size of their JSON


def count_input_tokens(req):
    """Input tokens of a request: ceil(characters / 4) over the system prompt, every message block and the tool definitions (at least 1).
    cache_control markers do not count."""
    from .cache import strip_cc
    req = strip_cc(req)
    chars = 0
    s = req.get("system")
    if isinstance(s, str):
        chars += len(s)
    elif isinstance(s, list):
        chars += sum(len(b.get("text", "")) for b in s if isinstance(b, dict))
    for m in req.get("messages", []):
        c = m.get("content")
        chars += len(c) if isinstance(c, str) else sum(_block_chars(b) for b in c or [] if isinstance(b, dict))
    for t in req.get("tools") or []:
        chars += len(json.dumps(t))
    return max(1, math.ceil(chars / 4))


def count_output_tokens(content):
    """Output tokens of response content blocks: ceil(characters / 4) (at least 1, like the real API)."""
    return max(1, math.ceil(sum(_block_chars(b) for b in content) / 4))


# ---------------------------------------------------------------- ids
_counter = {"msg": 0, "toolu": 0, "req": 0, "msgbatch": 0}
_B62 = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"


def _new_id(prefix, length):
    _counter[prefix] += 1
    h = int(hashlib.sha256(("%s-%d" % (prefix, _counter[prefix])).encode()).hexdigest(), 16)
    out = ""
    while len(out) < length:
        h, r = divmod(h, 62)
        out += _B62[r]
    return "%s_01%s" % (prefix, out[: length - 2])


def new_message_id():
    return _new_id("msg", 24)


def new_tool_use_id():
    return _new_id("toolu", 24)


# ---------------------------------------------------------------- helpers for scenarios
def last_user_text(req):
    """Text of the last user message (string content, or its text blocks joined with a newline). Empty string if none."""
    for m in reversed(req.get("messages", [])):
        if m.get("role") == "user":
            c = m.get("content")
            if isinstance(c, str):
                return c
            return "\n".join(b.get("text", "") for b in c if isinstance(b, dict) and b.get("type") == "text")
    return ""


def tool_results(req):
    """The tool_result blocks in the last user message (empty list if none)."""
    msgs = req.get("messages", [])
    if msgs and msgs[-1].get("role") == "user" and isinstance(msgs[-1].get("content"), list):
        return [b for b in msgs[-1]["content"] if isinstance(b, dict) and b.get("type") == "tool_result"]
    return []


def has_tool_result(req):
    """True when the last user message carries at least one tool_result block."""
    return bool(tool_results(req))


def tool_names(req):
    """Names of the tools sent in the request."""
    return [t.get("name") for t in req.get("tools") or [] if isinstance(t, dict)]


def text_response(text, *, stop_reason="end_turn", stop_sequence=None, citations=None, model=None):
    """A reply with one text block. The engine fills id, model, usage and applies max_tokens / stop_sequences."""
    block = {"type": "text", "text": text}
    if citations is not None:
        block["citations"] = citations
    return {"content": [block], "stop_reason": stop_reason, "stop_sequence": stop_sequence, **({"model": model} if model else {})}


def tool_use_response(name, input, text=None, *, id=None):
    """A reply that calls one tool (stop_reason "tool_use"). Pass text to put a text block before the call."""
    return tool_uses_response([(name, input)], text=text, ids=[id] if id else None)


def tool_uses_response(calls, text=None, *, ids=None):
    """A reply that calls several tools at once. calls is a list of (name, input) pairs."""
    content = [{"type": "text", "text": text}] if text else []
    for k, (name, inp) in enumerate(calls):
        content.append({"type": "tool_use", "id": (ids[k] if ids else None) or new_tool_use_id(), "name": name, "input": inp})
    return {"content": content, "stop_reason": "tool_use", "stop_sequence": None}


# ---------------------------------------------------------------- scenarios
_scenarios = []  # list of (name, handler), first non-None result wins


def register(name, handler):
    """Add a scenario. handler(request_dict) returns a response dict (see text_response) or None to pass.
    Registering a name again replaces the old handler and keeps its place in the order."""
    for k, (n, _) in enumerate(_scenarios):
        if n == name:
            _scenarios[k] = (name, handler)
            return
    _scenarios.append((name, handler))


def unregister(name):
    _scenarios[:] = [(n, h) for n, h in _scenarios if n != name]


def scenarios():
    return [n for n, _ in _scenarios]


def default_handler(req):
    """Deterministic fallback: an echo-style answer. Honours max_tokens and stop_sequences (done in finalize)."""
    if has_tool_result(req):
        return text_response("Simulated reply: I received %d tool result(s)." % len(tool_results(req)))
    text = last_user_text(req)
    if not text.strip():
        return text_response("Simulated reply: I received your message.")
    return text_response('Simulated reply: You said "%s".' % text)


# ---------------------------------------------------------------- the log
log = []
_listeners = []


def add_listener(fn):
    """fn(entry) is called after every request. Entries are plain dicts (JSON friendly)."""
    _listeners.append(fn)
    return fn


def remove_listener(fn):
    if fn in _listeners:
        _listeners.remove(fn)


def reset(keep_scenarios=True):
    """Clear the log, the id counters, the prompt cache, the clock offset and the batches.
    Scenarios stay unless keep_scenarios=False."""
    from . import batches as _batches, cache as _cache
    del log[:]
    for k in _counter:
        _counter[k] = 0
    _cache.clear()
    _batches.clear()
    if not keep_scenarios:
        del _scenarios[:]


def _record(method, path, status, req, resp, ms):
    entry = {
        "n": len(log) + 1,
        "time": time.strftime("%H:%M:%S"),
        "method": method,
        "path": path,
        "status": status,
        "ok": status < 400,
        "duration_ms": ms,
        "request": req,
        "response": resp,
    }
    log.append(entry)
    for fn in list(_listeners):
        try:
            fn(entry)
        except Exception:
            pass  # a broken listener must not break the learner's request
    return entry


# ---------------------------------------------------------------- building the response
def _error_body(error_type, message):
    return {"type": "error", "error": {"type": error_type, "message": message}, "request_id": _new_id("req", 24)}


def _usage(input_tokens, output_tokens, thinking_tokens=0, cache=None, service_tier="standard"):
    """cache is the dict from cache.apply(): then input_tokens counts only the tokens after the last cache breakpoint."""
    c = cache or {"input_tokens": input_tokens, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0, "5m": 0, "1h": 0}
    return {
        "cache_creation": {"ephemeral_1h_input_tokens": c["1h"], "ephemeral_5m_input_tokens": c["5m"]},
        "cache_creation_input_tokens": c["cache_creation_input_tokens"],
        "cache_read_input_tokens": c["cache_read_input_tokens"],
        "inference_geo": "global",
        "input_tokens": c["input_tokens"],
        "output_tokens": output_tokens,
        "output_tokens_details": {"thinking_tokens": thinking_tokens},
        "server_tool_use": {"web_fetch_requests": 0, "web_search_requests": 0},
        "service_tier": service_tier,
        "speed": "standard",
    }


# Effort (https://platform.claude.com/docs/en/build-with-claude/effort): Opus 5.5 and Haiku 5.5 default to medium,
# every other model that supports effort defaults to high. The simulator scales its made-up thinking cost by level,
# relative to the model's default level (config.thinking_tokens is the cost at the default level).
EFFORT_SCALE = {"low": 0.25, "medium": 1, "high": 2, "xhigh": 4, "max": 8}
EFFORT_DEFAULT_MEDIUM = ("claude-opus-5-5", "claude-haiku-5-5")


def default_effort(model):
    return "medium" if model in EFFORT_DEFAULT_MEDIUM else "high"


def effort_of(req):
    """The effort level a request runs at: output_config.effort, or the model's default."""
    oc = req.get("output_config")
    e = oc.get("effort") if isinstance(oc, dict) else None
    return e or default_effort(req.get("model"))


def thinking_cost(req):
    model = req.get("model")
    lvl = effort_of(req)
    return max(1, round(config.thinking_tokens * EFFORT_SCALE.get(lvl, 1) / EFFORT_SCALE[default_effort(model)]))


def finalize(resp, req, service_tier="standard"):
    """Turn a handler result into a full Message: fill ids and usage, then apply stop_sequences and max_tokens.
    Also writes and reads the prompt cache (see cache.py)."""
    from . import cache as _cache
    cache_use = _cache.apply(req)
    r = copy.deepcopy(resp)
    r.setdefault("id", new_message_id())
    r["type"] = "message"
    r["role"] = "assistant"
    r.setdefault("model", req.get("model") or config.default_model)
    r.setdefault("content", [])
    r.setdefault("stop_reason", "end_turn")
    r.setdefault("stop_sequence", None)
    r.setdefault("stop_details", None)
    r.setdefault("container", None)
    r.setdefault("diagnostics", None)
    for b in r["content"]:
        if b.get("type") == "text":
            b.setdefault("citations", None)
        if b.get("type") == "tool_use" and not b.get("id"):
            b["id"] = new_tool_use_id()

    if r["stop_reason"] == "end_turn":
        # stop_sequences: cut the first text at the earliest match
        seqs = [s for s in (req.get("stop_sequences") or []) if s]
        for b in r["content"]:
            if b.get("type") != "text" or not seqs:
                continue
            hits = [(b["text"].find(s), s) for s in seqs if s in b["text"]]
            if hits:
                pos, seq = min(hits, key=lambda h: (h[0], -len(h[1])))
                b["text"] = b["text"][:pos]
                r["stop_reason"], r["stop_sequence"] = "stop_sequence", seq
                r["content"] = r["content"][: r["content"].index(b) + 1]
                break
    if req.get("max_tokens") == 0:
        # max_tokens 0 only writes the prompt cache: content [], stop_reason max_tokens, no output tokens (prompt caching guide)
        r["content"], r["stop_reason"], r["stop_sequence"] = [], "max_tokens", None
        r["usage"] = {**_usage(count_input_tokens(req), 0, cache=cache_use, service_tier=service_tier), **(r.get("usage") or {}), "output_tokens": 0}
        return r
    think_cost = 0
    forced = (req.get("tool_choice") or {}).get("type") in ("any", "tool")  # a forced tool call skips thinking (define-tools page)
    if (not forced and config.thinking and re.match(r"claude-[a-z]+-5(-|$)", r["model"]) and r["stop_reason"] not in ("refusal", "pause_turn")
            and (req.get("thinking") or {}).get("type") not in ("disabled", "between_tools")):
        # Claude 5 models think by default. With display "omitted" the thinking text is empty, but the tokens are still counted.
        if not any(b.get("type") == "thinking" for b in r["content"]):
            r["content"].insert(0, {"type": "thinking", "thinking": "", "signature": THINKING_SIGNATURE})
        if all(not b.get("thinking") for b in r["content"] if b.get("type") == "thinking"):
            think_cost = thinking_cost(req)
    if r["stop_reason"] in ("end_turn", "stop_sequence"):
        # max_tokens: keep the first max_tokens * 4 characters (thinking tokens use part of that budget)
        limit = req.get("max_tokens", 1) * 4
        used = think_cost * 4
        for k, b in enumerate(r["content"]):
            if b.get("type") != "text":
                used += _block_chars(b)
                continue
            if used + len(b["text"]) > limit:
                b["text"] = b["text"][: max(0, limit - used)]
                r["content"] = r["content"][: k + 1]
                r["stop_reason"], r["stop_sequence"] = "max_tokens", None
                break
            used += len(b["text"])
    # drop empty trailing text blocks that truncation can leave (the real API never sends an empty text block)
    r["content"] = [b for b in r["content"] if not (b.get("type") == "text" and b.get("text") == "")] or r["content"]

    out = count_output_tokens(r["content"]) + think_cost
    if r["stop_reason"] == "max_tokens":
        out = req.get("max_tokens", out)
    usage = _usage(count_input_tokens(req), out, min(think_cost, out), cache=cache_use, service_tier=service_tier)
    usage.update(r.get("usage") or {})
    r["usage"] = usage
    return r


def handle(method, path, body_bytes):
    """Handle one HTTP request. Returns (status, response_dict). Used by the transport."""
    t0 = time.perf_counter()
    req = None
    try:
        req = json.loads(body_bytes) if body_bytes else None
    except ValueError:
        req = None
    clean_path = path.split("?")[0].rstrip("/")

    if clean_path == "/v1/messages" and method == "POST":
        if req is None:
            status, resp = 400, _error_body("invalid_request_error", "Request body must be valid JSON.")
        else:
            from . import cache as _cache
            bad = validate_messages_request(req, config.strict_alternation) or _cache.validate(req)
            if bad:
                status, resp = bad[0], _error_body(bad[1], bad[2])
            else:
                status, resp = _run_scenarios(req)
    elif clean_path == "/v1/messages/count_tokens" and method == "POST":
        bad = validate_messages_request({**(req or {}), "max_tokens": 1}, config.strict_alternation) if isinstance(req, dict) else (400, "invalid_request_error", "Request body must be a JSON object.")
        if bad:
            status, resp = bad[0], _error_body(bad[1], bad[2])
        else:
            status, resp = 200, {"input_tokens": count_input_tokens(req)}
    elif clean_path.startswith("/v1/messages/batches"):
        from . import batches as _batches
        status, resp = _batches.route(method, clean_path, req)
    else:
        status, resp = 404, _error_body("not_found_error", "The simulator serves POST /v1/messages, /v1/messages/count_tokens and the Message Batches endpoints.")

    ms = round((time.perf_counter() - t0) * 1000, 2)
    _record(method, clean_path, status, req, resp, ms)
    return status, resp


def _run_scenarios(req):
    try:
        for _, handler in list(_scenarios):
            result = handler(copy.deepcopy(req))
            if result is not None:
                return 200, finalize(result, req)
        return 200, finalize(default_handler(copy.deepcopy(req)), req)
    except ApiError as e:
        return e.status, _error_body(e.error_type, e.message)
    except Exception as e:  # a bug in a scenario handler
        return 500, _error_body("api_error", "Scenario handler failed: %s: %s" % (type(e).__name__, e))
