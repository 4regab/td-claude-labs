import anthropic

MODEL = "claude-haiku-5-5"

# On your own machine this reads the ANTHROPIC_API_KEY environment variable.
client = anthropic.Anthropic()


# Task 1: send your first request
SYSTEM = "You are a friendly study coach for cloud certification exams."
messages = [{"role": "user", "content": "In one sentence, what is an Amazon S3 bucket?"}]

response = client.messages.create(
    model=MODEL,
    max_tokens=1024,
    system=SYSTEM,
    messages=messages,
)
print("role:", response.role)
print("model:", response.model)
print("block types:", [block.type for block in response.content])


# Task 2: read the reply
def get_text(message):
    """Join the text of every text block in a reply."""
    return "".join(block.text for block in message.content if block.type == "text")


text = get_text(response)
input_tokens = response.usage.input_tokens
output_tokens = response.usage.output_tokens

print("Claude says:", text)
print("Tokens in / out:", input_tokens, "/", output_tokens)


# Task 3: keep the conversation going
# Claude remembers nothing between requests. Send the whole chat every time.
messages.append({"role": "assistant", "content": response.content})
messages.append({"role": "user", "content": "Now explain it to a 10-year-old."})

follow_up = client.messages.create(
    model=MODEL,
    max_tokens=1024,
    system=SYSTEM,
    messages=messages,
)
print("Follow-up:", get_text(follow_up))


# Task 4: stop a reply on purpose
short = client.messages.create(
    model=MODEL,
    max_tokens=20,
    messages=[{"role": "user", "content": "Explain what Amazon S3 is."}],
)
print(short.stop_reason, "|", get_text(short))

stopped = client.messages.create(
    model=MODEL,
    max_tokens=1024,
    stop_sequences=["END"],
    messages=[{"role": "user", "content": "List three AWS storage services, then write END."}],
)
print(stopped.stop_reason, "|", repr(stopped.stop_sequence))


# Task 5: handle every stop_reason
def handle(message):
    """Decide what to do next, based on why Claude stopped."""
    match message.stop_reason:
        case "end_turn" | "stop_sequence":
            return "done"  # use get_text(message)
        case "max_tokens" | "model_context_window_exceeded":
            return "truncated"  # raise max_tokens, or ask Claude to continue
        case "tool_use":
            return "run_tools"  # run the tools, then send tool_result blocks back
        case "pause_turn":
            return "continue"  # send the reply back as an assistant turn
        case "refusal":
            return "refused"  # read message.stop_details, then retry on another model
        case _:
            return "unknown"


# Simulator only: demo_replies.py sends one request for each stop_reason.
from demo_replies import get_reply

REASONS = ["end_turn", "max_tokens", "stop_sequence", "tool_use", "pause_turn", "refusal"]
results = {}
for reason in REASONS:
    reply = get_reply(reason)
    results[reason] = handle(reply)
    print(f"{reply.stop_reason:14} -> {results[reason]}")


# Task 6: read a 400 error
# Claude's last reply goes into the history, but the next user message is missing.
messages.append({"role": "assistant", "content": follow_up.content})

try:
    client.messages.create(model=MODEL, max_tokens=1024, system=SYSTEM, messages=messages)
except anthropic.BadRequestError as error:
    caught = error
    print("status:", error.status_code)
    print("type:", error.type)
    print("message:", error.api_message)
    print("request id:", error.request_id)
