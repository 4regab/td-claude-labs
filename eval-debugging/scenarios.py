# scenarios.py: how the built-in Claude simulator behaves in the eval and debugging lab.
# This file is read-only in the lab. It shows exactly what the "fake Claude" does,
# so you know what is real API behaviour and what is staged for teaching.
#
# Staged on purpose (simulated behaviour, real Claude will differ):
# - The classifier is a little wrong, the way real models can be:
#   * "money back" ticket: the category is wrong (account instead of billing). A model output failure.
#   * "colour theme" ticket: the JSON comes wrapped in a friendly sentence. Format drift, a model output failure.
#   * "reports page" ticket: the reason is long, so a small max_tokens cuts the reply off.
#     The cut itself is done by the simulator engine, exactly like the real API: stop_reason "max_tokens".
# - Prompt rules change the answers: a prompt that says money back / refund is billing fixes the
#   "money back" ticket, and a prompt that says "blocks" means high priority raises the sign-in ticket to high.
# - The ambiguous ticket ("... can't log in to cancel it") gets billing, account, billing, account, ...
#   The label depends on how many times this ticket was already sent in the current run (counted in the
#   simulator log, which is cleared before every run). Real Claude varies because its sampling is not
#   deterministic. This simulator is deterministic, so it alternates to show the same effect every time.
# - The judge (a request with <rubric>, <ticket> and <reason> tags) is lenient with a vague rubric: it gives
#   5 to every reason. With a rubric that says the reason must only state facts from the ticket, it checks
#   the words of the reason against the ticket and gives 5 (supported) or 1 (invented facts).
# - The lab's own checks send tickets with ZZZ-CUTOFF in them, to get a reply that is cut off
#   (stop_reason "max_tokens") whatever max_tokens you send.
# The simulator reads the ticket after the last "Ticket:" in your message. Everything before it is the prompt.
import json
import re

import claude_sim
from claude_sim import ApiError, last_user_text, text_response

MAX_REQUESTS_PER_RUN = 200
CUTOFF = "ZZZ-CUTOFF"
AMBIGUOUS_KEY = "log in to cancel"

LONG_REASON = ("The reports page crashes for every user on the team, so nobody can open "
               "or export the reports they need for their daily work.")

# key phrase in the ticket -> (category, priority, reason) that the simulated classifier answers with prompt v1
KNOWN = [
    ("charged twice", ("billing", "high", "Duplicate charge on the May invoice.")),
    ("sign in since", ("account", "medium", "Sign-in fails after a phone change.")),
    ("reports page crashes", ("bug", "high", LONG_REASON)),
    ("colour theme", ("other", "low", "A how-to question about the theme.")),
    ("money back", ("account", "medium", "The customer wants to cancel the plan.")),   # staged: wrong category
    ("export button", ("bug", "medium", "The export button does not respond.")),
]
FORMAT_DRIFT_KEY = "colour theme"   # staged: JSON wrapped in prose

STRICT_WORDS = ("not in the ticket", "not stated in the ticket", "only facts", "only states facts", "invent",
                "made up", "made-up", "hallucinat", "unsupported", "not supported by the ticket")
STOP = set("a an and any are as at be by can do does for from has have how i if in is it its my of on once or so "
           "that the their them they this to was what when with you your our".split())


# ------------------------------------------------------------------ helpers
def _split(text):
    """(prompt part, ticket) of a classifier request. The ticket is the text after the last 'Ticket:'."""
    k = text.rfind("Ticket:")
    if k < 0:
        return "", text.strip()
    return text[:k], text[k + len("Ticket:"):].strip()


def _guess(ticket):
    """A simple keyword classifier for tickets this file does not know."""
    low = ticket.lower()
    if any(w in low for w in ("charge", "invoice", "refund", "money", "receipt", "payment", "bill", "price")):
        cat = "billing"
    elif any(w in low for w in ("sign in", "log in", "login", "password", "account", "username")):
        cat = "account"
    elif any(w in low for w in ("crash", "error", "button", "broken", "does nothing", "slow", "bug", "freeze")):
        cat = "bug"
    else:
        cat = "other"
    if any(w in low for w in ("twice", "whole team", "crash", "urgent", "everyone", "down")):
        pri = "high"
    elif low.startswith(("how do", "how can", "where", "what", "can you")) or "receipt" in low:
        pri = "low"
    else:
        pri = "medium"
    return cat, pri, "A %s ticket." % cat


def _ambiguous_count():
    """How many times the ambiguous ticket was already sent in this run (the log is cleared before every run)."""
    n = 0
    for e in claude_sim.log:
        req = e.get("request")
        if isinstance(req, dict) and e.get("path") == "/v1/messages" and AMBIGUOUS_KEY in last_user_text(req).lower():
            n += 1
    return n


def classify_answer(prompt_part, ticket):
    """(category, priority, reason, wrap_in_prose) the simulated classifier gives. Used by the lab checks too."""
    low, rules = ticket.lower(), prompt_part.lower()
    if AMBIGUOUS_KEY in low:
        cat = ["billing", "account"][_ambiguous_count() % 2]
        return cat, "medium", "Charge for a plan the customer did not choose.", False
    cat = pri = reason = None
    for key, (c, p, r) in KNOWN:
        if key in low:
            cat, pri, reason = c, p, r
            break
    if cat is None:
        cat, pri, reason = _guess(ticket)
    if ("money back" in rules or "refund" in rules) and ("money back" in low or "refund" in low):
        cat = "billing"
    if "block" in rules and ("can't sign in" in low or "cannot sign in" in low or "can't log in" in low):
        pri = "high"
    return cat, pri, reason, FORMAT_DRIFT_KEY in low


# ------------------------------------------------------------------ the judge
def _tag(text, name):
    m = re.search(r"<%s>(.*?)</%s>" % (name, name), text, re.S)
    return m.group(1).strip() if m else None


def _stem(w):
    for suf in ("ing", "ed", "es", "s", "e"):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            return w[: -len(suf)]
    return w


def _words(text):
    return {_stem(w) for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOP and len(w) >= 3}


def is_strict(rubric):
    """True when the rubric says the reason may only state facts from the ticket."""
    return any(w in (rubric or "").lower() for w in STRICT_WORDS)


def judge_score(rubric, ticket, reason):
    """(score, why) the simulated judge gives. Used by the lab checks too."""
    if ticket is None or reason is None:
        return 3, "I could not find the ticket or the reason to grade."
    if not is_strict(rubric):
        return 5, "The reason sounds sensible for this ticket."   # staged: a vague rubric gives a lenient judge
    words = _words(reason)
    found = len(words & _words(ticket)) / len(words) if words else 0
    if found >= 0.5:
        return 5, "Every fact in the reason is stated in the ticket."
    return 1, "The reason states facts that are not in the ticket."


# ------------------------------------------------------------------ the one handler
def handler(req):
    if len(claude_sim.log) >= MAX_REQUESTS_PER_RUN:
        raise ApiError(400, "invalid_request_error",
                       "Lab simulator: more than %d requests in one run. Does your loop stop?" % MAX_REQUESTS_PER_RUN)
    text = last_user_text(req)
    if "<rubric>" in text:
        score, why = judge_score(_tag(text, "rubric") or "", _tag(text, "ticket"), _tag(text, "reason"))
        return text_response(json.dumps({"score": score, "reason": why}))
    if "Ticket:" not in text:
        return None   # the simulator's default echo answer
    prompt_part, ticket = _split(text)
    if CUTOFF in ticket:
        # used by the lab's own check: a reply that is cut off whatever max_tokens you send
        return {"content": [{"type": "text", "text": '{"category": "bug", "prior'}], "stop_reason": "max_tokens"}
    cat, pri, reason, prose = classify_answer(prompt_part, ticket)
    body = json.dumps({"category": cat, "priority": pri, "reason": reason})
    if prose:
        body = "Sure! Here is the classification:\n\n" + body
    return text_response(body)


claude_sim.register("eval-debugging-lab", handler)
