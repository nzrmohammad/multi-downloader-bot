"""Unit tests for ecosystem enhancements: FloodWait middleware, archive safety, affixes, rclone, group UX, and userbot proxy."""
from __future__ import annotations

import zipfile
from pathlib import Path

import pytest
from aiogram.exceptions import TelegramRetryAfter
from aiogram.methods import GetMe

from bot.middlewares.flood_retry import FloodWaitRetryMiddleware
from bot.services.archive_service import apply_filename_affixes, safe_extract_archive
from bot.services.browser_fallback import extract_media_urls_via_browser
from bot.services.group_config_service import (
    get_group_dedup_message_id,
    get_group_ext_options,
    record_group_dedup_message_id,
    set_group_ext_options,
)
from bot.services.rclone_service import is_rclone_configured, upload_file_with_rclone
from scripts.gen_userbot_session import parse_pyrogram_proxy


@pytest.mark.asyncio
async def test_flood_wait_retry_middleware_recovers(monkeypatch: pytest.MonkeyPatch):
    sleeps: list[float] = []

    async def _fake_sleep(sec: float) -> None:
        sleeps.append(sec)

    monkeypatch.setattr("bot.middlewares.flood_retry.asyncio.sleep", _fake_sleep)
    attempts = 0
    method = GetMe()

    async def _make_request(_bot, _method):
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise TelegramRetryAfter(method=method, message="flood", retry_after=1)
        return "ok"

    mw = FloodWaitRetryMiddleware(max_retries=3, max_wait_seconds=10.0)
    res = await mw(_make_request, None, method)  # type: ignore[arg-type]
    assert res == "ok"
    assert attempts == 2
    assert sleeps == [1.5]


def test_apply_filename_affixes_and_safe_extract(tmp_path: Path):
    src = tmp_path / "video.mp4"
    src.write_bytes(b"mp4")
    renamed = apply_filename_affixes(src, prefix="[CH]/", suffix="_v1!")
    assert renamed.exists()
    assert renamed.suffix == ".mp4"
    assert "/" not in renamed.name and "!" not in renamed.name
    assert renamed.name.startswith("CH") and renamed.stem.endswith("_v1")

    good_zip = tmp_path / "good.zip"
    with zipfile.ZipFile(good_zip, "w") as zf:
        zf.writestr("hello.txt", "world")
    out_dir = tmp_path / "ext_good"
    files = safe_extract_archive(good_zip, out_dir)
    assert len(files) == 1 and files[0].read_text(encoding="utf-8") == "world"

    bad_zip = tmp_path / "slip.zip"
    with zipfile.ZipFile(bad_zip, "w") as zf:
        zf.writestr("../evil.txt", "nope")
    with pytest.raises(ValueError, match="unsafe path"):
        safe_extract_archive(bad_zip, tmp_path / "ext_bad")

    bomb_zip = tmp_path / "bomb.zip"
    with zipfile.ZipFile(bomb_zip, "w") as zf:
        zf.writestr("big.bin", b"0" * 2048)
    with pytest.raises(ValueError, match="maximum allowed size"):
        safe_extract_archive(bomb_zip, tmp_path / "ext_bomb", max_total_bytes=512)


@pytest.mark.asyncio
async def test_rclone_and_playwright_guards(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("RCLONE_REMOTE", "")
    monkeypatch.setattr("bot.services.rclone_service.shutil.which", lambda _name: None)
    assert not is_rclone_configured()
    f = tmp_path / "a.bin"
    f.write_bytes(b"123")
    with pytest.raises(RuntimeError, match="rclone"):
        await upload_file_with_rclone(f)

    # Playwright fallback safely returns empty when disabled
    monkeypatch.setenv("PLAYWRIGHT_FALLBACK_ENABLED", "false")
    assert await extract_media_urls_via_browser("https://example.com/v") == []


@pytest.mark.asyncio
async def test_group_ext_options_and_dedup_memory(db_session_factory):
    async with db_session_factory() as session:
        opts = await set_group_ext_options(
            session,
            -100123456,
            auto_delete_link=True,
            show_sender_credit=True,
            dedup_reply_in_group=True,
        )
        await session.commit()
        assert opts == {
            "auto_delete_link": True,
            "show_sender_credit": True,
            "dedup_reply_in_group": True,
        }
        loaded = await get_group_ext_options(session, -100123456)
        assert loaded == opts

    record_group_dedup_message_id(-100123456, "https://x.com/test/status/1", 777)
    assert get_group_dedup_message_id(-100123456, "https://x.com/test/status/1") == 777
    assert get_group_dedup_message_id(-100999999, "https://x.com/test/status/1") is None


def test_parse_pyrogram_proxy():
    assert parse_pyrogram_proxy("") is None
    assert parse_pyrogram_proxy("socks5://user:pass@127.0.0.1:1080") == {
        "scheme": "socks5",
        "hostname": "127.0.0.1",
        "port": 1080,
        "username": "user",
        "password": "pass",
    }
    assert parse_pyrogram_proxy("http://10.0.0.2:8888") == {
        "scheme": "http",
        "hostname": "10.0.0.2",
        "port": 8888,
    }
    with pytest.raises(ValueError, match="Invalid proxy URL"):
        parse_pyrogram_proxy("ftp://bad:123")
