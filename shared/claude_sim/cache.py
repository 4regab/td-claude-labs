"""Prompt caching for the Claude simulator.

Follows https://platform.claude.com/docs/en/build-with-claude/prompt-caching (checked 2026-12-14):
- The prefix is tools, then system, then messages, in that order, up to and including a block with cache_control.
- A top-level cache_control (automatic caching) puts the breakpoint on the last cacheable block.
- At most 4 breakpoints. The automatic one uses one of the 4 slots.
- A write happens only at a breakpoint. A read walks back from each breakpoint, at most 20 positions
  (the breakpoint is the first), looking for entries earlier requests wrote. A run of tool_use blocks or a run of
  tool_result blocks counts as one position.
- Below the model's minimum cacheable length nothing is cached and no error is returned.
- A 1-hour entry must come before any 5-minute entry. A read refreshes the entry's lifetime.
- usage: cache_read_input_tokens + cache_creation_input_tokens + input_tokens = all input tokens.
  input_tokens counts only the tokens after the last breakpoint.
Simplifications: entries are kept per simulator run (reset() clears them), and the clock is the simulator's
clock (time.time() plus advance_time()), so a lab can show an entry expiring without waiting 5 minutes.
"""
import hashlib
import json
import math
import time

MAX_BREAKPOINTS = 4
LOOKBACK = 20
TTL_SECONDS = {"5m": 300, "1h": 3600}

# Minimum cacheable prompt length on the Claude API ("Cache limitations" on the prompt caching page).
MIN_TOKENS = {
    "claude-fable-5-2": 512, "claude-fable-5-1": 512, "claude-fable-5": 512,
    "claude-opus-5-5": 512, "claude-opus-5": 512, "claude-sonnet-5-5": 512, "claude-haiku-5-5": 512,
    "claude-opus-4-8": 1024, "claude-sonnet-5": 1024, "claude-sonnet-4-6": 1024,
    "claude-opus-4-7": 2048,
    "claude-opus-4-6": 4096, "claude-haiku-4-5": 4096, "claude-haiku-4-5-20251001": 4096,
}

_entries = {}            # prefix hash -> {"expires": float, "ttl": "5m"|"1h"}
_clock = {"offset": 0.0}


def now():
    return time.time() + _clock["offset"]


def advance_time(seconds):
    """Move the simulator's clock forward, for example advance_time(301) to let a 5-minute entry expire."""
    _clock["offset"] += float(seconds)


def clear():
    _entries.clear()
    _clock["offset"] = 0.0


def entries():
    """Live cache entries (for a lab's own display)."""
    t = now()
    return {k: dict(v) for k, v in _entries.items() if v["expires"] > t}


# ---------------------------------------------------------------- the prefix as a list of blocks
def strip_cc(obj):
    """A copy without cache_control keys (they do not change the prefix or its tokens)."""
    if isinstance(obj, dict):
        return {k: strip_cc(v) for k, v in obj.items() if k != "cache_control"}
    if isinstance(obj, list):
        return [strip_cc(v) for v in obj]
    return obj


def _block_chars(b):
    from .core import _block_chars as bc  # same character rule as the token count
    return bc(strip_cc(b))


def flatten(req):
    """The request as an ordered list of positions: dicts with where, kind, chars, cc (cache_control or None), raw."""
    out = []
    for i, t in enumerate(req.get("tools") or []):
        if isinstance(t, dict):
            out.append({"where": "tools.%d" % i, "level": "tools", "kind": "tool", "chars": len(json.dumps(strip_cc(t))), "cc": t.get("cache_control"), "raw": strip_cc(t)})
    s = req.get("system")
    if isinstance(s, str) and s:
        out.append({"where": "system", "level": "system", "kind": "text", "chars": len(s), "cc": None, "raw": s})
    elif isinstance(s, list):
        for i, b in enumerate(s):
            if isinstance(b, dict):
                out.append({"where": "system.%d" % i, "level": "system", "kind": "text", "chars": len(b.get("text", "")), "cc": b.get("cache_control"), "raw": strip_cc(b)})
    for i, m in enumerate(req.get("messages") or []):
        if not isinstance(m, dict):
            continue
        c = m.get("content")
        if isinstance(c, str):
            out.append({"where": "messages.%d" % i, "level": "messages", "kind": "text", "chars": len(c), "cc": None, "raw": [m.get("role"), c]})
            continue
        for j, b in enumerate(c or []):
            if isinstance(b, dict):
                out.append({"where": "messages.%d.content.%d" % (i, j), "level": "messages", "kind": b.get("type"),
                            "chars": _block_chars(b), "cc": b.get("cache_control"), "raw": [m.get("role"), strip_cc(b)]})
    return out


def _cacheable(p):
    """Thinking blocks and empty text blocks cannot carry a breakpoint."""
    if p["kind"] in ("thinking", "redacted_thinking"):
        return False
    if p["kind"] == "text":
        raw = p["raw"]
        if isinstance(raw, list):      # a message block: [role, text or block]
            raw = raw[1]
        txt = raw if isinstance(raw, str) else (raw or {}).get("text", "")
        return bool(str(txt).strip())
    return True


def breakpoints(req):
    """(positions, [(index, ttl), ...]) or raises ValueError(message) for a request the real API rejects."""
    pos = flatten(req)
    bps = []
    for k, p in enumerate(pos):
        cc = p["cc"]
        if isinstance(cc, dict):
            bps.append([k, cc.get("ttl") or "5m"])
    auto = req.get("cache_control")
    if isinstance(auto, dict):
        last = next((k for k in range(len(pos) - 1, -1, -1) if _cacheable(pos[k])), None)
        ttl = auto.get("ttl") or "5m"
        if last is not None:
            same = [b for b in bps if b[0] == last]
            if same and same[0][1] != ttl:
                raise ValueError("cache_control: the last block already has a cache_control with a different ttl than the top-level cache_control.")
            if not same:
                if len(bps) >= MAX_BREAKPOINTS:
                    raise ValueError("A maximum of %d blocks with cache_control may be provided. Found %d." % (MAX_BREAKPOINTS, len(bps) + 1))
                bps.append([last, ttl])
                bps.sort()
    if len(bps) > MAX_BREAKPOINTS:
        raise ValueError("A maximum of %d blocks with cache_control may be provided. Found %d." % (MAX_BREAKPOINTS, len(bps)))
    for b in bps:
        if b[1] not in TTL_SECONDS:
            raise ValueError("cache_control.ttl: Input should be '5m' or '1h'")
    seen5 = False
    for _, ttl in bps:
        if ttl == "5m":
            seen5 = True
        elif seen5:
            raise ValueError("cache_control: a cache_control block with ttl '1h' cannot come after one with ttl '5m'. Put longer lifetimes first.")
    return pos, [tuple(b) for b in bps]


def validate(req):
    """None, or (400, error_type, message), for cache_control problems."""
    try:
        breakpoints(req)
    except ValueError as e:
        return 400, "invalid_request_error", str(e)
    return None


def _hashes(req, pos):
    """Cumulative prefix hash at every position. The model, and for message blocks tool_choice, are part of the prefix."""
    h = hashlib.sha256(("model:" + str(req.get("model"))).encode())
    out = []
    tc_added = False
    for p in pos:
        if p["level"] == "messages" and not tc_added:
            h.update(("tool_choice:" + json.dumps(req.get("tool_choice"), sort_keys=True)).encode())
            tc_added = True
        h.update(json.dumps(p["raw"], sort_keys=True).encode())
        out.append(h.copy().hexdigest())
    return out


def _window(pos, b):
    """Indexes checked for breakpoint b, newest first: b and earlier, at most LOOKBACK positions.
    A run of tool_use blocks (or of tool_result blocks) counts as one position."""
    out, k, count = [], b, 0
    while k >= 0 and count < LOOKBACK:
        out.append(k)
        kind = pos[k]["kind"]
        if kind in ("tool_use", "tool_result"):
            j = k
            while j - 1 >= 0 and pos[j - 1]["kind"] == kind:
                j -= 1
                out.append(j)
            k = j
        k -= 1
        count += 1
    return out


def apply(req, write=True):
    """Work out the cache usage for one successful request and write or refresh entries.
    Returns a dict with input_tokens, cache_creation_input_tokens, cache_read_input_tokens, 5m and 1h creation tokens."""
    from .core import count_input_tokens
    total = count_input_tokens(req)
    zero = {"input_tokens": total, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0, "5m": 0, "1h": 0}
    try:
        pos, bps = breakpoints(req)
    except ValueError:
        return zero
    if not bps:
        return zero
    cum, c = [], 0
    for p in pos:
        c += p["chars"]
        cum.append(c)
    tok = lambda k: math.ceil(cum[k] / 4) if k >= 0 else 0  # tokens of the prefix up to and including position k
    minimum = MIN_TOKENS.get(req.get("model"), 1024)
    hashes = _hashes(req, pos)
    t = now()
    live = {k: v for k, v in _entries.items() if v["expires"] > t}
    _entries.clear()
    _entries.update(live)
    eligible = [(k, ttl) for k, ttl in bps if tok(k) >= minimum]
    if not eligible:
        return zero
    # reads: the newest prior entry in any breakpoint's lookback window
    read = -1
    for k, _ in eligible:
        for j in _window(pos, k):
            if hashes[j] in _entries:
                read = max(read, j)
                break
    last = eligible[-1][0]
    create = {"5m": 0, "1h": 0}
    prev = read
    for k, ttl in eligible:
        if k > prev:
            create[ttl] += tok(k) - tok(prev)
            prev = k
    if write:
        if read >= 0:  # a read restarts the entry's lifetime
            e = _entries[hashes[read]]
            e["expires"] = t + TTL_SECONDS[e["ttl"]]
        for k, ttl in eligible:
            e = _entries.get(hashes[k])
            if e is None or k > read:
                _entries[hashes[k]] = {"expires": t + TTL_SECONDS[ttl], "ttl": ttl}
    cached_to = max(last, read)
    return {"input_tokens": total - tok(cached_to), "cache_creation_input_tokens": create["5m"] + create["1h"],
            "cache_read_input_tokens": tok(read), "5m": create["5m"], "1h": create["1h"]}
