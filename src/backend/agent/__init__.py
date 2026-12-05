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

A spoken turn adds its ElevenLabs calls to the same trace, under an
"ElevenLabs" span of "Helvox": "ElevenLabs STT" for the question and one
"ElevenLabs TTS" per piece of the answer (see tracing.py).

Every LLM call is streamed. `emit` gets the events the web app shows live:
    {"type": "tool_start", "name", "arguments"}   a tool call starts
    {"type": "tool_end", "name", "arguments", "ok", "view"}
                                                  view: an MCP Apps view to show
                                                  (schemas.AppView), or null
    {"type": "delta", "text"}                     a piece of the answer
    {"type": "reset"}                             drop the text shown so far: it
                                                  was reasoning before a tool call
The text of a step is held back until it is clearly the answer, so the
reasoning Apertus writes before a tool call is not shown (see _AnswerStream).
"""

import asyncio
import json
import logging
import re
from collections.abc import Callable
from pathlib import Path

from langfuse import propagate_attributes

from backend import llm, skilder, tracing
from backend.agent import checks
from backend.schemas import AppView, Audience, ChatResponse, Message, ToolCall, ToolStep

logger = logging.getLogger("uvicorn.error")

PROMPTS = Path(__file__).parent


def _read(name: str) -> str:
    return (PROMPTS / name).read_text(encoding="utf-8")


BASE_PROMPT = _read("prompt.md")
# How to answer, by audience: plain words and next steps, or every value and reference.
AUDIENCE_PROMPTS: dict[str, str] = {
    "citizen": _read("prompt_citizen.md"),
    "expert": _read("prompt_expert.md"),
}
# prompt_tools.md goes before the skills' instructions: placed after them (measured
# 2026-12-05), Apertus stopped calling the tools on the French demo question. Without its
# "call the tool immediately" sentence Apertus often writes a fake tool result instead.
TOOLS_PROMPT = _read("prompt_tools.md")
# Output tokens per LLM step: an expert answer (facts, analysis, open points with
# their references) was cut at 800 tokens, a citizen answer is meant to stay short.
MAX_TOKENS: dict[str, int] = {"citizen": 1200, "expert": 2000}
# Voice mode: the answer starts with a <voice> summary, the part that is read aloud
# (the web app hides it on screen). It must carry every important remark of the answer.
VOICE_PROMPT = _read("prompt_voice.md")
VOICE_EXTRA_TOKENS = 250  # the summary: about 100 words
NO_TOOLS_PROMPT = _read("prompt_no_tools.md")
PROMPT_TASK_SUMMARY = (PROMPTS / "prompt_task_summary.md").read_text(encoding="utf-8")
# Chooses the Skilder App to open for a request (see _choose_app).
PROMPT_APP_CHOICE = _read("prompt_app_choice.md")
OPEN_APP = "open_app"

# The task summary is written from the user's latest requests only (the answers are long).
SUMMARY_TURNS = 6
SUMMARY_TURN_CHARS = 500
SUMMARY_MAX_CHARS = 400
# Amounts, incomes, house and parcel numbers are hidden from the summary writer,
# so it cannot copy them: "100 000 CHF", "900'000", "12" all become "…".
NUMBER = re.compile(r"\d(?:[\d'’., \u00a0\u202f]*\d)?")

# The step shown when the agent learns a commune's skill (not a function the model calls).
LOAD_COMMUNE = "load_commune_rules"

# History: the tool calls of the last answers are replayed to the model as real
# tool messages. Without them it saw its earlier turns as plain text answers, and
# on a follow-up ("and how many floors?", "and at avenue de Cour 33?") it imitated
# them: it answered from memory or announced a lookup without calling the tool.
REPLAYED_ANSWERS = 2  # older answers keep only their text, to bound the context
STEP_RESULT_CHARS = 1500  # per replayed result: the parcel, zone and article stay in
MAX_TOOL_STEPS = 12  # per answer, as Message.tool_steps allows

# A tool that fails this many times in a row is withdrawn for the rest of the answer:
# Apertus otherwise retried a failing tool with the same arguments, up to 5 times.
MAX_FAILURES_IN_A_ROW = 2

# A parcel question takes about 4 tool steps (geocode, parcel, zone, RPGA article).
MAX_STEPS = 10
# Apertus' raw tool syntax: if it shows up in the answer, the provider did not parse a call.
TOOLS_PREFIX = "<|tools_prefix|>"
LEAKED_TOOL_SYNTAX = (TOOLS_PREFIX, "<tool_call>")
# Sometimes the provider cuts the text right after the prefix: the call is lost, so ask again.
LEAK_RETRIES = 2
RETRY_TEMPERATURE = 0.5
# Apertus' reasoning before a tool call measured 160–620 characters: a step's text
# is only streamed past this length, or when the step ends without a call.
HOLD_CHARS = 1000

# The final answer is checked against the tool results (agent/checks.py). A failing
# answer is sent back with what to fix, at most twice; a third failure is kept, and traced.
MAX_CORRECTIONS = 2
# Starts the message that sends a draft back: it is not evidence of what the user said.
CORRECTION_MARK = "[Automatic check of your draft answer, not a message from the user]"
# The answer is a plan of tool calls ("I will first locate the address…") with none made.
NARRATED = "describes tool calls instead of making them"
OFFERED = "offers to look something up instead of doing it"
# Consulting a skill: reading its resources or running its scripts.
SKILL_TOOLS = {"execute_script", "learn"}

Emit = Callable[[dict], None]


def _ignore(_: dict) -> None:
    pass


async def answer(
    messages: list[Message],
    conversation_id: str | None = None,
    emit: Emit = _ignore,
    turn_id: str | None = None,
    audience: Audience = "citizen",
    voice: bool = False,
) -> ChatResponse:
    langfuse = tracing.langfuse()
    # The root of the turn's trace, which the ElevenLabs calls of the turn join.
    with tracing.turn_root(turn_id), langfuse.start_as_current_observation(
        name="Helvox",
        as_type="agent",
        input=[m.model_dump() for m in messages],
        metadata={"model": llm.model_name(), "audience": audience, "voice": voice},
    ) as root, propagate_attributes(
        trace_name=tracing.TURN_TRACE_NAME,
        session_id=conversation_id,  # groups the turns of one conversation in Langfuse Sessions
        tags=["skilder" if skilder.is_configured() else "no-tools", f"audience:{audience}", *(["voice"] if voice else [])],
    ):
        with llm.track_usage() as usage:
            try:
                response = await _answer(messages, emit, audience, voice)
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


def _system_prompt(audience: Audience, voice: bool, skills: str | None = None) -> str:
    """Base rules, audience, the spoken summary in voice mode, then the tool rules and
    the skills, or the no-tools rules."""
    base = BASE_PROMPT + AUDIENCE_PROMPTS[audience] + (VOICE_PROMPT if voice else "")
    if skills is None:
        return base + NO_TOOLS_PROMPT
    return base + TOOLS_PROMPT + "\n" + skills


def _max_tokens(audience: Audience, voice: bool) -> int:
    return MAX_TOKENS[audience] + (VOICE_EXTRA_TOKENS if voice else 0)


async def _answer(messages: list[Message], emit: Emit, audience: Audience, voice: bool) -> ChatResponse:
    langfuse = tracing.langfuse()
    skilder_error = None
    if skilder.is_configured():
        # Written while the Skilder session opens; init_skilder awaits it.
        summary = asyncio.create_task(_task_summary(messages))
        try:
            async with skilder.connect(summary) as toolbox:
                with propagate_attributes(skills_available=[{"name": s} for s in toolbox.skills]):
                    return await _tool_loop(messages, toolbox, emit, audience, voice)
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
        stream = _AnswerStream(emit)
        message = await llm.stream(
            [{"role": "system", "content": _system_prompt(audience, voice)},
             *({"role": m.role, "content": m.content} for m in messages)],
            temperature=0.2, max_tokens=_max_tokens(audience, voice), on_text=stream.feed,
        )
        stream.flush()
        reply = _final_text(message.content)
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


async def _tool_loop(
    messages: list[Message], toolbox: skilder.Toolbox, emit: Emit, audience: Audience, voice: bool
) -> ChatResponse:
    langfuse = tracing.langfuse()
    trace: list[ToolCall] = []
    communes = _Communes(toolbox, emit, trace)
    # A commune the user names is learned before the first step, so its rules
    # are in the prompt from the start, as when they were always loaded.
    await communes.learn(toolbox.communes_named_in(" ".join(m.content for m in messages if m.role == "user")))
    # ...and so is the commune an earlier answer found the plot in.
    await communes.learn([c for m in messages for s in m.tool_steps for c in skilder.municipalities(s.result)[:1]])
    steps: list[ToolStep] = []
    prompt: list[dict] = [
        {"role": "system", "content": _system_prompt(audience, voice, toolbox.instructions)},
        *_history(messages),
    ]
    await _open_app(messages, toolbox, emit, trace, steps, prompt)
    failures: dict[str, int] = {}  # tool -> failures in a row
    withdrawn: set[str] = set()
    corrections = 0
    temperature = 0.0
    for step in range(1, MAX_STEPS + 1):
        tools = [t for t in toolbox.openai_tools if t["function"]["name"] not in withdrawn]
        known_tools = {t["function"]["name"] for t in tools}
        with langfuse.start_as_current_observation(name=f"Step {step}", as_type="chain") as span:
            calls, text, stream = await _next_step(
                prompt, tools, step, emit, _max_tokens(audience, voice), temperature
            )
            temperature = 0.0
            if not calls:
                span.update(name=f"Step {step} · answer")
                reply = _final_text(text)
                problems, contacts = _grounding_check(
                    reply, prompt, trace, known_tools, final=corrections >= MAX_CORRECTIONS
                )
                if problems and corrections < MAX_CORRECTIONS:
                    # Ask for a corrected answer: the draft is dropped from the screen.
                    corrections += 1
                    stream.discard()
                    span.update(name=f"Step {step} · answer rejected", output=problems)
                    if NARRATED in problems:
                        # Shown its own plan, Apertus wrote it again (3 times in a row on M1):
                        # the plan stays out of the prompt and the retry varies the sampling.
                        temperature = RETRY_TEMPERATURE
                    else:
                        prompt.append({"role": "assistant", "content": reply})
                    prompt.append({"role": "user", "content": _correction(problems)})
                    continue
                if contacts and (cleaned := checks.strip_contacts(reply, contacts)):
                    # Replace what the screen shows by the answer without them.
                    reply = cleaned
                    stream.discard()
                    emit({"type": "delta", "text": reply})
                else:
                    stream.flush()
                span.update(output=reply)
                return ChatResponse(reply=reply, mode="llm", tool_calls=trace, tool_steps=steps[:MAX_TOOL_STEPS])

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
                emit({"type": "tool_start", "name": name, "arguments": raw_args})
                learned = len(toolbox.skills)
                result, view = await _run_tool(toolbox, known_tools, name, raw_args)
                if len(toolbox.skills) > learned:  # learn("/<skill>") added a skill's rules and tools
                    prompt[0]["content"] = _system_prompt(audience, voice, toolbox.instructions)
                logger.info("tool %s(%s) -> %s", name, raw_args, result[:200])
                trace.append(ToolCall(name=name, arguments=raw_args, ok=not result.startswith("ERROR"), view=view))
                emit({"type": "tool_end", **trace[-1].model_dump()})
                failures[name] = 0 if trace[-1].ok else failures.get(name, 0) + 1
                if failures[name] >= MAX_FAILURES_IN_A_ROW and name in known_tools:
                    withdrawn.add(name)
                    logger.warning("tool %s withdrawn after %d failures in a row", name, failures[name])
                    result += (f"\n\nNote: {name} failed {failures[name]} times in a row, it is no longer "
                               "available in this answer. Continue with your other tools, or say what is missing.")
                # The plot's commune is known: learn its skill, or say it is not covered.
                note = await communes.learn(skilder.municipalities(result)[:1], from_tool=True)
                if note:
                    result += f"\n\nNote: {note}"
                    prompt[0]["content"] = _system_prompt(audience, voice, toolbox.instructions)
                prompt.append({"role": "tool", "tool_call_id": call_id, "content": result})
                if trace[-1].ok:
                    steps.append(ToolStep(name=name, arguments=raw_args[:2000], result=_shorten(result)))
            span.update(output=[c.model_dump() for c in trace[-len(calls):]])

    raise llm.LLMUnavailable(f"no final answer after {MAX_STEPS} tool steps")


async def _choose_app(messages: list[Message], apps: list[str]) -> str | None:
    """The Skilder App that helps with the latest request, or None.

    Apertus did not call open_app by itself: 0 of 3 questions on financing or
    solar panels (measured 2026-12-05), and a prompt rule asking it to broke its
    tool calls on the parcel question. So a separate short call chooses, like
    _task_summary, and the backend opens the App (see _open_app).
    """
    request = next((m.content for m in reversed(messages) if m.role == "user"), "")
    try:
        text = await asyncio.to_thread(
            llm.complete, PROMPT_APP_CHOICE.replace("{apps}", "\n".join(f"- {a}" for a in apps)),
            [Message(role="user", content=request[:SUMMARY_TURN_CHARS * 2])],
            "Apertus · App choice", temperature=0, max_tokens=20,
        )
    except llm.LLMUnavailable as e:
        logger.warning("App choice unavailable: %s", e)
        return None
    answer = text.strip().strip('"“”«».` ').lower()
    return next((a for a in apps if a.lower() == answer), None)


async def _open_app(
    messages: list[Message], toolbox: skilder.Toolbox, emit: Emit,
    trace: list[ToolCall], steps: list[ToolStep], prompt: list[dict],
) -> None:
    """Open the Skilder App the request needs, as a first tool call the model sees.

    Not twice in a conversation: an App an earlier answer opened stays above.
    """
    if not toolbox.apps:
        return
    app = await _choose_app(messages, toolbox.apps)
    opened = {
        json.loads(s.arguments).get("name") for m in messages for s in m.tool_steps
        if s.name == OPEN_APP and s.arguments.startswith("{")
    }
    if app is None or app in opened:
        return
    args = json.dumps({"name": app}, ensure_ascii=False)
    emit({"type": "tool_start", "name": OPEN_APP, "arguments": args})
    result, view = await toolbox.call(OPEN_APP, {"name": app})
    trace.append(ToolCall(name=OPEN_APP, arguments=args, ok=not result.startswith("ERROR"), view=view))
    emit({"type": "tool_end", **trace[-1].model_dump()})
    if not trace[-1].ok:
        return
    steps.append(ToolStep(name=OPEN_APP, arguments=args, result=_shorten(result)))
    prompt.append({"role": "assistant", "content": None, "tool_calls": [
        {"id": "app-0", "type": "function", "function": {"name": OPEN_APP, "arguments": args}}
    ]})
    prompt.append({"role": "tool", "tool_call_id": "app-0", "content": result})


def _history(messages: list[Message]) -> list[dict]:
    """The conversation for the model, with the tool calls of the last answers.

    Each replayed call is an assistant tool call followed by its (shortened)
    result, then the answer text, as in the turn where it happened.
    """
    replayed = {i for i, m in enumerate(messages) if m.role == "assistant" and m.tool_steps}
    replayed = set(sorted(replayed)[-REPLAYED_ANSWERS:])
    history: list[dict] = []
    for i, m in enumerate(messages):
        for j, s in enumerate(m.tool_steps if i in replayed else []):
            try:
                json.loads(s.arguments)  # the web app sent it back: a provider rejects bad JSON
            except ValueError:
                continue
            call_id = f"history-{i}-{j}"
            history.append({"role": "assistant", "content": None, "tool_calls": [
                {"id": call_id, "type": "function", "function": {"name": s.name, "arguments": s.arguments}}
            ]})
            history.append({"role": "tool", "tool_call_id": call_id, "content": s.result})
        history.append({"role": m.role, "content": m.content})
    return history


def _shorten(result: str) -> str:
    if len(result) <= STEP_RESULT_CHARS:
        return result
    return result[:STEP_RESULT_CHARS] + "\n[shortened]"


class _Communes:
    """Learns the skills of the communes a conversation is about, once each."""

    def __init__(self, toolbox: skilder.Toolbox, emit: Emit, trace: list[ToolCall]):
        self.toolbox, self.emit, self.trace = toolbox, emit, trace
        self.seen: set[str] = set()

    async def learn(self, communes: list[str], from_tool: bool = False) -> str:
        """Learn the skills of new communes; returns a note for the model ("" if none)."""
        notes = []
        for commune in communes:
            key = commune.lower()
            if key in self.seen:
                continue
            self.seen.add(key)
            name = commune.title() if commune.islower() else commune
            skill = self.toolbox.communes.get(key)
            if skill is None:
                if from_tool:
                    notes.append(f"Helvox has no skill for the commune of {name} yet: its communal rules are not available.")
                continue
            if skill in self.toolbox.skills:
                continue
            args = json.dumps({"commune": name, "skill": skill}, ensure_ascii=False)
            self.emit({"type": "tool_start", "name": LOAD_COMMUNE, "arguments": args})
            view = None
            try:
                view = await self.toolbox.learn_skill(skill)
                ok = True
                notes.append(f'The plot is in {name}: the skill "{skill}" is now learned, follow its instructions.')
            except skilder.SkilderUnavailable as e:
                logger.warning("could not learn the skill of %s: %s", name, e)
                ok = False
                notes.append(f"The rules of the commune of {name} could not be loaded.")
            self.trace.append(ToolCall(name=LOAD_COMMUNE, arguments=args, ok=ok, view=view))
            self.emit({"type": "tool_end", **self.trace[-1].model_dump()})
        return " ".join(notes)


async def _run_tool(
    toolbox: skilder.Toolbox, known: set[str], name: str, raw_args: str
) -> tuple[str, AppView | None]:
    """Run one tool call: (result, MCP Apps view). Bad calls get an error the model can read."""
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
            return error, None
    return await toolbox.call(name, args)


class _AnswerStream:
    """Forwards a step's answer text as it streams, but not reasoning or tool calls.

    A step is either the answer, a tool call (`<|tools_prefix|>[...]`), or some
    reasoning then a call; it is not known until the text is done. Nothing is
    sent before HOLD_CHARS (reasoning is shorter), then text is sent until a
    marker shows up, holding back a tail that could be a marker's start. If the
    step still turns out to be a tool call, discard() tells the web app to drop
    what it showed.
    """

    def __init__(self, emit: Emit):
        self.emit = emit
        self.text = ""
        self.sent = 0
        self.blocked = False

    def feed(self, piece: str) -> None:
        self.text += piece
        if self.blocked:
            return
        found = [i for i in map(self.text.find, LEAKED_TOOL_SYNTAX) if i >= 0]
        if found:
            self.blocked = True
            if self.sent:
                self._send(min(found))
        elif self.sent or len(self.text) >= HOLD_CHARS:
            held = max(
                (k for m in LEAKED_TOOL_SYNTAX for k in range(1, len(m)) if self.text.endswith(m[:k])),
                default=0,
            )
            self._send(len(self.text) - held)

    def flush(self) -> None:
        """The step is the answer: send the held-back tail."""
        if not self.blocked:
            self._send(len(self.text))

    def discard(self) -> None:
        if self.sent:
            self.emit({"type": "reset"})

    def _send(self, end: int) -> None:
        if end > self.sent:
            self.emit({"type": "delta", "text": self.text[self.sent:end]})
            self.sent = end


async def _next_step(
    prompt: list[dict], tools: list[dict], step: int, emit: Emit, max_tokens: int,
    temperature: float = 0.0,
) -> tuple[list[tuple[str, str, str]], str, "_AnswerStream"]:
    """Ask the model for its next step: tool calls (id, name, JSON args), or the answer text.

    The answer's stream is returned unflushed: the caller checks the answer first,
    then flushes it, or discards it to ask for a corrected one.
    """
    for attempt in range(1, 2 + LEAK_RETRIES):
        name = "Apertus" if attempt == 1 else f"Apertus · retry {attempt - 1}"
        # At temperature 0 the same prompt gives the same cut-off call again: retries vary it.
        if attempt > 1:
            temperature = RETRY_TEMPERATURE
        stream = _AnswerStream(emit)
        message = await llm.stream(
            prompt, tools, name, temperature, max_tokens, on_text=stream.feed
        )
        calls, text = message.tool_calls, message.content
        if not calls:
            calls, text = _recover_calls(text, step, {t["function"]["name"] for t in tools})
        if calls:
            stream.discard()
            return calls, text, stream
        if not any(marker in text for marker in LEAKED_TOOL_SYNTAX):
            return calls, text, stream
        stream.discard()
        logger.warning("tool call cut off in the answer text, asking the model again")
        with tracing.langfuse().start_as_current_observation(
            name="Cut-off tool call → retry", as_type="guardrail",
            input=text, output={"passed": False, "action": "ask the model again"},
            level="WARNING", status_message="the provider cut the tool call after its prefix",
        ):
            pass
    return [], text, stream  # _final_text rejects it


def _recover_calls(
    text: str, step: int, tool_names: set[str]
) -> tuple[list[tuple[str, str, str]], str]:
    """Tool calls in Apertus' raw syntax: `<|tools_prefix|>[{"tool_name": {args}}]`.

    The provider does not parse them when streaming, so this is how every call
    is read. With long skill instructions Apertus also writes calls in other
    syntaxes (measured 2026-12-05 on the demo cases): `<tool_call>{"name": …,
    "arguments": {…}}` or a JSON block `{"tool_call": {"name": …, "arguments": …}}`.
    Those are read too, for known tools only. Sometimes Apertus writes some
    reasoning before its call (the prompt asks it not to): that is traced as a
    guardrail warning. Returns the calls and the text before them.
    """
    start = text.find(TOOLS_PREFIX)
    calls = []
    if start >= 0:
        raw = text[start + len(TOOLS_PREFIX):].strip()
        try:
            items, _ = json.JSONDecoder().raw_decode(raw)
        except ValueError:
            return [], text
        items = items if isinstance(items, list) else [items]
        for i, item in enumerate(items):
            if isinstance(item, dict) and len(item) == 1:
                (name, args), = item.items()
                calls.append((f"recovered-{step}-{i}", name, json.dumps(args, ensure_ascii=False)))
    else:
        start, written = _written_calls(text, tool_names)
        calls = [(f"recovered-{step}-{i}", name, args) for i, (name, args) in enumerate(written)]
        if not calls:
            return [], text
    reasoning = re.sub(r"(?:<tool_call>|```(?:json)?)\s*$", "", text[:start].rstrip()).strip()
    if calls and reasoning:
        logger.info("tool call after %d characters of reasoning", len(reasoning))
        with tracing.langfuse().start_as_current_observation(
            name="Tool call after reasoning text", as_type="guardrail",
            input=text, output={"passed": True, "calls": [n for _, n, _ in calls]},
            level="WARNING", status_message="Apertus wrote text before its tool call",
        ):
            pass
    return calls, reasoning


def _written_calls(text: str, tool_names: set[str]) -> tuple[int, list[tuple[str, str]]]:
    """Calls written as JSON objects in the text: (start of the first, [(name, JSON args)]).

    Accepts {"name", "arguments"|"parameters"}, wrapped or not in {"tool_call": …},
    {"tool_calls": [...]} or {"function": …}, for the names in tool_names only.
    """
    decoder = json.JSONDecoder()
    calls: list[tuple[str, str]] = []
    first = -1
    i = text.find("{")
    while i >= 0:
        try:
            obj, end = decoder.raw_decode(text, i)
        except ValueError:
            i = text.find("{", i + 1)
            continue
        found = False
        for item in _call_items(obj):
            name = item.get("name")
            args = item.get("arguments", item.get("parameters", {}))
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except ValueError:
                    continue
            if name in tool_names and isinstance(args, dict):
                calls.append((name, json.dumps(args, ensure_ascii=False)))
                found = True
        if found and first < 0:
            first = i
        i = text.find("{", end)
    return first, calls


def _call_items(obj) -> list[dict]:
    if isinstance(obj, list):
        return [item for o in obj for item in _call_items(o)]
    if not isinstance(obj, dict):
        return []
    for key in ("tool_call", "tool_calls", "function"):
        if key in obj:
            return _call_items(obj[key])
    return [obj] if isinstance(obj.get("name"), str) else []


def _grounding_check(
    reply: str, prompt: list[dict], trace: list[ToolCall], tool_names: set[str], final: bool
) -> tuple[list[str], list[str]]:
    """Checks the answer against what the tools returned. Traced as a guardrail.

    Returns (problems, contacts):
    - problems the model must fix: a plan of tool calls written instead of making
      them, articles no tool returned, an offer to look something up when no skill
      was consulted;
    - contact details (e-mails, phones, URLs) no tool returned: removed from the
      answer without asking the model again, which kept inventing the same ones.
    """
    # What the tools returned and the user wrote. The skill instructions cite articles as
    # examples ("Art. 101 al. 1"): only the contacts they name count (map.lausanne.ch).
    looked_up = "\n".join(
        m["content"] for m in prompt
        if m["role"] == "tool" or (m["role"] == "user" and not m["content"].startswith(CORRECTION_MARK))
    )
    evidence = prompt[0]["content"] + "\n" + looked_up
    problems = []
    if not any(c.name != LOAD_COMMUNE for c in trace) and checks.announces_tool_calls(reply, tool_names):
        problems.append(NARRATED)
    if articles := checks.ungrounded_articles(reply, looked_up):
        problems.append("cites " + ", ".join(f"Art. {n}" for n in articles))
    if checks.offers_to_look_up(reply) and not any(c.name in SKILL_TOOLS for c in trace):
        problems.append(OFFERED)
    contacts = checks.ungrounded_contacts(reply, evidence)
    action = "kept" if final or not problems else "sent back for correction"
    found = problems + [f"removed {c}" for c in contacts]
    with tracing.langfuse().start_as_current_observation(
        name="Grounding check", as_type="guardrail", input=reply,
        output={"passed": not found,
                "checks": ["tool calls made, not described", "articles and contacts from tool results",
                           "no offer to look up"],
                **({"problems": found, "action": action} if found else {})},
        **({"level": "WARNING", "status_message": f"{'; '.join(found)} ({action})"} if found else {}),
    ):
        pass
    if found:
        logger.warning("answer check: %s (%s)", "; ".join(found), action)
    return problems, contacts


def _correction(problems: list[str]) -> str:
    """The message that sends a draft back to the model, saying what to fix."""
    lines = [CORRECTION_MARK]
    if NARRATED in problems:
        lines.append(
            "- It describes the tool calls you plan instead of making them. Make the first "
            "tool call now, without writing any text before it."
        )
    cited = [p.removeprefix("cites ") for p in problems if p.startswith("cites ")]
    if cited:
        lines.append(
            f"- It cites {', '.join(cited)}, whose text is in no tool result of this conversation. "
            "Read these articles with your tools before citing them, or remove them."
        )
    if OFFERED in problems:
        lines.append(
            "- It offers to look something up: do it now with your tools instead of offering. "
            "If the question also covers solar panels or financing, learn the skill your instructions "
            'name for it with learn(path="/<skill name>"). Ask the user only for what no tool can give.'
        )
    lines.append("Then write the complete final answer again, in the same language as your draft.")
    return "\n".join(lines)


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
