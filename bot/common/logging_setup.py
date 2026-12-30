"""Centralized logging configuration, secret redaction, safe aiohttp access log, and throttled error alerts."""
from __future__ import annotations

import logging
import re
import time
import traceback
from html import escape
from typing import Any

from aiohttp.web_log import AccessLogger

from bot.config import get_settings

_LOG_FORMAT = "%(asctime)s | %(levelname)s | %(name)s | %(message)s"

# Query parameters whose values must never appear in logs
_SENSITIVE_QUERY_RE = re.compile(
    r"(?i)([?&](?:initData|webToken|password|token|api_key|apikey|secret|access_token|auth|t|s|sig)=)([^&#\s\"']+)"
)
# Telegram bot token pattern: optional "bot" prefix (e.g. /bot12345:AAH...) or word boundary
_BOT_TOKEN_RE = re.compile(r"(?:(?<=bot)|(?<![A-Za-z0-9_]))(\d{7,12}:)[A-Za-z0-9_-]{25,}\b")

_ERROR_ALERT_COOLDOWN_SECONDS = 300.0
_MAX_ALERT_KEYS = 256
_last_error_alert_at: dict[str, float] = {}


def sanitize_log_text(text: str) -> str:
    """Redact sensitive query parameters and Telegram bot tokens from log strings."""
    if not text:
        return text
    redacted = _SENSITIVE_QUERY_RE.sub(r"\1[REDACTED]", text)
    return _BOT_TOKEN_RE.sub(r"\1[REDACTED]", redacted)


class RedactingFilter(logging.Filter):
    """Logging filter that strips secrets/tokens from formatted log messages."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            rendered = record.getMessage()
            cleaned = sanitize_log_text(rendered)
            if cleaned != rendered:
                record.msg = cleaned
                record.args = ()
        except Exception:  # nosec B110
            pass
        return True


class SafeAccessLogger(AccessLogger):
    """aiohttp AccessLogger that strips sensitive query params (initData, webToken, password, t, s)."""

    def log(self, request: Any, response: Any, time: float) -> None:  # noqa: A002
        try:
            raw_path = getattr(request, "path_qs", "") or getattr(request, "path", "")
            safe_path = sanitize_log_text(str(raw_path))
            remote = getattr(request, "remote", "-") or "-"
            method = getattr(request, "method", "-")
            status = getattr(response, "status", 0)
            size = getattr(response, "body_length", None)
            if size is None:
                size = getattr(response, "content_length", 0) or 0
            self.logger.info(
                '%s "%s %s" %s %s %.3fs',
                remote,
                method,
                safe_path,
                status,
                size,
                time,
            )
        except Exception:
            self.logger.debug("Failed formatting access log entry", exc_info=True)


def configure_logging(level_name: str | None = None) -> None:
    """Configure root logging consistently for both bot and worker processes."""
    effective_level_name = (level_name or get_settings().LOG_LEVEL or "INFO").upper()
    level = getattr(logging, effective_level_name, logging.INFO)
    root = logging.getLogger()
    root.setLevel(level)

    redactor = RedactingFilter()
    if not root.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter(_LOG_FORMAT))
        handler.addFilter(redactor)
        root.addHandler(handler)
    else:
        for handler in root.handlers:
            if not any(isinstance(f, RedactingFilter) for f in handler.filters):
                handler.addFilter(redactor)
            if handler.formatter is None:
                handler.setFormatter(logging.Formatter(_LOG_FORMAT))


def warn_insecure_production_defaults(logger: logging.Logger) -> None:
    """Emit startup warnings when insecure default secrets are still active."""
    settings = get_settings()
    if settings.SESSION_ENCRYPTION_KEY == "dev-insecure-key-change-in-production":
        logger.warning(
            "SESSION_ENCRYPTION_KEY is still using the insecure default value; set a strong secret in .env before production launch."
        )


def reset_error_alert_throttle() -> None:
    """Clear alert throttle state (used by tests)."""
    _last_error_alert_at.clear()


async def notify_error_throttled(
    bot: Any,
    source: str,
    exc: BaseException,
    *,
    context: str = "",
    cooldown_seconds: float = _ERROR_ALERT_COOLDOWN_SECONDS,
) -> bool:
    """Send a rate-limited alert to ADMIN_TOPIC_ERRORS. Returns True if sent."""
    if bot is None:
        return False
    exc_type = type(exc).__name__
    key = f"{source}:{exc_type}"
    now = time.monotonic()
    last = _last_error_alert_at.get(key)
    if last is not None and (now - last) < cooldown_seconds:
        return False

    if len(_last_error_alert_at) >= _MAX_ALERT_KEYS:
        oldest_key = min(_last_error_alert_at, key=_last_error_alert_at.__getitem__)
        _last_error_alert_at.pop(oldest_key, None)
    _last_error_alert_at[key] = now

    from bot.services.admin_notifier import notify_admin_topic

    err_msg = sanitize_log_text(str(exc))[:400]
    ctx_clean = sanitize_log_text(context)[:250]
    tb_tail = sanitize_log_text("".join(traceback.format_exception(type(exc), exc, exc.__traceback__))[-700:])

    parts = [
        f"<b>خطای سیستمی ({escape(source)})</b>",
        f"نوع: <code>{escape(exc_type)}</code>",
    ]
    if ctx_clean:
        parts.append(f"مسیر: <code>{escape(ctx_clean)}</code>")
    if err_msg:
        parts.append(f"پیام: <code>{escape(err_msg)}</code>")
    if tb_tail.strip():
        parts.append(f"<pre>{escape(tb_tail.strip())}</pre>")

    msg_id = await notify_admin_topic(bot, "ADMIN_TOPIC_ERRORS", "\n".join(parts))
    return msg_id is not None
