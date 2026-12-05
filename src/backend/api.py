"""FastAPI app. Run with: uv run uvicorn --app-dir src backend.api:app --reload"""

import asyncio
import json
import logging
import re
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import StreamingResponse

from backend import agent, auth, llm, skilder, speech, tracing
from backend.schemas import (
    ChatRequest,
    ChatResponse,
    HealthResponse,
    SpeakRequest,
    TranscriptResponse,
    ViewToolCall,
)

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

logger = logging.getLogger("uvicorn.error")

FALLBACK_REPLY = (
    "The language model is unavailable right now. Please try again in a moment.\n\n"
    "For any question about a building project, contact the "
    "Commune de Lausanne, building permits office."
)


@asynccontextmanager
async def lifespan(_: FastAPI):
    warm_up = asyncio.create_task(speech.warm_up())  # in the background: the app starts at once
    yield
    warm_up.cancel()
    tracing.shutdown()


# No FastAPI request spans: they would go through the OpenTelemetry provider Langfuse
# registers, and the agent would become the child of a span that Langfuse never receives.
app = FastAPI(title="Helvox API", version="0.1.0", lifespan=lifespan, telemetry={"tracing": False})
auth.install(app)  # AGOV sign-in, when configured
# The chat and speech routes: open, or for signed-in users only (AGOV_REQUIRE_LOGIN).
SIGNED_IN = [Depends(auth.require_user)]


@app.get("/health")
def health() -> HealthResponse:
    return HealthResponse(
        llm_configured=llm.api_key() is not None,
        llm_model=llm.default_model(),
        llm_models=llm.available_models(),
        skilder_configured=skilder.is_configured(),
        tracing_enabled=tracing.is_enabled(),
        speech_configured=speech.is_configured(),
        auth_configured=auth.is_configured(),
        auth_required=auth.login_required(),
    )


def _check_model(request: ChatRequest) -> None:
    """Only the models listed by /health may be chosen."""
    if request.model is not None and request.model not in llm.available_models():
        raise HTTPException(400, "unknown model")


# Async for the MCP session; the agent runs the blocking LLM calls in threads.
@app.post("/chat", dependencies=SIGNED_IN)
async def chat(request: ChatRequest) -> ChatResponse:
    _check_model(request)
    try:
        with llm.use_model(request.model):
            return await agent.answer(
                request.messages, request.conversation_id,
                turn_id=request.turn_id, audience=request.audience, voice=request.voice,
            )
    except llm.LLMUnavailable as e:
        logger.warning("LLM unavailable: %s", e)
        return ChatResponse(reply=FALLBACK_REPLY, mode="fallback")


@app.post("/chat/stream", dependencies=SIGNED_IN, response_class=StreamingResponse)
async def chat_stream(request: ChatRequest) -> StreamingResponse:
    """Same answer as /chat, as Server-Sent Events: the tool calls and the answer
    text arrive as they happen (see agent.answer), then one "done" event carries
    the ChatResponse. An unexpected failure ends with {"type": "error"}.
    """
    _check_model(request)
    events: asyncio.Queue[dict | None] = asyncio.Queue()

    async def run() -> None:
        try:
            with llm.use_model(request.model):  # set inside the task: its context is its own
                response = await agent.answer(
                    request.messages, request.conversation_id, events.put_nowait,
                    request.turn_id, request.audience, request.voice,
                )
            events.put_nowait({"type": "done", **response.model_dump()})
        except llm.LLMUnavailable as e:
            logger.warning("LLM unavailable: %s", e)
            fallback = ChatResponse(reply=FALLBACK_REPLY, mode="fallback")
            events.put_nowait({"type": "done", **fallback.model_dump()})
        except Exception:
            logger.exception("chat stream failed")
            events.put_nowait({"type": "error"})
        finally:
            events.put_nowait(None)  # end of stream

    async def stream():
        # The agent runs in its own task: the Skilder MCP session must open and close
        # in one task, and a client that leaves cancels it here.
        task = asyncio.create_task(run())
        try:
            while (event := await events.get()) is not None:
                yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
        finally:
            task.cancel()

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# MCP Apps: the web app renders Skilder's views (cards, Apps) in sandboxed iframes.
# Each request opens its own MCP connection: a Skilder session id outlives the chat
# request that created it, so an App keeps working after the answer.
@app.get("/apps/resource", dependencies=SIGNED_IN)
async def app_resource(uri: str) -> dict:
    """A view's HTML page and its declared CSP and permissions."""
    try:
        return await skilder.read_ui_resource(uri)
    except skilder.SkilderUnavailable as e:
        logger.warning("MCP Apps resource unavailable: %s", e)
        raise HTTPException(502, "view unavailable") from e


@app.post("/apps/call", dependencies=SIGNED_IN)
async def app_call(body: ViewToolCall) -> dict:
    """A tool call from a view (an App's button): the MCP CallToolResult."""
    try:
        return await skilder.call_from_view(body.name, body.arguments, body.session_id)
    except PermissionError as e:
        raise HTTPException(403, str(e)) from e
    except skilder.SkilderUnavailable as e:
        logger.warning("MCP Apps tool call failed: %s", e)
        raise HTTPException(502, "tool call failed") from e


# A spoken question of a minute is well under this.
MAX_AUDIO_BYTES = 10 * 1024 * 1024
# Same id as ChatRequest.conversation_id: puts the speech calls in the chat's Langfuse session.
CONVERSATION_HEADER = "x-conversation-id"
# Same id as ChatRequest.turn_id: puts the speech calls in the trace of their message.
TURN_HEADER = "x-turn-id"
_ID = re.compile(r"^[A-Za-z0-9-]{1,64}$")


def _id_header(request: Request, header: str) -> str | None:
    value = request.headers.get(header, "")
    return value if _ID.match(value) else None


# Raw audio body (the browser's MediaRecorder blob), so no multipart parsing is needed.
@app.post("/stt", dependencies=SIGNED_IN)
async def stt(request: Request) -> TranscriptResponse:
    audio = await request.body()
    if not audio:
        raise HTTPException(400, "empty audio")
    if len(audio) > MAX_AUDIO_BYTES:
        raise HTTPException(413, "audio too long")
    mime_type = request.headers.get("content-type", "audio/webm").split(";")[0]
    try:
        result = await speech.transcribe(
            audio, mime_type, _id_header(request, CONVERSATION_HEADER), _id_header(request, TURN_HEADER)
        )
    except speech.SpeechUnavailable as e:
        logger.warning("STT unavailable: %s", e)
        raise HTTPException(503, "speech-to-text unavailable") from e
    return TranscriptResponse(text=result.text, language=result.language)


@app.post("/tts", dependencies=SIGNED_IN, response_class=Response, responses={200: {"content": {"audio/mpeg": {}}}})
async def tts(body: SpeakRequest, request: Request) -> Response:
    text = speech.speakable(body.text)
    if not text:
        raise HTTPException(400, "nothing to say")
    try:
        audio = await speech.speak(
            text, _id_header(request, CONVERSATION_HEADER), _id_header(request, TURN_HEADER)
        )
    except speech.SpeechUnavailable as e:
        logger.warning("TTS unavailable: %s", e)
        raise HTTPException(503, "text-to-speech unavailable") from e
    return Response(audio, media_type="audio/mpeg")
