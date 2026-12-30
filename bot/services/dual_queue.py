"""Smart dual-queue concurrency control separating download and upload slots (with Force Start bypass)."""
from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Literal

from bot.config import get_settings

QueueStage = Literal["download", "upload"]

_LOOP_SEMS: dict[tuple[int, QueueStage, int], asyncio.Semaphore] = {}
_STATS: dict[str, int] = {
    "active_downloads": 0,
    "active_uploads": 0,
    "waiting_downloads": 0,
    "waiting_uploads": 0,
}


def _stage_limit(stage: QueueStage) -> int:
    settings = get_settings()
    raw = settings.QUEUE_DOWNLOAD_LIMIT if stage == "download" else settings.QUEUE_UPLOAD_LIMIT
    return max(1, min(32, int(raw or 1)))


def _get_semaphore(stage: QueueStage, limit: int) -> asyncio.Semaphore:
    loop = asyncio.get_running_loop()
    key = (id(loop), stage, limit)
    sem = _LOOP_SEMS.get(key)
    if sem is None:
        # Prune stale keys from closed loops safely
        if len(_LOOP_SEMS) > 32:
            _LOOP_SEMS.clear()
        sem = asyncio.Semaphore(limit)
        _LOOP_SEMS[key] = sem
    return sem


@asynccontextmanager
async def acquire_queue_slot(
    stage: QueueStage,
    *,
    force_start: bool = False,
) -> AsyncIterator[None]:
    """Acquire a download or upload concurrency slot, bypassing wait when `force_start=True`."""
    active_key = "active_downloads" if stage == "download" else "active_uploads"
    waiting_key = "waiting_downloads" if stage == "download" else "waiting_uploads"
    if force_start:
        _STATS[active_key] += 1
        try:
            yield
        finally:
            _STATS[active_key] = max(0, _STATS[active_key] - 1)
        return

    sem = _get_semaphore(stage, _stage_limit(stage))
    _STATS[waiting_key] += 1
    acquired = False
    try:
        async with sem:
            acquired = True
            _STATS[waiting_key] = max(0, _STATS[waiting_key] - 1)
            _STATS[active_key] += 1
            try:
                yield
            finally:
                _STATS[active_key] = max(0, _STATS[active_key] - 1)
    except BaseException:
        if not acquired:
            _STATS[waiting_key] = max(0, _STATS[waiting_key] - 1)
        raise


def get_dual_queue_stats() -> dict[str, int]:
    """Return live download/upload concurrency counts and configured limits."""
    return {
        "download_limit": _stage_limit("download"),
        "upload_limit": _stage_limit("upload"),
        **_STATS,
    }
