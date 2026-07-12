"""Single entry point for all schnittDemo voice bots.

Usage:
    python -m bot -u <room_url> -t <token>

Bot names are defined in bot_configs.py BOT_CONFIGS.
"""

import argparse
import asyncio

from core.pipeline import build_and_run_bot


async def main():
    parser = argparse.ArgumentParser(description="SchnittDemo Voice Bot")
    parser.add_argument(
        "-u", "--url", type=str, required=True,
        help="URL of the Daily room to join",
    )
    parser.add_argument(
        "-t", "--token", type=str, required=False,
        help="Daily room token",
    )

    args = parser.parse_args()

    await build_and_run_bot()
        

if __name__ == "__main__":
    asyncio.run(main())
