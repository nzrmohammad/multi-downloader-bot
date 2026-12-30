"""Tests for post-commit notifications, SQL report aggregation, HTTP client pooling, and AdminLog pagination."""
from __future__ import annotations

import json
from datetime import timedelta
from unittest.mock import AsyncMock, patch

import pytest
from aiohttp.test_utils import make_mocked_request

from bot.common.http_pool import close_pooled_http_clients, get_pooled_http_client
from bot.db.models import (
    AdminLog,
    CryptoInvoice,
    DownloadJob,
    MediaCache,
    SubscriptionPlan,
    UserSubscription,
    WalletLedger,
    utcnow,
)
from bot.db.repositories.user_repo import UserRepository
from bot.db.repositories.wallet_repo import WalletRepository
from bot.services.reports_service import compute_dashboard_analytics, compute_detailed_admin_report
from bot.services.retention_service import run_wallet_auto_renew_once
from bot.services.scheduler import flush_pending_notifications, run_expiry_and_autorenew_once
from bot.web.routes_admin import handle_list_audit_logs


@pytest.mark.asyncio
async def test_pooled_http_client_reuses_and_isolates_proxies():
    c1 = get_pooled_http_client(timeout=12.0)
    c2 = get_pooled_http_client(timeout=12.0)
    c_proxy = get_pooled_http_client(proxy_url="http://127.0.0.1:8888", timeout=12.0)
    assert c1 is c2
    assert c1 is not c_proxy
    await close_pooled_http_clients()
    assert c1.is_closed
    assert c_proxy.is_closed


@pytest.mark.asyncio
async def test_expiry_and_wallet_autorenew_defer_notifications_until_flush(db_session_factory):
    bot = AsyncMock()
    now = utcnow()
    async with db_session_factory() as session:
        plan = SubscriptionPlan(
            slug="pro-post-commit",
            name_fa="پرو",
            name_en="Pro",
            price_toman=10_000,
            duration_days=30,
            daily_quota=50,
            is_active=True,
        )
        session.add(plan)
        await session.flush()

        await UserRepository(session).get_or_create(770001)
        await WalletRepository(session).adjust_balance(770001, 50_000, kind="topup", note="seed")
        sub = UserSubscription(
            user_telegram_id=770001,
            plan_id=plan.id,
            status="active",
            expires_at=now + timedelta(hours=6),
            auto_renew=True,
            reminded_before_expiry=False,
        )
        session.add(sub)
        await session.commit()

    pending: list[tuple[int, str, str | None]] = []
    async with db_session_factory() as session:
        stats = await run_expiry_and_autorenew_once(session, bot, pending_notifications=pending)
        assert stats["reminded"] == 1
        renewed = await run_wallet_auto_renew_once(session, bot, pending_notifications=pending)
        assert renewed == 1
        # Nothing sent before commit/flush
        bot.send_message.assert_not_awaited()
        assert len(pending) == 2
        await session.commit()

    await flush_pending_notifications(bot, pending)
    assert bot.send_message.await_count == 2


@pytest.mark.asyncio
async def test_sql_aggregated_reports_match_expected_metrics(db_session_factory):
    now = utcnow()
    async with db_session_factory() as session:
        await UserRepository(session).get_or_create(880001)
        await UserRepository(session).get_or_create(880002)
        session.add_all(
            [
                DownloadJob(
                    job_uid="j-r1",
                    user_telegram_id=880001,
                    source_url="https://example.com/1",
                    platform="youtube",
                    status="done",
                    file_size_bytes=1000,
                    created_at=now,
                ),
                DownloadJob(
                    job_uid="j-r2",
                    user_telegram_id=880001,
                    source_url="https://example.com/2",
                    platform="youtube",
                    status="failed",
                    file_size_bytes=500,
                    created_at=now,
                ),
                DownloadJob(
                    job_uid="j-r3",
                    user_telegram_id=880002,
                    source_url="https://example.com/3",
                    platform="instagram",
                    status="done",
                    file_size_bytes=3000,
                    created_at=now,
                ),
                MediaCache(
                    media_key="mk1",
                    platform="youtube",
                    quality="720p",
                    target_format="mp4",
                    media_type="video",
                    title="cached vid",
                    telegram_file_id="fid1",
                    file_size_bytes=2000,
                    hits=4,
                ),
                CryptoInvoice(
                    code="CR1",
                    user_telegram_id=880001,
                    coin="TON",
                    wallet_address="addr",
                    amount_toman=25_000,
                    expected_coin_amount="1.5",
                    status="paid",
                    expires_at=now + timedelta(hours=1),
                ),
                WalletLedger(
                    user_telegram_id=880001,
                    delta=40_000,
                    balance_after=40_000,
                    kind="topup",
                    note="card",
                    created_at=now,
                ),
            ]
        )
        await session.commit()

    async with db_session_factory() as session:
        detailed = await compute_detailed_admin_report(session, days=7)
        dash = await compute_dashboard_analytics(session)

    pb = {row["platform"]: row for row in detailed["platform_breakdown"]}
    assert pb["youtube"]["total"] == 2
    assert pb["youtube"]["done"] == 1
    assert pb["youtube"]["failed"] == 1
    assert pb["instagram"]["total_bytes"] == 3000
    assert detailed["cache_savings"]["cached_entries"] == 1
    assert detailed["cache_savings"]["total_cache_hits"] == 3
    assert detailed["cache_savings"]["saved_bytes_estimate"] == 6000
    assert detailed["revenue_breakdown"]["crypto_paid_count"] == 1
    assert detailed["revenue_breakdown"]["crypto_toman"] == 25_000
    assert {u["telegram_id"] for u in detailed["top_users"]} == {880001, 880002}
    assert dash["kpis"]["cache_hits"] == 3
    assert dash["kpis"]["cache_saved_bytes"] == 6000


@pytest.mark.asyncio
async def test_audit_logs_pagination_and_sql_search_beyond_100(db_session_factory):
    async with db_session_factory() as session:
        session.add(
            AdminLog(admin_telegram_id=100, action="old_needle_action", target="user:1", details={})
        )
        for i in range(120):
            session.add(
                AdminLog(admin_telegram_id=100, action="bulk_action", target=f"item:{i}", details={})
            )
        await session.commit()

    req_page1 = make_mocked_request("GET", "/api/admin/audit-logs?limit=20&offset=0")
    req_page1.app["session_factory"] = db_session_factory
    req_search = make_mocked_request("GET", "/api/admin/audit-logs?q=old_needle&limit=10")
    req_search.app["session_factory"] = db_session_factory

    with patch("bot.web.routes_admin.require_admin_access", new=AsyncMock(return_value={"id": 100})):
        r1 = await handle_list_audit_logs(req_page1)
        rs = await handle_list_audit_logs(req_search)

    d1 = json.loads(r1.body.decode("utf-8"))
    ds = json.loads(rs.body.decode("utf-8"))
    assert d1["total"] == 121
    assert len(d1["logs"]) == 20
    assert d1["has_next"] is True
    assert ds["total"] == 1
    assert ds["has_next"] is False
    assert ds["logs"][0]["action"] == "old_needle_action"
