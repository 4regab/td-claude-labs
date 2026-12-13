# scenarios.py: how the built-in Claude simulator behaves in this lab.
# This file is read-only in the lab. It shows exactly what the "fake Claude" does,
# so you know what is real API behaviour and what is staged for teaching.
#
# Staged on purpose:
# - Task 1: a plain "reply with JSON" prompt gets the replies a model sometimes gives
#   (prose and a code fence, a missing field, a wrong type). Real Claude is often cleaner.
#   Your code must handle the bad days anyway.
# - Task 3: with tool_choice "auto", Claude only calls the tool when the prompt names it.
# - Task 4 and 7: next to the cited claims, the answer has one claim with no citation.
#   Real answers can do that too, which is why task 7 keeps only cited claims.
# - JSON outputs: the reply is built from YOUR schema (any property names and types),
#   so it always matches it. Values come from the known lab texts, else simple defaults.
# - The lab's own checks send texts with ZZZ-CUTOFF or ZZZ-REFUSE in them, to get a
#   reply that is cut off (stop_reason "max_tokens") or refused (stop_reason "refusal").
# Error texts below are written for this lab. The real API's wording can differ.
import json
import re

import claude_sim
from claude_sim import ApiError, last_user_text, text_response, tool_use_response

# What a correct triage of each lab ticket looks like.
TRUTH = {
    "charged twice": {
        "category": "billing", "priority": "high", "needs_human": True,
        "summary": "Customer was charged twice for the May invoice and wants a refund before Friday.",
    },
    "sign in": {
        "category": "account", "priority": "medium", "needs_human": False,
        "summary": "Customer cannot sign in after changing phones because the code fails.",
    },
    "crashes": {
        "category": "bug", "priority": "high", "needs_human": True,
        "summary": "The reports page crashes and blocks the customer's whole team.",
    },
}
# What a correct order report looks like for the order emails (task 6).
ORDERS = {
    "a-1042": {"order_id": "A-1042", "items": ["mug", "tote bag"], "total": 38.5, "refund_requested": True, "reason": "damaged"},
    "b-2210": {"order_id": "B-2210", "items": ["desk lamp"], "total": 54.0, "refund_requested": False, "reason": "late"},
}
CUTOFF = "ZZZ-CUTOFF"   # used by the lab's own check: a reply cut off by max_tokens
REFUSE = "ZZZ-REFUSE"   # used by the lab's own check: a refused reply

# Models that reject tool_choice "any" and "tool" (from the official errors page and the "Forcing tool use" table).
# claude-haiku-5-5 and claude-opus-5 accept forced tool use. The Mythos models are listed for completeness.
NO_FORCED_TOOLS = ("claude-fable-5-2", "claude-fable-5-1", "claude-opus-5-5", "claude-sonnet-5-5", "claude-mythos-5-2", "claude-mythos-5-1")


# ------------------------------------------------------------------ small helpers
def _first_user_text(req):
    for m in req["messages"]:
        if m["role"] == "user":
            c = m["content"]
            if isinstance(c, str):
                return c
            return "\n".join(b.get("text", "") for b in c if isinstance(b, dict) and b.get("type") == "text")
    return ""


def _truth_for(text):
    low = text.lower().replace("\u2019", "'")
    for key, t in ORDERS.items():
        if key in low:
            return t
    if "can't sign in" in low or "cannot sign in" in low:
        return TRUTH["sign in"]
    for key, t in TRUTH.items():
        if key in low:
            return t
    return None


def _generic_truth(text):
    return {"category": "other", "priority": "low", "needs_human": False, "summary": text.strip()[:70]}


def _value(schema, v):
    """A value that matches one schema node. Uses v when it fits, else a simple default."""
    if not isinstance(schema, dict):
        return v
    t = schema.get("type")
    if isinstance(t, list):
        t = next((x for x in t if x != "null"), None)
    if "enum" in schema and schema["enum"]:
        for e in schema["enum"]:
            if e == v or (isinstance(e, str) and isinstance(v, str) and e.lower() == v.lower()):
                return e
        return schema["enum"][0]
    if t == "object":
        return _fill(schema, v if isinstance(v, dict) else {})
    if t == "array":
        return [_value(schema.get("items", {}), x) for x in v] if isinstance(v, list) else []
    if t == "boolean":
        return v if isinstance(v, bool) else False
    if t == "integer":
        return int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else 0
    if t == "number":
        return v if isinstance(v, (int, float)) and not isinstance(v, bool) else 0
    if t == "string":
        return v if isinstance(v, str) else "n/a"
    return v


def _fill(schema, truth):
    """Build an object for a JSON schema. Required properties come first, like the real API."""
    props = schema.get("properties", {})
    names = [n for n in schema.get("required", []) if n in props] + [n for n in props if n not in schema.get("required", [])]
    return {n: _value(props[n], truth.get(n)) for n in names}


def _walk(schema, path="schema"):
    """Yield (path, node) for every dict in a schema."""
    if isinstance(schema, dict):
        yield path, schema
        for k, v in schema.items():
            yield from _walk(v, path + "." + k)
    elif isinstance(schema, list):
        for i, v in enumerate(schema):
            yield from _walk(v, "%s[%d]" % (path, i))


UNSUPPORTED = ("minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum", "multipleOf", "minLength", "maxLength", "maxItems", "oneOf", "not")


def _check_schema(schema, where="output_config.format.schema"):
    """Mimic the documented limits of structured outputs. They also apply to strict tools. Raise ApiError(400) when the schema breaks them."""
    if not isinstance(schema, dict):
        raise ApiError(400, "invalid_request_error", "%s: Input should be a valid dictionary" % where)
    for path, node in _walk(schema):
        if node.get("type") == "object" and node.get("additionalProperties") is not False:
            raise ApiError(400, "invalid_request_error", "%s: For 'object' type, 'additionalProperties' must be explicitly set to false (at %s)" % (where, path))
        for k in UNSUPPORTED:
            if k in node and path.split(".")[-1] != "properties":
                raise ApiError(400, "invalid_request_error", "%s: '%s' is not supported by structured outputs (at %s)" % (where, k, path))


def _doc_blocks(req):
    out = []
    for m in req["messages"]:
        if m["role"] == "user" and isinstance(m["content"], list):
            out += [b for b in m["content"] if isinstance(b, dict) and b.get("type") == "document"]
    return out


# ------------------------------------------------------------------ plain prompting (task 1)
def _bad_reply(truth):
    """The reply a model might give when only asked in plain words."""
    if truth is TRUTH["charged twice"]:  # prose and a code fence around the JSON
        return "Sure! Here is the ticket as JSON:\n\n```json\n%s\n```\n\nLet me know if you want any changes." % json.dumps(truth, indent=2)
    if truth is TRUTH["sign in"]:  # valid JSON, but the priority field is missing
        return json.dumps({k: v for k, v in truth.items() if k != "priority"}, indent=2)
    return json.dumps({**truth, "needs_human": "yes"}, indent=2)  # valid JSON, wrong type


def _plain(req):
    truth = _truth_for(_first_user_text(req))
    if truth is None or truth not in TRUTH.values():
        return None
    return text_response(_bad_reply(truth))


# ------------------------------------------------------------------ JSON outputs (tasks 2 and 6)
def _json_output(req, fmt):
    if fmt.get("type") != "json_schema":
        raise ApiError(400, "invalid_request_error", "output_config.format.type: Input should be 'json_schema'")
    _check_schema(fmt.get("schema"))
    text = _first_user_text(req)
    if REFUSE in text:
        return text_response("I can't help with that request.", stop_reason="refusal")
    truth = _truth_for(text) or _generic_truth(text)
    body = json.dumps(_fill(fmt["schema"], truth))  # always matches the schema
    if CUTOFF in text:
        return {"content": [{"type": "text", "text": body[: max(1, len(body) // 3)]}], "stop_reason": "max_tokens"}
    return text_response(body)


# ------------------------------------------------------------------ tools (task 3)
def _tools(req):
    tool = next((t for t in req["tools"] if t.get("name") == "record_ticket"), None)
    choice = (req.get("tool_choice") or {}).get("type", "auto")
    if choice in ("any", "tool") and req["model"] in NO_FORCED_TOOLS:
        raise ApiError(400, "invalid_request_error", 'tool_choice: type "tool" and "any" are not supported for this model.')
    if tool is not None and tool.get("strict"):
        # Strict tools share the JSON Schema limits of structured outputs.
        _check_schema(tool.get("input_schema"), "tools.%d.input_schema" % req["tools"].index(tool))
    if tool is None or choice == "none":
        return None
    text = _first_user_text(req)
    if choice == "auto" and "record_ticket" not in text.lower():
        # Staged: with auto, Claude decides. A prompt that never mentions the tool can get a plain text answer.
        return text_response("This looks like a support ticket. Tell me to use the record_ticket tool and I will record it.")
    truth = _truth_for(text) or _generic_truth(text)
    args = _fill(tool["input_schema"], truth)
    if not tool.get("strict") and truth is TRUTH["crashes"] and "needs_human" in args:
        args["needs_human"] = "yes"  # without strict, the docs warn that types can be wrong
    # Forced tool use (models that allow it): the reply starts with the tool call and has no text before it.
    return tool_use_response(tool["name"], args)


# ------------------------------------------------------------------ citations (tasks 4 and 7)
REFUND_START = "Refunds are available within 30 days"
POLICY_CLAIMS = {
    "Refunds are available within 30 days of purchase.": "you can ask for a refund within 30 days of purchase",
    "Digital downloads cannot be refunded once opened.": "a download that you already opened cannot be refunded",
    "Annual plans can be cancelled at any time and are refunded for the unused months.": "annual plans can be cancelled at any time and are refunded for the unused months",
}
POLICY_TRIGGERS = [("how long", "days", "window", "30"), ("download", "opened", "open "), ("annual", "cancel", "unused", "plan")]
# The claim with no citation that the answer adds (staged, see the top of the file).
UNCITED_REFUND = "Most refunds reach your card within 5 business days."
UNCITED_OTHER = "In most cases this is sorted out within a week."
STOP = set("a an and any are at be can do does for how i if in is it my of on once or that the this to what when with within you your".split())


def _sentences(data):
    """Plain text documents are chunked into sentences. Each chunk keeps its trailing space."""
    return [(m.start(), m.end()) for m in re.finditer(r"[^.!?]+[.!?]+\s*|[^.!?]+$", data)]


def _stems(text):
    out = set()
    for w in re.findall(r"[a-z0-9]+", text.lower()):
        if w in STOP:
            continue
        for suf in ("ing", "ed", "es", "s"):
            if w.endswith(suf) and len(w) - len(suf) >= 3:
                w = w[: -len(suf)]
                break
        out.add(w)
    return out


def _pick(data, spans, question):
    """Which sentences answer the question: the lab's trigger words for the refund policy, word overlap for any other text."""
    if data.startswith(REFUND_START):
        picks = [i for i, words in enumerate(POLICY_TRIGGERS) if i < len(spans) and any(w in question for w in words)]
        return picks or [0]
    q = _stems(question)
    scores = [len(q & _stems(data[a:b])) for a, b in spans]
    picks = [i for i, s in enumerate(scores) if s >= 2]
    if not picks and scores:
        picks = [max(range(len(scores)), key=lambda i: scores[i])]
    return picks[:3]


def _claim(sentence):
    s = sentence.strip()
    if s in POLICY_CLAIMS:
        return POLICY_CLAIMS[s]
    s = s.rstrip(".!?")
    return s[:1].lower() + s[1:]


def _documents(req):
    docs = _doc_blocks(req)
    flags = [bool((d.get("citations") or {}).get("enabled")) for d in docs]
    if any(flags) and not all(flags):
        raise ApiError(400, "invalid_request_error", "Citations must be enabled on all documents or none of them.")
    if any(flags) and (req.get("output_config") or {}).get("format"):
        raise ApiError(400, "invalid_request_error", "Citations cannot be used together with output_config.format (structured outputs).")
    if not any(flags):
        return text_response("The document answers that. I can quote it if you turn on citations.")
    question = last_user_text(req).lower()
    chosen = []
    for idx, doc in enumerate(docs):
        data = doc["source"].get("data", "") if doc["source"].get("type") == "text" else ""
        spans = _sentences(data)
        for i in _pick(data, spans, question):
            if i < len(spans):
                chosen.append((idx, doc, data, spans[i]))
    # Like the real API: the answer is several text blocks, and only the blocks that make a cited claim carry citations.
    blocks = [{"type": "text", "text": "According to the document, "}]
    for n, (idx, doc, data, (a, b)) in enumerate(chosen):
        if n:
            blocks.append({"type": "text", "text": ". However, " if n == 1 else ". Also, "})
        sentence = data[a:b]
        cite = {"type": "char_location", "cited_text": sentence, "document_index": idx,
                "document_title": doc.get("title"), "start_char_index": a, "end_char_index": b}
        blocks.append({"type": "text", "text": _claim(sentence), "citations": [cite]})
    blocks.append({"type": "text", "text": ". "})
    refund = any((d["source"].get("data") or "").startswith(REFUND_START) for d in docs if d["source"].get("type") == "text")
    blocks.append({"type": "text", "text": UNCITED_REFUND if refund else UNCITED_OTHER})   # staged: a claim with no citation
    return {"content": blocks, "stop_reason": "end_turn"}


# ------------------------------------------------------------------ the one handler
def handler(req):
    msgs = req.get("messages") or [{}]
    if msgs[-1].get("role") == "assistant" and not str(req.get("model", "")).startswith("claude-haiku-4-5"):
        # Claude 4.6 and later models reject a prefilled assistant turn (official errors page, "Prefill not supported").
        raise ApiError(400, "invalid_request_error", "This model does not support assistant message prefill. The conversation must end with a user message.")
    if _doc_blocks(req):
        return _documents(req)
    fmt = (req.get("output_config") or {}).get("format")
    if fmt:
        return _json_output(req, fmt)
    if req.get("tools"):
        return _tools(req)
    return _plain(req)


claude_sim.register("structured-output-lab", handler)
