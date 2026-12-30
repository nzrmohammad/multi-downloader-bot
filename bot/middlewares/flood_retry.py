"""Global aiogram client request middleware for automatic Telegram FLOOD_WAIT retries."""
from __future__ import annotations

import asyncio
import logging
from typing import Any

from aiogram import Bot
from aiogram.client.session.middlewares.base import BaseRequestMiddleware, NextRequestMiddlewareType
from aiogram.exceptions import TelegramRetryAfter
from aiogram.methods import TelegramMethod
from aiogram.methods.base import Response

logger = logging.getLogger(__name__)


class FloodWaitRetryMiddleware(BaseRequestMiddleware):
    """Automatically pause and retry Telegram API calls on HTTP 420 FLOOD_WAIT responses."""

    def __init__(self, *, max_retries: int = 3, max_wait_seconds: float = 30.0) -> None:
        self.max_retries = max(1, max_retries)
        self.max_wait_seconds = max(1.0, max_wait_seconds)

    async def __call__(
        self,
        make_request: NextRequestMiddlewareType[Any],
        bot: Bot,
        method: TelegramMethod[Any],
    ) -> Response[Any]:
        for attempt in range(self.max_retries):
            try:
                return await make_request(bot, method)
            except TelegramRetryAfter as exc:
                if attempt + 1 >= self.max_retries:
                    raise
                delay = min(self.max_wait_seconds, float(exc.retry_after) + 0.5)
                logger.warning(
                    "Telegram FLOOD_WAIT on %s: sleeping %.1fs (attempt %d/%d)",
                    type(method).__name__,
                    delay,
                    attempt + 1,
                    self.max_retries,
                )
                await asyncio.sleep(delay)
        raise RuntimeError("FloodWaitRetryMiddleware exhausted retries")
