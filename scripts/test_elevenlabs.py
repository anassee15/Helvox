# /// script
# requires-python = ">=3.11"
# dependencies = ["elevenlabs", "python-dotenv"]
# ///
"""Smoke test for ElevenLabs TTS + STT (hackathon speech layer), via the official SDK.

Usage:
    uv run scripts/test_elevenlabs.py                      # TTS -> mp3, then STT round-trip
    uv run scripts/test_elevenlabs.py --text "Guten Tag"   # custom text
    uv run scripts/test_elevenlabs.py --stt-only rec.m4a   # transcribe an existing file

Env (.env): ELEVENLABS_API_KEY, optional ELEVENLABS_VOICE_ID.
"""

import argparse
import os
import sys
import time
from pathlib import Path

from dotenv import load_dotenv
from elevenlabs.client import ElevenLabs
from elevenlabs.core.api_error import ApiError

DEFAULT_VOICE_ID = "JBFqnCBsd6RMkjVDRZzb"  # "George", premade multilingual voice
TTS_MODEL = "eleven_multilingual_v2"
STT_MODEL = "scribe_v1"
TIMEOUT_S = 30

DEFAULT_TEXT = (
    "Bonjour, je suis Helvox. Votre parcelle à Lausanne se trouve en zone mixte "
    "de moyenne densité. Ces informations sont indicatives ; adressez-vous à la "
    "Commune de Lausanne pour toute décision."
)


def tts(client: ElevenLabs, text: str, voice_id: str, out: Path) -> None:
    t0 = time.perf_counter()
    audio = client.text_to_speech.convert(
        text=text,
        voice_id=voice_id,
        model_id=TTS_MODEL,
        output_format="mp3_44100_128",
    )
    data = b"".join(audio)  # SDK returns an iterator of byte chunks
    out.write_bytes(data)
    print(f"[TTS] {len(data) / 1024:.1f} KB -> {out} ({time.perf_counter() - t0:.2f}s)")


def stt(client: ElevenLabs, audio: Path) -> str:
    t0 = time.perf_counter()
    with audio.open("rb") as f:
        result = client.speech_to_text.convert(file=f, model_id=STT_MODEL)
    print(
        f"[STT] lang={result.language_code} "
        f"(p={result.language_probability}) ({time.perf_counter() - t0:.2f}s)"
    )
    return result.text


def main() -> int:
    load_dotenv()
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--text", default=DEFAULT_TEXT)
    p.add_argument("--voice", default=os.getenv("ELEVENLABS_VOICE_ID") or DEFAULT_VOICE_ID)
    p.add_argument("--out", type=Path, default=Path("data/elevenlabs_test.mp3"))
    p.add_argument("--stt-only", type=Path, metavar="AUDIO", help="only transcribe this file")
    args = p.parse_args()

    key = os.getenv("ELEVENLABS_API_KEY")
    if not key:
        print("ELEVENLABS_API_KEY missing in .env", file=sys.stderr)
        return 1

    client = ElevenLabs(api_key=key, timeout=TIMEOUT_S)
    try:
        if args.stt_only:
            audio = args.stt_only
        else:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            tts(client, args.text, args.voice, args.out)
            audio = args.out
        print(f"[STT] text: {stt(client, audio)}")
    except ApiError as e:
        print(f"ElevenLabs API error {e.status_code}: {e.body}", file=sys.stderr)
        return 1
    except Exception as e:  # network errors, timeouts
        print(f"Error: {e!r}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
