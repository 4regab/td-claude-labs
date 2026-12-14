"""Message Batches for the Claude simulator.

Follows https://platform.claude.com/docs/en/build-with-claude/batch-processing (checked 2026-12-14):
- POST /v1/messages/batches with {"requests": [{"custom_id", "params"}, ...]}. custom_id matches ^[a-zA-Z0-9_-]{1,64}$
  and is unique in the batch. At most 100,000 requests.
- processing_status starts as "in_progress" and becomes "ended" when every request has finished. request_counts
  shows "processing" until then.
- Results are a .jsonl file at results_url, one line per request: {"custom_id", "result": {"type": "succeeded", "message"}}
  or {"type": "errored", "error": {...}}, "canceled", "expired". They are not in request order: match them by custom_id.
- An invalid request does not fail the batch. It comes back as an "errored" result (invalid_request_error).
- Not supported inside a batch: stream, speed, max_tokens 0 (validation error).
- Billing is 50% of standard prices. The simulator marks those messages with usage.service_tier "batch".
Simplification: a batch ends on the retrieve call after config.batch_polls retrieves (default 1: the first retrieve
still says in_progress, the second one ends it), so a polling loop runs at least once. No 24 hour wait.
"""
import datetime
import hashlib
import json
import re

CUSTOM_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")
MAX_REQUESTS = 100000
RESULTS_URL = "https://api.anthropic.com/v1/messages/batches/%s/results"

_batches = {}


class JsonlBody(list):
    """A response the transport sends as .jsonl (one JSON object per line). The log keeps the list."""


def clear():
    _batches.clear()


def get(batch_id):
    """The simulator's record of a batch: id, requests, status, results (for a lab's checks)."""
    return _batches.get(batch_id)


def all_batches():
    return list(_batches.values())


def _iso(t):
    return datetime.datetime.fromtimestamp(t, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _err(status, typ, msg):
    from .core import _error_body
    return status, _error_body(typ, msg)


def _view(b):
    """The MessageBatch object the API returns."""
    n = len(b["requests"])
    counts = {"processing": n, "succeeded": 0, "errored": 0, "canceled": 0, "expired": 0}
    if b["status"] == "ended":
        counts["processing"] = 0
        for r in b["results"]:
            counts[r["result"]["type"]] += 1
    return {
        "id": b["id"], "type": "message_batch", "processing_status": b["status"], "request_counts": counts,
        "ended_at": _iso(b["ended"]) if b.get("ended") else None, "created_at": _iso(b["created"]),
        "expires_at": _iso(b["created"] + 86400), "archived_at": None,
        "cancel_initiated_at": _iso(b["cancel"]) if b.get("cancel") else None,
        "results_url": RESULTS_URL % b["id"] if b["status"] == "ended" else None,
    }


def _process(b):
    """Run every request through the normal Messages pipeline. Invalid ones become errored results."""
    from . import cache as _cache
    from .core import ApiError, _error_body, _scenarios, config, default_handler, finalize
    from .validate import validate_messages_request
    import copy
    results = []
    for item in b["requests"]:
        cid, params = item["custom_id"], item["params"]
        if b.get("cancel"):
            results.append({"custom_id": cid, "result": {"type": "canceled"}})
            continue
        bad = None
        if params.get("stream"):
            bad = (400, "invalid_request_error", "stream: streaming is not supported in a batch request.")
        elif params.get("speed") is not None:
            bad = (400, "invalid_request_error", "speed: fast mode is not supported in a batch request.")
        elif params.get("max_tokens") == 0:
            bad = (400, "invalid_request_error", "max_tokens: must be greater than 0 in a batch request.")
        bad = bad or validate_messages_request(params, config.strict_alternation) or _cache.validate(params)
        if bad:
            results.append({"custom_id": cid, "result": {"type": "errored", "error": _error_body(bad[1], bad[2])}})
            continue
        try:
            msg = None
            for _, handler in list(_scenarios):
                out = handler(copy.deepcopy(params))
                if out is not None:
                    msg = finalize(out, params, service_tier="batch")
                    break
            if msg is None:
                msg = finalize(default_handler(copy.deepcopy(params)), params, service_tier="batch")
            results.append({"custom_id": cid, "result": {"type": "succeeded", "message": msg}})
        except ApiError as e:
            results.append({"custom_id": cid, "result": {"type": "errored", "error": _error_body(e.error_type, e.message)}})
        except Exception as e:  # a bug in a scenario handler
            results.append({"custom_id": cid, "result": {"type": "errored", "error": _error_body("api_error", "Scenario handler failed: %s" % e)}})
    # results are not in request order (like the real API): match them by custom_id
    results.sort(key=lambda r: hashlib.sha256(r["custom_id"].encode()).hexdigest())
    b["results"] = results


def route(method, path, req):
    from . import cache as _cache
    from .core import _new_id, config
    parts = path.split("/")  # ['', 'v1', 'messages', 'batches', id?, action?]
    bid = parts[4] if len(parts) > 4 else None
    action = parts[5] if len(parts) > 5 else None
    if bid is None and method == "POST":
        if not isinstance(req, dict) or not isinstance(req.get("requests"), list):
            return _err(400, "invalid_request_error", "requests: Field required")
        reqs = req["requests"]
        if not reqs:
            return _err(400, "invalid_request_error", "requests: List should have at least 1 item after validation, not 0")
        if len(reqs) > MAX_REQUESTS:
            return _err(400, "invalid_request_error", "requests: a batch can hold at most %d requests" % MAX_REQUESTS)
        seen = set()
        for i, it in enumerate(reqs):
            if not isinstance(it, dict) or not isinstance(it.get("params"), dict):
                return _err(400, "invalid_request_error", "requests.%d.params: Field required" % i)
            cid = it.get("custom_id")
            if not isinstance(cid, str) or not CUSTOM_ID_RE.match(cid):
                return _err(400, "invalid_request_error", "requests.%d.custom_id: String should match pattern '^[a-zA-Z0-9_-]{1,64}$'" % i)
            if cid in seen:
                return _err(400, "invalid_request_error", "requests: custom_id %r is used more than once. Each custom_id must be unique in the batch." % cid)
            seen.add(cid)
        b = {"id": _new_id("msgbatch", 24), "created": _cache.now(), "requests": json.loads(json.dumps(reqs)),
             "status": "in_progress", "polls": 0, "results": None, "ended": None, "cancel": None}
        _batches[b["id"]] = b
        return 200, _view(b)
    if bid is None and method == "GET":
        data = [_view(b) for b in reversed(list(_batches.values()))]
        return 200, {"data": data, "has_more": False, "first_id": data[0]["id"] if data else None, "last_id": data[-1]["id"] if data else None}
    b = _batches.get(bid)
    if b is None:
        return _err(404, "not_found_error", "message batch %s not found" % bid)
    if action is None and method == "GET":
        b["polls"] += 1
        if b["status"] in ("in_progress", "canceling") and b["polls"] > config.batch_polls:
            _process(b)
            b["status"], b["ended"] = "ended", _cache.now()
        return 200, _view(b)
    if action == "cancel" and method == "POST":
        if b["status"] == "in_progress":
            b["status"], b["cancel"] = "canceling", _cache.now()
        return 200, _view(b)
    if action == "results" and method == "GET":
        if b["status"] != "ended":
            return _err(400, "invalid_request_error", "Batch %s is still %s. Results are ready when processing_status is ended." % (bid, b["status"]))
        return 200, JsonlBody(json.loads(json.dumps(b["results"])))
    return _err(404, "not_found_error", "The simulator does not serve %s %s." % (method, path))
