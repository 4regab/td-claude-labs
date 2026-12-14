# The finished main.py of the model cost lab (SOL(7) in index.html). Generated from the page; keep them in sync.
import anthropic
from review_data import RULES, TOOLS, POLICIES, QUESTIONS, TICKET_SYSTEM, LABELLED_TICKETS

MODEL = "claude-opus-5-5"

# On your own machine this reads the ANTHROPIC_API_KEY environment variable.
client = anthropic.Anthropic()


def get_text(message):
    """Join the text of every text block. Skip thinking and tool_use blocks."""
    return "".join(block.text for block in message.content if block.type == "text")


# Task 1: send one review request and price it
# US dollars per million tokens (MTok), from the pricing page.
# Haiku 5.5: these prices are for prompts up to 100,000 tokens.
PRICES = {
    "claude-opus-5-5": {"input": 4.00, "output": 20.00},
    "claude-haiku-5-5": {"input": 0.10, "output": 0.50},
}


def cost(usage, model=MODEL):
    """Dollar cost of one request without caching."""
    p = PRICES[model]
    return (usage.input_tokens * p["input"] + usage.output_tokens * p["output"]) / 1_000_000


first = client.messages.create(
    model=MODEL,
    max_tokens=1024,
    tools=TOOLS,
    system=RULES + "\n\n" + POLICIES["acme"],
    messages=[{"role": "user", "content": "Can Acme cancel the contract early?"}],
)
print("Answer:", get_text(first))
print("Input tokens:", first.usage.input_tokens, "| output tokens:", first.usage.output_tokens)
print("Input cost:  $%.6f" % (first.usage.input_tokens * PRICES[MODEL]["input"] / 1_000_000))
print("Output cost: $%.6f" % (first.usage.output_tokens * PRICES[MODEL]["output"] / 1_000_000))
print("Total cost:  $%.6f" % cost(first.usage))


# Task 2: cache the rules with one breakpoint
CACHED_SYSTEM = [
    {"type": "text", "text": RULES, "cache_control": {"type": "ephemeral"}},
    {"type": "text", "text": POLICIES["acme"]},
]


def show(label, message):
    u = message.usage
    print(label, "| write:", u.cache_creation_input_tokens, "| read:", u.cache_read_input_tokens, "| uncached:", u.input_tokens)


q1 = client.messages.create(
    model=MODEL,
    max_tokens=1024,
    tools=TOOLS,
    system=CACHED_SYSTEM,
    messages=[{"role": "user", "content": "Can Acme cancel the contract early?"}],
)
show("q1", q1)
q2 = client.messages.create(
    model=MODEL,
    max_tokens=1024,
    tools=TOOLS,
    system=CACHED_SYSTEM,
    messages=[{"role": "user", "content": "Who owns the data Acme uploads?"}],
)
show("q2", q2)


# Task 3: investigate a breakpoint on the question
def ask_v1(customer, question):
    """Version 1 of the service: the task 1 request with one breakpoint, on the question."""
    return client.messages.create(
        model=MODEL,
        max_tokens=1024,
        tools=TOOLS,
        system=RULES + "\n\n" + POLICIES[customer],
        messages=[{"role": "user", "content": [
            {"type": "text", "text": question, "cache_control": {"type": "ephemeral"}},
        ]}],
    )


for question in QUESTIONS[:3]:
    show("v1", ask_v1("initech", question))


# Task 4: investigate layered breakpoints
EPHEMERAL = {"type": "ephemeral"}


def ask(customer, question):
    """Breakpoint 1 after the rules (the same for every customer), breakpoint 2 after the customer's policy."""
    return client.messages.create(
        model=MODEL,
        max_tokens=1024,
        tools=TOOLS,
        system=[
            {"type": "text", "text": RULES, "cache_control": EPHEMERAL},
            {"type": "text", "text": POLICIES[customer], "cache_control": EPHEMERAL},
        ],
        messages=[{"role": "user", "content": question}],
    )


show("globex 1", ask("globex", "Can Globex cancel the contract early?"))
show("globex 2", ask("globex", "Who owns the data Globex uploads?"))
show("initech", ask("initech", "Can Initech cancel the contract early?"))


# Task 5: price cache writes and reads
CACHE_WRITE = 1.25   # a 5-minute cache write costs 1.25 x the base input price
CACHE_READ = {"claude-opus-5-5": 0.05, "claude-haiku-5-5": 0.10}   # a cache read: this x the base input price


def cost_cached(usage, model=MODEL):
    """Dollar cost of one request, with cache writes and reads at their own prices."""
    p = PRICES[model]
    dollars = usage.input_tokens * p["input"]
    dollars += usage.cache_creation_input_tokens * p["input"] * CACHE_WRITE
    dollars += usage.cache_read_input_tokens * p["input"] * CACHE_READ[model]
    dollars += usage.output_tokens * p["output"]
    return dollars / 1_000_000


def cost_uncached(usage, model=MODEL):
    """The same request with no caching: every input token at the base price."""
    p = PRICES[model]
    all_input = usage.input_tokens + usage.cache_creation_input_tokens + usage.cache_read_input_tokens
    return (all_input * p["input"] + usage.output_tokens * p["output"]) / 1_000_000


day = [ask("umbrella", question) for question in QUESTIONS]
with_cache = sum(cost_cached(r.usage) for r in day)
without_cache = sum(cost_uncached(r.usage) for r in day)
print("10 questions with caching:    $%.6f" % with_cache)
print("10 questions without caching: $%.6f" % without_cache)
print("Saving: %.0f%%" % (100 * (1 - with_cache / without_cache)))


# Task 6: run the nightly risk reports as a Message Batch
import time

requests = []
for customer in ["acme", "globex", "initech", "umbrella"]:
    requests.append({
        "custom_id": "report-" + customer,
        "params": {
            "model": MODEL,
            "max_tokens": 1024,
            "system": RULES + "\n\n" + POLICIES[customer],
            "messages": [{"role": "user", "content": "Write the nightly risk report."}],
        },
    })
# Copied from an old script. Claude Opus 5.5 does not accept temperature.
requests.append({
    "custom_id": "report-legacy",
    "params": {
        "model": MODEL,
        "max_tokens": 1024,
        "temperature": 0.2,
        "messages": [{"role": "user", "content": "Write the nightly risk report."}],
    },
})

batch = client.messages.batches.create(requests=requests)
while batch.processing_status != "ended":
    time.sleep(60)
    batch = client.messages.batches.retrieve(batch.id)
print("Request counts:", batch.request_counts)

reports, errored, order, batch_cost = {}, [], [], 0.0
for item in client.messages.batches.results(batch.id):
    order.append(item.custom_id)
    if item.result.type == "succeeded":
        reports[item.custom_id] = get_text(item.result.message)
        batch_cost += cost(item.result.message.usage) * 0.5
    else:
        errored.append(item.custom_id)
print("Results came back in this order:", order)
print("Errored:", errored)
print(reports["report-globex"])
print("Batch cost: $%.6f, half the standard price" % batch_cost)


# Task 7: pick a model tier and effort for ticket triage
MONTHLY_TICKETS = 2_000_000
BUDGET = 100.00       # US dollars a month
MIN_ACCURACY = 0.95


def triage_eval(model, effort):
    """Label every ticket in LABELLED_TICKETS. Return (accuracy, dollars per ticket)."""
    right, dollars = 0, 0.0
    for ticket, label in LABELLED_TICKETS:
        r = client.messages.create(
            model=model,
            max_tokens=1024,
            system=TICKET_SYSTEM,
            messages=[{"role": "user", "content": ticket}],
            output_config={"effort": effort},
        )
        if get_text(r).strip().lower() == label:
            right += 1
        dollars += cost(r.usage, model)
    return right / len(LABELLED_TICKETS), dollars / len(LABELLED_TICKETS)


for model, effort in [("claude-opus-5-5", "medium"), ("claude-haiku-5-5", "low")]:
    accuracy, per_ticket = triage_eval(model, effort)
    monthly = per_ticket * MONTHLY_TICKETS
    meets = accuracy >= MIN_ACCURACY and monthly <= BUDGET
    print(model, effort, "| accuracy: %.0f%%" % (accuracy * 100), "| per month: $%.2f" % monthly, "| meets both:", meets)
