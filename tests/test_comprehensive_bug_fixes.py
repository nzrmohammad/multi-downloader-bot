"""Regression tests for the comprehensive bug-fix pass."""
from __future__ import annotations

import zipfile
from datetime import timedelta
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest

from bot.db.models import AiUsageLog, SubscriptionPlan, UserSubscription, utcnow
from bot.db.repositories.user_repo import UserRepository
from bot.db.repositories.wallet_repo import WalletRepository
from bot.downloaders.base import DownloadContext, MediaMetadata
from bot.downloaders.providers.spotify import SpotifyDownloader
from bot.services.archive_service import safe_extract_archive
from bot.services.backup_service import _BACKUP_TABLES
from bot.services.bank_sms_parser import parse_deposit_sms
from bot.services.download_orchestrator import NoHealthyProxyError, run_with_resilience
from bot.services.dual_queue import acquire_queue_slot, get_dual_queue_stats
from bot.services.retention_service import run_winback_offers_once
from bot.services.user_admin_service import delete_admin_user


def test_bank_sms_rejects_outgoing_transfer_with_enteghal_be():
    outgoing = "برداشت: 500,000 ریال - انتقال به کارت 6037********9999 مانده 1,200,000 ریال"
    assert parse_deposit_sms(outgoing) is None
    incoming = "واریز: 500,000 ریال به حساب 1234 مانده 2,000,000 ریال"
    parsed = parse_deposit_sms(incoming)
    assert parsed is not None
    assert parsed.amount_toman == 50_000


@pytest.mark.asyncio
async def test_run_with_resilience_fails_closed_without_proxy(db_session_factory, tmp_path: Path):
    called = False

    async def _op(_ctx: DownloadContext) -> str:
        nonlocal called
        called = True
        return "should-not-run"

    async with db_session_factory() as session:
        with pytest.raises(NoHealthyProxyError):
            await run_with_resilience(
                session=session,
                platform_id="youtube",
                work_dir=tmp_path,
                user_id=123,
                allow_private_ig=False,
                ctx=DownloadContext(work_dir=tmp_path),
                operation=_op,
            )
    assert called is False


def test_safe_extract_archive_blocks_spoofed_zip_bomb(tmp_path: Path):
    zip_path = tmp_path / "bomb.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("big.txt", "A" * 200_000)
    dest = tmp_path / "out"
    with pytest.raises(ValueError, match="maximum allowed size"):
        safe_extract_archive(zip_path, dest, max_total_bytes=10_000)


@pytest.mark.asyncio
async def test_dual_queue_does_not_double_decrement_waiting_on_error():
    before = get_dual_queue_stats()["waiting_downloads"]
    with pytest.raises(RuntimeError, match="boom"):
        async with acquire_queue_slot("download"):
            raise RuntimeError("boom")
    after = get_dual_queue_stats()["waiting_downloads"]
    assert after == before


@pytest.mark.asyncio
async def test_spotify_thumbnail_download_returns_valid_result(tmp_path: Path):
    cover_file = tmp_path / "sp1_cover.jpg"
    cover_file.write_bytes(b"\xff\xd8\xff")
    meta = MediaMetadata(
        platform="spotify",
        media_id="sp1",
        source_url="https://open.spotify.com/track/sp1",
        title="Track",
        thumbnail_url="https://i.scdn.co/image/sp1",
    )
    from bot.downloaders.base import DownloadRequest

    req = DownloadRequest(
        url="https://open.spotify.com/track/sp1",
        quality="best",
        target_format="thumbnail",
        metadata=meta,
    )
    with patch(
        "bot.downloaders.providers.spotify.download_thumbnail",
        new=AsyncMock(return_value=cover_file),
    ):
        res = await SpotifyDownloader().download(
            req,
            DownloadContext(work_dir=tmp_path, proxy_url="http://1.2.3.4:8080"),
            AsyncMock(),
        )
    assert res.media_type == "photo"
    assert res.file_path == cover_file


def test_backup_tables_include_ai_usage_logs():
    table_names = {name for name, _, _ in _BACKUP_TABLES}
    assert "ai_usage_logs" in table_names


@pytest.mark.asyncio
async def test_delete_admin_user_clears_ai_usage_logs(db_session_factory):
    async with db_session_factory() as session:
        await UserRepository(session).get_or_create(8801, "deluser")
        await WalletRepository(session).get_wallet(8801)
        session.add(
            AiUsageLog(
                user_telegram_id=8801,
                provider="llm",
                model="gpt-4o-mini",
                units=500,
                estimated_cost_toman=100,
            )
        )
        await session.commit()

        deleted = await delete_admin_user(session, 8801)
        await session.commit()
        assert deleted is True


@pytest.mark.asyncio
async def test_winback_skips_users_with_active_subscription(db_session_factory):
    bot = AsyncMock()
    now = utcnow()
    async with db_session_factory() as session:
        await UserRepository(session).get_or_create(7701, "renewed")
        plan = SubscriptionPlan(
            slug="wb_plan",
            name_fa="تست",
            name_en="Test",
            price_toman=10_000,
            duration_days=30,
            daily_quota=10,
            max_quality="1080p",
            max_file_mb=500,
        )
        session.add(plan)
        await session.flush()
        session.add(
            UserSubscription(
                user_telegram_id=7701,
                plan_id=plan.id,
                status="expired",
                starts_at=now - timedelta(days=90),
                expires_at=now - timedelta(days=45),
            )
        )
        session.add(
            UserSubscription(
                user_telegram_id=7701,
                plan_id=plan.id,
                status="active",
                starts_at=now - timedelta(days=5),
                expires_at=now + timedelta(days=25),
            )
        )
        await session.commit()

        sent = await run_winback_offers_once(session, bot)
        assert sent == 0
        bot.send_message.assert_not_awaited()
