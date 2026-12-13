# Study helper agent. You build the loop one step at a time.
import json
from datetime import date

import anthropic

# In the lab this client talks to a built-in Claude simulator.
# On your own machine the same line uses your ANTHROPIC_API_KEY.
client = anthropic.Anthropic()
MODEL = "claude-sonnet-5-5"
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


def get_exam_info(code):
    if code not in EXAMS:
        raise ValueError(f"Unknown exam code: {code}")
    return EXAMS[code]


def days_until_exam(code):
    if code not in EXAM_DATES:
        raise ValueError(f"No exam date is booked for {code}. Try again.")
    exam_date = date.fromisoformat(EXAM_DATES[code])
    return {"code": code, "exam_date": EXAM_DATES[code], "days": (exam_date - TODAY).days}


TOOLS = [
    {
        "name": "get_exam_info",
        "description": (
            "Look up one exam by its code, for example SAA-C03. "
            "Returns the exam name, the number of questions and the minutes. "
            "Use it when the user asks about the length or format of an exam. "
            "It does not know exam dates."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "code": {"type": "string", "description": "The exam code, for example SAA-C03."},
            },
            "required": ["code"],
        },
    },
    {
        "name": "days_until_exam",
        "description": (
            "Count the days from today until the booked date of one exam. "
            "Returns the exam date and the number of days. "
            "Use it when the user asks when an exam is or how many days are left. "
            "It returns an error when no date is booked."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "code": {"type": "string", "description": "The exam code, for example CLF-C02."},
            },
            "required": ["code"],
        },
    },
]


def run_tool(name, tool_input):
    if name == "get_exam_info":
        return get_exam_info(**tool_input)
    if name == "days_until_exam":
        return days_until_exam(**tool_input)
    raise ValueError(f"Unknown tool: {name}")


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


MAX_TURNS = 5


def run_agent(question):
    messages = [{"role": "user", "content": question}]

    for turn in range(1, MAX_TURNS + 1):
        response = client.messages.create(
            model=MODEL, max_tokens=1024, tools=TOOLS, messages=messages
        )
        print(f"turn {turn}: stop_reason={response.stop_reason}")

        if response.stop_reason != "tool_use":
            return "".join(b.text for b in response.content if b.type == "text")

        messages.append({"role": "assistant", "content": response.content})
        results = [
            make_tool_result(block)
            for block in response.content
            if block.type == "tool_use"
        ]
        messages.append({"role": "user", "content": results})

    return f"Stopped after {MAX_TURNS} turns without a final answer."


if __name__ == "__main__":
    print(run_agent("How long is the CLF-C02 exam, and how many days until I sit it?"))
    print(run_agent("When is the AIF-C01 exam?"))
