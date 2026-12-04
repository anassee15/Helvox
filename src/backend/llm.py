"""Apertus client (OpenAI-compatible API).

The provider is set through env variables, so switching between hosts
(Infomaniak, Public AI, self-hosted) needs no code change.
"""

import logging
import os
import time
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import asdict, dataclass

from openai import OpenAI
from openai.types.chat import ChatCompletionMessage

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


def model_name() -> str:
    return os.getenv("LLM_MODEL") or DEFAULT_MODEL


def _client() -> OpenAI:
    key = api_key()
    if not key:
        raise LLMUnavailable("LLM_API_KEY is missing in .env")
    return OpenAI(
        base_url=os.getenv("LLM_BASE_URL") or DEFAULT_BASE_URL,
        api_key=key,
        timeout=TIMEOUT_S,
        max_retries=1,
    )


def complete(
    system_prompt: str,
    messages: list[Message],
    name: str = "Apertus",
    temperature: float = 0.2,
    max_tokens: int = 800,
) -> str:
    """One answer without tools."""
    prompt = [{"role": "system", "content": system_prompt}, *(m.model_dump() for m in messages)]
    message = _create(name, prompt, {"temperature": temperature, "max_tokens": max_tokens})
    if not message.content:
        raise LLMUnavailable("empty answer from the model")
    return message.content.strip()


def tool_step(
    prompt: list[dict], tools: list[dict], name: str = "Apertus", temperature: float = 0
) -> ChatCompletionMessage:
    """One step of the tool loop: the model either calls tools or answers.

    Measured on Infomaniak: tool calls are only parsed with stream=False and
    tool_choice="auto" ("required" and named choices return broken calls).
    """
    parameters = {"temperature": temperature, "max_tokens": 800, "tool_choice": "auto"}
    return _create(name, prompt, parameters, tools=tools)


def _create(name: str, prompt: list[dict], parameters: dict, tools: list[dict] | None = None):
    """One chat completion, traced as a Langfuse generation with tokens and cost."""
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
