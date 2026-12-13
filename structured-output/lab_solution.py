# main.py: the finished file for "Structured output you can trust".
# On your machine:  pip install anthropic   then set ANTHROPIC_API_KEY   then   python main.py
import json

import anthropic

# On your own machine this reads the ANTHROPIC_API_KEY environment variable.
client = anthropic.Anthropic()
MODEL = "claude-opus-5-5"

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


def get_text(resp):
    # The text of the first text block. content[0] can be a thinking block, so never trust it.
    return next((b.text for b in resp.content if b.type == "text"), "")


# Task 1: ask in plain words
def ask_plain(ticket_text):
    resp = client.messages.create(
        model=MODEL,
        max_tokens=1024,
        messages=[{"role": "user", "content": PROMPT + ticket_text}],
    )
    return get_text(resp)


if __name__ == "__main__":
    print("\n== Task 1: plain words ==")
    raws = []
    for ticket in TICKETS:
        raw = ask_plain(ticket)
        raws.append(raw)
        print(raw)
        try:
            json.loads(raw)
            print("-> json.loads worked\n")
        except json.JSONDecodeError as err:
            print("-> json.loads FAILED:", err, "\n")


# Task 2: JSON outputs with a schema
TRIAGE = "Triage this support ticket.\n\nTicket: "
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


def ask_with_schema(ticket_text, max_tokens=1024):
    resp = client.messages.create(
        model=MODEL,
        max_tokens=max_tokens,
        messages=[{"role": "user", "content": TRIAGE + ticket_text}],
        output_config={"format": {"type": "json_schema", "schema": TICKET_SCHEMA}},
    )
    if resp.stop_reason != "end_turn":
        raise RuntimeError(f"Reply is not complete: stop_reason={resp.stop_reason}")
    return json.loads(get_text(resp))


if __name__ == "__main__":
    print("\n== Task 2: JSON outputs ==")
    for ticket in TICKETS:
        print(ask_with_schema(ticket))
    try:
        ask_with_schema(TICKETS[0], max_tokens=10)
    except RuntimeError as err:
        print("Cut off on purpose:", err)


# Task 3: a strict tool, with tool_choice auto
TICKET_TOOL = {
    "name": "record_ticket",
    "description": "Record the triage result for one support ticket.",
    "strict": True,
    "input_schema": TICKET_SCHEMA,
}


def ask_with_tool(ticket_text):
    resp = client.messages.create(
        model=MODEL,
        max_tokens=1024,
        messages=[{"role": "user", "content": TRIAGE + ticket_text + "\n\nUse the record_ticket tool."}],
        tools=[TICKET_TOOL],
        tool_choice={"type": "auto"},
    )
    if resp.stop_reason != "tool_use":
        raise RuntimeError(f"Claude did not call the tool: stop_reason={resp.stop_reason}")
    block = next(b for b in resp.content if b.type == "tool_use")
    return block.input


if __name__ == "__main__":
    print("\n== Task 3: strict tool ==")
    for ticket in TICKETS:
        print(ask_with_tool(ticket))
    # What happens if you force the tool on this model?
    try:
        client.messages.create(
            model=MODEL,
            max_tokens=1024,
            messages=[{"role": "user", "content": TRIAGE + TICKETS[0]}],
            tools=[TICKET_TOOL],
            tool_choice={"type": "tool", "name": "record_ticket"},
        )
    except anthropic.BadRequestError as err:
        print("Forced tool:", err.status_code, err.api_message)


# Task 4: read the citation spans
POLICY = (
    "Refunds are available within 30 days of purchase. "
    "Digital downloads cannot be refunded once opened. "
    "Annual plans can be cancelled at any time and are refunded for the unused months."
)
QUESTION = "How long do I have to ask for a refund, and can I refund a download I already opened?"


def ask_with_citations(question):
    document = {
        "type": "document",
        "source": {"type": "text", "media_type": "text/plain", "data": POLICY},
        "title": "Refund policy",
        "citations": {"enabled": True},
    }
    resp = client.messages.create(
        model=MODEL,
        max_tokens=1024,
        messages=[{"role": "user", "content": [document, {"type": "text", "text": question}]}],
    )
    found = []
    for block in resp.content:
        if block.type == "text" and block.citations:
            for c in block.citations:
                found.append((block.text, c.cited_text, c.start_char_index, c.end_char_index))
    return found


if __name__ == "__main__":
    print("\n== Task 4: citations ==")
    for claim, quote, start, end in ask_with_citations(QUESTION):
        print(f'"{claim}" -> characters {start} to {end}: {quote!r}')
        assert POLICY[start:end] == quote  # a citation points at real text


# Task 5: a parser that never crashes
FALLBACK = {"category": "other", "priority": "medium", "summary": "", "needs_human": True}
ALLOWED = {
    "category": ("billing", "bug", "account", "other"),
    "priority": ("low", "medium", "high"),
}
TYPES = {"category": str, "priority": str, "summary": str, "needs_human": bool}


def parse_ticket(text):
    # Find the JSON object, load it, then keep only the values that pass. Never raise.
    ticket = dict(FALLBACK)
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end < start:
        return ticket
    try:
        data = json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        return ticket
    if not isinstance(data, dict):
        return ticket
    for field, expected in TYPES.items():
        value = data.get(field)
        if not isinstance(value, expected):
            continue
        if field in ALLOWED:
            value = value.lower()
            if value not in ALLOWED[field]:
                continue
        ticket[field] = value
    return ticket


if __name__ == "__main__":
    print("\n== Task 5: defensive parser ==")
    for raw in raws:
        print(parse_ticket(raw))


# Task 6: a schema for order reports
EMAIL = (
    "Hi, order A-1042 arrived today with a cracked mug and a torn tote bag. "
    "I paid 38.50 in total. The box was crushed, so it was clearly damaged in transit. "
    "Please refund me."
)
ORDER_SCHEMA = {
    "type": "object",
    "properties": {
        "order_id": {"type": "string"},
        "items": {"type": "array", "items": {"type": "string"}},
        "total": {"type": "number"},
        "refund_requested": {"type": "boolean"},
        "reason": {"type": "string", "enum": ["damaged", "late", "wrong_item", "other"]},
    },
    "required": ["order_id", "items", "total", "refund_requested", "reason"],
    "additionalProperties": False,
}


def extract_order(email_text):
    resp = client.messages.create(
        model=MODEL,
        max_tokens=1024,
        messages=[{"role": "user", "content": "Extract the order report from this email.\n\nEmail: " + email_text}],
        output_config={"format": {"type": "json_schema", "schema": ORDER_SCHEMA}},
    )
    if resp.stop_reason != "end_turn":
        raise RuntimeError(f"No complete order report: stop_reason={resp.stop_reason}")
    return json.loads(get_text(resp))


if __name__ == "__main__":
    print("\n== Task 6: order report ==")
    print(extract_order(EMAIL))


# Task 7: keep only grounded claims
SHIPPING = (
    "Orders ship within 2 business days. "
    "Express delivery costs 9 dollars and arrives the next day. "
    "Items that arrive damaged can be returned for free within 14 days. "
    "Gift cards cannot be returned."
)
SHIPPING_QUESTION = "How fast do orders ship, and can I return a damaged item for free?"


def grounded_claims(resp, document_text):
    # One entry per citation. Skip text with no citation, and citations that do not match the document.
    claims = []
    for block in resp.content:
        if block.type != "text" or not block.citations:
            continue
        for c in block.citations:
            if document_text[c.start_char_index : c.end_char_index] == c.cited_text:
                claims.append({"claim": block.text, "cited_text": c.cited_text, "start": c.start_char_index, "end": c.end_char_index})
    return claims


def ask_grounded(document_text, question):
    document = {
        "type": "document",
        "source": {"type": "text", "media_type": "text/plain", "data": document_text},
        "title": "Policy",
        "citations": {"enabled": True},
    }
    resp = client.messages.create(
        model=MODEL,
        max_tokens=1024,
        messages=[{"role": "user", "content": [document, {"type": "text", "text": question}]}],
    )
    return grounded_claims(resp, document_text)


if __name__ == "__main__":
    print("\n== Task 7: grounded claims ==")
    for c in ask_grounded(SHIPPING, SHIPPING_QUESTION):
        print(f'{c["claim"]!r} <- {c["cited_text"]!r} ({c["start"]} to {c["end"]})')
