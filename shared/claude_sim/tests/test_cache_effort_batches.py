"""Tests for prompt caching, effort and Message Batches in claude_sim (real anthropic SDK)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

import anthropic  # noqa: E402

import claude_sim  # noqa: E402
from claude_sim import cache  # noqa: E402

MODEL = "claude-opus-5-5"
BIG = "Policy text. " * 400            # 5200 characters = 1300 tokens, over Opus 5.5's 512 minimum
SMALL = "Short system prompt."          # far under the minimum


def raw(method, path, body=None):
    c = claude_sim.http_client()
    r = c.request(method, "http://sim.local" + path, json=body)
    return r.status_code, r.json()


class Base(unittest.TestCase):
    def setUp(self):
        claude_sim.install()
        claude_sim.reset(keep_scenarios=False)
        claude_sim.config.thinking = False
        claude_sim.config.strict_alternation = True
        claude_sim.config.batch_polls = 1
        self.client = anthropic.Anthropic(max_retries=0)

    def ask(self, question, system=None, **kw):
        kw.setdefault("model", MODEL)
        kw.setdefault("max_tokens", 1024)
        if system is not None:
            kw["system"] = system
        return self.client.messages.create(messages=[{"role": "user", "content": question}], **kw)


class CacheTests(Base):
    def sys_cached(self, text=BIG, ttl=None):
        cc = {"type": "ephemeral", **({"ttl": ttl} if ttl else {})}
        return [{"type": "text", "text": text, "cache_control": cc}]

    def test_write_then_read(self):
        a = self.ask("Question one?", system=self.sys_cached())
        b = self.ask("Question two?", system=self.sys_cached())
        self.assertGreater(a.usage.cache_creation_input_tokens, 0)
        self.assertEqual(a.usage.cache_read_input_tokens, 0)
        self.assertEqual(b.usage.cache_creation_input_tokens, 0)
        self.assertEqual(b.usage.cache_read_input_tokens, a.usage.cache_creation_input_tokens)
        self.assertEqual(a.usage.cache_creation.ephemeral_5m_input_tokens, a.usage.cache_creation_input_tokens)

    def test_total_is_sum_of_three_fields(self):
        q = "What is the refund window?"
        a = self.ask(q, system=self.sys_cached())
        total = self.client.messages.count_tokens(model=MODEL, system=self.sys_cached(), messages=[{"role": "user", "content": q}]).input_tokens
        u = a.usage
        self.assertEqual(u.input_tokens + u.cache_creation_input_tokens + u.cache_read_input_tokens, total)
        self.assertLess(u.input_tokens, 20)   # only the question after the breakpoint

    def test_below_minimum_is_not_cached_and_no_error(self):
        a = self.ask("Hi?", system=self.sys_cached(SMALL))
        self.assertEqual((a.usage.cache_creation_input_tokens, a.usage.cache_read_input_tokens), (0, 0))

    def test_haiku_45_minimum_is_4096(self):
        a = self.ask("Hi?", system=self.sys_cached(BIG), model="claude-haiku-4-5")   # 1300 tokens < 4096
        self.assertEqual(a.usage.cache_creation_input_tokens, 0)

    def test_breakpoint_on_changing_block_never_reads(self):
        for i in range(3):
            r = self.client.messages.create(model=MODEL, max_tokens=1024, system=BIG, messages=[
                {"role": "user", "content": [{"type": "text", "text": "Time %d. Question?" % i, "cache_control": {"type": "ephemeral"}}]}])
            self.assertEqual(r.usage.cache_read_input_tokens, 0)
            self.assertGreater(r.usage.cache_creation_input_tokens, 0)

    def test_automatic_caching_grows_with_conversation(self):
        msgs = [{"role": "user", "content": BIG + " First question?"}]
        a = self.client.messages.create(model=MODEL, max_tokens=1024, messages=msgs, cache_control={"type": "ephemeral"})
        msgs += [{"role": "assistant", "content": a.content}, {"role": "user", "content": "Second question?"}]
        b = self.client.messages.create(model=MODEL, max_tokens=1024, messages=msgs, cache_control={"type": "ephemeral"})
        self.assertGreater(a.usage.cache_creation_input_tokens, 0)
        self.assertEqual(b.usage.cache_read_input_tokens, a.usage.cache_creation_input_tokens)
        self.assertGreater(b.usage.cache_creation_input_tokens, 0)   # the new turns are written

    def test_layered_breakpoints(self):
        tools = [{"name": "lookup", "description": "Look up a policy. " * 150, "input_schema": {"type": "object", "properties": {}}, "cache_control": {"type": "ephemeral"}}]
        def req(policy, q):
            return self.client.messages.create(model=MODEL, max_tokens=1024, tools=tools,
                system=[{"type": "text", "text": policy, "cache_control": {"type": "ephemeral"}}],
                messages=[{"role": "user", "content": q}])
        a = req("Customer A policy. " * 200, "q1")
        b = req("Customer B policy. " * 200, "q2")   # tools prefix still read, policy written
        c = req("Customer B policy. " * 200, "q3")   # both read
        self.assertEqual(a.usage.cache_read_input_tokens, 0)
        self.assertGreater(b.usage.cache_read_input_tokens, 0)
        self.assertGreater(b.usage.cache_creation_input_tokens, 0)
        self.assertEqual(c.usage.cache_creation_input_tokens, 0)
        self.assertEqual(c.usage.cache_read_input_tokens, b.usage.cache_read_input_tokens + b.usage.cache_creation_input_tokens)

    def test_changing_tools_invalidates_everything(self):
        def req(desc):
            return self.client.messages.create(model=MODEL, max_tokens=1024,
                tools=[{"name": "t", "description": desc, "input_schema": {"type": "object", "properties": {}}}],
                system=self.sys_cached(), messages=[{"role": "user", "content": "q"}])
        req("one")
        b = req("two")
        self.assertEqual(b.usage.cache_read_input_tokens, 0)

    def test_expiry_after_five_minutes_and_one_hour(self):
        self.ask("a", system=self.sys_cached())
        claude_sim.advance_time(301)
        self.assertEqual(self.ask("b", system=self.sys_cached()).usage.cache_read_input_tokens, 0)
        claude_sim.reset()   # a read of a 5-minute entry would only refresh it, even with ttl 1h (docs), so start clean
        self.ask("c", system=self.sys_cached(ttl="1h"))
        claude_sim.advance_time(1800)
        r = self.ask("d", system=self.sys_cached(ttl="1h"))
        self.assertGreater(r.usage.cache_read_input_tokens, 0)

    def test_read_refreshes_lifetime(self):
        self.ask("a", system=self.sys_cached())
        claude_sim.advance_time(200)
        self.ask("b", system=self.sys_cached())     # read at 200 s restarts the 5 minutes
        claude_sim.advance_time(200)
        self.assertGreater(self.ask("c", system=self.sys_cached()).usage.cache_read_input_tokens, 0)

    def test_five_breakpoints_is_400(self):
        system = [{"type": "text", "text": "Part %d. " % i * 50, "cache_control": {"type": "ephemeral"}} for i in range(5)]
        with self.assertRaises(anthropic.BadRequestError) as cm:
            self.ask("q", system=system)
        self.assertIn("A maximum of 4 blocks with cache_control", str(cm.exception))

    def test_automatic_plus_four_explicit_is_400(self):
        system = [{"type": "text", "text": "Part %d. " % i * 50, "cache_control": {"type": "ephemeral"}} for i in range(4)]
        with self.assertRaises(anthropic.BadRequestError):
            self.ask("q", system=system, cache_control={"type": "ephemeral"})

    def test_one_hour_after_five_minutes_is_400(self):
        system = [{"type": "text", "text": BIG, "cache_control": {"type": "ephemeral"}},
                  {"type": "text", "text": BIG, "cache_control": {"type": "ephemeral", "ttl": "1h"}}]
        with self.assertRaises(anthropic.BadRequestError):
            self.ask("q", system=system)

    def test_reset_clears_the_cache(self):
        self.ask("a", system=self.sys_cached())
        claude_sim.reset()
        self.assertEqual(self.ask("b", system=self.sys_cached()).usage.cache_read_input_tokens, 0)

    def test_lookback_window_of_20_blocks(self):
        # write at block 1 (the system block), then put the breakpoint 25 blocks later: no hit
        blocks = [{"type": "text", "text": "Line %d of the notes." % i} for i in range(25)]
        self.ask("x", system=self.sys_cached())
        sysblocks = [{"type": "text", "text": BIG}] + blocks[:-1] + [dict(blocks[-1], cache_control={"type": "ephemeral"})]
        r = self.ask("y", system=sysblocks)
        self.assertEqual(r.usage.cache_read_input_tokens, 0)
        sysblocks2 = [{"type": "text", "text": BIG}] + blocks[:5] + [dict(blocks[5], cache_control={"type": "ephemeral"})]
        claude_sim.reset()
        self.ask("x", system=self.sys_cached())
        r2 = self.ask("y", system=sysblocks2)
        self.assertGreater(r2.usage.cache_read_input_tokens, 0)

    def test_max_tokens_zero_prewarms(self):
        self.client.messages.create(model=MODEL, max_tokens=0, system=self.sys_cached(), messages=[{"role": "user", "content": "warmup"}])
        self.assertGreater(self.ask("real question", system=self.sys_cached()).usage.cache_read_input_tokens, 0)


class EffortTests(Base):
    def setUp(self):
        super().setUp()
        claude_sim.config.thinking = True

    def think(self, r):
        return r.usage.output_tokens_details.thinking_tokens

    def test_default_is_medium_on_opus_55(self):
        base = self.think(self.ask("Hi"))
        self.assertEqual(base, self.think(self.ask("Hi", output_config={"effort": "medium"})))
        self.assertLess(self.think(self.ask("Hi", output_config={"effort": "low"})), base)
        self.assertGreater(self.think(self.ask("Hi", output_config={"effort": "high"})), base)
        self.assertGreater(self.think(self.ask("Hi", output_config={"effort": "max"})), self.think(self.ask("Hi", output_config={"effort": "xhigh"})))

    def test_effort_of(self):
        self.assertEqual(claude_sim.effort_of({"model": MODEL}), "medium")
        self.assertEqual(claude_sim.effort_of({"model": "claude-sonnet-5-5"}), "high")

    def test_bad_level_is_400(self):
        s, b = raw("POST", "/v1/messages", {"model": MODEL, "max_tokens": 10, "messages": [{"role": "user", "content": "hi"}], "output_config": {"effort": "ultra"}})
        self.assertEqual((s, b["error"]["type"]), (400, "invalid_request_error"))

    def test_xhigh_not_on_sonnet_46_and_no_effort_on_haiku_45(self):
        s, b = raw("POST", "/v1/messages", {"model": "claude-sonnet-4-6", "max_tokens": 10, "messages": [{"role": "user", "content": "hi"}], "output_config": {"effort": "xhigh"}})
        self.assertEqual(s, 400)
        s, b = raw("POST", "/v1/messages", {"model": "claude-haiku-4-5", "max_tokens": 10, "messages": [{"role": "user", "content": "hi"}], "output_config": {"effort": "low"}})
        self.assertEqual(s, 400)

    def test_haiku55_disabled_thinking_at_max_is_400(self):
        s, _ = raw("POST", "/v1/messages", {"model": "claude-haiku-5-5", "max_tokens": 10, "messages": [{"role": "user", "content": "hi"}], "thinking": {"type": "disabled"}, "output_config": {"effort": "max"}})
        self.assertEqual(s, 400)
        s, _ = raw("POST", "/v1/messages", {"model": "claude-haiku-5-5", "max_tokens": 10, "messages": [{"role": "user", "content": "hi"}], "thinking": {"type": "disabled"}, "output_config": {"effort": "high"}})
        self.assertEqual(s, 200)


class BatchTests(Base):
    def params(self, q, **kw):
        return {"model": MODEL, "max_tokens": 1024, "messages": [{"role": "user", "content": q}], **kw}

    def test_full_flow(self):
        reqs = [{"custom_id": "q-%d" % i, "params": self.params("Question %d?" % i)} for i in range(4)]
        reqs.append({"custom_id": "bad-1", "params": {"model": MODEL, "max_tokens": 1024, "messages": []}})
        batch = self.client.messages.batches.create(requests=reqs)
        self.assertEqual(batch.processing_status, "in_progress")
        self.assertEqual(batch.request_counts.processing, 5)
        with self.assertRaises(anthropic.AnthropicError):
            list(self.client.messages.batches.results(batch.id))   # results() retrieves first: still in progress
        b2 = self.client.messages.batches.retrieve(batch.id)
        self.assertEqual(b2.processing_status, "ended")
        self.assertEqual((b2.request_counts.succeeded, b2.request_counts.errored), (4, 1))
        results = list(self.client.messages.batches.results(batch.id))
        ids = [r.custom_id for r in results]
        self.assertEqual(sorted(ids), sorted(r["custom_id"] for r in reqs))
        self.assertNotEqual(ids, [r["custom_id"] for r in reqs])   # not in request order
        by = {r.custom_id: r.result for r in results}
        self.assertEqual(by["bad-1"].type, "errored")
        self.assertEqual(by["bad-1"].error.error.type, "invalid_request_error")
        self.assertEqual(by["q-0"].type, "succeeded")
        self.assertEqual(by["q-0"].message.usage.service_tier, "batch")

    def test_custom_id_rules(self):
        with self.assertRaises(anthropic.BadRequestError):
            self.client.messages.batches.create(requests=[{"custom_id": "has space", "params": self.params("x")}])
        with self.assertRaises(anthropic.BadRequestError):
            self.client.messages.batches.create(requests=[{"custom_id": "a", "params": self.params("x")}, {"custom_id": "a", "params": self.params("y")}])

    def test_stream_in_batch_is_errored_result(self):
        b = self.client.messages.batches.create(requests=[{"custom_id": "s", "params": self.params("x", stream=True)}])
        self.client.messages.batches.retrieve(b.id)
        self.client.messages.batches.retrieve(b.id)
        (r,) = list(self.client.messages.batches.results(b.id))
        self.assertEqual(r.result.type, "errored")

    def test_cancel(self):
        b = self.client.messages.batches.create(requests=[{"custom_id": "c", "params": self.params("x")}])
        c = self.client.messages.batches.cancel(b.id)
        self.assertEqual(c.processing_status, "canceling")
        self.client.messages.batches.retrieve(b.id)
        e = self.client.messages.batches.retrieve(b.id)
        self.assertEqual(e.request_counts.canceled, 1)

    def test_log_has_one_entry_per_http_call(self):
        b = self.client.messages.batches.create(requests=[{"custom_id": "c", "params": self.params("x")}])
        self.client.messages.batches.retrieve(b.id)
        self.client.messages.batches.retrieve(b.id)
        list(self.client.messages.batches.results(b.id))
        paths = [(e["method"], e["path"]) for e in claude_sim.log]
        self.assertEqual(paths[0], ("POST", "/v1/messages/batches"))
        self.assertEqual(paths[-1], ("GET", "/v1/messages/batches/%s/results" % b.id))
        self.assertIsInstance(claude_sim.log[-1]["response"], list)


if __name__ == "__main__":
    unittest.main(verbosity=2)
