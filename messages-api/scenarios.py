"""Scenarios for the "Your first Claude Messages API call" lab.

The lab page runs this file once, after the Claude simulator (shared/claude_sim) is loaded.
It teaches the simulator how Claude answers the prompts used in the tasks.
Anything it does not know falls through to the simulator's default echo answer.
"""
import claude_sim
from claude_sim import ApiError, last_user_text, text_response, tool_use_response

# The real API combines two user (or two assistant) turns in a row into one turn and does not
# return a 400. Match that. The simulator default is a strict 400.
claude_sim.config.strict_alternation = False

# Claude 5 models think before they answer. With the default display setting ("omitted") the
# thinking block comes back first, with an empty "thinking" field. The signature here is fake.
THINKING_BLOCK = {
    "type": "thinking",
    "thinking": "",
    "signature": "c2ltdWxhdGVkLXNpZ25hdHVyZS1ub3QtYS1yZWFsLW9uZQ==",
}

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


def _thinking_first(resp):
    resp["content"] = [dict(THINKING_BLOCK)] + resp["content"]
    return resp


def _has_assistant_turn(req):
    return any(m.get("role") == "assistant" for m in req.get("messages", []))


def messages_api_lab(req):
    # Claude 4.6 and later models cannot continue a conversation that ends on an assistant turn.
    if req["messages"][-1]["role"] == "assistant":
        raise ApiError(
            400,
            "invalid_request_error",
            "This model does not support assistant message prefill. The conversation must end with a user message.",
        )

    text = last_user_text(req).lower()
    tools = req.get("tools") or []

    # stop_reason "refusal": a normal 200 response with no content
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

    # stop_reason "pause_turn": a server tool (web search) hit its loop limit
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
        return _thinking_first(text_response(S3_ANSWER))

    if "10-year-old" in text:
        if _has_assistant_turn(req):
            return _thinking_first(text_response(S3_TEN_YEAR_OLD))
        return text_response("I am not sure what you want me to explain. Which topic should I explain to a 10-year-old?")

    if "explain what amazon s3 is" in text:
        return text_response(S3_LONG)

    if "list three aws storage services" in text:
        return text_response("1. Amazon S3\n2. Amazon EBS\n3. Amazon EFS\nEND\nThat is the list.")

    if "say hello" in text:
        return text_response("Hello! I am ready to help you study for your cloud exam.")

    return None  # the simulator's default echo answer


claude_sim.register("messages-api-lab", messages_api_lab)
