"""Prices of the LLM and speech calls, used to report the cost of each call in Langfuse.

A model that is not listed gets no cost rather than a guessed one.
"""

# USD per 1M tokens: (input, output). Figures given by the team, December 2026.
PRICES_USD_PER_MILLION = {
    "swiss-ai/Apertus-v1.5-70B": (0.82, 2.92),
}

# ElevenLabs API list prices in USD, same on every plan, excluding taxes.
# Source: https://elevenlabs.io/pricing/api, read 4 December 2026.
# Text to speech, per 1,000 characters of input text.
TTS_USD_PER_1K_CHARS = {
    "eleven_v4_turbo": 0.04,
    "eleven_v4": 0.08,
    "eleven_v3": 0.08,
    "eleven_v3_conversational": 0.04,
    "eleven_multilingual_v2": 0.08,
    "eleven_flash_v2_5": 0.04,
    "eleven_turbo_v2_5": 0.04,
}
# Speech to text (batch), per hour of audio, billed per second with no minimum.
# scribe_v1 is deprecated and no longer on the price list, so it has no cost.
STT_USD_PER_HOUR = {
    "scribe_v3": 0.20,
    "scribe_v2": 0.20,
}


def cost_details(model: str, input_tokens: int, output_tokens: int) -> dict[str, float] | None:
    """Cost of one LLM call in USD, or None if the model has no known price."""
    if model not in PRICES_USD_PER_MILLION:
        return None
    input_price, output_price = PRICES_USD_PER_MILLION[model]
    input_cost = input_tokens * input_price / 1_000_000
    output_cost = output_tokens * output_price / 1_000_000
    return {"input": input_cost, "output": output_cost, "total": input_cost + output_cost}


def tts_cost_details(model: str, characters: int) -> dict[str, float] | None:
    """Cost of one text-to-speech call in USD, or None if the model has no known price."""
    if model not in TTS_USD_PER_1K_CHARS:
        return None
    cost = characters * TTS_USD_PER_1K_CHARS[model] / 1_000
    return {"input": cost, "total": cost}


def stt_cost_details(model: str, audio_seconds: float) -> dict[str, float] | None:
    """Cost of one speech-to-text call in USD, or None if the model has no known price."""
    if model not in STT_USD_PER_HOUR:
        return None
    cost = audio_seconds * STT_USD_PER_HOUR[model] / 3_600
    return {"input": cost, "total": cost}
