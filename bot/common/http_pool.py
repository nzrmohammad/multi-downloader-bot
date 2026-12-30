"""Shared, proxy-isolated httpx.AsyncClient connection pool."""
from __future__ import annotations

import asyncio
import logging
from collections import OrderedDict

import httpx

logger = logging.getLogger(__name__)

_MAX_POOLED_CLIENTS = 32
_DEFAULT_LIMITS = httpx.Limits(
    max_connections=32,
    max_keepalive_connections=16,
    keepalive_expiry=30.0,
)

# Keyed by (loop_id, proxy_url, timeout_seconds) so clients never cross event loops or proxies.
_CLIENTS: OrderedDict[tuple[int, str, float], httpx.AsyncClient] = OrderedDict()
_CLOSING_TASKS: set[asyncio.Task[None]] = set()


def _schedule_close(client: httpx.AsyncClient) -> None:
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return
    task = loop.create_task(_safe_close(client))
    _CLOSING_TASKS.add(task)
    task.add_done_callback(_CLOSING_TASKS.discard)


async def _safe_close(client: httpx.AsyncClient) -> None:
    try:
        await client.aclose()
    except Exception as exc:
        logger.debug("Failed closing evicted httpx client: %s", exc)


def get_pooled_http_client(
    *,
    proxy_url: str | None = None,
    timeout: float = 15.0,
) -> httpx.AsyncClient:
    """Return a reusable AsyncClient scoped to the current event loop and exact proxy URL.

    Never falls back from a proxy URL to direct egress.
    """
    loop_id = id(asyncio.get_running_loop())
    key = (loop_id, (proxy_url or "").strip(), float(timeout))
    existing = _CLIENTS.get(key)
    if existing is not None and not existing.is_closed:
        _CLIENTS.move_to_end(key)
        return existing

    kwargs: dict = {
        "timeout": float(timeout),
        "limits": _DEFAULT_LIMITS,
    }
    if key[1]:
        kwargs["proxy"] = key[1]
    client = httpx.AsyncClient(**kwargs)
    _CLIENTS[key] = client
    _CLIENTS.move_to_end(key)

    while len(_CLIENTS) > _MAX_POOLED_CLIENTS:
        _, evicted = _CLIENTS.popitem(last=False)
        if not evicted.is_closed:
            _schedule_close(evicted)
    return client


async def close_pooled_http_clients() -> None:
    """Gracefully close all pooled HTTP clients (called on bot/worker shutdown)."""
    clients = list(_CLIENTS.values())
    _CLIENTS.clear()
    for client in clients:
        if not client.is_closed:
            await _safe_close(client)
    if _CLOSING_TASKS:
        await asyncio.gather(*list(_CLOSING_TASKS), return_exceptions=True)
