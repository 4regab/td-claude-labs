"""Tests for claude_sim. They use the REAL anthropic SDK, in CPython and in Pyodide.

Run with:  python tests/run_tests.py   (from shared/claude_sim)  or through tests/pyodide_run.mjs
"""
import asyncio
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

import anthropic  # noqa: E402

import claude_sim  # noqa: E402
from claude_sim import core  # noqa: E402

MODEL = "claude-opus-5-5"
HI = [{"role": "user", "content": "Hello there"}]


def raw_post(body):
    """POST a body to the simulator without the SDK's own argument checks. Returns (status, json)."""
    r = claude_sim.http_client().post("http://sim.local/v1/messages", json=body)
    return r.status_code, r.json()


class Base(unittest.TestCase):
    def setUp(self):
        claude_sim.install()
        claude_sim.reset(keep_scenarios=False)
        claude_sim.config.latency_ms = 0
        claude_sim.config.strict_alternation = True
        claude_sim.config.thinking = False
        self.client = anthropic.Anthropic()

    def create(self, **kw):
        kw.setdefault("model", MODEL)
        kw.setdefault("max_tokens", 100)
        kw.setdefault("messages", HI)
        return self.client.messages.create(**kw)


class TestBasic(Base):
    def test_basic_call(self):
        m = self.create()
        self.assertEqual(m.type, "message")
        self.assertEqual(m.role, "assistant")
        self.assertEqual(m.model, MODEL)
        self.assertTrue(m.id.startswith("msg_01") and len(m.id) == 28)
        self.assertEqual(m.content[0].type, "text")
        self.assertEqual(m.content[0].text, 'Simulated reply: You said "Hello there".')
        self.assertEqual(m.stop_reason, "end_turn")
        self.assertIsNone(m.stop_sequence)
        for k in ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"):
            self.assertIsInstance(getattr(m.usage, k), int, k)
        self.assertTrue(m._request_id.startswith("req_"))

    def test_token_rule(self):
        # input: 11 chars of "Hello there" -> ceil(11/4) = 3. output: 38 chars -> ceil(38/4) = 10
        m = self.create()
        self.assertEqual(m.usage.input_tokens, 3)
        self.assertEqual(m.usage.output_tokens, 10)
        self.assertEqual(claude_sim.count_text_tokens("abcde"), 2)
        # system prompt and tools count as input
        m2 = self.create(system="x" * 40)
        self.assertEqual(m2.usage.input_tokens, 3 + 10)

    def test_multi_turn(self):
        msgs = [
            {"role": "user", "content": "My name is Ada."},
            {"role": "assistant", "content": "Nice to meet you, Ada."},
            {"role": "user", "content": [{"type": "text", "text": "What is my name?"}]},
        ]
        m = self.create(messages=msgs)
        self.assertIn("What is my name?", m.content[0].text)
        self.assertEqual(claude_sim.last_user_text(claude_sim.log[-1]["request"]), "What is my name?")
        self.assertEqual(len(claude_sim.log[-1]["request"]["messages"]), 3)

    def test_system_prompt_accepted(self):
        self.assertEqual(self.create(system="You are terse.").stop_reason, "end_turn")
        self.assertEqual(self.create(system=[{"type": "text", "text": "You are terse."}]).stop_reason, "end_turn")

    def test_default_handler_deterministic(self):
        self.assertEqual(self.create().content[0].text, self.create().content[0].text)

    def test_client_import_and_make_client(self):
        m = claude_sim.client.messages.create(model=MODEL, max_tokens=50, messages=HI)
        self.assertEqual(m.stop_reason, "end_turn")
        m = claude_sim.make_client().messages.create(model=MODEL, max_tokens=50, messages=HI)
        self.assertEqual(m.type, "message")

    def test_count_tokens_endpoint(self):
        r = self.client.messages.count_tokens(model=MODEL, messages=HI)
        self.assertEqual(r.input_tokens, 3)


class TestStopReasons(Base):
    def test_end_turn(self):
        self.assertEqual(self.create().stop_reason, "end_turn")

    def test_max_tokens_default_handler(self):
        m = self.create(max_tokens=2, messages=[{"role": "user", "content": "Tell me a long story please"}])
        self.assertEqual(m.stop_reason, "max_tokens")
        self.assertEqual(m.usage.output_tokens, 2)
        self.assertEqual(len(m.content[0].text), 8)  # 2 tokens * 4 characters
        self.assertIsNone(m.stop_sequence)

    def test_max_tokens_applies_to_scenario_text(self):
        claude_sim.register("long", lambda req: claude_sim.text_response("word " * 100))
        m = self.create(max_tokens=10)
        self.assertEqual(m.stop_reason, "max_tokens")
        self.assertEqual(m.usage.output_tokens, 10)

    def test_stop_sequence(self):
        claude_sim.register("list", lambda req: claude_sim.text_response("1. one\n2. two\nEND\n3. three"))
        m = self.create(stop_sequences=["END"])
        self.assertEqual(m.stop_reason, "stop_sequence")
        self.assertEqual(m.stop_sequence, "END")
        self.assertEqual(m.content[0].text, "1. one\n2. two\n")

    def test_stop_sequence_not_hit(self):
        m = self.create(stop_sequences=["ZZZ"])
        self.assertEqual(m.stop_reason, "end_turn")

    def test_tool_use(self):
        claude_sim.register("t", lambda req: claude_sim.tool_use_response("get_weather", {"city": "Paris"}, text="Let me check."))
        m = self.create(tools=[{"name": "get_weather", "description": "d", "input_schema": {"type": "object", "properties": {}}}])
        self.assertEqual(m.stop_reason, "tool_use")
        self.assertEqual([b.type for b in m.content], ["text", "tool_use"])
        tu = m.content[1]
        self.assertTrue(tu.id.startswith("toolu_01"))
        self.assertEqual((tu.name, tu.input), ("get_weather", {"city": "Paris"}))

    def test_pause_turn_refusal_context_window(self):
        for reason in ("pause_turn", "refusal", "model_context_window_exceeded"):
            claude_sim.register("r", lambda req, reason=reason: claude_sim.text_response("...", stop_reason=reason))
            self.assertEqual(self.create().stop_reason, reason)


class TestToolRoundTrip(Base):
    TOOLS = [{"name": "add", "description": "Add two numbers", "input_schema": {"type": "object", "properties": {"a": {"type": "number"}, "b": {"type": "number"}}, "required": ["a", "b"]}}]

    def scenario(self, req):
        if claude_sim.has_tool_result(req):
            return claude_sim.text_response("The answer is " + claude_sim.tool_results(req)[0]["content"])
        return claude_sim.tool_use_response("add", {"a": 2, "b": 3})

    def test_round_trip(self):
        claude_sim.register("add", self.scenario)
        msgs = [{"role": "user", "content": "What is 2 + 3?"}]
        r1 = self.create(messages=msgs, tools=self.TOOLS)
        self.assertEqual(r1.stop_reason, "tool_use")
        call = r1.content[0]
        msgs.append({"role": "assistant", "content": [b.model_dump(exclude_none=True) for b in r1.content]})
        msgs.append({"role": "user", "content": [{"type": "tool_result", "tool_use_id": call.id, "content": "5"}]})
        r2 = self.create(messages=msgs, tools=self.TOOLS)
        self.assertEqual(r2.stop_reason, "end_turn")
        self.assertEqual(r2.content[0].text, "The answer is 5")
        self.assertEqual(len(claude_sim.log), 2)

    def test_parallel_tool_calls(self):
        claude_sim.register("p", lambda req: claude_sim.tool_uses_response([("add", {"a": 1, "b": 1}), ("add", {"a": 2, "b": 2})]))
        r = self.create(tools=self.TOOLS)
        ids = [b.id for b in r.content]
        self.assertEqual(len(set(ids)), 2)


class TestErrors(Base):
    def assertError(self, body, status, etype, contains=""):
        st, js = raw_post(body)
        self.assertEqual(st, status, js)
        self.assertEqual(js["type"], "error")
        self.assertEqual(js["error"]["type"], etype)
        self.assertIn(contains, js["error"]["message"])
        self.assertTrue(js["request_id"].startswith("req_"))
        return js

    def base(self, **kw):
        b = {"model": MODEL, "max_tokens": 100, "messages": HI}
        b.update(kw)
        return b

    def test_missing_max_tokens(self):
        b = self.base()
        del b["max_tokens"]
        self.assertError(b, 400, "invalid_request_error", "max_tokens: Field required")

    def test_missing_model_and_messages(self):
        b = self.base()
        del b["model"]
        self.assertError(b, 400, "invalid_request_error", "model: Field required")
        b = self.base()
        del b["messages"]
        self.assertError(b, 400, "invalid_request_error", "messages: Field required")

    def test_max_tokens_values(self):
        self.assertError(self.base(max_tokens=-1), 400, "invalid_request_error", "greater than or equal to 0")
        self.assertError(self.base(max_tokens=999999), 400, "invalid_request_error", "maximum allowed number of output tokens")

    def test_empty_messages(self):
        self.assertError(self.base(messages=[]), 400, "invalid_request_error", "at least one message")

    def test_first_message_not_user(self):
        self.assertError(self.base(messages=[{"role": "assistant", "content": "Hi"}]), 400, "invalid_request_error", 'first message must use the "user" role')

    def test_not_alternating(self):
        msgs = [{"role": "user", "content": "a"}, {"role": "user", "content": "b"}]
        self.assertError(self.base(messages=msgs), 400, "invalid_request_error", "roles must alternate")
        # through the SDK it raises BadRequestError
        with self.assertRaises(anthropic.BadRequestError):
            self.create(messages=msgs)

    def test_alternation_can_be_relaxed(self):
        claude_sim.config.strict_alternation = False
        msgs = [{"role": "user", "content": "a"}, {"role": "user", "content": "b"}]
        self.assertEqual(self.create(messages=msgs).stop_reason, "end_turn")

    def test_unknown_model(self):
        js = self.assertError(self.base(model="claude-nope-9"), 404, "not_found_error", "model: claude-nope-9")
        with self.assertRaises(anthropic.NotFoundError):
            self.create(model="claude-nope-9")
        self.assertEqual(js["type"], "error")

    def test_tool_result_without_tool_use(self):
        msgs = [
            {"role": "user", "content": "hi"},
            {"role": "assistant", "content": "hello"},
            {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "toolu_missing", "content": "x"}]},
        ]
        self.assertError(self.base(messages=msgs), 400, "invalid_request_error", "unexpected `tool_use_id` found in `tool_result` blocks: toolu_missing")

    def test_tool_use_without_tool_result(self):
        msgs = [
            {"role": "user", "content": "hi"},
            {"role": "assistant", "content": [{"type": "tool_use", "id": "toolu_1", "name": "add", "input": {}}]},
            {"role": "user", "content": "and now?"},
        ]
        self.assertError(self.base(messages=msgs), 400, "invalid_request_error", "`tool_use` ids were found without `tool_result` blocks immediately after: toolu_1")

    def test_bad_tool_definition(self):
        self.assertError(self.base(tools=[{"name": "bad name!", "input_schema": {"type": "object"}}]), 400, "invalid_request_error", "tools.0.custom.name")
        self.assertError(self.base(tools=[{"name": "ok"}]), 400, "invalid_request_error", "input_schema: Field required")

    def test_stream_not_supported(self):
        self.assertError(self.base(stream=True), 400, "invalid_request_error", "streaming is not supported")

    def test_empty_content(self):
        self.assertError(self.base(messages=[{"role": "user", "content": ""}]), 400, "invalid_request_error", "non-empty content")

    def test_error_is_logged(self):
        raw_post(self.base(max_tokens=-1))
        self.assertEqual(claude_sim.log[-1]["status"], 400)
        self.assertFalse(claude_sim.log[-1]["ok"])

    def test_unknown_path(self):
        r = claude_sim.http_client().get("http://sim.local/v1/nothing")
        self.assertEqual(r.status_code, 404)


class TestScenarios(Base):
    def test_first_non_none_wins_then_default(self):
        calls = []
        claude_sim.register("a", lambda req: calls.append("a") or None)
        claude_sim.register("b", lambda req: calls.append("b") or (claude_sim.text_response("from b") if "b" in claude_sim.last_user_text(req) else None))
        claude_sim.register("c", lambda req: calls.append("c") or claude_sim.text_response("from c"))
        self.assertEqual(self.create(messages=[{"role": "user", "content": "b please"}]).content[0].text, "from b")
        self.assertEqual(calls, ["a", "b"])
        self.assertEqual(self.create(messages=[{"role": "user", "content": "other"}]).content[0].text, "from c")
        claude_sim.unregister("c")
        self.assertTrue(self.create().content[0].text.startswith("Simulated reply"))
        self.assertEqual(claude_sim.scenarios(), ["a", "b"])

    def test_register_same_name_replaces(self):
        claude_sim.register("x", lambda req: claude_sim.text_response("one"))
        claude_sim.register("x", lambda req: claude_sim.text_response("two"))
        self.assertEqual(claude_sim.scenarios(), ["x"])
        self.assertEqual(self.create().content[0].text, "two")

    def test_handler_gets_a_copy(self):
        def h(req):
            req["messages"].clear()
            return None

        claude_sim.register("mut", h)
        self.create()
        self.assertEqual(len(claude_sim.log[-1]["request"]["messages"]), 1)

    def test_api_error_from_handler(self):
        def h(req):
            raise claude_sim.ApiError(529, "overloaded_error", "Overloaded")

        claude_sim.register("busy", h)
        client = anthropic.Anthropic(max_retries=0)
        with self.assertRaises(anthropic.APIStatusError) as cm:
            client.messages.create(model=MODEL, max_tokens=10, messages=HI)
        self.assertEqual(cm.exception.status_code, 529)

    def test_crashing_handler_gives_500(self):
        claude_sim.register("boom", lambda req: 1 / 0)
        client = anthropic.Anthropic(max_retries=0)
        with self.assertRaises(anthropic.InternalServerError):
            client.messages.create(model=MODEL, max_tokens=10, messages=HI)

    def test_handler_can_set_usage_and_model(self):
        claude_sim.register("u", lambda req: {**claude_sim.text_response("hi"), "usage": {"cache_read_input_tokens": 7}})
        m = self.create()
        self.assertEqual(m.usage.cache_read_input_tokens, 7)
        self.assertEqual(m.usage.input_tokens, 3)

    def test_citations_in_text_block(self):
        cit = [{"type": "char_location", "cited_text": "abc", "document_index": 0, "document_title": "t", "start_char_index": 0, "end_char_index": 3}]
        claude_sim.register("c", lambda req: claude_sim.text_response("According to the doc, abc.", citations=cit))
        m = self.create()
        self.assertEqual(m.content[0].citations[0].cited_text, "abc")


class TestLog(Base):
    def test_log_listener_and_reset(self):
        seen = []
        claude_sim.add_listener(seen.append)
        try:
            self.create()
            raw_post({"model": MODEL})
        finally:
            claude_sim.remove_listener(seen.append)
        self.assertEqual([e["n"] for e in seen], [1, 2])
        e = claude_sim.log[0]
        self.assertEqual((e["method"], e["path"], e["status"], e["ok"]), ("POST", "/v1/messages", 200, True))
        self.assertEqual(e["request"]["model"], MODEL)
        self.assertEqual(e["response"]["type"], "message")
        json.dumps(claude_sim.log)  # entries are plain JSON data
        claude_sim.reset()
        self.assertEqual(claude_sim.log, [])

    def test_ids_are_deterministic_after_reset(self):
        a = self.create().id
        claude_sim.reset()
        self.assertEqual(self.create().id, a)

    def test_broken_listener_does_not_break_request(self):
        def bad(entry):
            raise RuntimeError("x")

        claude_sim.add_listener(bad)
        try:
            self.assertEqual(self.create().stop_reason, "end_turn")
        finally:
            claude_sim.remove_listener(bad)


async def async_smoke():
    """The async client check. unittest cannot run it in Pyodide (no asyncio.run there), so pyodide_run.mjs awaits it directly."""
    claude_sim.install()
    claude_sim.reset(keep_scenarios=False)
    c = anthropic.AsyncAnthropic()
    m = await c.messages.create(model=MODEL, max_tokens=50, messages=HI)
    text = next(b.text for b in m.content if b.type == "text")
    assert m.stop_reason == "end_turn" and text.startswith("Simulated reply"), m
    assert claude_sim.log[-1]["status"] == 200
    print("async_smoke: ok")


class TestAsync(Base):
    @unittest.skipIf(sys.platform == "emscripten", "asyncio.run is not available in Pyodide; async_smoke() covers it")
    def test_async_client(self):
        asyncio.run(async_smoke())

    def test_explicit_http_client_is_kept(self):
        # a learner who passes their own transport is not overridden
        import httpx2 as httpx

        seen = []

        def handler(request):
            seen.append(request.url.path)
            return httpx.Response(200, json={"id": "msg_x", "type": "message", "role": "assistant", "model": MODEL, "content": [{"type": "text", "text": "mine"}], "stop_reason": "end_turn", "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1}})

        c = anthropic.Anthropic(api_key="k", http_client=httpx.Client(transport=httpx.MockTransport(handler)))
        self.assertEqual(c.messages.create(model=MODEL, max_tokens=5, messages=HI).content[0].text, "mine")
        self.assertEqual(seen, ["/v1/messages"])
        self.assertEqual(claude_sim.log, [])


class ThinkingTests(Base):
    def setUp(self):
        super().setUp()
        claude_sim.config.thinking = True
        self.addCleanup(setattr, claude_sim.config, "thinking", False)

    def test_thinking_block_first_and_counted(self):
        m = self.create(max_tokens=1024)
        self.assertEqual([b.type for b in m.content], ["thinking", "text"])
        self.assertEqual(m.content[0].thinking, "")
        self.assertEqual(m.usage.output_tokens, claude_sim.count_text_tokens(m.content[1].text) + claude_sim.config.thinking_tokens)

    def test_thinking_tokens_count_toward_max_tokens(self):
        m = self.create(max_tokens=20, messages=[{"role": "user", "content": "x" * 400}])
        self.assertEqual(m.stop_reason, "max_tokens")
        self.assertEqual(m.usage.output_tokens, 20)
        self.assertLessEqual(len(m.content[1].text), (20 - claude_sim.config.thinking_tokens) * 4)

    def test_thinking_only_when_budget_is_tiny(self):
        m = self.create(max_tokens=4)
        self.assertEqual([b.type for b in m.content], ["thinking"])
        self.assertEqual(m.stop_reason, "max_tokens")

    def test_thinking_can_be_disabled_on_models_that_allow_it(self):
        m = self.create(model="claude-opus-5", thinking={"type": "disabled"})
        self.assertEqual([b.type for b in m.content], ["text"])


class TestModelRules(Base):
    """400s copied from https://platform.claude.com/docs/en/api/errors (Common validation errors)."""

    def err(self, **kw):
        with self.assertRaises(anthropic.BadRequestError) as cm:
            self.create(**kw)
        return str(cm.exception)

    def test_opus55_rejects_disabled_and_enabled_thinking(self):
        self.assertIn('"thinking.type.disabled" is not supported for this model.', self.err(thinking={"type": "disabled"}))
        self.assertIn('"thinking.type.enabled" is not supported for this model.', self.err(thinking={"type": "enabled", "budget_tokens": 50}))
        self.create(thinking={"type": "adaptive"})

    def test_sonnet55_disabled_points_to_between_tools(self):
        self.assertIn('send "thinking": {"type": "between_tools"}', self.err(model="claude-sonnet-5-5", thinking={"type": "disabled"}))
        m = self.create(model="claude-sonnet-5-5", thinking={"type": "between_tools"})
        self.assertEqual([b.type for b in m.content], ["text"])
        self.assertIn('"thinking.type.between_tools" is not supported', self.err(thinking={"type": "between_tools"}))

    def test_haiku45_rejects_adaptive(self):
        self.assertIn("adaptive thinking is not supported on this model", self.err(model="claude-haiku-4-5", thinking={"type": "adaptive"}))

    def test_forced_tool_choice(self):
        tool = {"name": "t", "input_schema": {"type": "object"}}
        self.assertIn('tool_choice: type "tool" and "any" are not supported for this model.', self.err(tools=[tool], tool_choice={"type": "any"}))
        self.assertIn('tool_choice: type "tool" and "any"', self.err(tools=[tool], tool_choice={"type": "tool", "name": "t"}))
        self.create(tools=[tool], tool_choice={"type": "auto"})
        self.create(model="claude-haiku-5-5", tools=[tool], tool_choice={"type": "any"})
        r = claude_sim.http_client().post("http://sim.local/v1/messages/count_tokens",
                                          json={"model": MODEL, "messages": HI, "tools": [tool], "tool_choice": {"type": "any"}})
        self.assertEqual(r.status_code, 400)

    def test_sampling_params(self):
        # anthropic 2.x has no temperature / top_p / top_k arguments, so send raw JSON
        st, body = raw_post({"model": MODEL, "max_tokens": 50, "messages": HI, "temperature": 0})
        self.assertEqual((st, body["error"]["type"]), (400, "invalid_request_error"))
        self.assertIn("temperature", body["error"]["message"])
        st, _ = raw_post({"model": "claude-sonnet-4-6", "max_tokens": 50, "messages": HI, "temperature": 0.2})
        self.assertEqual(st, 200)
        st, body = raw_post({"model": "claude-sonnet-4-6", "max_tokens": 50, "messages": HI, "temperature": 0.2, "top_p": 0.9})
        self.assertEqual(st, 400)

    def test_prefill(self):
        msgs = HI + [{"role": "assistant", "content": "The answer is"}]
        self.assertIn("This model does not support assistant message prefill.", self.err(messages=msgs))
        self.create(model="claude-haiku-4-5", messages=msgs)

    def test_tool_name_up_to_128_chars(self):
        self.create(tools=[{"name": "t" * 128, "input_schema": {"type": "object"}}])
        self.assertIn("1,128", self.err(tools=[{"name": "t" * 129, "input_schema": {"type": "object"}}]))

    def test_max_tokens_zero_prewarms(self):
        m = self.create(max_tokens=0)
        self.assertEqual((m.content, m.stop_reason, m.usage.output_tokens), ([], "max_tokens", 0))

    def test_usage_has_thinking_tokens_and_speed(self):
        claude_sim.config.thinking = True
        self.addCleanup(setattr, claude_sim.config, "thinking", False)
        m = self.create(max_tokens=200)
        self.assertEqual(m.usage.output_tokens_details.thinking_tokens, claude_sim.config.thinking_tokens)
        self.assertEqual(m.usage.speed, "standard")

    def test_forced_tool_skips_thinking(self):
        claude_sim.config.thinking = True
        self.addCleanup(setattr, claude_sim.config, "thinking", False)
        claude_sim.register("t", lambda r: claude_sim.tool_use_response("t", {}))
        m = self.create(model="claude-opus-5", tools=[{"name": "t", "input_schema": {"type": "object"}}], tool_choice={"type": "tool", "name": "t"})
        self.assertEqual([b.type for b in m.content], ["tool_use"])

    def test_mid_conversation_system_message(self):
        ok = [{"role": "user", "content": "Hi"}, {"role": "system", "content": "Answer in French."}]
        self.create(messages=ok)
        self.create(messages=ok + [{"role": "assistant", "content": "Salut"}, {"role": "user", "content": "Again"}])
        self.assertIn("role 'system' is not supported on this model", self.err(model="claude-sonnet-5", messages=ok))
        st, body = raw_post({"model": MODEL, "max_tokens": 50, "messages": [{"role": "system", "content": "x"}, {"role": "user", "content": "Hi"}]})
        self.assertEqual(st, 400)

    def test_haiku45_output_cap(self):
        st, body = raw_post({"model": "claude-haiku-4-5", "max_tokens": 100000, "messages": HI})
        self.assertEqual(st, 400)
        self.assertIn("64000", body["error"]["message"])
        st, _ = raw_post({"model": MODEL, "max_tokens": 100000, "messages": HI})
        self.assertEqual(st, 200)

if __name__ == "__main__":
    unittest.main(verbosity=2)
