"""Common helper utilities."""
from __future__ import annotations

import asyncio
import logging
import re
import shutil
import uuid
from collections.abc import Awaitable, Callable, Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from aiogram.exceptions import TelegramNetworkError, TelegramRetryAfter

logger = logging.getLogger(__name__)

URL_RE = re.compile(r"https?://[^\s<>\"']+", re.IGNORECASE)
SEPARATOR = "━━━━━━━━━━━━━━━━━━"

_TRACKING_PARAMS = frozenset({
    "igsh",
    "igshid",
    "ig_rid",
    "si",
    "fbclid",
    "gclid",
    "mc_cid",
    "mc_eid",
    "feature",
    "pp",
    "ref",
    "ref_src",
    "ref_url",
})


def sanitize_url_tracking(url: str) -> str:
    """Strip social/analytics tracking query parameters while keeping essential media IDs."""
    try:
        parsed = urlparse(url.strip())
    except Exception:
        return url
    if not parsed.query:
        return url
    kept = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=True)
        if not k.lower().startswith("utm_") and k.lower() not in _TRACKING_PARAMS
    ]
    clean_query = urlencode(kept, doseq=True)
    return urlunparse(parsed._replace(query=clean_query))


def extract_first_url(text: str | None) -> str | None:
    if not text:
        return None
    m = URL_RE.search(text.strip())
    if not m:
        return None
    return sanitize_url_tracking(m.group(0).rstrip(".,);!؟"))


def extract_all_urls(text: str | None, limit: int = 10) -> list[str]:
    """Extract up to `limit` unique tracking-cleaned HTTP(S) URLs from text."""
    if not text:
        return []
    seen: set[str] = set()
    urls: list[str] = []
    for match in URL_RE.finditer(text.strip()):
        cleaned = sanitize_url_tracking(match.group(0).rstrip(".,);!؟"))
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            urls.append(cleaned)
            if len(urls) >= limit:
                break
    return urls


def format_channel_link(channel: str | None) -> str | None:
    if not channel:
        return None
    raw = channel.strip()
    if raw.startswith("https://") or raw.startswith("http://"):
        return raw
    if raw.startswith("@"):
        return f"https://t.me/{raw[1:]}"
    if raw.lstrip("-").isdigit():
        return None
    return f"https://t.me/{raw}"


_SHORTLINK_HOSTS = frozenset({"t.co", "vt.tiktok.com", "vm.tiktok.com", "instagr.am", "fb.watch"})


async def expand_short_url(url: str, proxy_url: str | None = None) -> str:
    """Resolve known shortlinks (t.co, vt.tiktok.com, instagr.am) with SSRF guard for dedup/cache accuracy."""
    try:
        host = (urlparse(url).hostname or "").lower().removeprefix("www.")
    except Exception:
        return url
    if host not in _SHORTLINK_HOSTS:
        return url

    import httpx

    from bot.downloaders.providers.direct_file import (
        build_safe_http_client,
        is_safe_public_url,
    )

    if not await asyncio.to_thread(is_safe_public_url, url):
        return url

    try:
        async with build_safe_http_client(
            timeout=httpx.Timeout(5.0, connect=3.0),
            proxy_url=proxy_url,
        ) as client:
            resp = await client.head(url)
            if resp.status_code >= 400:
                resp = await client.get(url)
            resolved = sanitize_url_tracking(str(resp.url))
            return resolved or url
    except Exception:
        return url


async def telegram_call_with_retry[T](send_fn: Callable[[], Awaitable[T]], *, retries: int = 3) -> T:
    """Retry transient Telegram Bot API network resets and flood-wait delays cleanly."""
    last_exc: Exception | None = None
    for attempt in range(retries):
        try:
            return await send_fn()
        except TelegramRetryAfter as exc:
            last_exc = exc
            if attempt + 1 >= retries:
                raise
            await asyncio.sleep(min(30.0, float(exc.retry_after) + 0.5))
        except (TelegramNetworkError, TimeoutError, OSError) as exc:
            last_exc = exc
            if attempt + 1 >= retries:
                raise
            await asyncio.sleep(1.5 * (attempt + 1))
    assert last_exc is not None
    raise last_exc


async def resolve_bot_username(bot: Any, *, retries: int = 2) -> str:
    """Safely resolve and cache Bot username with transient retry and empty fallback."""
    if bot is None:
        return ""
    try:
        me_obj = await telegram_call_with_retry(bot.me, retries=retries)
        uname = getattr(me_obj, "username", "")
        return uname.strip() if isinstance(uname, str) else ""
    except Exception as exc:
        logger.warning("Could not resolve bot username from Telegram API: %s", exc)
        return ""


def safe_int_param(raw: Any, default: int, min_val: int, max_val: int) -> int:
    """Safely parse and clamp an untrusted numeric query parameter."""
    if raw is None or raw == "":
        return default
    try:
        val = int(raw)
    except (TypeError, ValueError):
        return default
    return max(min_val, min(max_val, val))


def sanitize_csv_cell(value: Any) -> Any:
    """Neutralize spreadsheet formula injection (CWE-1236) in CSV string cells."""
    if isinstance(value, str) and value and value[0] in ("=", "+", "-", "@", "\t", "\r"):
        return f"'{value}"
    return value


def ensure_utc(dt: datetime) -> datetime:
    """Ensure a datetime is timezone-aware UTC (interpreting naive values as UTC)."""
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


@contextmanager
def temp_work_dir(prefix: str = "work") -> Iterator[Path]:
    """Create an isolated temp directory under temp_dir_path and always clean it up."""
    from bot.config import get_settings

    work_dir = get_settings().temp_dir_path / f"{prefix}_{uuid.uuid4().hex[:8]}"
    work_dir.mkdir(parents=True, exist_ok=True)
    try:
        yield work_dir
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)
