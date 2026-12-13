# main.py: the finished file for "Structured output you can trust".
# On your machine:  pip install anthropic   then set ANTHROPIC_API_KEY   then   python main.py
import json

import anthropic

client = anthropic.Anthropic()
MODEL = "claude-opus-5-5"
TOOL_MODEL = "claude-opus-5"  # forced tool use is not supported on Opus 5.5, Sonnet 5.5 or Fable 5.2

TICKETS = [
    "I was charged twice for my May invoice. Please fix this today, I need the refund before Friday.",
    "I can't sign in since I changed my phone. I get a code error every time.",
    "The app crashes when I open the reports page. It's blocking our whole team.",
]
PROMPT = (
    "Read this support ticket and reply with a JSON object with the keys "
    "category (billing, bug, account or other), priority (low, medium or high), "
    "summary (one sentence) and needs_human (true or false).\n\nTicket: "
)
TRIAGE = "Triage this support ticket.\n\nTicket: "


def get_text(resp):
    """The text of the first text block. A reply is a list of blocks, so content[0] may not be text."""
    return next(b.text for b in resp.content if b.type == "text")


# ---------- Task 1: ask in plain words
def ask_plain(ticket_text):
    """Ask in plain words and return the text of Claude's reply."""
    resp = client.messages.create(
        model=MODEL,
        max_tokens=300,
        messages=[{"role": "user", "content": PROMPT + ticket_text}],
    )
    return get_text(resp)


# ---------- Task 2: parse defensively
REQUIRED = {"category": str, "priority": str, "summary": str, "needs_human": bool}
ALLOWED = {
    "category": ("billing", "bug", "account", "other"),
    "priority": ("low", "medium", "high"),
}


def parse_ticket(text):
    """Turn Claude's reply into a ticket dict, or raise ValueError that says what is wrong."""
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("Could not find a JSON object in the reply")
    try:
        data = json.loads(text[start : end + 1])
    except json.JSONDecodeError as err:
        raise ValueError(f"Invalid JSON: {err}")
    for field, expected in REQUIRED.items():
        if field not in data:
            raise ValueError(f"missing field: {field}")
        if not isinstance(data[field], expected):
            raise ValueError(f"{field} must be a {expected.__name__}")
    for field, options in ALLOWED.items():
        if data[field] not in options:
            raise ValueError(f"{field} must be one of: {', '.join(options)}")
    return data


# ---------- Task 3: retry once and tell Claude what was wrong
def ask_for_ticket(ticket_text):
    """Ask, validate, and retry one time if the reply is not a valid ticket."""
    messages = [{"role": "user", "content": PROMPT + ticket_text}]
    for attempt in range(2):
        resp = client.messages.create(model=MODEL, max_tokens=300, messages=messages)
        text = get_text(resp)
        try:
            return parse_ticket(text)
        except ValueError as err:
            messages.append({"role": "assistant", "content": text})
            messages.append(
                {
                    "role": "user",
                    "content": f"That reply failed validation: {err}. Reply again with only the JSON object.",
                }
            )
    raise ValueError("Claude did not return a valid ticket after one retry")


# ---------- Task 4: JSON outputs with a schema
TICKET_SCHEMA = {
    "type": "object",
    "properties": {
        "category": {"type": "string", "enum": ["billing", "bug", "account", "other"]},
        "priority": {"type": "string", "enum": ["low", "medium", "high"]},
        "summary": {"type": "string"},
        "needs_human": {"type": "boolean"},
    },
    "required": ["category", "priority", "summary", "needs_human"],
    "additionalProperties": False,
}


def ask_with_schema(ticket_text, max_tokens=300):
    """Ask for a ticket with a JSON schema in output_config. Check stop_reason before you parse."""
    resp = client.messages.create(
        model=MODEL,
        max_tokens=max_tokens,
        messages=[{"role": "user", "content": TRIAGE + ticket_text}],
        output_config={"format": {"type": "json_schema", "schema": TICKET_SCHEMA}},
    )
    if resp.stop_reason != "end_turn":
        raise RuntimeError(f"Reply is not complete: stop_reason={resp.stop_reason}")
    return json.loads(get_text(resp))


# ---------- Task 5: force a tool
def ask_with_tool(ticket_text):
    """Force Claude to call record_ticket. The tool input is the ticket, already a dict."""
    resp = client.messages.create(
        model=TOOL_MODEL,
        max_tokens=300,
        messages=[{"role": "user", "content": TRIAGE + ticket_text}],
        tools=[
            {
                "name": "record_ticket",
                "description": "Record the triage result for one support ticket.",
                "strict": True,
                "input_schema": TICKET_SCHEMA,
            }
        ],
        tool_choice={"type": "tool", "name": "record_ticket"},
    )
    block = next(b for b in resp.content if b.type == "tool_use")
    return block.input


# ---------- Task 6: citations from a document
POLICY = (
    "Refunds are available within 30 days of purchase. "
    "Digital downloads cannot be refunded once opened. "
    "Annual plans can be cancelled at any time and are refunded for the unused months."
)
QUESTION = "How long do I have to ask for a refund, and can I refund a download I already opened?"


def ask_with_citations(question):
    """Ask about POLICY. Return one (claim, cited_text, start, end) tuple per citation."""
    resp = client.messages.create(
        model=MODEL,
        max_tokens=500,
        messages=[
            {
                "role": "user",
                "content": [
                    {
                        "type": "document",
                        "source": {"type": "text", "media_type": "text/plain", "data": POLICY},
                        "title": "Refund policy",
                        "citations": {"enabled": True},
                    },
                    {"type": "text", "text": question},
                ],
            }
        ],
    )
    found = []
    for block in resp.content:
        if block.type == "text" and block.citations:
            for c in block.citations:
                found.append((block.text, c.cited_text, c.start_char_index, c.end_char_index))
    return found


if __name__ == "__main__":
    for ticket in TICKETS:
        print("plain :", ask_plain(ticket)[:60].replace("\n", " "), "...")
        print("retry :", ask_for_ticket(ticket))
        print("schema:", ask_with_schema(ticket))
        print("tool  :", ask_with_tool(ticket))
    for claim, quote, start, end in ask_with_citations(QUESTION):
        print(f'cited : "{claim}" -> characters {start} to {end}: {quote!r}')
        assert POLICY[start:end] == quote
