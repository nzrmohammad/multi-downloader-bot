"""Application entrypoint: runs aiogram Bot + aiohttp TMA server + Redis/ARQ pool."""
from __future__ import annotations

import asyncio
import logging

from aiogram import Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.fsm.storage.redis import RedisStorage
from aiogram.types import BotCommand, ErrorEvent, MenuButtonWebApp, WebAppInfo
from aiogram.webhook.aiohttp_server import SimpleRequestHandler, setup_application
from aiohttp import web
from arq import create_pool
from arq.connections import RedisSettings
from redis.asyncio import from_url as redis_from_url

from bot.common.http_pool import close_pooled_http_clients
from bot.common.logging_setup import (
    SafeAccessLogger,
    configure_logging,
    notify_error_throttled,
    warn_insecure_production_defaults,
)
from bot.config import get_settings
from bot.db.base import create_engine_and_session, init_db
from bot.db.migrate import upgrade_head
from bot.db.repositories.subscription_repo import SubscriptionRepository
from bot.downloaders.registry import get_registry
from bot.handlers import register_routers
from bot.middlewares import (
    AccessGateMiddleware,
    BanCheckMiddleware,
    DbSessionMiddleware,
    RateLimitMiddleware,
)
from bot.services.cache import FastCache
from bot.services.download_orchestrator import build_bot_instance
from bot.services.scheduler import (
    auto_backup_loop,
    auto_proxy_sync_loop,
    birthday_sweep_loop,
    canary_health_loop,
    crypto_rate_sync_loop,
    crypto_watcher_loop,
    deferred_jobs_loop,
    expiry_loop,
    media_watcher_loop,
    nightly_report_loop,
    retention_loop,
    scheduled_publisher_loop,
)
from bot.web.server import create_web_app


async def main() -> None:
    settings = get_settings()
    configure_logging(settings.LOG_LEVEL)
    logger = logging.getLogger("bot.main")
    warn_insecure_production_defaults(logger)

    if ":memory:" in settings.DATABASE_URL:
        engine, session_factory = create_engine_and_session(settings.DATABASE_URL)
        await init_db(engine)
    else:
        await upgrade_head()
        engine, session_factory = create_engine_and_session(settings.DATABASE_URL)
        # Ensure any newly added columns on legacy pre-squash DBs also exist
        await init_db(engine)

    # Sync discovered downloader plugins & default plans
    registry = get_registry()
    async with session_factory() as session:
        await SubscriptionRepository(session).ensure_default_plans()
        await registry.sync_db_configs(session)
        await session.commit()
    logger.info("Registered %d downloader plugins: %s", len(registry.all()), [p.platform_id for p in registry.all()])

    redis_client = None
    storage_redis = None
    arq_pool = None
    bot = None
    runner: web.AppRunner | None = None
    bg_tasks: list[asyncio.Task] = []
    try:
        storage = MemoryStorage()
        if settings.REDIS_URL.strip():
            redis_client = redis_from_url(settings.REDIS_URL, decode_responses=True)
            storage_redis = redis_from_url(settings.REDIS_URL)
            storage = RedisStorage(redis=storage_redis)
            arq_pool = await create_pool(RedisSettings.from_dsn(settings.REDIS_URL))

        cache = FastCache(redis_client)
        bot = build_bot_instance()
        from bot.middlewares.flood_retry import FloodWaitRetryMiddleware

        bot.session.middleware(FloodWaitRetryMiddleware())
        bot.session_factory = session_factory
        bot.cache = cache
        bot.arq_pool = arq_pool

        dp = Dispatcher(storage=storage)
        dp.update.middleware(RateLimitMiddleware())
        dp.update.middleware(DbSessionMiddleware(session_factory))
        dp.update.middleware(BanCheckMiddleware())
        dp.update.middleware(AccessGateMiddleware())
        register_routers(dp)

        _err_tasks: set[asyncio.Task] = set()

        def _spawn_error_alert(source: str, exc: BaseException, context: str = "") -> None:
            task = asyncio.create_task(notify_error_throttled(bot, source, exc, context=context))
            _err_tasks.add(task)
            task.add_done_callback(_err_tasks.discard)

        @dp.errors()
        async def _global_dp_error_handler(event: ErrorEvent) -> bool:
            exc = event.exception
            update_id = getattr(event.update, "update_id", "unknown")
            logger.error("Unhandled Telegram update error (update_id=%s)", update_id, exc_info=exc)
            if isinstance(exc, BaseException):
                await notify_error_throttled(
                    bot,
                    "telegram.update",
                    exc,
                    context=f"update_id={update_id}",
                )
            return True

        loop = asyncio.get_running_loop()

        def _loop_exception_handler(_loop: asyncio.AbstractEventLoop, ctx: dict) -> None:
            exc = ctx.get("exception")
            msg = ctx.get("message", "Unhandled asyncio exception")
            if exc is not None:
                logger.error("Asyncio loop exception: %s", msg, exc_info=exc)
                _spawn_error_alert("asyncio.loop", exc, context=str(msg))
            else:
                logger.error("Asyncio loop error: %s", msg)

        loop.set_exception_handler(_loop_exception_handler)

        # Register Bot slash commands & Telegram Mini App Menu Button
        try:
            await bot.set_my_commands(
                [
                    BotCommand(command="start", description="منوی اصلی / Start"),
                    BotCommand(command="dl", description="دانلود لینک (در چت یا گروه) / Download URL"),
                    BotCommand(command="music", description="جستجوی مستقیم آهنگ / Search music"),
                    BotCommand(command="artist", description="آرشیو خواننده‌ها و پلی‌لیست / Artist playlists"),
                    BotCommand(command="referral", description="دعوت دوستان و پورسانت / Invite friends"),
                    BotCommand(command="lang", description="تغییر زبان فارسی/انگلیسی / Switch language"),
                    BotCommand(command="shazam", description="تشخیص آهنگ از ویس یا ویدیو / Identify song"),
                    BotCommand(command="transcript", description="تبدیل ویس یا ویدیو به متن و زیرنویس / Whisper"),
                    BotCommand(command="summary", description="خلاصه‌ساز هوشمند ویدیو/ویس / AI Summary"),
                    BotCommand(command="watermark", description="تنظیم واترمارک کانال روی ویدیوها / Watermark"),
                    BotCommand(command="verify_age", description="تایید سن 18+ (در صورت فعال بودن) / Age verification"),
                    BotCommand(command="ig_cookie", description="اتصال کوکی شخصی اینستاگرام (Pro)"),
                ]
            )
            if settings.WEB_APP_URL.strip().lower().startswith("https://"):
                await bot.set_chat_menu_button(
                    menu_button=MenuButtonWebApp(
                        text="🚀 مینی‌اپ" if settings.DEFAULT_LANGUAGE == "fa" else "🚀 Open App",
                        web_app=WebAppInfo(url=settings.WEB_APP_URL.strip()),
                    )
                )
        except Exception as exc:
            logger.warning("Could not register bot commands/menu button: %s", exc)

        if settings.BOT_UPDATE_MODE == "webhook" and not settings.WEB_ENABLED:
            raise RuntimeError("BOT_UPDATE_MODE='webhook' requires WEB_ENABLED=true.")

        if settings.WEB_ENABLED:
            web_app = create_web_app(session_factory=session_factory, bot=bot, cache=cache)
            if settings.BOT_UPDATE_MODE == "webhook":
                SimpleRequestHandler(
                    dispatcher=dp,
                    bot=bot,
                    secret_token=settings.resolved_telegram_webhook_secret,
                ).register(web_app, path=settings.TELEGRAM_WEBHOOK_PATH)
                setup_application(web_app, dp, bot=bot)

            runner = web.AppRunner(web_app, access_log_class=SafeAccessLogger)
            await runner.setup()
            site = web.TCPSite(runner, settings.WEB_HOST, settings.WEB_PORT)
            await site.start()
            logger.info("Mini App web server listening on http://%s:%d", settings.WEB_HOST, settings.WEB_PORT)
            if settings.BOT_UPDATE_MODE == "webhook":
                await bot.set_webhook(
                    url=settings.resolved_telegram_webhook_url,
                    secret_token=settings.resolved_telegram_webhook_secret,
                )

        bg_tasks = [
            asyncio.create_task(expiry_loop(session_factory, bot)),
            asyncio.create_task(auto_backup_loop(session_factory, bot)),
            asyncio.create_task(crypto_watcher_loop(session_factory, bot)),
            asyncio.create_task(nightly_report_loop(session_factory, bot)),
            asyncio.create_task(media_watcher_loop(session_factory, bot)),
            asyncio.create_task(retention_loop(session_factory, bot)),
            asyncio.create_task(scheduled_publisher_loop(session_factory, bot)),
            asyncio.create_task(canary_health_loop(session_factory, bot)),
            asyncio.create_task(auto_proxy_sync_loop(session_factory)),
            asyncio.create_task(crypto_rate_sync_loop(session_factory)),
            asyncio.create_task(birthday_sweep_loop(session_factory, bot)),
        ]
        if arq_pool is None:
            bg_tasks.append(asyncio.create_task(deferred_jobs_loop(session_factory, bot, cache)))

        if settings.BOT_UPDATE_MODE == "webhook":
            await asyncio.Event().wait()
        else:
            await bot.delete_webhook(drop_pending_updates=False)
            await dp.start_polling(bot)
    finally:
        for task in bg_tasks:
            task.cancel()
        if bg_tasks:
            await asyncio.gather(*bg_tasks, return_exceptions=True)
        if runner is not None:
            await runner.cleanup()
        if arq_pool is not None:
            await arq_pool.close()
        if redis_client is not None:
            await redis_client.aclose()
        if storage_redis is not None:
            await storage_redis.aclose()
        if bot is not None:
            await bot.session.close()
        await close_pooled_http_clients()
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
