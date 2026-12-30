"""Per-Group managed bot policy configuration (platform allowlist, max MB, VIP-only, admin tag, UX toggles)."""

from __future__ import annotations

import time

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.db.models import AppSetting, GroupConfig
from bot.services.quota_service import EffectiveEntitlements

_GROUP_DEDUP_TTL_SEC = 7 * 24 * 3600
_GROUP_DEDUP_MEM: dict[tuple[int, str], tuple[int, float]] = {}


def _ext_key(chat_id: int) -> str:
    return f"grp_ext:{chat_id}"


async def get_group_ext_options(session: AsyncSession, chat_id: int) -> dict:
    row = (await session.execute(select(AppSetting).where(AppSetting.key == _ext_key(chat_id)))).scalar_one_or_none()
    data = dict(row.value_json or {}) if row else {}
    return {
        "auto_delete_link": bool(data.get("auto_delete_link", False)),
        "show_sender_credit": bool(data.get("show_sender_credit", False)),
        "dedup_reply_in_group": bool(data.get("dedup_reply_in_group", False)),
    }


async def set_group_ext_options(
    session: AsyncSession,
    chat_id: int,
    *,
    auto_delete_link: bool | None = None,
    show_sender_credit: bool | None = None,
    dedup_reply_in_group: bool | None = None,
) -> dict:
    cur = await get_group_ext_options(session, chat_id)
    if auto_delete_link is not None:
        cur["auto_delete_link"] = bool(auto_delete_link)
    if show_sender_credit is not None:
        cur["show_sender_credit"] = bool(show_sender_credit)
    if dedup_reply_in_group is not None:
        cur["dedup_reply_in_group"] = bool(dedup_reply_in_group)
    key = _ext_key(chat_id)
    row = (await session.execute(select(AppSetting).where(AppSetting.key == key))).scalar_one_or_none()
    if row is None:
        session.add(AppSetting(key=key, value_json=cur))
    else:
        row.value_json = cur
    await session.flush()
    return cur


def get_group_dedup_message_id(chat_id: int, normalized_url: str) -> int | None:
    hit = _GROUP_DEDUP_MEM.get((chat_id, normalized_url))
    if not hit:
        return None
    msg_id, expires_at = hit
    if time.monotonic() >= expires_at:
        _GROUP_DEDUP_MEM.pop((chat_id, normalized_url), None)
        return None
    return msg_id


def record_group_dedup_message_id(chat_id: int, normalized_url: str, message_id: int | None) -> None:
    if not message_id or not normalized_url:
        return
    if len(_GROUP_DEDUP_MEM) > 4000:
        now = time.monotonic()
        stale = [k for k, (_, exp) in _GROUP_DEDUP_MEM.items() if exp <= now]
        for k in stale[:1000]:
            _GROUP_DEDUP_MEM.pop(k, None)
    _GROUP_DEDUP_MEM[(chat_id, normalized_url)] = (int(message_id), time.monotonic() + _GROUP_DEDUP_TTL_SEC)


async def get_group_config(session: AsyncSession, chat_id: int) -> GroupConfig | None:
    return (await session.execute(select(GroupConfig).where(GroupConfig.chat_id == chat_id))).scalar_one_or_none()


async def list_owner_groups(session: AsyncSession, owner_telegram_id: int) -> list[GroupConfig]:
    res = await session.execute(
        select(GroupConfig)
        .where(GroupConfig.owner_telegram_id == owner_telegram_id)
        .order_by(GroupConfig.updated_at.desc())
    )
    return list(res.scalars().all())


async def upsert_group_config(
    session: AsyncSession,
    *,
    chat_id: int,
    owner_telegram_id: int,
    allowed_platforms: list[str] | None = None,
    max_file_mb: int = 100,
    vip_only: bool = False,
    admin_tag: str = "",
    is_enabled: bool = True,
) -> GroupConfig:
    cleaned_plats = [p.strip().lower() for p in (allowed_platforms or []) if p and p.strip()]
    cfg = await get_group_config(session, chat_id)
    if cfg is None:
        cfg = GroupConfig(
            chat_id=chat_id,
            owner_telegram_id=owner_telegram_id,
            allowed_platforms_json=cleaned_plats,
            max_file_mb=max(10, min(2000, int(max_file_mb or 100))),
            vip_only=bool(vip_only),
            admin_tag=(admin_tag or "").strip()[:64],
            is_enabled=bool(is_enabled),
        )
        session.add(cfg)
    else:
        if cfg.owner_telegram_id != owner_telegram_id:
            raise ValueError("شما مالک تنظیمات این گروه نیستید.")
        cfg.allowed_platforms_json = cleaned_plats
        cfg.max_file_mb = max(10, min(2000, int(max_file_mb or 100)))
        cfg.vip_only = bool(vip_only)
        cfg.admin_tag = (admin_tag or "").strip()[:64]
        cfg.is_enabled = bool(is_enabled)
    await session.flush()
    return cfg


async def evaluate_group_policy(
    session: AsyncSession,
    chat_id: int,
    platform_id: str,
    ent: EffectiveEntitlements,
) -> tuple[bool, str | None, dict]:
    """Check whether a group allows downloading from `platform_id` for `ent`."""
    cfg = await get_group_config(session, chat_id)
    if cfg is None:
        return True, None, {}
    if not cfg.is_enabled:
        return False, "⛔ دانلود در این گروه توسط مدیر گروه غیرفعال شده است.", {}
    if cfg.vip_only and not ent.is_paid:
        return False, "💎 دانلود در این گروه فقط برای کاربران دارای اشتراک VIP مجاز است.", {}
    allowed = [p.lower() for p in (cfg.allowed_platforms_json or [])]
    if allowed and platform_id.lower() not in allowed:
        return False, f"⚠️ مدیر گروه فقط پلتفرم‌های {', '.join(allowed)} را در این گروه مجاز کرده است.", {}
    ext = await get_group_ext_options(session, chat_id)
    return True, None, {"max_file_mb": cfg.max_file_mb, "admin_tag": cfg.admin_tag, **ext}
