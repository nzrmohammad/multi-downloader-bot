"""Cloud/Webhook export service with HMAC-SHA256 signed temporary download links."""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import time
from pathlib import Path

import httpx

from bot.config import get_settings
from bot.downloaders.providers.direct_file import is_safe_public_url


def sign_export_token(job_uid: str, expires_at: int) -> str:
    secret = get_settings().SESSION_ENCRYPTION_KEY.encode("utf-8")
    msg = f"{job_uid}:{expires_at}".encode()
    return hmac.new(secret, msg, hashlib.sha256).hexdigest()


def verify_export_token(job_uid: str, expires_raw: str, sig: str) -> bool:
    if not expires_raw.isdigit() or not sig:
        return False
    exp = int(expires_raw)
    if exp < int(time.time()):
        return False
    expected = sign_export_token(job_uid, exp)
    return hmac.compare_digest(expected, sig)


def build_signed_export_url(job_uid: str, ttl_seconds: int = 3600) -> str:
    settings = get_settings()
    base = settings.WEB_APP_URL.rstrip("/")
    exp = int(time.time()) + max(60, ttl_seconds)
    sig = sign_export_token(job_uid, exp)
    path = f"/api/public/export/{job_uid}?exp={exp}&sig={sig}"
    return f"{base}{path}" if base else path


async def push_job_to_export_webhook(webhook_url: str, payload: dict) -> dict:
    """Push downloaded media metadata + signed download URL to user's Drive/n8n/Zapier/S3 webhook."""
    clean = webhook_url.strip()
    if not clean or not await asyncio.to_thread(is_safe_public_url, clean):
        return {"ok": False, "error": "آدرس وب‌هوک نامعتبر یا مسدود است."}

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(clean, json=payload)
            return {"ok": resp.status_code < 400, "status": resp.status_code}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


async def sync_file_to_cloud_url(
    file_source: bytes | Path,
    target_url: str,
    *,
    content_type: str = "application/octet-stream",
) -> dict:
    """Upload file bytes or stream a local Path directly to a user S3/R2 Presigned PUT URL or WebDAV endpoint."""
    clean = (target_url or "").strip()
    if not clean or not await asyncio.to_thread(is_safe_public_url, clean):
        return {"ok": False, "error": "آدرس فضای ابری نامعتبر یا مسدود است."}
    try:
        async with httpx.AsyncClient(timeout=120.0) as client:
            if isinstance(file_source, Path):
                file_size = await asyncio.to_thread(lambda: file_source.stat().st_size)

                async def _iter_file(path: Path):
                    def _read_chunk(fh):
                        return fh.read(1024 * 1024)

                    with path.open("rb") as fh:
                        while True:
                            chunk = await asyncio.to_thread(_read_chunk, fh)
                            if not chunk:
                                break
                            yield chunk

                resp = await client.put(
                    clean,
                    content=_iter_file(file_source),
                    headers={"Content-Type": content_type, "Content-Length": str(file_size)},
                )
            else:
                resp = await client.put(clean, content=file_source, headers={"Content-Type": content_type})
            return {"ok": resp.status_code < 400, "status": resp.status_code}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
