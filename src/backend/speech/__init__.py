"""Speech layer: STT (audio -> text) and TTS (text -> audio), behind a swappable interface.

ElevenLabs is a hackathon convenience. Another provider (an open, self-hosted
model) only has to implement `STT` and `TTS` and be returned by `stt()` / `tts()`.
Only audio and the reply text go to the speech provider: the reasoning stays
on public infrastructure, and the text chat works without any of this.
"""

import os
import re
from dataclasses import dataclass
from typing import Protocol


class SpeechUnavailable(Exception):
    """The speech provider is not configured or could not be reached."""


@dataclass
class Transcript:
    text: str
    language: str | None = None  # ISO 639-3 code as given by the provider, e.g. "fra"


class STT(Protocol):
    def transcribe(self, audio: bytes, mime_type: str) -> Transcript: ...


class TTS(Protocol):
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
