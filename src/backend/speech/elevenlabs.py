"""ElevenLabs implementation of the speech interface (demo only, see speech/__init__.py)."""

import os
from functools import lru_cache

from elevenlabs.client import ElevenLabs
from elevenlabs.core.api_error import ApiError

from backend.speech import SpeechUnavailable, Transcript

# "Emilie - Pro", a native French voice from the ElevenLabs voice library, verified in
# French, German, Italian and English. A library voice is slow on its first request
# (about 10 s): see warm_up().
DEFAULT_VOICE_ID = "i6ke7jvmGEVUyV4zjSaT"
# Low latency (about 0.7 s for a sentence) and more natural than the v2 models.
TTS_MODEL = "eleven_v4_turbo"
STT_MODEL = "scribe_v1"
TIMEOUT_S = 30


class ElevenLabsSpeech:
    provider = "ElevenLabs"
    stt_model = STT_MODEL
    tts_model = TTS_MODEL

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
            raise SpeechUnavailable(f"ElevenLabs STT failed: {_describe(e)}") from e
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
            raise SpeechUnavailable(f"ElevenLabs TTS failed: {_describe(e)}") from e


def _describe(error: Exception) -> str:
    # ApiError's repr is empty: the status and body say what went wrong (bad model, quota…).
    if isinstance(error, ApiError):
        return f"HTTP {error.status_code}: {str(error.body)[:300]}"
    return repr(error)


@lru_cache(maxsize=1)
def provider() -> ElevenLabsSpeech:
    key = os.getenv("ELEVENLABS_API_KEY")
    if not key:
        raise SpeechUnavailable("ELEVENLABS_API_KEY is not set")
    return ElevenLabsSpeech(key, os.getenv("ELEVENLABS_VOICE_ID") or DEFAULT_VOICE_ID)
