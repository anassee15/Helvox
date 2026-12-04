"""The Langfuse client shared by the backend.

Code that traces calls `tracing.langfuse()` and uses the Langfuse SDK directly
(start_as_current_observation with the agent, chain, generation, tool and
guardrail types). This module only builds that one client, because two
settings must apply to every trace:

- without Langfuse keys, tracing is off and every observation is a no-op;
- message content is sent in clear text to debug the product: use test data
  only. LANGFUSE_CAPTURE_CONTENT=false masks inputs, outputs and metadata
  (error messages are never masked).
"""

import os
from functools import lru_cache
from typing import Any

from langfuse import Langfuse

MASKED = "[masked]"


def is_enabled() -> bool:
    return bool(os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY"))


def captures_content() -> bool:
    return os.getenv("LANGFUSE_CAPTURE_CONTENT", "").strip().lower() != "false"


def _mask(*, data: Any, **_: Any) -> Any:
    return data if captures_content() else MASKED


@lru_cache(maxsize=1)
def langfuse() -> Langfuse:
    # Built on first use, after .env is loaded. Reads the keys and LANGFUSE_BASE_URL.
    return Langfuse(mask=_mask, tracing_enabled=is_enabled())


def shutdown() -> None:
    """Send the pending traces before the process exits."""
    if langfuse.cache_info().currsize:
        langfuse().shutdown()
