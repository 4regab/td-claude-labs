# demo_replies.py is provided by the lab. It is read-only.
#
# get_reply("tool_use") sends one request with the Anthropic SDK and gives you back the Message.
# Open the Requests tab after you run main.py to read every one of them.
#
# Simulator only: in this lab the simulator FORCES the pause_turn and refusal replies so you can practise handling them.
# With the real API these two requests usually end with end_turn, because pause_turn comes when a server tool loop
# reaches its iteration limit (10 per request by default) and a refusal needs a prompt that a safety classifier declines.
import anthropic

MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()


def ask(text):
    return [{"role": "user", "content": text}]


# A tool you define. Claude can ask you to run it.
EXAM_TOOL = {
    "name": "get_exam_info",
    "description": "Get the question count and time limit of a certification exam by its code.",
    "input_schema": {
        "type": "object",
        "properties": {"code": {"type": "string", "description": "Exam code such as SAA-C03"}},
        "required": ["code"],
    },
}

# A tool that runs on Anthropic's servers.
WEB_SEARCH_TOOL = {"type": "web_search_20250305", "name": "web_search"}

REQUESTS = {
    # Claude finishes its answer.
    "end_turn": dict(max_tokens=1024, messages=ask("Say hello to a student.")),
    # The reply is longer than max_tokens allows.
    "max_tokens": dict(max_tokens=20, messages=ask("Explain what Amazon S3 is.")),
    # Claude writes one of your stop_sequences.
    "stop_sequence": dict(
        max_tokens=1024,
        stop_sequences=["END"],
        messages=ask("List three AWS storage services, then write END."),
    ),
    # Claude wants you to run your tool.
    "tool_use": dict(
        max_tokens=1024,
        tools=[EXAM_TOOL],
        messages=ask("How many questions are on the SAA-C03 exam?"),
    ),
    # Forced by the simulator: a server tool such as web search ran as long as it is allowed to in one request.
    "pause_turn": dict(
        max_tokens=1024,
        tools=[WEB_SEARCH_TOOL],
        messages=ask("Search the web for the latest AWS exam changes."),
    ),
    # Forced by the simulator: a safety classifier declined. This is a normal 200 response, not an error.
    # The text is a placeholder prompt, like the one in the docs. It does not trigger a refusal on the real API.
    "refusal": dict(max_tokens=1024, messages=ask("[Unsafe request]")),
}


def get_reply(reason):
    """Send the request that ends with stop_reason `reason` and return the Message."""
    return client.messages.create(model=MODEL, **REQUESTS[reason])
