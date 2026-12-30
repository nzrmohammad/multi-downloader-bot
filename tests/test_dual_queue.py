"""Unit tests for smart dual-queue concurrency slots and Force Start bypass."""
from __future__ import annotations

import asyncio

import pytest

from bot.services import dual_queue


@pytest.mark.asyncio
async def test_dual_queue_separates_download_and_upload_slots(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("QUEUE_DOWNLOAD_LIMIT", "1")
    monkeypatch.setenv("QUEUE_UPLOAD_LIMIT", "1")
    dual_queue.get_settings.cache_clear()
    try:
        dl_entered = asyncio.Event()
        ul_entered = asyncio.Event()
        release_dl = asyncio.Event()

        async def _dl_task() -> None:
            async with dual_queue.acquire_queue_slot("download"):
                dl_entered.set()
                await release_dl.wait()

        async def _ul_task() -> None:
            async with dual_queue.acquire_queue_slot("upload"):
                ul_entered.set()

        t_dl = asyncio.create_task(_dl_task())
        await dl_entered.wait()

        # Upload slot must NOT be blocked by a saturated download slot.
        await asyncio.wait_for(_ul_task(), timeout=1.0)
        assert ul_entered.is_set()

        # Force Start must bypass the saturated download semaphore immediately.
        forced_ran = False
        async with dual_queue.acquire_queue_slot("download", force_start=True):
            forced_ran = True
        assert forced_ran

        release_dl.set()
        await t_dl
        stats = dual_queue.get_dual_queue_stats()
        assert stats["active_downloads"] == 0
        assert stats["active_uploads"] == 0
        assert stats["waiting_downloads"] == 0
        assert stats["waiting_uploads"] == 0
    finally:
        dual_queue.get_settings.cache_clear()


@pytest.mark.asyncio
async def test_dual_queue_cleans_counters_on_error():
    with pytest.raises(RuntimeError, match="boom"):
        async with dual_queue.acquire_queue_slot("upload"):
            raise RuntimeError("boom")
    stats = dual_queue.get_dual_queue_stats()
    assert stats["active_uploads"] == 0
    assert stats["waiting_uploads"] == 0
