"""Request checks that mimic the real Messages API.

Each check returns None when the request is fine, or (status, error_type, message).
The messages copy the wording the real API uses, as far as it is documented.
"""
import re

# Model IDs from https://platform.claude.com/docs/en/about-claude/models/overview
# (checked while building this lab). Dateless IDs are pinned snapshots.
MODELS = (
    "claude-fable-5-2",
    "claude-opus-5-5",
    "claude-sonnet-5-5",
    "claude-haiku-5-5",
    "claude-fable-5-1",
    "claude-fable-5",
    "claude-opus-5",
    "claude-sonnet-5",
    "claude-opus-4-8",
    "claude-opus-4-7",
    "claude-opus-4-6",
    "claude-sonnet-4-6",
    "claude-haiku-4-5",
    "claude-haiku-4-5-20251001",
)
MAX_OUTPUT_TOKENS = 128000  # "Max output" for every current model

ROLES = ("user", "assistant")
BLOCK_TYPES_USER = ("text", "image", "document", "tool_result", "search_result")
BLOCK_TYPES_ASSISTANT = ("text", "tool_use", "thinking", "redacted_thinking", "server_tool_use")
TOOL_NAME_RE = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")


def _err(msg, status=400, typ="invalid_request_error"):
    return status, typ, msg


def _blocks(content):
    """Message content as a list of blocks (a plain string is one text block)."""
    if isinstance(content, str):
        return [{"type": "text", "text": content}]
    return content


def validate_messages_request(req, strict_alternation=True):
    """Return None if the request is valid, else (http_status, error_type, message)."""
    if not isinstance(req, dict):
        return _err("Request body must be a JSON object.")

    if "model" not in req:
        return _err("model: Field required")
    if not isinstance(req["model"], str) or not req["model"]:
        return _err("model: Input should be a valid string")
    if "max_tokens" not in req:
        return _err("max_tokens: Field required")
    mt = req["max_tokens"]
    if isinstance(mt, bool) or not isinstance(mt, int):
        return _err("max_tokens: Input should be a valid integer")
    if mt < 1:
        return _err("max_tokens: Input should be greater than or equal to 1")
    if "messages" not in req:
        return _err("messages: Field required")
    msgs = req["messages"]
    if not isinstance(msgs, list):
        return _err("messages: Input should be a valid list")
    if not msgs:
        return _err("messages: at least one message is required")

    if req["model"] not in MODELS:
        return _err("model: " + req["model"], 404, "not_found_error")
    if mt > MAX_OUTPUT_TOKENS:
        return _err(
            "max_tokens: %d > %d, which is the maximum allowed number of output tokens for model %s"
            % (mt, MAX_OUTPUT_TOKENS, req["model"])
        )

    if req.get("stream"):
        return _err("stream: streaming is not supported by the Claude simulator. Leave stream unset.")

    # system: string or list of text blocks
    sysm = req.get("system")
    if sysm is not None and not isinstance(sysm, str):
        if not isinstance(sysm, list) or any(
            not isinstance(b, dict) or b.get("type") != "text" or not isinstance(b.get("text"), str) for b in sysm
        ):
            return _err("system: Input should be a valid string or a list of text blocks")

    # stop_sequences, temperature, top_p, top_k
    ss = req.get("stop_sequences")
    if ss is not None and (not isinstance(ss, list) or any(not isinstance(s, str) for s in ss)):
        return _err("stop_sequences: Input should be a valid list of strings")
    if ss is not None and any(s == "" for s in ss):
        return _err("stop_sequences: each stop sequence must contain non-whitespace characters")
    t = req.get("temperature")
    if t is not None and (isinstance(t, bool) or not isinstance(t, (int, float))):
        return _err("temperature: Input should be a valid number")
    if t is not None and not 0 <= t <= 1:
        return _err("temperature: Input should be less than or equal to 1" if t > 1 else "temperature: Input should be greater than or equal to 0")

    # tools
    tools = req.get("tools")
    names = set()
    if tools is not None:
        if not isinstance(tools, list):
            return _err("tools: Input should be a valid list")
        for i, tool in enumerate(tools):
            if not isinstance(tool, dict):
                return _err("tools.%d: Input should be a valid dictionary" % i)
            if tool.get("type") not in (None, "custom"):
                continue  # server tools (web_search and so on) are not checked
            name = tool.get("name")
            if not isinstance(name, str) or not TOOL_NAME_RE.match(name):
                return _err("tools.%d.custom.name: String should match pattern '^[a-zA-Z0-9_-]{1,64}$'" % i)
            if name in names:
                return _err("tools: Tool names must be unique.")
            names.add(name)
            schema = tool.get("input_schema")
            if schema is None:
                return _err("tools.%d.custom.input_schema: Field required" % i)
            if not isinstance(schema, dict) or schema.get("type") != "object":
                return _err("tools.%d.custom.input_schema.type: Input should be 'object'" % i)
    tc = req.get("tool_choice")
    if tc is not None:
        if not isinstance(tc, dict) or tc.get("type") not in ("auto", "any", "tool", "none"):
            return _err("tool_choice.type: Input should be 'auto', 'any', 'tool' or 'none'")
        if tc["type"] == "tool" and tc.get("name") not in names:
            return _err("tool_choice: Tool '%s' not found in provided tools" % tc.get("name"))
        if tc["type"] in ("any", "tool") and not tools:
            return _err("tool_choice: tool_choice requires at least one tool in `tools`")

    # messages
    prev_role = None
    prev_tool_use_ids = []
    for i, m in enumerate(msgs):
        if not isinstance(m, dict):
            return _err("messages.%d: Input should be a valid dictionary" % i)
        role = m.get("role")
        if role not in ROLES:
            return _err("messages.%d.role: Input should be 'user' or 'assistant'" % i)
        if "content" not in m:
            return _err("messages.%d.content: Field required" % i)
        content = m["content"]
        if isinstance(content, str):
            if content.strip() == "" and not (role == "assistant" and i == len(msgs) - 1):
                return _err("messages.%d: all messages must have non-empty content except for the optional final assistant message" % i)
        elif isinstance(content, list):
            if not content:
                return _err("messages.%d.content: at least one content block is required" % i)
        else:
            return _err("messages.%d.content: Input should be a valid string or a list of content blocks" % i)

        if i == 0 and role != "user":
            return _err('messages: first message must use the "user" role')
        if strict_alternation and prev_role == role:
            return _err('messages: roles must alternate between "user" and "assistant", but found multiple "%s" roles in a row' % role)

        blocks = _blocks(content)
        allowed = BLOCK_TYPES_USER if role == "user" else BLOCK_TYPES_ASSISTANT
        result_ids = []
        use_ids = []
        for j, b in enumerate(blocks):
            where = "messages.%d.content.%d" % (i, j)
            if not isinstance(b, dict) or "type" not in b:
                return _err(where + ".type: Field required")
            bt = b["type"]
            if bt not in allowed:
                return _err("%s.type: Input should be %s" % (where, " or ".join("'%s'" % a for a in allowed)))
            if bt == "text":
                if not isinstance(b.get("text"), str):
                    return _err(where + ".text.text: Field required")
                if b["text"].strip() == "":
                    return _err(where + ".text: text content blocks must contain non-whitespace text")
            elif bt == "tool_use":
                for k in ("id", "name"):
                    if not isinstance(b.get(k), str):
                        return _err("%s.tool_use.%s: Field required" % (where, k))
                if not isinstance(b.get("input"), dict):
                    return _err(where + ".tool_use.input: Field required")
                use_ids.append(b["id"])
            elif bt == "tool_result":
                if not isinstance(b.get("tool_use_id"), str):
                    return _err(where + ".tool_result.tool_use_id: Field required")
                result_ids.append(b["tool_use_id"])

        if role == "user":
            # every tool_result must answer a tool_use in the message right before it
            bad = [r for r in result_ids if r not in prev_tool_use_ids]
            if bad:
                return _err(
                    "messages.%d.content.%d: unexpected `tool_use_id` found in `tool_result` blocks: %s. "
                    "Each `tool_result` block must have a corresponding `tool_use` block in the previous message."
                    % (i, _first_index(blocks, bad[0]), ", ".join(bad))
                )
            # every tool_use of the previous message must be answered here
            missing = [u for u in prev_tool_use_ids if u not in result_ids]
            if missing:
                return _err(
                    "messages.%d: `tool_use` ids were found without `tool_result` blocks immediately after: %s. "
                    "Each `tool_use` block must have a corresponding `tool_result` block in the next message."
                    % (i - 1, ", ".join(missing))
                )
        prev_role = role
        prev_tool_use_ids = use_ids if role == "assistant" else []

    # last message is an assistant message that used tools but has no results after it
    if prev_tool_use_ids and prev_role == "assistant":
        # A trailing assistant turn is a prefill. A prefill that ends in tool_use is invalid.
        return _err(
            "messages.%d: `tool_use` ids were found without `tool_result` blocks immediately after: %s. "
            "Each `tool_use` block must have a corresponding `tool_result` block in the next message."
            % (len(msgs) - 1, ", ".join(prev_tool_use_ids))
        )
    return None


def _first_index(blocks, tool_use_id):
    for j, b in enumerate(blocks):
        if isinstance(b, dict) and b.get("tool_use_id") == tool_use_id:
            return j
    return 0
