"""FastAPI app. Run with: uv run uvicorn --app-dir src backend.api:app --reload"""

import logging
import re
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request, Response

from backend import agent, llm, skilder, speech, tracing
from backend.schemas import (
    ChatRequest,
    ChatResponse,
    HealthResponse,
    SpeakRequest,
    TranscriptResponse,
)

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

logger = logging.getLogger("uvicorn.error")

FALLBACK_REPLY = (
    "Le modèle de langage est indisponible pour le moment. Réessayez dans un instant.\n\n"
    "Pour toute question sur un projet de construction, adressez-vous à la "
    "Commune de Lausanne, service des permis de construire."
)


@asynccontextmanager
async def lifespan(_: FastAPI):
    yield
    tracing.shutdown()


app = FastAPI(title="Helvox API", version="0.1.0", lifespan=lifespan)


@app.get("/health")
def health() -> HealthResponse:
    return HealthResponse(
        llm_configured=llm.api_key() is not None,
        llm_model=llm.model_name(),
        skilder_configured=skilder.is_configured(),
        tracing_enabled=tracing.is_enabled(),
        speech_configured=speech.is_configured(),
    )


# Async for the MCP session; the agent runs the blocking LLM calls in threads.
@app.post("/chat")
async def chat(request: ChatRequest) -> ChatResponse:
    try:
        return await agent.answer(request.messages, request.conversation_id)
    except llm.LLMUnavailable as e:
        logger.warning("LLM unavailable: %s", e)
        return ChatResponse(reply=FALLBACK_REPLY, mode="fallback")


# A spoken question of a minute is well under this.
MAX_AUDIO_BYTES = 10 * 1024 * 1024
# Same id as ChatRequest.conversation_id: puts the speech calls in the chat's Langfuse session.
CONVERSATION_HEADER = "x-conversation-id"
_CONVERSATION_ID = re.compile(r"^[A-Za-z0-9-]{1,64}$")


def _conversation_id(request: Request) -> str | None:
    value = request.headers.get(CONVERSATION_HEADER, "")
    return value if _CONVERSATION_ID.match(value) else None


# Raw audio body (the browser's MediaRecorder blob), so no multipart parsing is needed.
@app.post("/stt")
async def stt(request: Request) -> TranscriptResponse:
    audio = await request.body()
    if not audio:
        raise HTTPException(400, "empty audio")
    if len(audio) > MAX_AUDIO_BYTES:
        raise HTTPException(413, "audio too long")
    mime_type = request.headers.get("content-type", "audio/webm").split(";")[0]
    try:
        result = await speech.transcribe(audio, mime_type, _conversation_id(request))
    except speech.SpeechUnavailable as e:
        logger.warning("STT unavailable: %s", e)
        raise HTTPException(503, "speech-to-text unavailable") from e
    return TranscriptResponse(text=result.text, language=result.language)


@app.post("/tts", response_class=Response, responses={200: {"content": {"audio/mpeg": {}}}})
async def tts(body: SpeakRequest, request: Request) -> Response:
    text = speech.speakable(body.text)
    if not text:
        raise HTTPException(400, "nothing to say")
    try:
        audio = await speech.speak(text, _conversation_id(request))
    except speech.SpeechUnavailable as e:
        logger.warning("TTS unavailable: %s", e)
        raise HTTPException(503, "text-to-speech unavailable") from e
    return Response(audio, media_type="audio/mpeg")
