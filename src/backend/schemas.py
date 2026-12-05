"""Pydantic models for the HTTP API."""

from typing import Literal

from pydantic import BaseModel, Field

# Who the answer is for: "citizen" gets plain words and next steps,
# "expert" (architect, notary, commune official…) a detailed answer with every reference.
Audience = Literal["citizen", "expert"]


class Message(BaseModel):
    # "system" is deliberately excluded: only the server sets the system prompt.
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=4000)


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


class Source(BaseModel):
    label: str
    url: str


class ToolCall(BaseModel):
    """One tool call made by the agent, shown in the trace."""

    name: str
    arguments: str
    ok: bool


class ChatResponse(BaseModel):
    reply: str
    sources: list[Source] = []
    mode: Literal["llm", "fallback"]
    tool_calls: list[ToolCall] = []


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


class SpeakRequest(BaseModel):
    text: str = Field(min_length=1, max_length=8000)
