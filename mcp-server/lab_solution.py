# Study Helper server: the file you build in the lab (server.py after task 7).
# On your machine:  pip install fastmcp   then   fastmcp run server.py
from datetime import date
from fastmcp import FastMCP
from fastmcp.exceptions import ResourceError, ToolError

# Sample data from the AWS exam pages. Check the official
# page before you rely on it. Scores are scaled, 100 to 1000.
EXAMS = {
    "SAA-C03": {
        "name": "AWS Certified Solutions Architect - Associate",
        "questions": 65,
        "minutes": 130,
        "passing": 720,
    },
    "CLF-C02": {
        "name": "AWS Certified Cloud Practitioner",
        "questions": 65,
        "minutes": 90,
        "passing": 700,
    },
    "AIF-C01": {
        "name": "AWS Certified AI Practitioner",
        "questions": 65,
        "minutes": 90,
        "passing": 700,
    },
}


# Task 1: create the server and your first tool
mcp = FastMCP("Study Helper")


@mcp.tool
def get_exam_info(code: str) -> dict:
    """Get an exam's name, question count and minutes by code."""
    unknown = {"error": f"Unknown exam code: {code}"}
    return EXAMS.get(code.upper(), unknown)


# Task 2: a tool with two inputs, and a resource
@mcp.tool
def days_until_exam(today: str, exam_date: str) -> int:
    """Count the days from today to the exam date (ISO dates)."""
    start = date.fromisoformat(today)
    end = date.fromisoformat(exam_date)
    return (end - start).days


@mcp.resource("exam://codes")
def exam_codes() -> str:
    """The exam codes this server knows."""
    return ", ".join(EXAMS)


# Task 5: check_score rejects bad input with a tool error
@mcp.tool
def check_score(code: str, score: int) -> dict:
    """Say if a scaled score (100 to 1000) passes an exam."""
    if code not in EXAMS:
        valid = ", ".join(EXAMS)
        raise ToolError(f"Unknown exam code: {code}. Use one of: {valid}")
    if score < 100 or score > 1000:
        raise ToolError(f"Score {score} is out of range. Scores run from 100 to 1000.")
    exam = EXAMS[code]
    return {"code": code, "score": score, "passed": score >= exam["passing"]}


# Task 6: a tool written from a spec
NOTES = {}


@mcp.tool
def add_note(code: str, note: str) -> int:
    """Save a study note for an exam. Returns how many notes that exam has."""
    if code not in EXAMS:
        raise ToolError(f"Unknown exam code: {code}")
    if not note.strip():
        raise ToolError("The note is empty. Write some text.")
    NOTES.setdefault(code, []).append(note.strip())
    return len(NOTES[code])


# Task 7: a resource template written from a spec
@mcp.resource("notes://{code}")
def exam_notes(code: str) -> str:
    """The study notes saved for one exam, one per line."""
    if code not in EXAMS:
        raise ResourceError(f"Unknown exam code: {code}")
    return "\n".join(NOTES.get(code, [])) or "No notes yet."


# Keep this block last: "python server.py" starts here.
if __name__ == "__main__":
    mcp.run()
