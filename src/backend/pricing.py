"""LLM token prices, used to report the cost of each call in Langfuse."""

# USD per 1M tokens: (input, output). Figures given by the team, December 2026.
# A model that is not listed gets no cost rather than a guessed one.
PRICES_USD_PER_MILLION = {
    "swiss-ai/Apertus-v1.5-70B": (0.82, 2.92),
}


def cost_details(model: str, input_tokens: int, output_tokens: int) -> dict[str, float] | None:
    """Cost of one call in USD, or None if the model has no known price."""
    if model not in PRICES_USD_PER_MILLION:
        return None
    input_price, output_price = PRICES_USD_PER_MILLION[model]
    input_cost = input_tokens * input_price / 1_000_000
    output_cost = output_tokens * output_price / 1_000_000
    return {"input": input_cost, "output": output_cost, "total": input_cost + output_cost}
