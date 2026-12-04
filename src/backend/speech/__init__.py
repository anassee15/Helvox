"""Speech layer: STT (audio -> text) and TTS (text -> audio), behind a swappable interface.

ElevenLabs is a hackathon convenience. Another provider (an open, self-hosted
model) only has to implement `STT` and `TTS` and be returned by `stt()` / `tts()`.
Only audio and the reply text go to the speech provider: the reasoning stays
on public infrastructure, and the text chat works without any of this.
"""

import asyncio
import logging
import os
import re
from dataclasses import dataclass
from typing import Protocol

from langfuse import propagate_attributes

from backend import tracing


class SpeechUnavailable(Exception):
    """The speech provider is not configured or could not be reached."""


@dataclass
class Transcript:
    text: str
    language: str | None = None  # ISO 639-3 code as given by the provider, e.g. "fra"


class STT(Protocol):
    provider: str  # shown in Langfuse
    stt_model: str

    def transcribe(self, audio: bytes, mime_type: str) -> Transcript: ...


class TTS(Protocol):
    provider: str
    tts_model: str

    def speak(self, text: str) -> bytes:
        """Returns MP3 audio."""
        ...


def is_configured() -> bool:
    return bool(os.getenv("ELEVENLABS_API_KEY"))


def stt() -> STT:
    from backend.speech import elevenlabs

    return elevenlabs.provider()


def tts() -> TTS:
    from backend.speech import elevenlabs

    return elevenlabs.provider()


async def warm_up() -> None:
    """Loads the voice at ElevenLabs before the first real request, which would otherwise
    take about 10 s. Not traced; a failure only means the first sentence is slow."""
    if not is_configured():
        return
    try:
        await asyncio.to_thread(tts().speak, "Bonjour.")
    except SpeechUnavailable as e:
        logging.getLogger("uvicorn.error").warning("speech warm-up failed: %s", e)


# Spoken text: no URLs or markup, which a voice would read letter by letter.
MAX_SPOKEN_CHARS = 2500
# A URL never ends with the punctuation or bracket that follows it in a sentence.
_URL = re.compile(r"(?:https?://|www\.)[^\s()<>\[\]]*[^\s()<>\[\].,;:!?'\"]")
_MARKUP = re.compile(r"[*_#`>|\[\]]")


def speakable(text: str) -> str:
    text = _URL.sub("", text)
    text = _MARKUP.sub("", text)
    text = re.sub(r"\(\s*\)", "", text)  # parentheses left empty by a removed URL
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" ([.,;:])", r"\1", text).strip()
    return text[:MAX_SPOKEN_CHARS]


# Traced entry points used by the API. Each call is its own Langfuse trace, in the
# same session as the chat turns of the conversation. The audio itself is never
# sent to Langfuse: only its size, the transcript and the spoken text (both masked
# with LANGFUSE_CAPTURE_CONTENT=false).


async def transcribe(audio: bytes, mime_type: str, conversation_id: str | None = None) -> Transcript:
    engine = stt()
    with tracing.langfuse().start_as_current_observation(
        name=f"{engine.provider} STT",
        as_type="generation",
        model=engine.stt_model,
        input={"audio_bytes": len(audio), "mime_type": mime_type},
        metadata={"provider": engine.provider},
    ) as generation, propagate_attributes(
        trace_name="Helvox speech-to-text", session_id=conversation_id, tags=["speech", "stt"]
    ):
        try:
            result = await asyncio.to_thread(engine.transcribe, audio, mime_type)
        except SpeechUnavailable as e:
            generation.update(level="ERROR", status_message=str(e))
            raise
        generation.update(output=result.text, metadata={"language": result.language})
    return result


async def speak(text: str, conversation_id: str | None = None) -> bytes:
    engine = tts()
    with tracing.langfuse().start_as_current_observation(
        name=f"{engine.provider} TTS",
        as_type="generation",
        model=engine.tts_model,
        input=text,
        metadata={"provider": engine.provider, "characters": len(text)},
    ) as generation, propagate_attributes(
        trace_name="Helvox text-to-speech", session_id=conversation_id, tags=["speech", "tts"]
    ):
        try:
            audio = await asyncio.to_thread(engine.speak, text)
        except SpeechUnavailable as e:
            generation.update(level="ERROR", status_message=str(e))
            raise
        generation.update(output={"audio_bytes": len(audio), "format": "mp3"})
    return audio
