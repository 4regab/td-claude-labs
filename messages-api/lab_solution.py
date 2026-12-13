import anthropic

MODEL = "claude-opus-5-5"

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
    """Join the text of every text block. Skip thinking and tool_use blocks."""
    return "".join(block.text for block in message.content if block.type == "text")


text = get_text(response)
print("Claude says:", text)
print("stop_reason:", response.stop_reason)


# Task 3: investigate usage, stop_reason and content blocks
print("Tokens in / out:", response.usage.input_tokens, "/", response.usage.output_tokens)

# Simulator only: demo_replies.py sends one request that ends with each stop_reason.
from demo_replies import get_reply

for reason in ["end_turn", "max_tokens", "stop_sequence", "tool_use"]:
    reply = get_reply(reason)
    kinds = [block.type for block in reply.content]
    print(reply.stop_reason, "| out:", reply.usage.output_tokens, "|", kinds)


# Task 4: watch the history grow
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
print("Turns sent:", len(messages))
print("Input tokens, first / follow-up:", response.usage.input_tokens, "/", follow_up.usage.input_tokens)


# Task 5: handle a reply that hits max_tokens
short = client.messages.create(
    model=MODEL,
    max_tokens=20,
    messages=[{"role": "user", "content": "Explain what Amazon S3 is."}],
)
print("short:", short.stop_reason, "|", get_text(short))


def ask(prompt, max_tokens):
    """Send prompt with this max_tokens. If the reply is cut off, send it again with max_tokens=1024."""
    reply = client.messages.create(
        model=MODEL,
        max_tokens=max_tokens,
        messages=[{"role": "user", "content": prompt}],
    )
    if reply.stop_reason == "max_tokens":
        print("Cut off at", max_tokens, "tokens. Asking again with 1024.")
        reply = client.messages.create(
            model=MODEL,
            max_tokens=1024,
            messages=[{"role": "user", "content": prompt}],
        )
    return reply


full = ask("Explain what Amazon S3 is.", 20)
print("full:", full.stop_reason, "|", get_text(full))


# Task 6: one turn of a chat
def chat_turn(history, user_text):
    """Add user_text to history, ask Claude, add the reply to history, return the reply text."""
    history.append({"role": "user", "content": user_text})
    reply = client.messages.create(
        model=MODEL,
        max_tokens=1024,
        system=SYSTEM,
        messages=history,
    )
    history.append({"role": "assistant", "content": reply.content})
    return get_text(reply)


chat = []
print("Turn 1:", chat_turn(chat, "In one sentence, what is an Amazon S3 bucket?"))
print("Turn 2:", chat_turn(chat, "Now explain it to a 10-year-old."))
print("Turns in chat:", len(chat))


# Task 7: a chat in the terminal
print("Chat with Claude. Type quit to stop.")
history = []
while True:
    user_text = input("You: ").strip()
    if user_text.lower() == "quit":
        break
    if not user_text:
        continue
    print("Claude:", chat_turn(history, user_text))
print("Bye. The chat had", len(history), "turns.")
