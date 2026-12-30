"""Optional Rclone cloud upload service for oversized VIP files (Google Drive, S3, OneDrive, etc.)."""
from __future__ import annotations

import asyncio
import logging
import shutil
from dataclasses import dataclass
from pathlib import Path

from bot.config import get_settings

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class RcloneUploadResult:
    remote_path: str
    share_url: str | None = None


def is_rclone_configured() -> bool:
    settings = get_settings()
    return bool(settings.RCLONE_REMOTE.strip() and shutil.which("rclone"))


async def upload_file_with_rclone(
    file_path: Path,
    *,
    remote_name: str | None = None,
    subdir: str = "",
    timeout_sec: int = 600,
) -> RcloneUploadResult:
    """Upload `file_path` to configured Rclone remote and optionally generate a share link."""
    rclone_bin = shutil.which("rclone")
    if not rclone_bin:
        raise RuntimeError("ابزار rclone روی سرور نصب نشده است.")
    settings = get_settings()
    base_remote = (remote_name or settings.RCLONE_REMOTE).strip().rstrip("/")
    if not base_remote:
        raise RuntimeError("مقصد ابری RCLONE_REMOTE تنظیم نشده است.")
    if not file_path.is_file():
        raise FileNotFoundError(f"File not found for rclone upload: {file_path}")

    safe_sub = "/".join(p for p in subdir.replace("\\", "/").split("/") if p and p not in (".", ".."))
    dest = f"{base_remote}/{safe_sub}/{file_path.name}" if safe_sub else f"{base_remote}/{file_path.name}"

    base_args: list[str] = [rclone_bin]
    cfg_path = settings.RCLONE_CONFIG_PATH.strip()
    if cfg_path and Path(cfg_path).is_file():
        base_args.extend(["--config", cfg_path])

    proc = await asyncio.create_subprocess_exec(
        *base_args,
        "copyto",
        str(file_path),
        dest,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        _, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout_sec)
    except TimeoutError as exc:
        proc.kill()
        await proc.wait()
        raise RuntimeError("زمان مجاز آپلود ابری با rclone به پایان رسید.") from exc

    if proc.returncode != 0:
        err = stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"rclone upload failed ({proc.returncode}): {err[:240]}")

    share_url: str | None = None
    try:
        link_proc = await asyncio.create_subprocess_exec(
            *base_args,
            "link",
            dest,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            out, _ = await asyncio.wait_for(link_proc.communicate(), timeout=30)
        except (TimeoutError, asyncio.CancelledError):
            link_proc.kill()
            await link_proc.wait()
            raise
        if link_proc.returncode == 0:
            candidate = out.decode("utf-8", errors="replace").strip().splitlines()
            if candidate and candidate[0].startswith(("http://", "https://")):
                share_url = candidate[0]
    except Exception as exc:
        logger.warning("rclone link generation skipped: %s", exc)

    return RcloneUploadResult(remote_path=dest, share_url=share_url)
