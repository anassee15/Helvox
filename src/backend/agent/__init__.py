"""Helvox agent: Apertus tool-use loop over the tools of our Skilder skills.

Without Skilder (not configured or unreachable) the agent answers in a single
LLM turn without tools, so the demo keeps working.

Each request is one Langfuse trace that mirrors what the system does:

    Helvox (agent)
    ├── Skilder · session setup (chain): init_skilder, learn role, learn skills (tools)
    ├── Step 1 · swisstopo_geocode (chain)
    │   ├── Apertus (generation): prompt, tool definitions, tokens, cost
    │   └── swisstopo_geocode (tool): arguments and result, via Skilder
    ├── Step 2 · …  (+ guardrail when a tool call is recovered from text or retried)
    └── Step N · answer (chain): Apertus (generation), Answer check (guardrail)
"""

import asyncio
import json
import logging
import re
from pathlib import Path

from langfuse import propagate_attributes

from backend import llm, skilder, tracing
from backend.schemas import ChatResponse, Message, ToolCall

logger = logging.getLogger("uvicorn.error")

PROMPTS = Path(__file__).parent
BASE_PROMPT = (PROMPTS / "prompt.md").read_text(encoding="utf-8")
# prompt_tools.md keeps two French sentences as measured: without them Apertus
# often writes a fake tool result in text instead of calling the tool.
PROMPT_WITH_TOOLS = BASE_PROMPT + (PROMPTS / "prompt_tools.md").read_text(encoding="utf-8")
PROMPT_NO_TOOLS = BASE_PROMPT + (PROMPTS / "prompt_no_tools.md").read_text(encoding="utf-8")
PROMPT_TASK_SUMMARY = (PROMPTS / "prompt_task_summary.md").read_text(encoding="utf-8")

# The task summary is written from the user's latest requests only (the answers are long).
SUMMARY_TURNS = 6
SUMMARY_TURN_CHARS = 500
SUMMARY_MAX_CHARS = 400
# Amounts, incomes, house and parcel numbers are hidden from the summary writer,
# so it cannot copy them: "100 000 CHF", "900'000", "12" all become "…".
NUMBER = re.compile(r"\d(?:[\d'’., \u00a0\u202f]*\d)?")

# A parcel question takes about 4 tool steps (geocode, parcel, zone, RPGA article).
MAX_STEPS = 10
# Apertus' raw tool syntax: if it shows up in the answer, the provider did not parse a call.
TOOLS_PREFIX = "<|tools_prefix|>"
LEAKED_TOOL_SYNTAX = (TOOLS_PREFIX, "<tool_call>")
# Sometimes the provider cuts the text right after the prefix: the call is lost, so ask again.
LEAK_RETRIES = 2
RETRY_TEMPERATURE = 0.5


async def answer(messages: list[Message], conversation_id: str | None = None) -> ChatResponse:
    langfuse = tracing.langfuse()
    with langfuse.start_as_current_observation(
        name="Helvox",
        as_type="agent",
        input=[m.model_dump() for m in messages],
        metadata={"model": llm.model_name()},
    ) as root, propagate_attributes(
        trace_name="Helvox chat",
        session_id=conversation_id,  # groups the turns of one conversation in Langfuse Sessions
        tags=["skilder" if skilder.is_configured() else "no-tools"],
    ):
        with llm.track_usage() as usage:
            try:
                response = await _answer(messages)
            except llm.LLMUnavailable as e:
                _log_total(usage, failed=True)
                root.update(level="ERROR", status_message=str(e), metadata={"usage": usage.as_dict()})
                raise
        _log_total(usage)
        root.update(
            output=response.reply,
            metadata={
                "mode": "tools" if response.tool_calls else "no-tools",
                "tool_calls": [c.name for c in response.tool_calls],
                "usage": usage.as_dict(),
            },
        )
    return response


def _log_total(usage: llm.TokenUsage, failed: bool = False) -> None:
    logger.info(
        "request%s: %d LLM calls, %d input + %d output = %d tokens, %.4f USD",
        " (failed)" if failed else "", usage.calls, usage.input_tokens, usage.output_tokens,
        usage.input_tokens + usage.output_tokens, usage.cost_usd,
    )


async def _answer(messages: list[Message]) -> ChatResponse:
    langfuse = tracing.langfuse()
    skilder_error = None
    if skilder.is_configured():
        # Written while the Skilder session opens; init_skilder awaits it.
        summary = asyncio.create_task(_task_summary(messages))
        try:
            async with skilder.connect(summary) as toolbox:
                with propagate_attributes(skills_available=[{"name": s} for s in toolbox.skills]):
                    return await _tool_loop(messages, toolbox)
        except skilder.SkilderUnavailable as e:
            logger.warning("Skilder unavailable, answering without tools: %s", e)
            skilder_error = str(e)
        finally:
            summary.cancel()  # no-op once done; stops it if Skilder failed first

    with langfuse.start_as_current_observation(
        name="Fallback · answer without tools" if skilder_error else "Answer without tools",
        as_type="chain",
        **({"level": "WARNING", "status_message": f"Skilder unavailable: {skilder_error}"}
           if skilder_error else {}),
    ) as span:
        reply = await asyncio.to_thread(llm.complete, PROMPT_NO_TOOLS, messages)
        span.update(output=reply)
    return ChatResponse(reply=reply, mode="llm")


async def _task_summary(messages: list[Message]) -> str:
    """One sentence on what the user is asking now, for init_skilder.

    Skilder wants an agent-authored sentence, never the user's verbatim message,
    and it must not carry personal data (CLAUDE.md: incomes and addresses go only
    to Public AI and the official APIs). Falls back to the fixed TASK_SUMMARY.
    """
    requests = [NUMBER.sub("…", m.content.strip()) for m in messages if m.role == "user"]
    requests = requests[-SUMMARY_TURNS:]
    listing = "\n".join(f"{i}. {text[:SUMMARY_TURN_CHARS]}" for i, text in enumerate(requests, 1))
    try:
        text = await asyncio.to_thread(
            llm.complete, PROMPT_TASK_SUMMARY,
            [Message(role="user", content=f"User requests, oldest first:\n{listing}")],
            "Apertus · task summary", temperature=0, max_tokens=80,
        )
    except llm.LLMUnavailable as e:
        logger.warning("task summary unavailable, using the fixed one: %s", e)
        return skilder.TASK_SUMMARY
    summary = " ".join(text.split()).strip('"“”«» ')
    problem = (
        "empty" if not summary
        else "too long" if len(summary) > SUMMARY_MAX_CHARS
        else "contains a number" if re.search(r"\d", summary)
        else "copies the user's message"
        if any(len(r) >= 20 and r.lower() in summary.lower() for r in requests)
        else None
    )
    if problem:
        logger.warning("task summary rejected (%s), using the fixed one: %r", problem, summary)
        return skilder.TASK_SUMMARY
    return summary


async def _tool_loop(messages: list[Message], toolbox: skilder.Toolbox) -> ChatResponse:
    langfuse = tracing.langfuse()
    prompt: list[dict] = [
        {"role": "system", "content": PROMPT_WITH_TOOLS + "\n" + toolbox.instructions},
        *(m.model_dump() for m in messages),
    ]
    known_tools = {t["function"]["name"] for t in toolbox.openai_tools}
    trace: list[ToolCall] = []
    for step in range(1, MAX_STEPS + 1):
        with langfuse.start_as_current_observation(name=f"Step {step}", as_type="chain") as span:
            calls, text = await _next_step(prompt, toolbox, step)
            if not calls:
                span.update(name=f"Step {step} · answer")
                reply = _final_text(text)
                span.update(output=reply)
                return ChatResponse(reply=reply, mode="llm", tool_calls=trace)

            span.update(name=f"Step {step} · " + ", ".join(name for _, name, _ in calls))
            prompt.append({
                "role": "assistant",
                "content": text or None,
                "tool_calls": [
                    {"id": id_, "type": "function", "function": {"name": name, "arguments": args}}
                    for id_, name, args in calls
                ],
            })
            for call_id, name, raw_args in calls:
                result = await _run_tool(toolbox, known_tools, name, raw_args)
                logger.info("tool %s(%s) -> %s", name, raw_args, result[:200])
                trace.append(ToolCall(name=name, arguments=raw_args, ok=not result.startswith("ERROR")))
                prompt.append({"role": "tool", "tool_call_id": call_id, "content": result})
            span.update(output=[c.model_dump() for c in trace[-len(calls):]])

    raise llm.LLMUnavailable(f"no final answer after {MAX_STEPS} tool steps")


async def _run_tool(toolbox: skilder.Toolbox, known: set[str], name: str, raw_args: str) -> str:
    """Run one tool call; bad calls are answered with an error the model can read."""
    error = None
    args: dict = {}
    if name not in known:
        error = f"ERROR: unknown tool {name!r}. Available: {', '.join(sorted(known))}"
    else:
        try:
            args = json.loads(raw_args)
            if not isinstance(args, dict):
                raise ValueError("arguments must be a JSON object")
        except ValueError as e:
            error = f"ERROR: invalid JSON arguments ({e}). Call the tool again."
    if error:
        with tracing.langfuse().start_as_current_observation(
            name="Tool call check", as_type="guardrail",
            input={"tool": name, "arguments": raw_args},
            output={"passed": False, "reason": error},
            level="ERROR", status_message=error,
        ):
            return error
    return await toolbox.call(name, args)


async def _next_step(
    prompt: list[dict], toolbox: skilder.Toolbox, step: int
) -> tuple[list[tuple[str, str, str]], str]:
    """Ask the model for its next step: tool calls (id, name, JSON args), or the answer text."""
    for attempt in range(1, 2 + LEAK_RETRIES):
        name = "Apertus" if attempt == 1 else f"Apertus · retry {attempt - 1}"
        # At temperature 0 the same prompt gives the same cut-off call again: retries vary it.
        temperature = 0 if attempt == 1 else RETRY_TEMPERATURE
        # The OpenAI client is blocking: run it off the event loop.
        message = await asyncio.to_thread(
            llm.tool_step, prompt, toolbox.openai_tools, name, temperature
        )
        calls = [(c.id, c.function.name, c.function.arguments or "{}") for c in message.tool_calls or []]
        text = message.content or ""
        if not calls:
            calls, text = _recover_calls(text, step)
        if calls or TOOLS_PREFIX not in text:
            return calls, text
        logger.warning("tool call cut off in the answer text, asking the model again")
        with tracing.langfuse().start_as_current_observation(
            name="Cut-off tool call → retry", as_type="guardrail",
            input=text, output={"passed": False, "action": "ask the model again"},
            level="WARNING", status_message="the provider cut the tool call after its prefix",
        ):
            pass
    return [], text  # _final_text rejects it


def _recover_calls(text: str, step: int) -> tuple[list[tuple[str, str, str]], str]:
    """Tool calls Apertus wrote as text, which the provider did not parse.

    When Apertus writes some reasoning before its call, Infomaniak returns the
    raw `<|tools_prefix|>[{"tool_name": {args}}]` in the content. The call is
    usually well formed, so it is run rather than lost. Returns the calls and
    the text before them.
    """
    start = text.find(TOOLS_PREFIX)
    if start < 0:
        return [], text
    raw = text[start + len(TOOLS_PREFIX):].strip()
    try:
        items, _ = json.JSONDecoder().raw_decode(raw)
    except ValueError:
        return [], text
    items = items if isinstance(items, list) else [items]
    calls = []
    for i, item in enumerate(items):
        if isinstance(item, dict) and len(item) == 1:
            (name, args), = item.items()
            calls.append((f"recovered-{step}-{i}", name, json.dumps(args, ensure_ascii=False)))
    if calls:
        logger.info("recovered %d tool call(s) from the answer text", len(calls))
        with tracing.langfuse().start_as_current_observation(
            name="Tool call recovered from text", as_type="guardrail",
            input=text, output={"passed": True, "recovered": [n for _, n, _ in calls]},
            level="WARNING", status_message="the provider did not parse the tool call",
        ):
            pass
    return calls, text[:start].strip()


def _final_text(content: str | None) -> str:
    """Check the answer before it reaches the user, traced as a guardrail."""
    text = (content or "").strip()
    if not text:
        reason = "empty answer"
    elif any(marker in text for marker in LEAKED_TOOL_SYNTAX):
        reason = "raw tool-call syntax in the answer"
    else:
        reason = None
    with tracing.langfuse().start_as_current_observation(
        name="Answer check", as_type="guardrail", input=text,
        output={"passed": reason is None, "checks": ["not empty", "no raw tool-call syntax"],
                **({"reason": reason} if reason else {})},
        **({"level": "ERROR", "status_message": reason} if reason else {}),
    ):
        pass
    if reason:
        raise llm.LLMUnavailable(f"{reason}: {text[:300]!r}")
    return text
