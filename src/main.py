"""Compatibility entry point for ``python src/main.py``."""

import asyncio

from better_morning.main import main


if __name__ == "__main__":
    asyncio.run(main())
