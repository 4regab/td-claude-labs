"""Scenarios for the "Your first Claude Messages API call" lab.

The lab page runs this file once, after the Claude simulator (shared/claude_sim) is loaded.
It teaches the simulator how Claude answers the prompts used in the tasks.
Anything it does not know falls through to the simulator's default echo answer.
It also makes input() read the scripted lines of cli_inputs.txt (task 7), because the lab terminal has no stdin.
"""
import claude_sim
from claude_sim import ApiError, last_user_text, text_response, tool_use_response

# The real API combines two user (or two assistant) turns in a row into one turn and does not
# return a 400. Match that. The simulator default is a strict 400.
claude_sim.config.strict_alternation = False

# Thinking is always on for claude-opus-5-5, and Claude decides on each request whether to think, so a real reply to a
# simple prompt can have no thinking block. The simulator (shared/claude_sim) puts a thinking block first in every reply
# and counts its tokens, so the scenarios below only write the visible text.

S3_ANSWER = (
    "An Amazon S3 bucket is a container in Amazon S3 where you store objects, "
    "such as files, and its name must be unique across AWS."
)
S3_TEN_YEAR_OLD = (
    "Think of a bucket as a big toy box in the cloud. You drop your files inside, "
    "give the box a name, and only people you trust get a key to open it."
)
S3_LONG = (
    "Amazon S3 (Simple Storage Service) is an object storage service. You keep your data as "
    "objects inside buckets, and you can read it from anywhere with an API call or a URL."
)
EXAM_TOOL_NAME = "get_exam_info"
WEB_SEARCH_PREFIX = "web_search"
MAX_REQUESTS_PER_RUN = 200


def _is_pause_turn_continuation(message):
    content = message.get("content")
    return isinstance(content, list) and any(isinstance(b, dict) and b.get("type") == "server_tool_use" for b in content)


def _has_assistant_turn(req):
    return any(m.get("role") == "assistant" for m in req.get("messages", []))


def messages_api_lab(req):
    # A loop that never stops would call the simulator forever and freeze the tab. Stop it with a clear 400 instead.
    if len(claude_sim.log) >= MAX_REQUESTS_PER_RUN:
        raise ApiError(
            400,
            "invalid_request_error",
            "Lab simulator: more than %d requests in one run. Does your loop stop?" % MAX_REQUESTS_PER_RUN,
        )

    # Claude 4.6 and later models cannot continue a conversation that ends on an assistant turn.
    # One exception: a pause_turn reply (it holds a server_tool_use block) is sent back as the last assistant turn to continue it.
    last = req["messages"][-1]
    if last["role"] == "assistant" and not _is_pause_turn_continuation(last):
        raise ApiError(
            400,
            "invalid_request_error",
            "This model does not support assistant message prefill. The conversation must end with a user message.",
        )

    text = last_user_text(req).lower()
    tools = req.get("tools") or []

    # stop_reason "refusal": FORCED by this simulator for the placeholder prompt "[Unsafe request]". With the real API that
    # text does not trigger a refusal. A refusal needs a prompt that a safety classifier declines. It is a normal 200 response.
    if "[unsafe request]" in text:
        return {
            "content": [],
            "stop_reason": "refusal",
            "stop_details": {
                "type": "refusal",
                "category": "general_harms",
                "explanation": "This request was declined because it could be related to an area that was determined as harmful.",
            },
            "usage": {"output_tokens": 0},
        }

    # stop_reason "pause_turn": FORCED by this simulator. With the real API one search request usually ends with end_turn.
    # pause_turn is returned when the server-side loop reaches its iteration limit (10 per request by default).
    if any(str(t.get("type", "")).startswith(WEB_SEARCH_PREFIX) for t in tools):
        return {
            "content": [
                {
                    "type": "server_tool_use",
                    "id": "srvtoolu_01SimulatedSearch0001",
                    "name": "web_search",
                    "input": {"query": "latest AWS certification exam changes"},
                }
            ],
            "stop_reason": "pause_turn",
        }

    # stop_reason "tool_use": Claude asks you to run your tool
    if any(t.get("name") == EXAM_TOOL_NAME for t in tools) and not claude_sim.has_tool_result(req):
        return tool_use_response(EXAM_TOOL_NAME, {"code": "SAA-C03"}, text="I will look up the exam details.")

    if "what is an amazon s3 bucket" in text:
        return text_response(S3_ANSWER)

    if "10-year-old" in text:
        if _has_assistant_turn(req):
            return text_response(S3_TEN_YEAR_OLD)
        return text_response("I am not sure what you want me to explain. Which topic should I explain to a 10-year-old?")

    if "explain what amazon s3 is" in text:
        return text_response(S3_LONG)

    if "list three aws storage services" in text:
        return text_response("1. Amazon S3\n2. Amazon EBS\n3. Amazon EFS\nEND\nThat is the list.")

    if "say hello" in text:
        return text_response("Hello! I am ready to help you study for your cloud exam.")

    return None  # the simulator's default echo answer


claude_sim.register("messages-api-lab", messages_api_lab)


# ---------------------------------------------------------------- scripted input() for task 7
# The lab terminal has no keyboard input for a running program. So input() reads the lines of the read-only
# file cli_inputs.txt, one per call, and prints "prompt + line" as if you had typed it. When the lines run out it
# raises EOFError, like real Python does at the end of stdin. On your own machine input() reads what you type.
# Every run of main.py starts again at the first line. The check feeds its own lines with _cli_set_lines(...).
import builtins as _cli_builtins
import os as _cli_os
import sys as _cli_sys

CLI_INPUTS_FILE = "cli_inputs.txt"
_cli = {"run": None, "lines": [], "i": 0, "override": None}


def _cli_set_lines(lines):
    """Feed these lines to input() in the next run (None: read cli_inputs.txt again)."""
    _cli["override"] = None if lines is None else [str(x) for x in lines]
    _cli["run"] = None


def _cli_reads():
    """How many lines input() handed out in the current run."""
    return _cli["i"]


def _cli_run_namespace():
    """The globals of the running main.py: a new dict on every run, so it tells one run from the next."""
    f = _cli_sys._getframe(2)
    while f is not None:
        if f.f_globals.get("__file__") == "main.py":
            return f.f_globals
        f = f.f_back
    return None


def _cli_load():
    if _cli["override"] is not None:
        return list(_cli["override"])
    for path in (CLI_INPUTS_FILE, _cli_os.path.join("/home/pyodide", CLI_INPUTS_FILE)):
        try:
            with open(path, encoding="utf-8") as fh:
                return fh.read().splitlines()
        except OSError:
            continue
    return []


def _cli_input(prompt=""):
    run = _cli_run_namespace()
    if run is None or run is not _cli["run"]:
        _cli["run"], _cli["lines"], _cli["i"] = run, _cli_load(), 0   # keep a reference so the next run's dict is never the same object
    _cli_sys.stdout.write(str(prompt))
    if _cli["i"] >= len(_cli["lines"]):
        _cli_sys.stdout.write("\n")
        raise EOFError("EOF when reading a line (no more lines in %s)" % CLI_INPUTS_FILE)
    line = _cli["lines"][_cli["i"]]
    _cli["i"] += 1
    _cli_sys.stdout.write(line + "\n")
    return line


_cli_builtins.input = _cli_input
