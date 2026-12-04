"""The Langfuse client shared by the backend.

Code that traces calls `tracing.langfuse()` and uses the Langfuse SDK directly
(start_as_current_observation with the agent, chain, generation, tool and
guardrail types). This module only builds that one client, because two
settings must apply to every trace:

- without Langfuse keys, tracing is off and every observation is a no-op;
- message content is sent in clear text to debug the product: use test data
  only. LANGFUSE_CAPTURE_CONTENT=false masks inputs, outputs and metadata
  (error messages are never masked).
"""

import hashlib
import os
from collections import OrderedDict
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from langfuse import Langfuse
from opentelemetry import trace as otel_trace
from opentelemetry.sdk.trace.id_generator import RandomIdGenerator

MASKED = "[masked]"
# Name of the trace of one chat turn: the agent and its speech calls.
TURN_TRACE_NAME = "Helvox chat"


def is_enabled() -> bool:
    return bool(os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY"))


def captures_content() -> bool:
    return os.getenv("LANGFUSE_CAPTURE_CONTENT", "").strip().lower() != "false"


def _mask(*, data: Any, **_: Any) -> Any:
    return data if captures_content() else MASKED


# One chat turn (a question and its answer) is one trace, made of separate HTTP
# requests: the speech-to-text of the question, the chat request, the text-to-speech
# of each piece of the answer. The web app sends the same random turn id with each of
# them, and the ids of the trace and of its two fixed spans derive from it, so every
# request knows where its spans go:
#
#     Helvox (agent): the root, made by the chat request
#     ├── Skilder · session setup, Step 1, Step 2…
#     └── ElevenLabs (span): parent of every speech call of the turn
#         ├── ElevenLabs STT (generation)
#         └── ElevenLabs TTS (generation), one per piece of speech
#
# Langfuse does not merge spans sent twice with one id, so the "ElevenLabs" span is sent
# once, by the first speech call of the turn (its timing is that call's): the later
# calls only point at its id.


@dataclass
class _Pinned:
    trace_id: int | None = None
    span_id: int | None = None


_pinned: ContextVar[_Pinned | None] = ContextVar("pinned_ids", default=None)


class _TurnIdGenerator(RandomIdGenerator):
    """Random ids, except for the next span started inside `_pin`."""

    def generate_trace_id(self) -> int:
        pinned = _pinned.get()
        if pinned and pinned.trace_id:
            trace_id, pinned.trace_id = pinned.trace_id, None
            return trace_id
        return super().generate_trace_id()

    def generate_span_id(self) -> int:
        pinned = _pinned.get()
        if pinned and pinned.span_id:
            span_id, pinned.span_id = pinned.span_id, None
            return span_id
        return super().generate_span_id()


@contextmanager
def _pin(trace_id: int | None = None, span_id: int | None = None) -> Iterator[None]:
    """The next span started in the block gets these ids (the trace id only if it is a root)."""
    token = _pinned.set(_Pinned(trace_id, span_id))
    try:
        yield
    finally:
        _pinned.reset(token)


@dataclass(frozen=True)
class _TurnIds:
    trace_id: int
    agent_span_id: int
    speech_span_id: int


def _turn_ids(turn_id: str) -> _TurnIds:
    digest = hashlib.sha256(f"helvox-turn:{turn_id}".encode()).digest()
    return _TurnIds(
        trace_id=int.from_bytes(digest[:16]),
        agent_span_id=int.from_bytes(digest[16:24]),
        speech_span_id=int.from_bytes(digest[24:32]),
    )


@lru_cache(maxsize=1)
def langfuse() -> Langfuse:
    # Built on first use, after .env is loaded. Reads the keys and LANGFUSE_BASE_URL.
    return Langfuse(mask=_mask, tracing_enabled=is_enabled(), id_generator=_TurnIdGenerator())


@contextmanager
def turn_root(turn_id: str | None) -> Iterator[None]:
    """The agent observation started in the block becomes the root of the turn's trace
    (of a trace of its own without a turn id), even if a span is current around it."""
    with otel_trace.use_span(otel_trace.INVALID_SPAN):
        if not turn_id:
            yield
            return
        ids = _turn_ids(turn_id)
        with _pin(ids.trace_id, ids.agent_span_id):
            yield


# Turns whose "ElevenLabs" span was already sent by this process, most recent last.
_speech_spans_sent: OrderedDict[str, None] = OrderedDict()
MAX_REMEMBERED_TURNS = 2000


def _parent(trace_id: int, span_id: int) -> otel_trace.NonRecordingSpan:
    """A span made by another request, as the parent of spans started under it."""
    return otel_trace.NonRecordingSpan(
        otel_trace.SpanContext(
            trace_id=trace_id,
            span_id=span_id,
            is_remote=True,
            trace_flags=otel_trace.TraceFlags(otel_trace.TraceFlags.SAMPLED),
        )
    )


@contextmanager
def turn_speech(turn_id: str | None, provider: str) -> Iterator[None]:
    """Observations started in the block go under the turn's speech span (see above).
    Without a turn id they start a trace of their own."""
    if not turn_id:
        yield
        return
    ids = _turn_ids(turn_id)
    if turn_id in _speech_spans_sent:
        with otel_trace.use_span(_parent(ids.trace_id, ids.speech_span_id)):
            yield
        return
    # No await between the check and this line: concurrent calls of one turn cannot both send it.
    _speech_spans_sent[turn_id] = None
    if len(_speech_spans_sent) > MAX_REMEMBERED_TURNS:
        _speech_spans_sent.popitem(last=False)
    with (
        otel_trace.use_span(_parent(ids.trace_id, ids.agent_span_id)),
        _pin(span_id=ids.speech_span_id),
        langfuse().start_as_current_observation(
            name=provider, as_type="span", metadata={"provider": provider}
        ),
    ):
        yield


def shutdown() -> None:
    """Send the pending traces before the process exits."""
    if langfuse.cache_info().currsize:
        langfuse().shutdown()
