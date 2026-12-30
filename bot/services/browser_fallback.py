"""Optional headless Chromium fallback (Playwright) for JS-only media players."""
from __future__ import annotations

import asyncio
import importlib.util
import logging

from bot.config import get_settings
from bot.downloaders.providers.direct_file import is_safe_public_url

logger = logging.getLogger(__name__)

_MEDIA_URL_SUFFIXES = (".m3u8", ".mpd", ".mp4", ".webm", ".mp3", ".m4a")


def is_playwright_fallback_ready() -> bool:
    return bool(
        get_settings().PLAYWRIGHT_FALLBACK_ENABLED
        and importlib.util.find_spec("playwright") is not None
    )


async def extract_media_urls_via_browser(
    url: str,
    *,
    proxy_url: str | None = None,
    timeout_sec: int = 20,
) -> list[str]:
    """Intercept media stream URLs from a JS-only page when Playwright is installed and enabled."""
    if not is_playwright_fallback_ready():
        return []
    if not await asyncio.to_thread(is_safe_public_url, url):
        return []

    from playwright.async_api import async_playwright  # type: ignore[import-not-found]

    found: list[str] = []
    seen: set[str] = set()
    launch_kwargs: dict = {"headless": True}
    if not proxy_url or not proxy_url.startswith(("http://", "https://", "socks5://", "socks5h://")):
        return []
    launch_kwargs["proxy"] = {"server": proxy_url}

    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch(**launch_kwargs)
            try:
                page = await browser.new_page()

                def _on_response(resp) -> None:
                    rurl = str(getattr(resp, "url", "") or "")
                    low = rurl.split("?", 1)[0].lower()
                    if rurl.startswith(("http://", "https://")) and any(low.endswith(s) for s in _MEDIA_URL_SUFFIXES):
                        if rurl not in seen:
                            seen.add(rurl)
                            found.append(rurl)

                page.on("response", _on_response)
                await page.goto(url, wait_until="domcontentloaded", timeout=timeout_sec * 1000)
                await asyncio.sleep(2.5)
            finally:
                await browser.close()
    except Exception as exc:
        logger.warning("Playwright fallback failed for %s: %s", url, exc)
        return []

    safe_urls: list[str] = []
    for u in found[:10]:
        if await asyncio.to_thread(is_safe_public_url, u):
            safe_urls.append(u)
    return safe_urls
