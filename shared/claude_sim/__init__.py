"""claude_sim: a local stand-in for the Claude Messages API.

Learners write normal code with the real `anthropic` SDK:

    import anthropic
    client = anthropic.Anthropic()
    msg = client.messages.create(model="claude-opus-5-5", max_tokens=100, messages=[{"role": "user", "content": "Hi"}])

Call claude_sim.install() once and that code talks to this simulator instead of the network.
Outside the browser (with a real key) the same code talks to the real API, because install() is not called there.
"""
import asyncio
import json
import time

try:  # anthropic 2.x uses httpx2, 1.x uses httpx
    import httpx2 as _httpx
except ImportError:  # pragma: no cover
    import httpx as _httpx

from . import batches, cache, core  # noqa: F401  (cache and batches are public too)
from .cache import advance_time  # noqa: F401
from .core import (  # noqa: F401  (public API)
    ApiError,
    effort_of,
    add_listener,
    config,
    count_input_tokens,
    count_output_tokens,
    count_text_tokens,
    default_handler,
    has_tool_result,
    last_user_text,
    log,
    register,
    remove_listener,
    reset,
    scenarios,
    text_response,
    tool_names,
    tool_results,
    tool_use_response,
    tool_uses_response,
    unregister,
)
from .validate import MODELS  # noqa: F401

__version__ = "1.0.0"
DEFAULT_API_KEY = "sk-ant-sim-0000000000000000"


def _respond(request):
    status, body = core.handle(request.method, request.url.raw_path.decode() if hasattr(request.url, "raw_path") else request.url.path, request.content)
    if isinstance(body, batches.JsonlBody):  # batch results: a .jsonl file, one result per line
        return _httpx.Response(
            status,
            content="".join(json.dumps(x) + "\n" for x in body).encode(),
            headers={"request-id": core._new_id("req", 24), "content-type": "application/binary"},
        )
    return _httpx.Response(
        status,
        json=body,
        headers={"request-id": body.get("request_id") or core._new_id("req", 24), "content-type": "application/json"},
    )


def _sync_handler(request):
    if core.config.latency_ms:
        time.sleep(core.config.latency_ms / 1000)
    return _respond(request)


async def _async_handler(request):
    if core.config.latency_ms:
        await asyncio.sleep(core.config.latency_ms / 1000)
    return _respond(request)


def http_client():
    """An httpx client whose transport is the simulator. Pass it as http_client= to anthropic.Anthropic()."""
    return _httpx.Client(transport=_httpx.MockTransport(_sync_handler))


def async_http_client():
    """Same as http_client() for anthropic.AsyncAnthropic()."""
    return _httpx.AsyncClient(transport=_httpx.MockTransport(_async_handler))


_installed = False


def install():
    """Make anthropic.Anthropic() and anthropic.AsyncAnthropic() use the simulator when the code gives no http_client.
    Safe to call more than once."""
    global _installed
    if _installed:
        return
    import functools

    import anthropic

    def patch(cls, make):
        orig = cls.__init__

        @functools.wraps(orig)
        def __init__(self, *args, **kwargs):
            if kwargs.get("http_client") is None and not args:
                kwargs["http_client"] = make()
                if kwargs.get("api_key") is None and kwargs.get("auth_token") is None:
                    kwargs["api_key"] = DEFAULT_API_KEY
            return orig(self, *args, **kwargs)

        cls.__init__ = __init__

    patch(anthropic.Anthropic, http_client)
    patch(anthropic.AsyncAnthropic, async_http_client)
    _installed = True


def make_client(**kwargs):
    """anthropic.Anthropic wired to the simulator (does not need install())."""
    import anthropic

    kwargs.setdefault("api_key", DEFAULT_API_KEY)
    kwargs.setdefault("http_client", http_client())
    return anthropic.Anthropic(**kwargs)


def make_async_client(**kwargs):
    import anthropic

    kwargs.setdefault("api_key", DEFAULT_API_KEY)
    kwargs.setdefault("http_client", async_http_client())
    return anthropic.AsyncAnthropic(**kwargs)


_lazy = {}


def __getattr__(name):
    """`from claude_sim import client` gives a ready client (created on first use)."""
    if name == "client":
        return _lazy.setdefault("client", make_client())
    if name == "async_client":
        return _lazy.setdefault("async_client", make_async_client())
    raise AttributeError(name)


def log_json(indent=2):
    """The request log as JSON text (for printing in a terminal)."""
    return json.dumps(core.log, indent=indent)
