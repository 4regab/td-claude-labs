# Study Helper server: the file you build in the lab.
# On your machine:  pip install fastmcp   then   fastmcp run server.py
from datetime import date   # used in the days_until_exam tool
from fastmcp import FastMCP

mcp = FastMCP("Study Helper")

# Sample data for this lab, taken from the AWS exam pages. Check the official page before you rely on it.
EXAMS = {
    "SAA-C03": {"name": "AWS Certified Solutions Architect - Associate", "questions": 65, "minutes": 130},
    "CLF-C02": {"name": "AWS Certified Cloud Practitioner", "questions": 65, "minutes": 90},
    "AIF-C01": {"name": "AWS Certified AI Practitioner", "questions": 65, "minutes": 90},
}


@mcp.tool
def get_exam_info(code: str) -> dict:
    """Look up an AWS exam by code (SAA-C03, CLF-C02 or AIF-C01). Returns its name, number of questions and minutes."""
    return EXAMS.get(code.upper(), {"error": f"Unknown exam code: {code}"})


@mcp.tool
def days_until_exam(today: str, exam_date: str) -> int:
    """Count the days from today to the exam date. Both dates are ISO strings like 2026-03-31."""
    return (date.fromisoformat(exam_date) - date.fromisoformat(today)).days


@mcp.resource("exam://codes")
def exam_codes() -> str:
    """The exam codes this server knows."""
    return ", ".join(EXAMS)


# Bonus (task 6, not checked)
@mcp.prompt
def study_plan(code: str) -> str:
    """A study plan request for one exam."""
    return f"Make a 2-week study plan for the {code} exam."


if __name__ == "__main__":
    mcp.run()
