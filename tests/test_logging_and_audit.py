"""Tests for centralized logging, secret redaction, error alerting, and AdminLog audit coverage."""
from __future__ import annotations

import logging
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from aiohttp import web
from aiohttp.test_utils import make_mocked_request
from sqlalchemy import select

from bot.common.logging_setup import (
    RedactingFilter,
    SafeAccessLogger,
    notify_error_throttled,
    reset_error_alert_throttle,
    sanitize_log_text,
    warn_insecure_production_defaults,
)
from bot.db.models import AdminLog
from bot.db.repositories.user_repo import UserRepository
from bot.web.routes_admin import handle_admin_backup_download, handle_toggle_ban
from bot.web.server import api_error_middleware


def test_sanitize_log_text_redacts_query_secrets_and_bot_tokens():
    raw = (
        "GET /api/user/progress?initData=query_id%3D123&webToken=abc.def.ghi&ok=1 "
        "POST /api/admin/backup/download?password=supersecret "
        "https://api.telegram.org/bot123456789:AAHfakeTokenValueWithEnoughLength99999/getMe"
    )
    cleaned = sanitize_log_text(raw)
    assert "query_id%3D123" not in cleaned
    assert "abc.def.ghi" not in cleaned
    assert "supersecret" not in cleaned
    assert "AAHfakeTokenValueWithEnoughLength99999" not in cleaned
    assert "ok=1" in cleaned
    assert "[REDACTED]" in cleaned


def test_redacting_filter_scrubs_formatted_args():
    flt = RedactingFilter()
    rec = logging.LogRecord("test", logging.INFO, __file__, 1, "url=%s", ("/stream?webToken=tok123&t=sig1",), None)
    assert flt.filter(rec) is True
    msg = rec.getMessage()
    assert "tok123" not in msg
    assert "sig1" not in msg
    assert "webToken=[REDACTED]" in msg


def test_safe_access_logger_redacts_path_qs():
    inner_logger = MagicMock()
    access_logger = SafeAccessLogger(inner_logger, "")
    req = SimpleNamespace(
        path_qs="/api/user/jobs/u1/stream?initData=secretdata&webToken=jwt123",
        path="/api/user/jobs/u1/stream",
        remote="1.2.3.4",
        method="GET",
    )
    resp = SimpleNamespace(status=200, body_length=512, content_length=512)
    access_logger.log(req, resp, 0.123)
    inner_logger.info.assert_called_once()
    logged_args = " ".join(str(a) for a in inner_logger.info.call_args.args)
    assert "secretdata" not in logged_args
    assert "jwt123" not in logged_args
    assert "[REDACTED]" in logged_args


def test_warn_insecure_production_defaults(caplog):
    test_logger = logging.getLogger("test.startup")
    with patch("bot.common.logging_setup.get_settings") as mock_settings:
        mock_settings.return_value = SimpleNamespace(SESSION_ENCRYPTION_KEY="dev-insecure-key-change-in-production")
        with caplog.at_level(logging.WARNING, logger="test.startup"):
            warn_insecure_production_defaults(test_logger)
    assert any("SESSION_ENCRYPTION_KEY" in r.message for r in caplog.records)


@pytest.mark.asyncio
async def test_notify_error_throttled_sends_html_and_throttles():
    reset_error_alert_throttle()
    fake_bot = object()
    with patch("bot.services.admin_notifier.notify_admin_topic", new=AsyncMock(return_value=42)) as mock_notify:
        sent_first = await notify_error_throttled(
            fake_bot,
            "web.api",
            RuntimeError("boom <tag> ?webToken=secret123"),
            context="GET /api/x?initData=secret456",
            cooldown_seconds=300,
        )
        sent_second = await notify_error_throttled(
            fake_bot,
            "web.api",
            RuntimeError("duplicate"),
            context="GET /api/x",
            cooldown_seconds=300,
        )
    assert sent_first is True
    assert sent_second is False
    mock_notify.assert_awaited_once()
    topic_attr = mock_notify.call_args.args[1]
    html_text = mock_notify.call_args.args[2]
    assert topic_attr == "ADMIN_TOPIC_ERRORS"
    assert "<tag>" not in html_text
    assert "&lt;tag&gt;" in html_text
    assert "secret123" not in html_text
    assert "secret456" not in html_text
    reset_error_alert_throttle()


@pytest.mark.asyncio
async def test_api_error_middleware_returns_500_and_alerts():
    req = make_mocked_request("GET", "/api/user/boom")
    req.app["bot"] = object()

    async def _failing_handler(_request):
        raise RuntimeError("unexpected crash")

    with patch("bot.web.server.notify_error_throttled", new=AsyncMock(return_value=True)) as mock_alert:
        resp = await api_error_middleware(req, _failing_handler)
    assert isinstance(resp, web.Response)
    assert resp.status == 500
    assert b'"ok": false' in resp.body
    mock_alert.assert_awaited_once()


@pytest.mark.asyncio
async def test_toggle_ban_and_backup_download_write_admin_logs_and_ignore_query_password(db_session_factory):
    async with db_session_factory() as session:
        await UserRepository(session).get_or_create(990011)
        await session.commit()

    ban_req = make_mocked_request(
        "POST",
        "/api/admin/users/990011/toggle-ban",
        match_info={"tg_id": "990011"},
    )
    ban_req.app["session_factory"] = db_session_factory

    with patch("bot.web.routes_admin.require_admin_access", new=AsyncMock(return_value={"id": 10001})):
        ban_resp = await handle_toggle_ban(ban_req)
    assert ban_resp.status == 200

    bkp_req = make_mocked_request(
        "GET",
        "/api/admin/backup/download?password=should_be_ignored",
    )
    bkp_req.app["session_factory"] = db_session_factory
    captured_pw: list[str | None] = []

    async def _fake_backup(_session, password=None):
        captured_pw.append(password)
        return "backup.zip", b"PK\x05\x06" + b"\x00" * 18

    with (
        patch("bot.web.routes_admin.require_admin_access", new=AsyncMock(return_value={"id": 10001})),
        patch("bot.web.routes_admin.build_encrypted_backup_bytes", side_effect=_fake_backup),
    ):
        bkp_resp = await handle_admin_backup_download(bkp_req)
    assert bkp_resp.status == 200
    assert captured_pw == [None]

    async with db_session_factory() as session:
        logs = (await session.execute(select(AdminLog).order_by(AdminLog.id.asc()))).scalars().all()
    actions = {log.action: log for log in logs}
    assert "toggle_ban" in actions
    assert actions["toggle_ban"].target == "user:990011"
    assert "backup_download" in actions
    assert actions["backup_download"].details == {"encrypted": False, "bytes": 22}


def test_nginx_conf_redacts_query_string():
    nginx_conf = Path("deploy/nginx.conf").read_text(encoding="utf-8")
    assert "log_format vexla_redacted" in nginx_conf
    assert "access_log /var/log/nginx/access.log vexla_redacted;" in nginx_conf
    fmt_line = next(line for line in nginx_conf.splitlines() if "log_format vexla_redacted" in line)
    assert "$uri" in fmt_line
    assert "$args" not in fmt_line
    assert "$query_string" not in fmt_line
    assert "$request_uri" not in fmt_line
