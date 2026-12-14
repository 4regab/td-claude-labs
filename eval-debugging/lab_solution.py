import json

import anthropic

# On your own machine this reads the ANTHROPIC_API_KEY environment variable.
client = anthropic.Anthropic()
MODEL = "claude-opus-5-5"
MAX_TOKENS = 48   # a teammate lowered this "to save cost"

CATEGORIES = ["billing", "account", "bug", "other"]
PRIORITIES = ["low", "medium", "high"]
PROMPT_V1 = (
    "Classify this support ticket. Reply with only a JSON object with the keys "
    "category (billing, account, bug or other), priority (low, medium or high) "
    "and reason (one short sentence)."
)


def get_text(resp):
    """Join the text blocks. A reply can start with a thinking block, so never read content[0].text."""
    return "".join(b.text for b in resp.content if b.type == "text")


def classify(ticket, prompt=PROMPT_V1):
    """Ask Claude to classify one ticket. Returns the whole Message."""
    return client.messages.create(
        model=MODEL,
        max_tokens=MAX_TOKENS,
        messages=[{"role": "user", "content": prompt + "\n\nTicket: " + ticket}],
    )


# Task 1: grade a golden set
GOLDEN = [
    {"ticket": "I was charged twice for my May invoice.", "category": "billing", "priority": "high"},
    {"ticket": "I can't sign in since I changed my phone.", "category": "account", "priority": "medium"},
    {"ticket": "The reports page crashes for our whole team.", "category": "bug", "priority": "high"},
    {"ticket": "How do I change the colour theme?", "category": "other", "priority": "low"},
    {"ticket": "I want to cancel my plan and get my money back.", "category": "billing", "priority": "medium"},
    {"ticket": "The export button does nothing when I click it.", "category": "bug", "priority": "medium"},
]


def grade_exact(text, case):
    """Code-based grader: pass only if the reply is JSON with the expected labels."""
    try:
        got = json.loads(text)
    except json.JSONDecodeError:
        return False
    return got.get("category") == case["category"] and got.get("priority") == case["priority"]


results = []
for case in GOLDEN:
    resp = classify(case["ticket"])
    results.append((case, resp))
    print("PASS" if grade_exact(get_text(resp), case) else "FAIL", "|", case["ticket"])

accuracy = sum(grade_exact(get_text(r), c) for c, r in results) / len(results)
print(f"accuracy: {accuracy:.0%}")


# Task 2: check the format of every reply
def check_format(text):
    """Return a list of format problems. An empty list means the reply is usable."""
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return ["not valid JSON"]
    if not isinstance(data, dict):
        return ["not a JSON object"]
    problems = []
    if data.get("category") not in CATEGORIES:
        problems.append("bad category")
    if data.get("priority") not in PRIORITIES:
        problems.append("bad priority")
    return problems


format_failures = 0
for case, resp in results:
    problems = check_format(get_text(resp))
    if problems:
        format_failures += 1
        print("FORMAT:", problems, "|", case["ticket"])
print("format failures:", format_failures, "of", len(results))


# Task 3: read the failing traces
for case, resp in results:
    if check_format(get_text(resp)):
        print("TRACE |", case["ticket"])
        print("  stop_reason:", resp.stop_reason)
        print("  output_tokens:", resp.usage.output_tokens, "of max_tokens", MAX_TOKENS)
        print("  text:", repr(get_text(resp)[:70]))


# Task 4: run one ambiguous ticket five times
AMBIGUOUS = "I was charged for a plan I never chose, and now I can't log in to cancel it."
labels = []
for run in range(5):
    data = json.loads(get_text(classify(AMBIGUOUS)))
    labels.append(data["category"])

top = max(set(labels), key=labels.count)
consistency = labels.count(top) / len(labels)
print("labels:", labels)
print(f"consistency: {consistency:.0%} of runs gave {top}")


# Task 5: an LLM judge, calibrated against human labels
RUBRIC_VAGUE = "Score 1 to 5. Is this a good reason for the label?"
RUBRIC_DETAILED = (
    "Score 5 if every fact in the reason is stated in the ticket. "
    "Score 1 if the reason states any fact that is not in the ticket."
)
HUMAN_LABELS = [
    {"ticket": "I was charged twice for my May invoice.", "reason": "Duplicate charge on the May invoice.", "human": "pass"},
    {"ticket": "I can't sign in since I changed my phone.", "reason": "The account was hacked last week.", "human": "fail"},
    {"ticket": "The export button does nothing when I click it.", "reason": "The export button does not respond to clicks.", "human": "pass"},
    {"ticket": "How do I change the colour theme?", "reason": "The customer is angry and wants a refund.", "human": "fail"},
]


def judge(ticket, reason, rubric):
    """Ask Claude to grade one reason. Returns {"score": 1 to 5, "reason": ...}."""
    prompt = (
        "Grade the reason a classifier gave for a support ticket.\n"
        f"<rubric>{rubric}</rubric>\n<ticket>{ticket}</ticket>\n<reason>{reason}</reason>\n"
        'Reply with only JSON: {"score": 1 to 5, "reason": "one sentence"}'
    )
    resp = client.messages.create(
        model=MODEL,
        max_tokens=1024,
        messages=[{"role": "user", "content": prompt}],
    )
    return json.loads(get_text(resp))


def judge_agreement(rubric):
    """Share of items where the judge's pass or fail matches the human label."""
    same = 0
    for item in HUMAN_LABELS:
        verdict = judge(item["ticket"], item["reason"], rubric)
        judge_pass = verdict["score"] >= 4
        human_pass = item["human"] == "pass"
        same += judge_pass == human_pass
    return same / len(HUMAN_LABELS)


print(f"vague rubric agrees with humans: {judge_agreement(RUBRIC_VAGUE):.0%}")
print(f"detailed rubric agrees with humans: {judge_agreement(RUBRIC_DETAILED):.0%}")


# Task 6: a regression test for a prompt change
PROMPT_V2 = PROMPT_V1 + (
    " A ticket that asks for money back is billing."
    " A ticket that blocks the customer from working is high priority."
)


def run_eval(prompt):
    """Grade every golden case with this prompt. Returns {ticket: True or False}."""
    return {c["ticket"]: grade_exact(get_text(classify(c["ticket"], prompt)), c) for c in GOLDEN}


def find_regressions(before, after):
    """Tickets that passed before and fail now."""
    return [t for t in before if before[t] and not after.get(t)]


def safe_to_ship(before, after):
    """Ship only if the score did not drop and no case that passed now fails."""
    acc_before = sum(before.values()) / len(before)
    acc_after = sum(after.values()) / len(after)
    return acc_after >= acc_before and not find_regressions(before, after)


v1 = run_eval(PROMPT_V1)
v2 = run_eval(PROMPT_V2)
print(f"v1: {sum(v1.values())} of {len(v1)}   v2: {sum(v2.values())} of {len(v2)}")
print("fixed by v2:", [t for t in v2 if v2[t] and not v1[t]])
print("broken by v2:", find_regressions(v1, v2))
print("safe to ship v2:", safe_to_ship(v1, v2))


# Task 7: fix the cause, guard the symptom, run the eval again
MAX_TOKENS = 1024   # the cut came from our code, not from Claude


def classify_checked(ticket, prompt=PROMPT_V1):
    """Classify, but never hand a cut-off reply to the grader."""
    resp = classify(ticket, prompt)
    if resp.stop_reason == "max_tokens":
        raise RuntimeError(f"Reply cut off at max_tokens={MAX_TOKENS}. Raise the limit.")
    return resp


fixed = {c["ticket"]: grade_exact(get_text(classify_checked(c["ticket"])), c) for c in GOLDEN}
print(f"after the fix: {sum(fixed.values())} of {len(fixed)}")
print("still failing:", [t for t in fixed if not fixed[t]])
print("broken by the fix:", find_regressions(v1, fixed))
