import asyncio
from typing import Any


async def main(event: dict, context: Any) -> dict:
    pass


def lambda_handler(event: dict, context: Any) -> dict:
    return asyncio.run(main(event, context))
