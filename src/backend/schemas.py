"""Pydantic models for the HTTP API."""

from typing import Any, Literal

from pydantic import BaseModel, Field

# Who the answer is for: "citizen" gets plain words and next steps,
# "expert" (architect, notary, commune official…) a detailed answer with every reference.
Audience = Literal["citizen", "expert"]


class ToolStep(BaseModel):
    """A successful tool call of an earlier turn, with its result shortened.

    The web app stores them with the answer and sends them back with the history,
    so the model sees its own earlier calls and their data (see agent._history).
    """

    name: str = Field(min_length=1, max_length=64)
    arguments: str = Field(max_length=2000)
    result: str = Field(max_length=2000)


class Message(BaseModel):
    # "system" is deliberately excluded: only the server sets the system prompt.
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=4000)
    # Assistant messages only: the tool calls that led to this answer.
    tool_steps: list[ToolStep] = Field(default_factory=list, max_length=12)


class ChatRequest(BaseModel):
    messages: list[Message] = Field(min_length=1, max_length=40)
    # Random id made by the web app for one conversation: groups its turns in Langfuse.
    conversation_id: str | None = Field(default=None, max_length=64, pattern=r"^[A-Za-z0-9-]+$")
    # Random id made by the web app for one question and its answer: the ElevenLabs calls
    # sent with the same id (X-Turn-Id header) join this turn's Langfuse trace.
    turn_id: str | None = Field(default=None, max_length=64, pattern=r"^[A-Za-z0-9-]+$")
    # One of HealthResponse.llm_models; None uses the default model.
    model: str | None = Field(default=None, max_length=128)
    audience: Audience = "citizen"
    # Asked in voice mode: the answer starts with a <voice>…</voice> summary to read aloud.
    voice: bool = False


class Source(BaseModel):
    label: str
    url: str


class AppView(BaseModel):
    """An MCP Apps view to show the user: a Skilder card or App (see skilder.py).

    The web app loads the page (`resource_uri`, via /apps/resource), renders it in a
    sandboxed iframe and sends it the tool's input and result; the view's own tool
    calls go through /apps/call with `session_id`.
    """

    resource_uri: str
    tool: dict[str, Any]  # the tool's MCP listing: name, inputSchema, _meta
    arguments: dict[str, Any]  # what the tool was called with
    result: dict[str, Any]  # the MCP CallToolResult (content, structuredContent, _meta)
    session_id: str  # the Skilder session the view continues
    inline: bool  # shown in the answer (an App), else with its research step (a card)


class ToolCall(BaseModel):
    """One tool call made by the agent, shown in the trace."""

    name: str
    arguments: str
    ok: bool
    view: AppView | None = None


class ChatResponse(BaseModel):
    reply: str
    sources: list[Source] = []
    mode: Literal["llm", "fallback"]
    tool_calls: list[ToolCall] = []
    # To send back with this answer in the history (Message.tool_steps).
    tool_steps: list[ToolStep] = []


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    llm_configured: bool
    llm_model: str  # the default model
    llm_models: list[str]  # the models a chat request may choose, default first
    skilder_configured: bool
    tracing_enabled: bool
    speech_configured: bool
    auth_configured: bool  # AGOV sign-in available
    auth_required: bool  # chat and speech need a signed-in user


class TranscriptResponse(BaseModel):
    text: str
    language: str | None = None


class ViewToolCall(BaseModel):
    """A tool call made by an MCP Apps view (e.g. an App's button), for /apps/call."""

    name: str = Field(min_length=1, max_length=64)
    arguments: dict[str, Any] = Field(default_factory=dict)
    session_id: str = Field(min_length=1, max_length=128)


class SpeakRequest(BaseModel):
    text: str = Field(min_length=1, max_length=8000)
