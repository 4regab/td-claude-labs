# Study helper agent. You build the agent loop one task at a time.
import json
from datetime import date

import anthropic

MODEL = "claude-opus-5-5"

# In the lab this client talks to a built-in Claude simulator.
# On your own machine the same line uses your ANTHROPIC_API_KEY.
client = anthropic.Anthropic()
TODAY = date(2026, 3, 1)  # fixed, so every run gives the same answer

# Sample data. Check the official exam pages before you rely on it.
EXAMS = {
    "SAA-C03": {
        "name": "AWS Certified Solutions Architect - Associate",
        "questions": 65,
        "minutes": 130,
    },
    "CLF-C02": {
        "name": "AWS Certified Cloud Practitioner",
        "questions": 65,
        "minutes": 90,
    },
    "AIF-C01": {
        "name": "AWS Certified AI Practitioner",
        "questions": 65,
        "minutes": 90,
    },
}
EXAM_DATES = {"SAA-C03": "2026-05-15", "CLF-C02": "2026-04-20"}
PASS_SCORES = {"SAA-C03": 720, "CLF-C02": 700, "AIF-C01": 700}  # out of 1000, used in task 7


def get_exam_info(code):
    if code not in EXAMS:
        raise ValueError(f"Unknown exam code: {code}")
    return EXAMS[code]


def days_until_exam(code):
    if code not in EXAM_DATES:
        raise ValueError(f"No exam date is booked for {code}. Try again.")
    exam_date = date.fromisoformat(EXAM_DATES[code])
    return {"code": code, "exam_date": EXAM_DATES[code], "days": (exam_date - TODAY).days}


def run_tool(name, tool_input):
    """Run the Python function that has this tool name."""
    if name == "get_exam_info":
        return get_exam_info(**tool_input)
    if name == "days_until_exam":
        return days_until_exam(**tool_input)
    raise ValueError(f"Unknown tool: {name}")


def get_text(message):
    """Join the text of every text block in a reply. Thinking and tool_use blocks have no text."""
    return "".join(block.text for block in message.content if block.type == "text")


# Task 1: describe the two tools to Claude
CODE_SCHEMA = {
    "type": "object",
    "properties": {
        "code": {"type": "string", "description": "The exam code, for example SAA-C03."},
    },
    "required": ["code"],
}

TOOLS = [
    {
        "name": "get_exam_info",
        "description": (
            "Look up one exam by its code, for example SAA-C03. "
            "Returns the exam name, the number of questions and the minutes. "
            "Use it when the user asks about the length or format of an exam. "
            "It does not know exam dates."
        ),
        "input_schema": CODE_SCHEMA,
    },
    {
        "name": "days_until_exam",
        "description": (
            "Count the days from today until the booked date of one exam. "
            "Returns the exam date and the number of days. "
            "Use it when the user asks when an exam is or how many days are left. "
            "It returns an error when no date is booked."
        ),
        "input_schema": CODE_SCHEMA,
    },
]


# Task 2: loop until Claude is done
def run_agent(question):
    messages = [{"role": "user", "content": question}]
    response = client.messages.create(
        model=MODEL, max_tokens=4096, tools=TOOLS, messages=messages
    )
    print("stop_reason:", response.stop_reason)

    while response.stop_reason == "tool_use":
        messages.append({"role": "assistant", "content": response.content})
        results = [
            make_tool_result(block)
            for block in response.content
            if block.type == "tool_use"
        ]
        messages.append({"role": "user", "content": results})

        response = client.messages.create(
            model=MODEL, max_tokens=4096, tools=TOOLS, messages=messages
        )
        print("stop_reason:", response.stop_reason)

    return get_text(response)


def make_tool_result(block):
    result = run_tool(block.name, block.input)
    return {
        "type": "tool_result",
        "tool_use_id": block.id,
        "content": json.dumps(result),
    }


# Task 3: look inside one reply
def peek(question):
    reply = client.messages.create(
        model=MODEL,
        max_tokens=4096,
        tools=TOOLS,
        messages=[{"role": "user", "content": question}],
    )
    print("stop_reason:", reply.stop_reason)
    for block in reply.content:
        print(block.type, "->", block.model_dump(exclude_none=True))
    return reply


# Task 4: two tool calls in one reply
print(run_agent("Compare SAA-C03 and CLF-C02: how many minutes is each exam?"))


# Task 5: this make_tool_result replaces the one from task 2
def make_tool_result(block):
    try:
        result = run_tool(block.name, block.input)
        return {
            "type": "tool_result",
            "tool_use_id": block.id,
            "content": json.dumps(result),
        }
    except Exception as error:
        return {
            "type": "tool_result",
            "tool_use_id": block.id,
            "content": f"Error: {error}",
            "is_error": True,
        }


# XYZ-999 is not a real exam code, so get_exam_info raises an error.
print(run_agent("How long is the XYZ-999 exam?"))


# Task 6: this run_agent replaces the one from task 2
MAX_TURNS = 5


def run_agent(question):
    messages = [{"role": "user", "content": question}]

    for turn in range(1, MAX_TURNS + 1):
        response = client.messages.create(
            model=MODEL, max_tokens=4096, tools=TOOLS, messages=messages
        )
        print(f"turn {turn}: stop_reason={response.stop_reason}")

        if response.stop_reason != "tool_use":
            return get_text(response)

        messages.append({"role": "assistant", "content": response.content})
        results = [
            make_tool_result(block)
            for block in response.content
            if block.type == "tool_use"
        ]
        messages.append({"role": "user", "content": results})

    return f"Stopped after {MAX_TURNS} turns without a final answer."


# AIF-C01 has no exam date booked, so days_until_exam fails every time
# and the simulated Claude keeps asking for it again.
print(run_agent("When is the AIF-C01 exam?"))


# Task 7: a third tool for the passing score
def get_pass_score(code):
    if code not in PASS_SCORES:
        raise ValueError(f"No passing score is known for {code}")
    return {"code": code, "pass_score": PASS_SCORES[code], "out_of": 1000}


TOOLS.append({
    "name": "get_pass_score",
    "description": (
        "Look up the passing score of one exam by its code, for example SAA-C03. "
        "Returns the scaled score out of 1000 that a candidate needs to pass. "
        "Use it when the user asks what score they need to pass an exam."
    ),
    "input_schema": CODE_SCHEMA,
})


def run_tool(name, tool_input):
    if name == "get_exam_info":
        return get_exam_info(**tool_input)
    if name == "days_until_exam":
        return days_until_exam(**tool_input)
    if name == "get_pass_score":
        return get_pass_score(**tool_input)
    raise ValueError(f"Unknown tool: {name}")


# PASS_SCORES near the top of main.py has the numbers.
# Claude can only reach them through a tool.
print(run_agent("What score do I need to pass the SAA-C03 exam?"))
