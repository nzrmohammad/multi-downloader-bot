"""Partner / Reseller HTTP API authenticated via X-API-Key."""
from __future__ import annotations

from aiohttp import web

from bot.common.helpers import temp_work_dir
from bot.db.repositories.wallet_repo import WalletRepository
from bot.downloaders.base import DownloadContext
from bot.downloaders.registry import get_registry
from bot.handlers.downloader import QueueCapError, enqueue_download
from bot.services.addons_and_reseller import authenticate_reseller_key
from bot.services.proxy_service import report_proxy_outcome
from bot.web.auth import require_healthy_proxy


def setup_reseller_routes(app: web.Application) -> None:
    app.router.add_post("/api/v1/reseller/analyze", handle_reseller_analyze)
    app.router.add_post("/api/v1/reseller/download", handle_reseller_download)


async def _require_reseller(request: web.Request):
    from sqlalchemy import select

    from bot.db.models import User

    raw_key = request.headers.get("X-API-Key") or ""
    sf = request.app["session_factory"]
    async with sf() as session:
        row = await authenticate_reseller_key(session, raw_key)
        if row is not None:
            is_banned = (
                await session.execute(select(User.is_banned).where(User.telegram_id == row.user_telegram_id))
            ).scalar_one_or_none()
            if is_banned:
                return None
        await session.commit()
        return row


async def _is_provider_allowed(session, provider, user_telegram_id: int | None = None) -> tuple[bool, str | None]:
    from bot.db.repositories.session_repo import SessionPoolRepository
    from bot.services.app_settings_service import get_store_settings

    store = await get_store_settings(session)
    if provider.requires_age_verification:
        if not store.adult_enabled:
            return False, "Service disabled"
        if user_telegram_id is not None:
            from sqlalchemy import select

            from bot.db.models import User

            age_ok = (
                await session.execute(select(User.is_age_verified).where(User.telegram_id == user_telegram_id))
            ).scalar_one_or_none()
            if not age_ok:
                return False, "Age verification required"
    cfg = await SessionPoolRepository(session).get_provider(provider.platform_id)
    if cfg is not None and not cfg.is_enabled:
        return False, "Provider disabled"
    return True, None


async def handle_reseller_analyze(request: web.Request) -> web.Response:
    key_row = await _require_reseller(request)
    if key_row is None:
        return web.json_response({"ok": False, "error": "Invalid API Key"}, status=401)
    body = await request.json()
    url = str(body.get("url") or "").strip()
    provider = get_registry().match_url(url)
    if provider is None:
        return web.json_response({"ok": False, "error": "Unsupported URL"}, status=400)

    sf = request.app["session_factory"]
    async with sf() as session:
        allowed, err = await _is_provider_allowed(session, provider, user_telegram_id=key_row.user_telegram_id)
        if not allowed:
            return web.json_response({"ok": False, "error": err}, status=403)
    proxy_url, proxy_err = await require_healthy_proxy(
        request,
        platform=provider.platform_id,
        error_msg="No healthy proxy available in pool",
    )
    if proxy_err is not None or not proxy_url:
        return proxy_err

    with temp_work_dir("reseller") as work_dir:
        try:
            meta = await provider.extract(url, DownloadContext(work_dir=work_dir, proxy_url=proxy_url))
            async with sf() as session:
                await report_proxy_outcome(session, proxy_url, success=True, platform=provider.platform_id)
                await session.commit()
        except Exception as exc:
            async with sf() as session:
                await report_proxy_outcome(
                    session, proxy_url, success=False, error_msg=str(exc), platform=provider.platform_id
                )
                await session.commit()
            return web.json_response({"ok": False, "error": "Extraction failed"}, status=502)
    return web.json_response(
        {
            "ok": True,
            "platform": meta.platform,
            "title": meta.title,
            "thumbnail_url": meta.thumbnail_url,
            "duration_sec": meta.duration_sec,
            "qualities": [{"id": q.id, "label": q.label} for q in meta.qualities],
        }
    )


async def handle_reseller_download(request: web.Request) -> web.Response:
    key_row = await _require_reseller(request)
    if key_row is None:
        return web.json_response({"ok": False, "error": "Invalid API Key"}, status=401)

    body = await request.json()
    url = str(body.get("url") or "").strip()
    quality = str(body.get("quality") or "best")
    target_format = str(body.get("target_format") or "original")
    provider = get_registry().match_url(url)
    if provider is None:
        return web.json_response({"ok": False, "error": "Unsupported URL"}, status=400)
    sf = request.app["session_factory"]
    bot = request.app["bot"]
    async with sf() as session:
        from bot.services.app_settings_service import get_store_settings

        allowed, err = await _is_provider_allowed(session, provider, user_telegram_id=key_row.user_telegram_id)
        if not allowed:
            return web.json_response({"ok": False, "error": err}, status=403)
        store = await get_store_settings(session)
        wallet_repo = WalletRepository(session)
        fee = store.reseller_fee_toman
        if fee > 0:
            try:
                await wallet_repo.adjust_balance(
                    key_row.user_telegram_id,
                    -fee,
                    kind="reseller_api",
                    reference=f"key:{key_row.id}",
                    note=f"API request ({provider.platform_id})",
                )
            except ValueError:
                return web.json_response({"ok": False, "error": "Insufficient reseller wallet balance"}, status=402)
        try:
            job_uid = await enqueue_download(
                bot=bot,
                session=session,
                user_id=key_row.user_telegram_id,
                platform=provider.platform_id,
                url=url,
                quality=quality,
                target_format=target_format,
                enforce_cap=True,
            )
        except QueueCapError as exc:
            await session.rollback()
            return web.json_response({"ok": False, "error": str(exc)}, status=429)
        await session.commit()
    return web.json_response({"ok": True, "job_uid": job_uid, "fee_toman": fee})
