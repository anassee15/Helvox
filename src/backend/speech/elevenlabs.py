"""ElevenLabs implementation of the speech interface (demo only, see speech/__init__.py)."""

import os
from functools import lru_cache

from elevenlabs.client import ElevenLabs

from backend.speech import SpeechUnavailable, Transcript

DEFAULT_VOICE_ID = "JBFqnCBsd6RMkjVDRZzb"  # "George", premade multilingual voice
TTS_MODEL = "eleven_multilingual_v2"  # FR/DE/IT from the same voice
STT_MODEL = "scribe_v1"
TIMEOUT_S = 30


class ElevenLabsSpeech:
    def __init__(self, api_key: str, voice_id: str):
        self._client = ElevenLabs(api_key=api_key, timeout=TIMEOUT_S)
        self._voice_id = voice_id

    def transcribe(self, audio: bytes, mime_type: str) -> Transcript:
        try:
            result = self._client.speech_to_text.convert(
                file=("speech", audio, mime_type),
                model_id=STT_MODEL,
                tag_audio_events=False,  # no "(rires)" in the question sent to the agent
            )
        except Exception as e:  # API errors, network, timeout
            raise SpeechUnavailable(f"ElevenLabs STT failed: {e!r}") from e
        return Transcript(text=(result.text or "").strip(), language=result.language_code)

    def speak(self, text: str) -> bytes:
        try:
            chunks = self._client.text_to_speech.convert(
                voice_id=self._voice_id,
                text=text,
                model_id=TTS_MODEL,
                output_format="mp3_44100_128",
            )
            return b"".join(chunks)  # the SDK yields byte chunks
        except Exception as e:
            raise SpeechUnavailable(f"ElevenLabs TTS failed: {e!r}") from e


@lru_cache(maxsize=1)
def provider() -> ElevenLabsSpeech:
    key = os.getenv("ELEVENLABS_API_KEY")
    if not key:
        raise SpeechUnavailable("ELEVENLABS_API_KEY is not set")
    return ElevenLabsSpeech(key, os.getenv("ELEVENLABS_VOICE_ID") or DEFAULT_VOICE_ID)
