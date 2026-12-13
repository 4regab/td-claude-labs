# scenarios.py: how the built-in Claude simulator behaves in this lab.
# This file is read-only in the lab. It shows exactly what the "fake Claude" does,
# so you know what is real API behaviour and what is staged for teaching.
#
# Staged on purpose: in tasks 1 to 3 the simulator answers a plain "reply with JSON"
# prompt the way a model sometimes does (prose and a code fence, a missing field,
# a wrong type). Real Claude is often cleaner. Your code must handle the bad days.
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
STUBBORN = "ZZZ-STUBBORN"  # used by the lab's own check: a model that never fixes its reply

# Models that reject tool_choice "any" and "tool" (from the official errors page).
NO_FORCED_TOOLS = ("claude-fable-5-2", "claude-fable-5-1", "claude-opus-5-5", "claude-sonnet-5-5")

# Words in an error report that tell the model what to fix.
ERROR_WORDS = ("missing", "must be", "could not", "invalid", "error", "failed", "not valid")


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
    if "can't sign in" in low or "cannot sign in" in low:
        return TRUTH["sign in"]
    for key, t in TRUTH.items():
        if key in low:
            return t
    return None


def _generic_truth(text):
    return {"category": "other", "priority": "low", "needs_human": False, "summary": text.strip()[:70]}


def _fill(schema, truth):
    """Build an object for a JSON schema. Required properties come first, like the real API."""
    props = schema.get("properties", {})
    names = [n for n in schema.get("required", []) if n in props] + [n for n in props if n not in schema.get("required", [])]
    out = {}
    for n in names:
        p, v = props[n], truth.get(n)
        if v is None or ("enum" in p and v not in p["enum"]):
            v = p["enum"][0] if "enum" in p else {"string": "n/a", "integer": 0, "number": 0, "boolean": False, "array": []}.get(p.get("type"), None)
        out[n] = v
    return out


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


def _check_schema(schema):
    """Mimic the documented limits of output_config.format. Raise ApiError(400) when the schema breaks them."""
    if not isinstance(schema, dict):
        raise ApiError(400, "invalid_request_error", "output_config.format.schema: Input should be a valid dictionary")
    for path, node in _walk(schema):
        if node.get("type") == "object" and node.get("additionalProperties") is not False:
            raise ApiError(400, "invalid_request_error", "output_config.format.schema: For 'object' type, 'additionalProperties' must be explicitly set to false (at %s)" % path)
        for k in UNSUPPORTED:
            if k in node and isinstance(node, dict) and path.split(".")[-1] != "properties":
                raise ApiError(400, "invalid_request_error", "output_config.format.schema: '%s' is not supported by structured outputs (at %s)" % (k, path))


def _doc_blocks(req):
    out = []
    for m in req["messages"]:
        if m["role"] == "user" and isinstance(m["content"], list):
            out += [b for b in m["content"] if isinstance(b, dict) and b.get("type") == "document"]
    return out


# ------------------------------------------------------------------ plain prompting (tasks 1 to 3)
def _bad_reply(truth, text):
    """The reply a model might give when only asked in plain words."""
    if text and STUBBORN in text:
        return "I'm sorry, I can't put that into JSON. The ticket looks like a normal support request."
    if truth is TRUTH["charged twice"]:  # prose and a code fence around the JSON
        return "Sure! Here is the ticket as JSON:\n\n```json\n%s\n```\n\nLet me know if you want any changes." % json.dumps(truth, indent=2)
    if truth is TRUTH["sign in"]:  # valid JSON, but the priority field is missing
        return json.dumps({k: v for k, v in truth.items() if k != "priority"}, indent=2)
    return json.dumps({**truth, "needs_human": "yes"}, indent=2)  # valid JSON, wrong type


def _plain(req):
    text = _first_user_text(req)
    truth = _truth_for(text)
    if truth is None and STUBBORN not in text:
        return None
    last = last_user_text(req).lower()
    retry = len(req["messages"]) >= 3 and any(w in last for w in ERROR_WORDS)
    if retry and STUBBORN not in text:
        return text_response(json.dumps(truth))  # told what was wrong, the model fixes it
    return text_response(_bad_reply(truth, text))


# ------------------------------------------------------------------ JSON outputs (task 4)
def _json_output(req, fmt):
    if fmt.get("type") != "json_schema":
        raise ApiError(400, "invalid_request_error", "output_config.format.type: Input should be 'json_schema'")
    _check_schema(fmt.get("schema"))
    if req["messages"][-1]["role"] == "assistant":
        raise ApiError(400, "invalid_request_error", "Prefilling an assistant message is not supported together with output_config.format")
    truth = _truth_for(_first_user_text(req)) or _generic_truth(_first_user_text(req))
    return text_response(json.dumps(_fill(fmt["schema"], truth)))  # always matches the schema


# ------------------------------------------------------------------ tools (task 5)
def _tools(req):
    tool = next((t for t in req["tools"] if t.get("name") == "record_ticket"), None)
    choice = (req.get("tool_choice") or {}).get("type", "auto")
    if choice in ("any", "tool") and req["model"] in NO_FORCED_TOOLS:
        raise ApiError(400, "invalid_request_error", 'tool_choice: type "tool" and "any" are not supported for this model.')
    if tool is None or choice == "none":
        return None
    text = _first_user_text(req)
    truth = _truth_for(text) or _generic_truth(text)
    args = _fill(tool["input_schema"], truth)
    if not tool.get("strict") and truth is TRUTH["crashes"] and "needs_human" in args:
        args["needs_human"] = "yes"  # without strict, the docs warn that types can be wrong
    # Forced tool use: the reply starts with the tool call and has no text before it.
    return tool_use_response(tool["name"], args)


# ------------------------------------------------------------------ citations (task 6)
POLICY_CLAIMS = {
    "Refunds are available within 30 days of purchase.": "you can ask for a refund within 30 days of purchase",
    "Digital downloads cannot be refunded once opened.": "a download that you already opened cannot be refunded",
    "Annual plans can be cancelled at any time and are refunded for the unused months.": "annual plans can be cancelled at any time and are refunded for the unused months",
}
POLICY_TRIGGERS = [("how long", "days", "window", "30"), ("download", "opened", "open "), ("annual", "cancel", "unused", "plan")]


def _sentences(data):
    """Plain text documents are chunked into sentences. Each chunk keeps its trailing space."""
    return [(m.start(), m.end()) for m in re.finditer(r"[^.!?]+[.!?]+\s*|[^.!?]+$", data)]


def _documents(req):
    docs = _doc_blocks(req)
    flags = [bool((d.get("citations") or {}).get("enabled")) for d in docs]
    if any(flags) and not all(flags):
        raise ApiError(400, "invalid_request_error", "Citations must be enabled on all documents or none of them.")
    if any(flags) and (req.get("output_config") or {}).get("format"):
        raise ApiError(400, "invalid_request_error", "Citations cannot be used together with output_config.format (structured outputs).")
    if not any(flags):
        return text_response("The document talks about refunds. I can quote it if you turn on citations.")
    question = last_user_text(req).lower()
    chosen = []
    for idx, doc in enumerate(docs):
        data = doc["source"].get("data", "") if doc["source"].get("type") == "text" else ""
        spans = _sentences(data)
        picks = [i for i, words in enumerate(POLICY_TRIGGERS) if i < len(spans) and any(w in question for w in words)]
        for i in picks or [0]:
            if i < len(spans):
                chosen.append((idx, doc, data, spans[i]))
    # Like the real API: the answer is several text blocks, and only the blocks that make a claim carry citations.
    blocks = [{"type": "text", "text": "According to the policy, "}]
    for n, (idx, doc, data, (a, b)) in enumerate(chosen):
        if n:
            blocks.append({"type": "text", "text": ". However, " if n == 1 else ". Also, "})
        sentence = data[a:b]
        cite = {"type": "char_location", "cited_text": sentence, "document_index": idx,
                "document_title": doc.get("title"), "start_char_index": a, "end_char_index": b}
        blocks.append({"type": "text", "text": POLICY_CLAIMS.get(sentence.strip(), sentence.strip()), "citations": [cite]})
    blocks.append({"type": "text", "text": "."})
    return {"content": blocks, "stop_reason": "end_turn"}


# ------------------------------------------------------------------ the one handler
def handler(req):
    if _doc_blocks(req):
        return _documents(req)
    fmt = (req.get("output_config") or {}).get("format")
    if fmt:
        return _json_output(req, fmt)
    if req.get("tools"):
        return _tools(req)
    return _plain(req)


claude_sim.register("structured-output-lab", handler)
