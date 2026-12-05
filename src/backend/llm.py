"""Apertus client (OpenAI-compatible API).

The provider is set through env variables, so switching between hosts
(Infomaniak, Public AI, self-hosted) needs no code change.
"""

import logging
import os
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime

from openai import AsyncOpenAI, OpenAI

from backend import pricing, tracing
from backend.schemas import Message

DEFAULT_BASE_URL = "https://api.infomaniak.com/2/ai/114581/openai/v1"
DEFAULT_MODEL = "swiss-ai/Apertus-v1.5-70B"
TIMEOUT_S = 30.0

logger = logging.getLogger("uvicorn.error")


@dataclass
class TokenUsage:
    """Tokens and cost of the LLM calls of one request."""

    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0

    def as_dict(self) -> dict:
        return {
            **asdict(self),
            "total_tokens": self.input_tokens + self.output_tokens,
            "cost_usd": round(self.cost_usd, 5),
        }


_request_usage: ContextVar[TokenUsage | None] = ContextVar("request_usage", default=None)


@contextmanager
def track_usage() -> Iterator[TokenUsage]:
    """Add up the tokens of every LLM call made inside the block, threads included."""
    usage = TokenUsage()
    token = _request_usage.set(usage)
    try:
        yield usage
    finally:
        _request_usage.reset(token)


class LLMUnavailable(Exception):
    """The LLM is not configured or did not return a usable answer."""


def api_key() -> str | None:
    return os.getenv("LLM_API_KEY") or None


def default_model() -> str:
    return os.getenv("LLM_MODEL") or DEFAULT_MODEL


def available_models() -> list[str]:
    """Models the web app may choose from: the default one, then LLM_MODELS (comma-separated)."""
    extra = (m.strip() for m in os.getenv("LLM_MODELS", "").split(","))
    return list(dict.fromkeys([default_model(), *filter(None, extra)]))


# Model chosen in the web app for the current request (None: the default one).
_request_model: ContextVar[str | None] = ContextVar("request_model", default=None)


@contextmanager
def use_model(model: str | None) -> Iterator[None]:
    """Use this model for every LLM call made inside the block, tasks and threads included."""
    token = _request_model.set(model)
    try:
        yield
    finally:
        _request_model.reset(token)


def model_name() -> str:
    return _request_model.get() or default_model()


def _client_options() -> dict:
    key = api_key()
    if not key:
        raise LLMUnavailable("LLM_API_KEY is missing in .env")
    return {
        "base_url": os.getenv("LLM_BASE_URL") or DEFAULT_BASE_URL,
        "api_key": key,
        "timeout": TIMEOUT_S,  # per read when streaming: the time between two chunks
        "max_retries": 1,
    }


def _client() -> OpenAI:
    return OpenAI(**_client_options())


def complete(
    system_prompt: str,
    messages: list[Message],
    name: str = "Apertus",
    temperature: float = 0.2,
    max_tokens: int = 1200,
) -> str:
    """One answer without tools."""
    prompt = [{"role": "system", "content": system_prompt}, *(m.model_dump() for m in messages)]
    message = _create(name, prompt, {"temperature": temperature, "max_tokens": max_tokens})
    if not message.content:
        raise LLMUnavailable("empty answer from the model")
    return message.content.strip()


@dataclass
class StreamedMessage:
    content: str
    # (id, name, JSON arguments), from native tool-call deltas.
    tool_calls: list[tuple[str, str, str]] = field(default_factory=list)


async def stream(
    prompt: list[dict],
    tools: list[dict] | None = None,
    name: str = "Apertus",
    temperature: float = 0,
    max_tokens: int = 1200,
    on_text: Callable[[str], None] | None = None,
) -> StreamedMessage:
    """One completion streamed token by token: on_text gets each piece of text.

    Measured on Infomaniak: with stream=True the provider does not parse tool
    calls, Apertus' raw `<|tools_prefix|>[{"tool_name": {args}}]` comes as text
    (the same tokens as without streaming), so the caller parses it. Native
    tool-call deltas are still collected in case the provider starts parsing them.
    tool_choice is "auto": "required" and named choices return broken calls.
    """
    model = model_name()
    parameters = {"temperature": temperature, "max_tokens": max_tokens}
    extra = {"tools": tools, "tool_choice": "auto"} if tools else {}
    async with AsyncOpenAI(**_client_options()) as client:
        with tracing.langfuse().start_as_current_observation(
            name=name,
            as_type="generation",
            model=model,
            model_parameters={**parameters, "stream": True},
            # Same shape as the OpenAI request: Langfuse shows the chat and the tool definitions.
            input={"messages": prompt, **({"tools": tools} if tools else {})},
            metadata={"provider": client.base_url.host},
        ) as generation:
            started = time.perf_counter()
            text: list[str] = []
            calls: dict[int, dict] = {}
            usage = None
            try:
                response = await client.chat.completions.create(
                    model=model, messages=prompt, stream=True,
                    stream_options={"include_usage": True}, **parameters, **extra,
                )
                async for chunk in response:
                    usage = chunk.usage or usage
                    if not chunk.choices:
                        continue
                    delta = chunk.choices[0].delta
                    if delta.content:
                        if not text:  # time to first token, shown by Langfuse
                            generation.update(completion_start_time=datetime.now(UTC))
                        text.append(delta.content)
                        if on_text:
                            on_text(delta.content)
                    for call in delta.tool_calls or []:
                        entry = calls.setdefault(call.index, {"id": "", "name": "", "arguments": ""})
                        entry["id"] = call.id or entry["id"]
                        if call.function:
                            entry["name"] += call.function.name or ""
                            entry["arguments"] += call.function.arguments or ""
            except Exception as e:  # network, auth, timeout: the API must keep answering
                generation.update(level="ERROR", status_message=f"{type(e).__name__}: {e}")
                raise LLMUnavailable(f"{type(e).__name__}: {e}") from e
            message = StreamedMessage(
                content="".join(text),
                tool_calls=[
                    (c["id"] or f"call-{i}", c["name"], c["arguments"] or "{}")
                    for i, c in sorted(calls.items())
                ],
            )
            _log_usage(name, model, usage, time.perf_counter() - started)
            generation.update(
                output={"content": message.content, "tool_calls": message.tool_calls or None},
                **_usage(model, usage),
            )
    return message


def _create(name: str, prompt: list[dict], parameters: dict, tools: list[dict] | None = None):
    """One chat completion (not streamed), traced as a Langfuse generation with tokens and cost."""
    client = _client()
    model = model_name()
    extra = {"tools": tools} if tools else {}
    with tracing.langfuse().start_as_current_observation(
        name=name,
        as_type="generation",
        model=model,
        model_parameters=parameters,
        # Same shape as the OpenAI request: Langfuse shows the chat and the tool definitions.
        input={"messages": prompt, **extra},
        metadata={"provider": client.base_url.host},
    ) as generation:
        started = time.perf_counter()
        try:
            response = client.chat.completions.create(
                model=model, messages=prompt, stream=False, **parameters, **extra
            )
        except Exception as e:  # network, auth, timeout: the API must keep answering
            generation.update(level="ERROR", status_message=f"{type(e).__name__}: {e}")
            raise LLMUnavailable(f"{type(e).__name__}: {e}") from e
        message = response.choices[0].message if response.choices else None
        _log_usage(name, model, response.usage, time.perf_counter() - started)
        generation.update(
            output=message.model_dump(exclude_none=True) if message else None,
            **_usage(model, response.usage),
        )
        if message is None:
            generation.update(level="ERROR", status_message="empty answer")
            raise LLMUnavailable("empty answer from the model")
    return message


def _log_usage(name: str, model: str, usage, seconds: float) -> None:
    """Log the tokens of one call and add them to the request's total."""
    if not usage:
        logger.info("%s: no token usage returned (%.1fs)", name, seconds)
        return
    cost = (pricing.cost_details(model, usage.prompt_tokens, usage.completion_tokens) or {}).get("total", 0.0)
    logger.info(
        "%s: %d input + %d output = %d tokens, %.4f USD, %.1fs",
        name, usage.prompt_tokens, usage.completion_tokens, usage.total_tokens, cost, seconds,
    )
    total = _request_usage.get()
    if total is not None:
        total.calls += 1
        total.input_tokens += usage.prompt_tokens
        total.output_tokens += usage.completion_tokens
        total.cost_usd += cost


def _usage(model: str, usage) -> dict:
    """Token counts and cost in USD for the Langfuse generation."""
    if not usage:
        return {}
    return {
        "usage_details": {
            "input": usage.prompt_tokens,  # cached tokens included, billed as input
            "output": usage.completion_tokens,
            "total": usage.total_tokens,
        },
        "cost_details": pricing.cost_details(model, usage.prompt_tokens, usage.completion_tokens),
    }
