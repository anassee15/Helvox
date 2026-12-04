"""Check the Skilder MCP connection: learn the configured skills and list the agent's tools.

    PYTHONPATH=src uv run python scripts/test_skilder.py
"""

import asyncio
import time

from dotenv import load_dotenv

from backend import skilder


async def main() -> None:
    load_dotenv()
    t0 = time.perf_counter()
    async with skilder.connect() as toolbox:
        print(f"Session ready in {time.perf_counter() - t0:.1f}s. Tools given to the agent:")
        for tool in toolbox.openai_tools:
            fn = tool["function"]
            print(f"- {fn['name']}: {fn['description'][:100]}")
        print(f"\nSkill instructions added to the prompt: {len(toolbox.instructions)} characters")


if __name__ == "__main__":
    asyncio.run(main())
