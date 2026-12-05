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

from backend import pricing, tracing


class SpeechUnavailable(Exception):
    """The speech provider is not configured or could not be reached."""


@dataclass
class Transcript:
    text: str
    language: str | None = None  # ISO 639-3 code as given by the provider, e.g. "fra"
    audio_seconds: float | None = None  # length of the audio, what STT is billed on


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
# An amount written with thousands separators (1'250'000, 120 000), joined into one number.
_GROUPED_NUMBER = re.compile(r"(?<![\d.,'’])\d{1,3}(?:['’   ]\d{3})+(?![\d'’])")
# A word holding a number too long to say (an EGRID such as CH680632087723, a reference):
# a voice reads it digit by digit, which tells the listener nothing. It stays in the text reply.
MAX_SPOKEN_DIGITS = 9
_LONG_NUMBER = re.compile(rf"[^\W\d]*\d{{{MAX_SPOKEN_DIGITS + 1},}}\w*")


def _ungroup(match: re.Match) -> str:
    return re.sub(r"\D", "", match.group())


def speakable(text: str) -> str:
    text = _URL.sub("", text)
    text = _MARKUP.sub("", text)
    text = _GROUPED_NUMBER.sub(_ungroup, text)
    text = _LONG_NUMBER.sub("", text)
    text = re.sub(r"\(\s*\)", "", text)  # parentheses left empty by a removed URL
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" ([.,;:])", r"\1", text).strip()
    return text[:MAX_SPOKEN_CHARS]


# Traced entry points used by the API. A call made for a chat turn (turn_id given) goes
# under the turn's "ElevenLabs" span, in the trace of the message (see tracing.py);
# without one it gets its own trace. Either way it joins the conversation's Langfuse session. The audio itself is
# never sent to Langfuse: only its size and length, the transcript and the spoken text
# (both masked with LANGFUSE_CAPTURE_CONTENT=false).


def _trace_attributes(conversation_id: str | None, turn_id: str | None, own_trace_name: str, kind: str):
    return propagate_attributes(
        # Same name as the agent's trace, so the turn's trace keeps its name.
        trace_name=tracing.TURN_TRACE_NAME if turn_id else own_trace_name,
        session_id=conversation_id,
        tags=["speech", kind],
    )


async def transcribe(
    audio: bytes, mime_type: str, conversation_id: str | None = None, turn_id: str | None = None
) -> Transcript:
    engine = stt()
    with (
        _trace_attributes(conversation_id, turn_id, "Helvox speech-to-text", "stt"),
        tracing.turn_speech(turn_id, engine.provider),
        tracing.langfuse().start_as_current_observation(
            name=f"{engine.provider} STT",
            as_type="generation",
            model=engine.stt_model,
            input={"audio_bytes": len(audio), "mime_type": mime_type},
            metadata={"provider": engine.provider},
        ) as generation,
    ):
        try:
            result = await asyncio.to_thread(engine.transcribe, audio, mime_type)
        except SpeechUnavailable as e:
            generation.update(level="ERROR", status_message=str(e))
            raise
        usage = {}
        if result.audio_seconds is not None:
            usage = {
                # Seconds of audio, rounded: Langfuse usage counts are integers. The cost uses the exact length.
                "usage_details": {"input": round(result.audio_seconds)},
                "cost_details": pricing.stt_cost_details(engine.stt_model, result.audio_seconds),
            }
        generation.update(
            output=result.text,
            metadata={"language": result.language, "audio_seconds": result.audio_seconds},
            **usage,
        )
    return result


async def speak(text: str, conversation_id: str | None = None, turn_id: str | None = None) -> bytes:
    engine = tts()
    with (
        _trace_attributes(conversation_id, turn_id, "Helvox text-to-speech", "tts"),
        tracing.turn_speech(turn_id, engine.provider),
        tracing.langfuse().start_as_current_observation(
            name=f"{engine.provider} TTS",
            as_type="generation",
            model=engine.tts_model,
            input=text,
            metadata={"provider": engine.provider, "characters": len(text)},
        ) as generation,
    ):
        try:
            audio = await asyncio.to_thread(engine.speak, text)
        except SpeechUnavailable as e:
            generation.update(level="ERROR", status_message=str(e))
            raise
        generation.update(
            output={"audio_bytes": len(audio), "format": "mp3"},
            # Characters of the text sent: what TTS is billed on.
            usage_details={"input": len(text)},
            cost_details=pricing.tts_cost_details(engine.tts_model, len(text)),
        )
    return audio
