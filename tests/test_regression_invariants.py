"""Automated architectural invariants & regression tests to prevent bug recurrence."""
from __future__ import annotations

import inspect
import re
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from aiogram.types import PreCheckoutQuery
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from bot.db.models import (
    Base,
    Coupon,
    CryptoInvoice,
    GiftCode,
    GiftRedemption,
    Order,
    ProcessedBankSMS,
    SubscriptionPlan,
    TopupRequest,
    UserSubscription,
    WalletLedger,
    utcnow,
)
from bot.db.repositories.user_repo import UserRepository
from bot.db.repositories.wallet_repo import WalletRepository
from bot.downloaders.fallback_engine import fetch_via_fallback
from bot.handlers.payment_stars import stars_successful_payment
from bot.middlewares.access_gate import AccessGateMiddleware
from bot.middlewares.ban_check import BanCheckMiddleware
from bot.middlewares.rate_limit import RateLimitMiddleware
from bot.services import backup_service, user_admin_service
from bot.services.access_policy_service import update_access_policy
from bot.services.birthday_service import claim_birthday_gift
from bot.services.engagement_service import create_shared_payment_link, settle_shared_payment_link
from bot.services.media_tools_service import fetch_song_lyrics
from bot.services.provider_health import run_platform_proxy_matrix, run_synthetic_canary_check
from bot.services.purchase_service import purchase_subscription

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_all_user_fk_tables_covered_by_backup_and_admin_delete():
    """Every table referencing users.telegram_id must be in _BACKUP_TABLES and delete_admin_user."""
    backup_models = {model for _, model, _ in backup_service._BACKUP_TABLES}
    delete_src = inspect.getsource(user_admin_service.delete_admin_user)

    excluded_tables = {"download_jobs"}  # controlled explicitly via purge_downloads flag
    missing_from_backup: list[str] = []
    missing_from_delete: list[str] = []

    mapper_by_table = {m.local_table.name: m.class_ for m in Base.registry.mappers}
    for tbl_name, table in Base.metadata.tables.items():
        if tbl_name in excluded_tables:
            continue
        refs_user = any(
            fk.column.table.name == "users" and fk.column.name == "telegram_id"
            for fk in table.foreign_keys
        )
        if not refs_user:
            continue
        model_cls = mapper_by_table.get(tbl_name)
        if model_cls is not None and model_cls not in backup_models:
            missing_from_backup.append(tbl_name)
        if model_cls is not None and model_cls.__name__ not in delete_src:
            missing_from_delete.append(f"{tbl_name} ({model_cls.__name__})")

    assert not missing_from_backup, f"Tables missing from _BACKUP_TABLES: {missing_from_backup}"
    assert not missing_from_delete, f"Tables missing from delete_admin_user: {missing_from_delete}"


def test_no_direct_ip_source_address_in_downloaders():
    """Enforce Proxy-Only Law: never bind yt-dlp to direct IPv4 0.0.0.0."""
    offenders: list[str] = []
    for path in (REPO_ROOT / "bot" / "downloaders").rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        if re.search(r'source_address["\']?\s*[:=]\s*["\']0\.0\.0\.0["\']', text):
            offenders.append(str(path.relative_to(REPO_ROOT)))
    assert not offenders, f"Direct IP egress found in: {offenders}"


def test_no_empty_ternary_ui_regressions_in_frontend():
    """Prevent accidental empty-string icon/emoji stripping ternaries in TSX."""
    pat = re.compile(r'\?\s*""\s*:\s*""')
    offenders: list[str] = []
    for path in (REPO_ROOT / "frontend" / "src").rglob("*.tsx"):
        text = path.read_text(encoding="utf-8")
        if pat.search(text):
            offenders.append(str(path.relative_to(REPO_ROOT)))
    assert not offenders, f"Empty ternary leftovers found in: {offenders}"


def test_watcher_moderation_callbacks_have_handlers():
    """Ensure mod:approve:* and mod:reject:* emitted by watcher_service are handled."""
    handler_text = "\n".join(
        p.read_text(encoding="utf-8") for p in (REPO_ROOT / "bot" / "handlers").rglob("*.py")
    )
    assert "mod:(approve|reject)" in handler_text or ("mod:approve:" in handler_text and "mod:reject:" in handler_text)


@pytest.mark.asyncio
async def test_db_uniqueness_constraints_crypto_topup_ledger_sms(db_session_factory):
    now = utcnow()
    async with db_session_factory() as session:
        await UserRepository(session).get_or_create(5001, "u5001")
        await UserRepository(session).get_or_create(5002, "u5002")

        # 1) CryptoInvoice.tx_hash unique (multiple NULLs allowed)
        session.add_all(
            [
                CryptoInvoice(
                    code="INV1", user_telegram_id=5001, coin="TRX", amount_toman=10_000,
                    expected_coin_amount="1.0", wallet_address="T1", status="pending",
                    tx_hash=None, expires_at=now + timedelta(hours=1),
                ),
                CryptoInvoice(
                    code="INV2", user_telegram_id=5001, coin="TRX", amount_toman=10_000,
                    expected_coin_amount="1.0", wallet_address="T1", status="pending",
                    tx_hash=None, expires_at=now + timedelta(hours=1),
                ),
                CryptoInvoice(
                    code="INV3", user_telegram_id=5001, coin="TRX", amount_toman=10_000,
                    expected_coin_amount="1.0", wallet_address="T1", status="paid",
                    tx_hash="HASH_DUP", expires_at=now + timedelta(hours=1),
                ),
            ]
        )
        await session.flush()
        with pytest.raises(IntegrityError):
            async with session.begin_nested():
                session.add(
                    CryptoInvoice(
                        code="INV4", user_telegram_id=5002, coin="TRX", amount_toman=10_000,
                        expected_coin_amount="1.0", wallet_address="T1", status="paid",
                        tx_hash="HASH_DUP", expires_at=now + timedelta(hours=1),
                    )
                )
                await session.flush()

        # 2) TopupRequest.tracking_code unique (multiple NULLs allowed)
        t1 = TopupRequest(user_telegram_id=5001, amount=50_000, tracking_code=None)
        t2 = TopupRequest(user_telegram_id=5001, amount=50_000, tracking_code=None)
        t3 = TopupRequest(user_telegram_id=5001, amount=50_000, tracking_code="TRK-999")
        session.add_all([t1, t2, t3])
        await session.flush()
        with pytest.raises(IntegrityError):
            async with session.begin_nested():
                session.add(TopupRequest(user_telegram_id=5002, amount=50_000, tracking_code="TRK-999"))
                await session.flush()

        # 3) WalletLedger partial unique index for stars & birthday_gift
        session.add(
            WalletLedger(user_telegram_id=5001, delta=1000, balance_after=1000, kind="stars", reference="CH-1")
        )
        await session.flush()
        with pytest.raises(IntegrityError):
            async with session.begin_nested():
                session.add(
                    WalletLedger(user_telegram_id=5002, delta=1000, balance_after=1000, kind="stars", reference="CH-1")
                )
                await session.flush()

        # 4) ProcessedBankSMS unique hash
        session.add(ProcessedBankSMS(sms_hash="abc" * 20, matched_topup_id=t3.id))
        await session.flush()
        with pytest.raises(IntegrityError):
            async with session.begin_nested():
                session.add(ProcessedBankSMS(sms_hash="abc" * 20))
                await session.flush()


@pytest.mark.asyncio
async def test_stars_rejects_empty_and_duplicate_charge_id(db_session_factory):
    bot = AsyncMock()
    async with db_session_factory() as session:
        await UserRepository(session).get_or_create(5101, "starsu")
        from bot.services.app_settings_service import update_store_settings

        await update_store_settings(session, {"stars_enabled": True, "stars_rate_toman": 1000})
        await session.commit()

        empty_msg = SimpleNamespace(
            from_user=SimpleNamespace(id=5101),
            successful_payment=SimpleNamespace(
                currency="XTR", total_amount=10, telegram_payment_charge_id="", invoice_payload="stars:5101"
            ),
            answer=AsyncMock(),
        )
        await stars_successful_payment(empty_msg, bot, session)
        w = await WalletRepository(session).get_wallet(5101)
        assert w.balance == 0

        good_msg = SimpleNamespace(
            from_user=SimpleNamespace(id=5101),
            successful_payment=SimpleNamespace(
                currency="XTR", total_amount=10, telegram_payment_charge_id="CHARGE_UNIQUE_1", invoice_payload="stars:5101"
            ),
            answer=AsyncMock(),
        )
        await stars_successful_payment(good_msg, bot, session)
        await stars_successful_payment(good_msg, bot, session)
        w = await WalletRepository(session).get_wallet(5101)
        assert w.balance == 10_000


@pytest.mark.asyncio
async def test_middlewares_reject_precheckout_explicitly(db_session_factory):
    async with db_session_factory() as session:
        # BanCheckMiddleware
        u = await UserRepository(session).get_or_create(5201, "banned")
        u.is_banned = True
        await session.flush()
        pq_ban = SimpleNamespace(
            __class__=PreCheckoutQuery,
            from_user=SimpleNamespace(id=5201),
            answer=AsyncMock(),
        )
        # Use real PreCheckoutQuery check via helper mock subclass
        pq_ban = PreCheckoutQuery(
            id="pq1", from_user=dict(id=5201, is_bot=False, first_name="B"),
            currency="XTR", total_amount=10, invoice_payload="stars:5201",
        )
        ans_ban = AsyncMock()
        object.__setattr__(pq_ban, "answer", ans_ban)
        await BanCheckMiddleware()(AsyncMock(), pq_ban, {"session": session})
        ans_ban.assert_awaited_once()
        assert ans_ban.await_args.kwargs["ok"] is False

        # RateLimitMiddleware
        rl = RateLimitMiddleware(max_events=0, window_seconds=10.0)
        pq_rl = PreCheckoutQuery(
            id="pq2", from_user=dict(id=5202, is_bot=False, first_name="R"),
            currency="XTR", total_amount=10, invoice_payload="stars:5202",
        )
        ans_rl = AsyncMock()
        object.__setattr__(pq_rl, "answer", ans_rl)
        await rl(AsyncMock(), pq_rl, {"session": session})
        ans_rl.assert_awaited_once()
        assert ans_rl.await_args.kwargs["ok"] is False

        # AccessGateMiddleware (maintenance mode)
        await update_access_policy(session, maintenance_mode=True)
        pq_gate = PreCheckoutQuery(
            id="pq3", from_user=dict(id=5203, is_bot=False, first_name="G"),
            currency="XTR", total_amount=10, invoice_payload="stars:5203",
        )
        ans_gate = AsyncMock()
        object.__setattr__(pq_gate, "answer", ans_gate)
        await AccessGateMiddleware()(AsyncMock(), pq_gate, {"session": session})
        ans_gate.assert_awaited_once()
        assert ans_gate.await_args.kwargs["ok"] is False


@pytest.mark.asyncio
async def test_purchase_and_shared_paylink_rollback_stock_and_coupon_on_failure(db_session_factory):
    async with db_session_factory() as session:
        await UserRepository(session).get_or_create(5301, "buyer1")
        await UserRepository(session).get_or_create(5302, "payer2")
        await WalletRepository(session).adjust_balance(5301, 200_000, kind="admin_adjust", note="seed")

        plan = SubscriptionPlan(
            slug="limited_rb", name_fa="محدود", name_en="Limited",
            price_toman=100_000, duration_days=30, daily_quota=10,
            max_quality="1080p", max_file_mb=500, max_purchases=5, purchases_count=0,
        )
        coupon = Coupon(code="ONEUSE", discount_percent=10, max_uses=1, used_count=0, is_active=True)
        session.add_all([plan, coupon])
        await session.flush()

        # Shared paylink with insufficient payer balance must rollback stock & coupon
        link_res = await create_shared_payment_link(session, 5301, plan.id, coupon_code="ONEUSE")
        assert link_res["ok"] is True
        settle = await settle_shared_payment_link(session, link_res["code"], 5302)
        assert settle["ok"] is False
        await session.refresh(plan)
        await session.refresh(coupon)
        assert plan.purchases_count == 0
        assert coupon.used_count == 0

        # purchase_subscription with exhausted coupon must rollback limited stock
        coupon.used_count = 1
        await session.flush()
        res = await purchase_subscription(session, 5301, plan.id, coupon_code="ONEUSE")
        assert res.ok is False
        await session.refresh(plan)
        assert plan.purchases_count == 0


@pytest.mark.asyncio
async def test_proxy_only_fail_closed_helpers(db_session_factory, tmp_path: Path):
    assert await fetch_via_fallback("https://youtube.com/watch?v=abc", tmp_path, proxy_url=None) is None
    assert await fetch_song_lyrics("Test", "Artist", proxy_url=None) is None

    async with db_session_factory() as session:
        from bot.db.models import ProviderConfig

        session.add(ProviderConfig(platform_id="youtube", display_name="YouTube", is_enabled=True))
        await session.flush()
        res = await run_synthetic_canary_check(session)
        assert "youtube" in res
        for _pid, info in res.items():
            assert info["ok"] is False

        matrix = await run_platform_proxy_matrix(session, "youtube")
        assert matrix["direct"]["ok"] is False
        assert matrix["direct"]["reason"] == "policy_disabled"


@pytest.mark.asyncio
async def test_backup_merge_remaps_plan_and_gift_code_ids(db_session_factory, tmp_path: Path):
    async with db_session_factory() as session:
        await UserRepository(session).get_or_create(5401, "bkp_u")
        local_plan = SubscriptionPlan(
            slug="gold_remap", name_fa="طلایی", name_en="Gold",
            price_toman=50_000, duration_days=30, daily_quota=50,
            max_quality="1080p", max_file_mb=500,
        )
        local_gift = GiftCode(code="GIFT_REMAP", bonus_downloads=5, bonus_days=0, max_uses=5)
        session.add_all([local_plan, local_gift])
        await session.commit()
        local_plan_id = local_plan.id
        local_gift_id = local_gift.id

        # Simulate backup from another DB where plan_id=999 and gift_code_id=888
        now = utcnow()
        fake_sub = UserSubscription(
            user_telegram_id=5401, plan_id=999, status="active",
            starts_at=now, expires_at=now + timedelta(days=30),
        )
        fake_order = Order(
            user_telegram_id=5401, plan_id=999, plan_name="Gold", amount=50_000, status="paid",
        )
        fake_redemp = GiftRedemption(gift_code_id=888, user_telegram_id=5401)
        backup_plan = {
            "id": 999, "slug": "gold_remap", "name_fa": "طلایی", "name_en": "Gold",
            "price_toman": 50_000, "duration_days": 30, "daily_quota": 50,
            "max_quality": "1080p", "max_file_mb": 500,
        }
        backup_gift = {
            "id": 888, "code": "GIFT_REMAP", "bonus_downloads": 5, "bonus_days": 0, "max_uses": 5,
        }
        snapshot = {
            "plans": [backup_plan],
            "gift_codes": [backup_gift],
            "subscriptions": [backup_service._serialize_row(fake_sub, UserSubscription)],
            "orders": [backup_service._serialize_row(fake_order, Order)],
            "gift_redemptions": [backup_service._serialize_row(fake_redemp, GiftRedemption)],
        }
        import hashlib
        import io
        import json
        import zipfile

        raw_json = json.dumps(snapshot, default=str)
        secret = backup_service._resolve_backup_secret(None)
        manifest = {
            "schema_version": 2,
            "exported_at": now.isoformat(),
            "counts": {k: len(v) for k, v in snapshot.items()},
            "sha256": hashlib.sha256(raw_json.encode("utf-8")).hexdigest(),
        }
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("backup_encrypted.fernet", backup_service.encrypt_secret(raw_json, secret))
            zf.writestr("manifest.json", json.dumps(manifest))

        await backup_service.restore_encrypted_backup(session, buf.getvalue(), mode="merge")
        await session.commit()

        sub_row = (await session.execute(select(UserSubscription).where(UserSubscription.user_telegram_id == 5401))).scalar_one()
        ord_row = (await session.execute(select(Order).where(Order.user_telegram_id == 5401))).scalar_one()
        red_row = (await session.execute(select(GiftRedemption).where(GiftRedemption.user_telegram_id == 5401))).scalar_one()
        assert sub_row.plan_id == local_plan_id
        assert ord_row.plan_id == local_plan_id
        assert red_row.gift_code_id == local_gift_id


@pytest.mark.asyncio
async def test_birthday_claim_idempotent_and_multi_user_safe(db_session_factory, monkeypatch):
    from bot.services.birthday_service import _jalali_today, set_birthday_reward_config

    today_j = _jalali_today("Asia/Tehran")
    bday_str = f"1375-{today_j.month:02d}-{today_j.day:02d}"
    async with db_session_factory() as session:
        await set_birthday_reward_config(
            session,
            enabled=True,
            require_paid_order=False,
            bonus_downloads=5,
            discount_percent=15,
            wallet_bonus_toman=10_000,
        )
        u1 = await UserRepository(session).get_or_create(5501, "bday1")
        u2 = await UserRepository(session).get_or_create(5502, "bday2")
        u1.birth_date_jalali = bday_str
        u2.birth_date_jalali = bday_str
        await session.commit()

        r1a = await claim_birthday_gift(session, u1)
        r1b = await claim_birthday_gift(session, u1)
        r2 = await claim_birthday_gift(session, u2)
        assert r1a["ok"] is True
        assert r1b["ok"] is False and r1b.get("already_claimed") is True
        assert r2["ok"] is True
        await session.refresh(u1)
        await session.refresh(u2)
        assert u1.extra_quota_balance == 5
        assert u2.extra_quota_balance == 5
        assert (await WalletRepository(session).get_wallet(5501)).balance == 10_000
        assert (await WalletRepository(session).get_wallet(5502)).balance == 10_000


def test_no_duplicate_mod_callback_handlers():
    """Ensure mod:(approve|reject) is registered exactly once across bot/handlers."""
    count = 0
    for path in (REPO_ROOT / "bot" / "handlers").rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        count += len(re.findall(r"mod:\(approve\|reject\)", text))
    assert count == 1, f"Expected exactly 1 mod:(approve|reject) handler, found {count}"


def test_evaluate_download_access_gate_always_awaited():
    """Prevent calling async evaluate_download_access_gate synchronously."""
    offenders: list[str] = []
    for path in (REPO_ROOT / "bot").rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        for m in re.finditer(r"(?<!await\s)(?<!def\s)evaluate_download_access_gate\s*\(", text):
            offenders.append(f"{path.relative_to(REPO_ROOT)}:{text.count(chr(10), 0, m.start()) + 1}")
    assert not offenders, f"Unawaited evaluate_download_access_gate calls: {offenders}"


def test_telegram_window_open_uses_noopener():
    """Prevent reverse tabnabbing in frontend window.open fallbacks."""
    src = (REPO_ROOT / "frontend" / "src" / "lib" / "telegram.ts").read_text(encoding="utf-8")
    for m in re.finditer(r"window\.open\([^)]+\)", src):
        assert "noopener" in m.group(0), f"Missing noopener in {m.group(0)}"


def test_no_max_50_file_size_floor_in_providers():
    """Prevent hardcoded max(50, ...) floor from bypassing smaller plan/admin limits."""
    offenders: list[str] = []
    for path in (REPO_ROOT / "bot" / "downloaders" / "providers").rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        if re.search(r"max\(\s*50\s*,", text):
            offenders.append(str(path.relative_to(REPO_ROOT)))
    assert not offenders, f"Hardcoded max(50, ...) limit floor found in: {offenders}"


@pytest.mark.asyncio
async def test_retry_reconvert_and_nondict_json_http(db_session_factory):
    from aiohttp.test_utils import TestClient, TestServer

    from bot.db.repositories.download_repo import DownloadRepository
    from bot.web.auth import create_web_session_token
    from bot.web.server import create_web_app

    async with db_session_factory() as session:
        await UserRepository(session).get_or_create(5601, "httptest")
        dl_repo = DownloadRepository(session)
        j = await dl_repo.create_job(
            job_uid="failed_http_1",
            user_telegram_id=5601,
            platform="youtube",
            source_url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            quality="best",
            target_format="original",
        )
        await dl_repo.mark_status(j, "failed")
        await session.commit()

    token = create_web_session_token({"id": 5601, "first_name": "HTTP"})
    headers = {"Authorization": f"WebToken {token}"}
    app = create_web_app(session_factory=db_session_factory, bot=AsyncMock(), cache=None)
    async with TestClient(TestServer(app)) as client:
        # Non-dict JSON returns 400 (never 500)
        r_bad = await client.post("/api/user/jobs/failed_http_1/reconvert", json=[], headers=headers)
        assert r_bad.status == 400

        # Free user reconvert returns clean 403 string error (never 500 or list)
        r_rec = await client.post(
            "/api/user/jobs/failed_http_1/reconvert",
            json={"target_format": "mp3"},
            headers=headers,
        )
        assert r_rec.status in (200, 403)
        body_rec = await r_rec.json()
        if r_rec.status == 403:
            assert isinstance(body_rec.get("error"), str)

        # Retry failed succeeds (no TypeError / 500)
        r_ret = await client.post("/api/user/jobs/retry-failed", headers=headers)
        assert r_ret.status == 200
        body_ret = await r_ret.json()
        assert body_ret["ok"] is True


@pytest.mark.asyncio
async def test_social_and_podcast_fail_closed_without_proxy(tmp_path: Path):
    from unittest.mock import patch

    from bot.services.creative_studio import article_to_podcast
    from bot.services.social_feed_service import (
        fetch_instagram_profile_snapshot,
        fetch_twitter_profile_posts,
    )

    assert await fetch_twitter_profile_posts("openai", proxy_url=None) == []
    assert await fetch_instagram_profile_snapshot("nasa", proxy_url=None) == {}
    with (
        patch("bot.services.creative_studio.is_safe_public_url", return_value=True),
        pytest.raises(RuntimeError),
    ):
        await article_to_podcast("https://example.com/article", tmp_path, proxy_url=None)


def test_proxy_candidate_parser_blocks_cgnat_and_unspecified():
    from bot.services.proxy_service import _parse_proxy_candidates

    raw = "\n".join([
        "http://100.64.0.1:8080",
        "http://0.0.0.0:8080",
        "http://127.0.0.1:8080",
        "http://169.254.169.254:8080",
        "http://8.8.8.8:8080",
    ])
    parsed = _parse_proxy_candidates(raw)
    assert parsed == ["http://8.8.8.8:8080"]


def test_qr_encoder_rejects_oversized_payload():
    from bot.services.qr_encoder import _build_qr_matrix

    with pytest.raises(ValueError, match="maximum capacity"):
        _build_qr_matrix("https://example.com/" + ("a" * 200))


def test_no_empty_numeric_spec_labels_in_admin_settings():
    src = (
        REPO_ROOT
        / "frontend"
        / "src"
        / "pages"
        / "admin"
        / "settings"
        / "general"
        / "GeneralGrowthLimitsGroup.tsx"
    ).read_text(encoding="utf-8")
    assert 'label: ""' not in src


def test_extension_preserves_subpath():
    src = (REPO_ROOT / "browser_extension" / "popup.js").read_text(encoding="utf-8")
    assert "parsedBase.pathname" in src


@pytest.mark.asyncio
async def test_user_jobs_csv_neutralizes_formula_injection(db_session_factory):
    from bot.db.repositories.download_repo import DownloadRepository
    from bot.services.reports_service import build_user_jobs_csv

    async with db_session_factory() as session:
        await UserRepository(session).get_or_create(5701, "csvu")
        await DownloadRepository(session).create_job(
            job_uid="csv_1",
            user_telegram_id=5701,
            platform="youtube",
            source_url="=CMD|' /C calc'!A0",
            quality="best",
            target_format="original",
            title="+SUM(1,1)",
        )
        await session.commit()
        raw_csv = (await build_user_jobs_csv(session, 5701)).decode("utf-8-sig")
    assert "'+SUM(1,1)" in raw_csv
    assert "'=CMD" in raw_csv


@pytest.mark.asyncio
async def test_cloud_export_streams_path_instead_of_buffering(tmp_path: Path, monkeypatch):
    from collections.abc import AsyncIterator
    from unittest.mock import patch

    from bot.services.cloud_export_service import sync_file_to_cloud_url

    f = tmp_path / "big.bin"
    f.write_bytes(b"X" * 1024)
    seen_content = None

    class _FakeResp:
        status_code = 200

    class _FakeClient:
        def __init__(self, *a, **kw):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return None

        async def put(self, url, *, content=None, headers=None):
            nonlocal seen_content
            seen_content = content
            if isinstance(content, AsyncIterator):
                chunks = [c async for c in content]
                assert b"".join(chunks) == b"X" * 1024
            return _FakeResp()

    with (
        patch("bot.services.cloud_export_service.is_safe_public_url", return_value=True),
        patch("bot.services.cloud_export_service.httpx.AsyncClient", _FakeClient),
    ):
        res = await sync_file_to_cloud_url(f, "https://storage.example.com/upload")
    assert res["ok"] is True
    assert isinstance(seen_content, AsyncIterator)


@pytest.mark.asyncio
async def test_probe_candidate_proxy_blocks_socks5_loopback():
    import asyncio

    from bot.services.proxy_service import _probe_candidate_proxy

    sem = asyncio.Semaphore(2)
    assert await _probe_candidate_proxy("socks5h://127.0.0.1:1080", sem) is None
    assert await _probe_candidate_proxy("http://169.254.169.254:8080", sem) is None


def test_main_webhook_order_and_validation_invariant():
    src = (REPO_ROOT / "bot" / "main.py").read_text(encoding="utf-8")
    assert 'BOT_UPDATE_MODE == "webhook" and not settings.WEB_ENABLED' in src
    assert src.index("await site.start()") < src.index("await bot.set_webhook(")


def test_proxy_pool_mutations_use_for_update_lock():
    src = (REPO_ROOT / "bot" / "services" / "proxy_service.py").read_text(encoding="utf-8")
    assert "ProxyNode" in src
    assert ".with_for_update()" in src
    from bot.db.models import ProxyNode
    from bot.services import backup_service

    assert ProxyNode in {model for _, model, _ in backup_service._BACKUP_TABLES}


@pytest.mark.asyncio
async def test_global_middleware_rejects_nondict_json_across_routes(db_session_factory):
    from aiohttp.test_utils import TestClient, TestServer

    from bot.web.auth import create_web_session_token
    from bot.web.server import create_web_app

    async with db_session_factory() as session:
        await UserRepository(session).get_or_create(5801, "jsontest")
        await session.commit()

    token = create_web_session_token({"id": 5801, "first_name": "J"})
    headers = {"Authorization": f"WebToken {token}"}
    app = create_web_app(session_factory=db_session_factory, bot=AsyncMock(), cache=None)
    async with TestClient(TestServer(app)) as client:
        for path in ("/api/user/analyze", "/api/user/tickets", "/api/user/watchers"):
            r_list = await client.post(path, json=[], headers=headers)
            assert r_list.status == 400, f"{path} accepted [] with {r_list.status}"
            r_null = await client.post(path, data="null", headers={**headers, "Content-Type": "application/json"})
            assert r_null.status == 400, f"{path} accepted null with {r_null.status}"


@pytest.mark.asyncio
async def test_scheduled_post_recovers_stale_publishing(db_session_factory):
    from bot.db.models import ScheduledPost
    from bot.services.channel_publisher_service import process_due_scheduled_posts_once

    now = utcnow()
    bot = AsyncMock()
    async with db_session_factory() as session:
        await UserRepository(session).get_or_create(5901, "sched")
        post = ScheduledPost(
            user_telegram_id=5901,
            target_chat_id="@chan_recover",
            job_uid="brgt:1",
            caption="Recovered text",
            publish_at=now - timedelta(minutes=30),
            status="publishing",
            updated_at=now - timedelta(minutes=20),
        )
        session.add(post)
        await session.commit()

        published = await process_due_scheduled_posts_once(session, bot)
        await session.commit()
        await session.refresh(post)

    assert published == 1
    assert post.status == "published"
    bot.send_message.assert_awaited_once()


def test_validate_card_topup_phone_shared_helper():
    from bot.services.finance_ops_service import validate_card_topup_phone

    no_req = SimpleNamespace(card_require_phone_verification=False, card_phone_iran_only=True)
    assert validate_card_topup_phone(no_req, None) == (True, None, False)

    req_ir = SimpleNamespace(card_require_phone_verification=True, card_phone_iran_only=True)
    assert validate_card_topup_phone(req_ir, None)[2] is True
    assert validate_card_topup_phone(req_ir, "+14155551234")[0] is False
    assert validate_card_topup_phone(req_ir, "+989121234567") == (True, None, False)
    assert validate_card_topup_phone(req_ir, "09121234567") == (True, None, False)


@pytest.mark.asyncio
async def test_release_plan_and_coupon_reservations_clamps_zero(db_session_factory):
    from bot.services.purchase_service import release_plan_and_coupon_reservations

    async with db_session_factory() as session:
        plan = SubscriptionPlan(
            slug="rel_plan", name_fa="تست", name_en="Test",
            price_toman=10_000, duration_days=30, daily_quota=10,
            max_quality="1080p", max_file_mb=500, max_purchases=5, purchases_count=1,
        )
        coupon = Coupon(code="RELCP", discount_percent=10, max_uses=5, used_count=1, is_active=True)
        session.add_all([plan, coupon])
        await session.flush()

        await release_plan_and_coupon_reservations(session, plan=plan, coupon_id=coupon.id)
        await release_plan_and_coupon_reservations(session, plan=plan, coupon_id=coupon.id)
        await session.refresh(plan)
        await session.refresh(coupon)
        assert plan.purchases_count == 0
        assert coupon.used_count == 0


@pytest.mark.asyncio
async def test_send_weekly_digests_computes_leaderboard_once(db_session_factory):
    from unittest.mock import patch

    from bot.db.repositories.download_repo import DownloadRepository
    from bot.worker import send_weekly_digests

    async with db_session_factory() as session:
        for uid in (5951, 5952):
            await UserRepository(session).get_or_create(uid, f"u{uid}")
            j = await DownloadRepository(session).create_job(
                job_uid=f"dig_{uid}",
                user_telegram_id=uid,
                platform="youtube",
                source_url=f"https://youtu.be/{uid}",
                quality="best",
                target_format="original",
            )
            await DownloadRepository(session).mark_status(j, "done", file_size_bytes=1024)
        await session.commit()

    bot = AsyncMock()
    snap_mock = AsyncMock(
        return_value={"masked_names": {}, "daily": {}, "yesterday": {}, "7d": {}, "30d": {}, "monthly": {}}
    )
    with patch("bot.services.reports_service.load_global_leaderboard_snapshot", snap_mock):
        await send_weekly_digests({"session_factory": db_session_factory, "bot": bot})
    assert snap_mock.await_count == 1
    assert bot.send_message.await_count == 2


@pytest.mark.asyncio
async def test_ai_usage_inherits_team_owner_budget(db_session_factory):
    from bot.db.models import TeamMember
    from bot.services.ai_usage_service import get_user_ai_budget_status

    now = utcnow()
    async with db_session_factory() as session:
        await UserRepository(session).get_or_create(5961, "owner")
        await UserRepository(session).get_or_create(5962, "member")
        plan = SubscriptionPlan(
            slug="team_ai_plan", name_fa="تیم AI", name_en="Team AI",
            price_toman=100_000, duration_days=30, daily_quota=100,
            max_quality="4k", max_file_mb=1000, ai_monthly_budget_toman=25_000,
        )
        session.add(plan)
        await session.flush()
        session.add(
            UserSubscription(
                user_telegram_id=5961, plan_id=plan.id, status="active",
                starts_at=now - timedelta(days=1), expires_at=now + timedelta(days=29),
            )
        )
        session.add(TeamMember(owner_telegram_id=5961, member_telegram_id=5962))
        await session.commit()

        status = await get_user_ai_budget_status(session, 5962)
        assert status["budget_toman"] == 25_000


def test_sanitize_csv_cell_ssot():
    from bot.common.helpers import sanitize_csv_cell

    assert sanitize_csv_cell("=1+1") == "'=1+1"
    assert sanitize_csv_cell("+SUM(A1)") == "'+SUM(A1)"
    assert sanitize_csv_cell("-2") == "'-2"
    assert sanitize_csv_cell("@cmd") == "'@cmd"
    assert sanitize_csv_cell("safe text") == "safe text"
    assert sanitize_csv_cell(123) == 123


def test_frontend_safe_url_and_csv_ssot():
    """Ensure isSafeMediaUrl is defined once in lib/format.ts and reused across components."""
    defs: list[str] = []
    for path in (REPO_ROOT / "frontend" / "src").rglob("*.ts*"):
        if "function isSafeMediaUrl(" in path.read_text(encoding="utf-8"):
            defs.append(str(path.relative_to(REPO_ROOT)))
    assert defs == [str(Path("frontend/src/lib/format.ts"))]


def test_worker_uses_modern_select_distinct():
    src = (REPO_ROOT / "bot" / "worker.py").read_text(encoding="utf-8")
    assert "select(distinct(" not in src


def test_ensure_utc_helper():
    from datetime import datetime, timedelta, timezone

    from bot.common.helpers import ensure_utc

    naive = datetime(2026, 12, 30, 12, 0, 0)
    aware_plus = datetime(2026, 12, 30, 15, 30, 0, tzinfo=timezone(timedelta(hours=3, minutes=30)))
    assert ensure_utc(naive).tzinfo == timezone.utc
    assert ensure_utc(aware_plus) == aware_plus


def test_temp_work_dir_creates_and_cleans_up_on_error():
    from bot.common.helpers import temp_work_dir

    created: Path | None = None
    with pytest.raises(RuntimeError, match="boom"):
        with temp_work_dir("invar") as wd:
            created = wd
            assert wd.is_dir()
            (wd / "tmp.txt").write_text("x", encoding="utf-8")
            raise RuntimeError("boom")
    assert created is not None and not created.exists()


def test_handlers_and_web_use_temp_work_dir_helper():
    """Prevent reintroducing manual temp_dir_path / mkdir / shutil.rmtree boilerplate."""
    offenders: list[str] = []
    for folder in (REPO_ROOT / "bot" / "handlers", REPO_ROOT / "bot" / "web"):
        for path in folder.rglob("*.py"):
            if "temp_dir_path / f" in path.read_text(encoding="utf-8"):
                offenders.append(str(path.relative_to(REPO_ROOT)))
    assert not offenders, f"Use temp_work_dir() instead of manual temp_dir_path in: {offenders}"
