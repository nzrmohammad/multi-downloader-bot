"""Curated artist discography & playlist catalog stored in AppSetting (zero-hosting metadata)."""
from __future__ import annotations

import re
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.db.models import AppSetting, DownloadJob
from bot.downloaders.base import DownloadContext
from bot.downloaders.registry import get_registry
from bot.services.music_search import (
    is_remix_or_mix_track,
    resolve_direct_audio_url,
    search_music,
    search_official_artist_songs,
)

ARTIST_CATALOG_KEY = "artist_playlists_catalog"
_SLUG_RE = re.compile(r"[^a-z0-9\-]+")
_HEX_COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{3,8}$")

DEFAULT_ARTIST_PLAYLISTS: list[dict[str, Any]] = [
    {
        "slug": "dariush",
        "name_fa": "داریوش اقبالی",
        "name_en": "Dariush",
        "subtitle_fa": "گلچین آثار ماندگار",
        "subtitle_en": "Classic Collection",
        "accent": "#6366F1",
        "search_query": "Dariush Eghbali best songs",
        "source_url": "",
    },
    {
        "slug": "siavash-ghomayshi",
        "name_fa": "سیاوش قمیشی",
        "name_en": "Siavash Ghomayshi",
        "subtitle_fa": "منتخب آلبوم‌ها و تک‌آهنگ‌ها",
        "subtitle_en": "Essential Tracks",
        "accent": "#0EA5E9",
        "search_query": "Siavash Ghomayshi best songs",
        "source_url": "",
    },
    {
        "slug": "ebi",
        "name_fa": "ابی",
        "name_en": "Ebi",
        "subtitle_fa": "برترین آثار کلاسیک",
        "subtitle_en": "Greatest Hits",
        "accent": "#F59E0B",
        "search_query": "Ebi best songs",
        "source_url": "",
    },
    {
        "slug": "moein",
        "name_fa": "معین",
        "name_en": "Moein",
        "subtitle_fa": "پلی‌لیست عاشقانه و نوستالژیک",
        "subtitle_en": "Nostalgic Hits",
        "accent": "#EC4899",
        "search_query": "Moein best songs",
        "source_url": "",
    },
    {
        "slug": "hayedeh",
        "name_fa": "هایده",
        "name_en": "Hayedeh",
        "subtitle_fa": "ماندگارترین ترانه‌ها",
        "subtitle_en": "Timeless Classics",
        "accent": "#10B981",
        "search_query": "Hayedeh best songs",
        "source_url": "",
    },
    {
        "slug": "shadmehr",
        "name_fa": "شادمهر عقیلی",
        "name_en": "Shadmehr Aghili",
        "subtitle_fa": "مجموعه آثار پرطرفدار",
        "subtitle_en": "Popular Collection",
        "accent": "#8B5CF6",
        "search_query": "Shadmehr Aghili best songs",
        "source_url": "",
    },
    {
        "slug": "googoosh",
        "name_fa": "گوگوش",
        "name_en": "Googoosh",
        "subtitle_fa": "گلچین تاریخ موسیقی پاپ",
        "subtitle_en": "Pop Icons",
        "accent": "#D946EF",
        "search_query": "Googoosh best songs",
        "source_url": "",
    },
    {
        "slug": "mahasti",
        "name_fa": "مهستی",
        "name_en": "Mahasti",
        "subtitle_fa": "ترانه‌های جاودانه کلاسیک",
        "subtitle_en": "Timeless Melodies",
        "accent": "#14B8A6",
        "search_query": "Mahasti best songs",
        "source_url": "",
    },
    {
        "slug": "homeyra",
        "name_fa": "حمیرا",
        "name_en": "Homeyra",
        "subtitle_fa": "گلچین آثار اصیل و پاپ",
        "subtitle_en": "Classic Gems",
        "accent": "#F97316",
        "search_query": "Homeyra best songs",
        "source_url": "",
    },
    {
        "slug": "farhad",
        "name_fa": "فرهاد مهراد",
        "name_en": "Farhad Mehrad",
        "subtitle_fa": "آثار ماندگار راک و کلاسیک",
        "subtitle_en": "Iconic Ballads",
        "accent": "#64748B",
        "search_query": "Farhad Mehrad best songs",
        "source_url": "",
    },
    {
        "slug": "fereydoun-foroughi",
        "name_fa": "فریدون فروغی",
        "name_en": "Fereydoun Foroughi",
        "subtitle_fa": "گلچین ترانه‌های خاطره‌انگیز",
        "subtitle_en": "Vintage Classics",
        "accent": "#EF4444",
        "search_query": "Fereydoun Foroughi best songs",
        "source_url": "",
    },
    {
        "slug": "habib",
        "name_fa": "حبیب",
        "name_en": "Habib",
        "subtitle_fa": "برترین آثار پاپ و راک",
        "subtitle_en": "Legendary Songs",
        "accent": "#3B82F6",
        "search_query": "Habib Mohebian best songs",
        "source_url": "",
    },
    {
        "slug": "sattar",
        "name_fa": "ستار",
        "name_en": "Sattar",
        "subtitle_fa": "منتخب آهنگ‌های قدیمی",
        "subtitle_en": "Golden Hits",
        "accent": "#06B6D4",
        "search_query": "Sattar best songs",
        "source_url": "",
    },
    {
        "slug": "vigen",
        "name_fa": "ویگن",
        "name_en": "Vigen",
        "subtitle_fa": "سلطان جاز و پاپ ایران",
        "subtitle_en": "Jazz & Pop Classics",
        "accent": "#EAB308",
        "search_query": "Vigen best songs",
        "source_url": "",
    },
    {
        "slug": "martik",
        "name_fa": "مارتیک",
        "name_en": "Martik",
        "subtitle_fa": "خاطره‌سازترین ترانه‌ها",
        "subtitle_en": "Sweet Classics",
        "accent": "#A855F7",
        "search_query": "Martik best songs",
        "source_url": "",
    },
    {
        "slug": "shohreh",
        "name_fa": "شهره",
        "name_en": "Shohreh",
        "subtitle_fa": "پلی‌لیست شاد و نوستالژیک",
        "subtitle_en": "Upbeat Nostalgia",
        "accent": "#F43F5E",
        "search_query": "Shohreh Solati best songs",
        "source_url": "",
    },
    {
        "slug": "mohsen-chavoshi",
        "name_fa": "محسن چاوشی",
        "name_en": "Mohsen Chavoshi",
        "subtitle_fa": "گلچین آلبوم‌ها و تک‌آهنگ‌ها",
        "subtitle_en": "Top Albums",
        "accent": "#22C55E",
        "search_query": "Mohsen Chavoshi best songs",
        "source_url": "",
    },
    {
        "slug": "homayoun-shajarian",
        "name_fa": "همایون شجریان",
        "name_en": "Homayoun Shajarian",
        "subtitle_fa": "موسیقی اصیل و تلفیقی",
        "subtitle_en": "Traditional & Fusion",
        "accent": "#0284C7",
        "search_query": "Homayoun Shajarian best songs",
        "source_url": "",
    },
    {
        "slug": "andy",
        "name_fa": "اندی",
        "name_en": "Andy",
        "subtitle_fa": "آثار شاد و خاطره‌انگیز",
        "subtitle_en": "Classic Party Hits",
        "accent": "#F43F5E",
        "search_query": "Andy Madadian",
        "source_url": "",
    },
    {
        "slug": "kouros",
        "name_fa": "کوروس",
        "name_en": "Kouros",
        "subtitle_fa": "نوستالژی دهه ۶۰ و ۷۰",
        "subtitle_en": "Retro Classics",
        "accent": "#FB923C",
        "search_query": "Kouros Shahmiri",
        "source_url": "",
    },
    {
        "slug": "aref",
        "name_fa": "عارف",
        "name_en": "Aref",
        "subtitle_fa": "آثار ماندگار پاپ کلاسیک",
        "subtitle_en": "Golden Voice",
        "accent": "#EAB308",
        "search_query": "Aref Arefkia",
        "source_url": "",
    },
    {
        "slug": "shahram-shabpareh",
        "name_fa": "شهرام شب‌پره",
        "name_en": "Shahram Shabpareh",
        "subtitle_fa": "گلچین آثار شاد و قدیمی",
        "subtitle_en": "Pop Dance Classics",
        "accent": "#EC4899",
        "search_query": "Shahram Shabpareh",
        "source_url": "",
    },
    {
        "slug": "shahram-solati",
        "name_fa": "شهرام صولتی",
        "name_en": "Shahram Solati",
        "subtitle_fa": "منتخب ترانه‌های خاطره",
        "subtitle_en": "Classic Favorites",
        "accent": "#8B5CF6",
        "search_query": "Shahram Solati",
        "source_url": "",
    },
    {
        "slug": "leila-forouhar",
        "name_fa": "لیلا فروهر",
        "name_en": "Leila Forouhar",
        "subtitle_fa": "آثار پاپ و خاطره‌انگیز",
        "subtitle_en": "Pop Classics",
        "accent": "#D946EF",
        "search_query": "Leila Forouhar",
        "source_url": "",
    },
    {
        "slug": "mansour",
        "name_fa": "منصور",
        "name_en": "Mansour",
        "subtitle_fa": "آلبوم‌ها و تک‌آهنگ‌ها",
        "subtitle_en": "Essential Tracks",
        "accent": "#3B82F6",
        "search_query": "Mansour Jafari",
        "source_url": "",
    },
    {
        "slug": "susan-roshan",
        "name_fa": "سوزان روشن",
        "name_en": "Susan Roshan",
        "subtitle_fa": "پاپ نوستالژیک",
        "subtitle_en": "90s Classics",
        "accent": "#10B981",
        "search_query": "Susan Roshan",
        "source_url": "",
    },
    {
        "slug": "nooshafarin",
        "name_fa": "نوش‌آفرین",
        "name_en": "Nooshafarin",
        "subtitle_fa": "ترانه‌های قدیمی ماندگار",
        "subtitle_en": "Vintage Hits",
        "accent": "#14B8A6",
        "search_query": "Nooshafarin",
        "source_url": "",
    },
    {
        "slug": "siavash-shams",
        "name_fa": "سیاوش شمس",
        "name_en": "Siavash Shams",
        "subtitle_fa": "نوستالژی صحنه و پاپ",
        "subtitle_en": "Sahneh Classics",
        "accent": "#0EA5E9",
        "search_query": "Siavash Shams",
        "source_url": "",
    },
    {
        "slug": "davood-behboudi",
        "name_fa": "داوود بهبودی",
        "name_en": "Davood Behboudi",
        "subtitle_fa": "آثار عاشقانه قدیمی",
        "subtitle_en": "Classic Ballads",
        "accent": "#6366F1",
        "search_query": "Davood Behboudi",
        "source_url": "",
    },
    {
        "slug": "mohammadreza-shajarian",
        "name_fa": "محمدرضا شجریان",
        "name_en": "M.R. Shajarian",
        "subtitle_fa": "موسیقی سنتی و اصیل ایران",
        "subtitle_en": "Classical Persian",
        "accent": "#0F766E",
        "search_query": "Mohammadreza Shajarian",
        "source_url": "",
    },
    {
        "slug": "alireza-eftekhari",
        "name_fa": "علیرضا افتخاری",
        "name_en": "Alireza Eftekhari",
        "subtitle_fa": "تصنیف‌ها و آثار اصیل",
        "subtitle_en": "Traditional Gems",
        "accent": "#475569",
        "search_query": "Alireza Eftekhari",
        "source_url": "",
    },
    {
        "slug": "gholamhossein-banan",
        "name_fa": "غلامحسین بنان",
        "name_en": "Banan",
        "subtitle_fa": "آثار جاودانه موسیقی ایران",
        "subtitle_en": "Masterpieces",
        "accent": "#B45309",
        "search_query": "Gholamhossein Banan",
        "source_url": "",
    },
]


def _normalize_slug(raw: str) -> str:
    clean = _SLUG_RE.sub("-", raw.strip().lower()).strip("-")
    return clean[:48] or f"artist-{uuid.uuid4().hex[:6]}"


def _sanitize_tracks(raw_tracks: Any) -> list[dict[str, str]]:
    if not isinstance(raw_tracks, list):
        return []
    out: list[dict[str, str]] = []
    seen_urls: set[str] = set()
    for entry in raw_tracks[:60]:
        if not isinstance(entry, dict):
            continue
        url = str(entry.get("url") or "").strip()[:500]
        if not url.startswith(("http://", "https://")) or url in seen_urls:
            continue
        seen_urls.add(url)
        title = str(entry.get("title") or "").strip()[:120] or url.rsplit("/", 1)[-1][:60]
        artist = str(entry.get("artist") or "").strip()[:80]
        tid = str(entry.get("id") or f"custom-{uuid.uuid4().hex[:8]}")[:64]
        out.append({"id": tid, "title": title, "artist": artist, "url": url})
    return out


def _sanitize_item(raw: dict[str, Any]) -> dict[str, Any]:
    name_fa = str(raw.get("name_fa") or raw.get("name_en") or "").strip()[:60]
    name_en = str(raw.get("name_en") or name_fa).strip()[:60]
    if not name_fa:
        raise ValueError("نام هنرمند یا پلی‌لیست نمی‌تواند خالی باشد.")
    slug = _normalize_slug(str(raw.get("slug") or name_en or name_fa))
    source_url = str(raw.get("source_url") or "").strip()[:500]
    if source_url and not source_url.startswith(("http://", "https://")):
        raise ValueError("لینک مرجع باید با http یا https شروع شود.")
    cover_url = str(raw.get("cover_url") or "").strip()[:500]
    if cover_url and not cover_url.startswith(("http://", "https://")):
        raise ValueError("لینک کاور باید با http یا https شروع شود.")
    search_query = str(raw.get("search_query") or f"{name_en} best songs").strip()[:120]
    raw_accent = str(raw.get("accent") or "#6366F1").strip()[:20]
    accent = raw_accent if _HEX_COLOR_RE.match(raw_accent) else "#6366F1"
    return {
        "slug": slug,
        "name_fa": name_fa,
        "name_en": name_en,
        "subtitle_fa": str(raw.get("subtitle_fa") or "").strip()[:80],
        "subtitle_en": str(raw.get("subtitle_en") or "").strip()[:80],
        "accent": accent,
        "cover_url": cover_url or None,
        "search_query": search_query,
        "source_url": source_url,
        "tracks": _sanitize_tracks(raw.get("tracks")),
    }


async def list_artist_playlists(session: AsyncSession) -> list[dict[str, Any]]:
    """Return configured curated artist playlists, falling back to built-in defaults."""
    row = (await session.execute(select(AppSetting).where(AppSetting.key == ARTIST_CATALOG_KEY))).scalar_one_or_none()
    if row is None or not isinstance(row.value_json, dict):
        return [dict(item) for item in DEFAULT_ARTIST_PLAYLISTS]
    items = row.value_json.get("items")
    if not isinstance(items, list) or not items:
        return [dict(item) for item in DEFAULT_ARTIST_PLAYLISTS]
    return [dict(it) for it in items if isinstance(it, dict) and it.get("slug")]


async def _save_artist_playlists(session: AsyncSession, items: list[dict[str, Any]]) -> None:
    row = (await session.execute(select(AppSetting).where(AppSetting.key == ARTIST_CATALOG_KEY))).scalar_one_or_none()
    if row is None:
        session.add(AppSetting(key=ARTIST_CATALOG_KEY, value_json={"items": items}))
    else:
        row.value_json = {"items": items}
    await session.flush()


async def upsert_artist_playlist(session: AsyncSession, payload: dict[str, Any]) -> dict[str, Any]:
    item = _sanitize_item(payload)
    items = await list_artist_playlists(session)
    for idx, existing in enumerate(items):
        if existing.get("slug") == item["slug"]:
            items[idx] = item
            await _save_artist_playlists(session, items)
            return item
    if len(items) >= 40:
        raise ValueError("حداکثر 40 پلی‌لیست منتخب مجاز است.")
    items.append(item)
    await _save_artist_playlists(session, items)
    return item


async def delete_artist_playlist(session: AsyncSession, slug: str) -> bool:
    clean = slug.strip().lower()
    items = await list_artist_playlists(session)
    filtered = [it for it in items if str(it.get("slug") or "").lower() != clean]
    if len(filtered) == len(items):
        return False
    await _save_artist_playlists(session, filtered)
    return True


async def _find_user_cached_job_map(
    session: AsyncSession,
    user_id: int,
    urls: list[str],
) -> dict[str, str]:
    clean_urls = [u.strip() for u in urls if u and u.strip()]
    if not clean_urls:
        return {}
    rows = (
        await session.execute(
            select(DownloadJob.source_url, DownloadJob.job_uid)
            .where(
                DownloadJob.user_telegram_id == user_id,
                DownloadJob.source_url.in_(clean_urls),
                DownloadJob.telegram_file_id.is_not(None),
                DownloadJob.status == "done",
            )
            .order_by(DownloadJob.created_at.desc())
        )
    ).all()
    out: dict[str, str] = {}
    for src, uid in rows:
        if src and uid and src not in out:
            out[src] = uid
    return out


def _dedup_and_filter_hits(
    hits: list[Any],
    *,
    mode: str,
    limit: int,
    artist_label: str,
    cover_url: str | None,
) -> list[dict[str, Any]]:
    filtered: list[dict[str, Any]] = []
    seen_titles: set[str] = set()
    for h in hits:
        norm_title = " ".join(str(h.title or "").strip().lower().split())
        if not norm_title or norm_title in seen_titles:
            continue
        is_mix = is_remix_or_mix_track(h.title, h.duration_sec)
        if mode == "songs" and is_mix:
            continue
        if mode == "remixes" and not is_mix:
            continue
        seen_titles.add(norm_title)
        filtered.append(
            {
                "id": h.id,
                "title": h.title,
                "artist": h.artist or artist_label,
                "duration_sec": h.duration_sec,
                "thumbnail_url": h.thumbnail_url or cover_url,
                "url": h.url,
                "platform": "youtube",
                "is_remix": is_mix,
            }
        )
        if len(filtered) >= limit:
            break
    return filtered


async def fetch_artist_tracks(
    session: AsyncSession,
    user_id: int,
    slug: str,
    *,
    limit: int = 60,
    mode: str = "songs",
    proxy_url: str | None = None,
) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    """Fetch curated artist tracks separated into original songs vs remixes/mixes."""
    items = await list_artist_playlists(session)
    artist = next((it for it in items if str(it.get("slug") or "").lower() == slug.strip().lower()), None)
    if artist is None:
        return None, []

    norm_mode = mode if mode in ("songs", "remixes", "all") else "songs"
    artist_label = str(artist.get("name_fa") or artist.get("name_en") or "")
    cover_url = artist.get("cover_url")
    tracks: list[dict[str, Any]] = []

    if norm_mode != "remixes":
        for raw_t in _sanitize_tracks(artist.get("tracks"))[:limit]:
            matched_prov = get_registry().match_url(raw_t["url"])
            tracks.append(
                {
                    "id": raw_t["id"],
                    "title": raw_t["title"],
                    "artist": raw_t["artist"] or artist_label,
                    "duration_sec": None,
                    "thumbnail_url": cover_url,
                    "url": raw_t["url"],
                    "platform": matched_prov.platform_id if matched_prov else "youtube",
                    "is_remix": is_remix_or_mix_track(raw_t["title"]),
                }
            )

    source_url = str(artist.get("source_url") or "").strip()
    if not tracks and not proxy_url:
        return artist, []
    if not tracks and source_url and norm_mode != "remixes":
        provider = get_registry().match_url(source_url)
        if provider is not None:
            from bot.common.helpers import temp_work_dir

            with temp_work_dir("artist") as work_dir:
                try:
                    meta = await provider.extract(source_url, DownloadContext(work_dir=work_dir, proxy_url=proxy_url))
                    for entry in (meta.entries or [])[:limit]:
                        tracks.append(
                            {
                                "id": str(entry.id),
                                "title": str(entry.title or "Track")[:120],
                                "artist": artist_label,
                                "duration_sec": entry.duration_sec,
                                "thumbnail_url": meta.thumbnail_url or cover_url,
                                "url": entry.url,
                                "platform": provider.platform_id,
                                "is_remix": is_remix_or_mix_track(str(entry.title or ""), entry.duration_sec),
                            }
                        )
                except Exception:
                    tracks = []

    if not tracks:
        base_name = str(artist.get("name_en") or artist.get("name_fa") or artist.get("search_query") or "").strip()
        if norm_mode == "remixes":
            query = f"{base_name} remix nonstop mix"
            hits = await search_music(
                query, limit=min(limit * 2, 80), kind="music", raw_query=True, proxy_url=proxy_url
            )
            tracks = _dedup_and_filter_hits(
                hits, mode="remixes", limit=limit, artist_label=artist_label, cover_url=cover_url
            )
            if not tracks:
                tracks = _dedup_and_filter_hits(
                    hits, mode="all", limit=limit, artist_label=artist_label, cover_url=cover_url
                )
        else:
            official_hits = await search_official_artist_songs(base_name, limit=limit, proxy_url=proxy_url)
            if len(official_hits) >= 5:
                tracks = [
                    {
                        "id": h.id,
                        "title": h.title,
                        "artist": h.artist or artist_label,
                        "duration_sec": h.duration_sec,
                        "thumbnail_url": h.thumbnail_url or cover_url,
                        "url": h.url,
                        "platform": "apple_music",
                        "is_remix": False,
                    }
                    for h in official_hits
                ]
            else:
                raw_base = str(artist.get("search_query") or base_name).strip()
                cleaned_base = re.sub(r"\bbest songs\b", "", raw_base, flags=re.IGNORECASE).strip() or base_name
                query = f"{cleaned_base} topic official audio"
                hits = await search_music(
                    query, limit=min(limit * 2, 100), kind="music", raw_query=True, proxy_url=proxy_url
                )
                tracks = _dedup_and_filter_hits(
                    hits, mode=norm_mode, limit=limit, artist_label=artist_label, cover_url=cover_url
                )
                if len(tracks) < min(20, limit):
                    fallback_hits = await search_music(
                        f"{cleaned_base} song",
                        limit=min(limit * 2, 80),
                        kind="music",
                        raw_query=True,
                        proxy_url=proxy_url,
                    )
                    seen = {t["id"] for t in tracks}
                    extra = _dedup_and_filter_hits(
                        [h for h in fallback_hits if h.id not in seen],
                        mode=norm_mode,
                        limit=limit - len(tracks),
                        artist_label=artist_label,
                        cover_url=cover_url,
                    )
                    tracks.extend(extra)

    cached_map = await _find_user_cached_job_map(session, user_id, [t["url"] for t in tracks])
    for t in tracks:
        job_uid = cached_map.get(t["url"])
        t["cached_job_uid"] = job_uid
        t["is_cached"] = bool(job_uid)
    return artist, tracks


async def resolve_track_stream(
    session: AsyncSession,
    user_id: int,
    track_url: str,
    *,
    proxy_url: str | None = None,
    proxy_urls: list[str] | None = None,
    title: str | None = None,
    artist: str | None = None,
    expected_duration_sec: int | None = None,
) -> dict[str, Any]:
    """Return cached Telegram stream or proxy-resolved audio URL (never direct server IP)."""
    clean_url = track_url.strip()
    if clean_url and not clean_url.startswith(("http://", "https://")):
        return {"ok": False, "error": "لینک ترک نامعتبر است."}

    if clean_url:
        cached_map = await _find_user_cached_job_map(session, user_id, [clean_url])
        if clean_url in cached_map:
            uid = cached_map[clean_url]
            return {
                "ok": True,
                "stream_url": f"/api/user/jobs/{uid}/stream",
                "fallback_url": None,
                "mode": "cached",
                "source": "archive",
                "job_uid": uid,
            }

    resolved = await resolve_direct_audio_url(
        clean_url,
        proxy_url=proxy_url,
        proxy_urls=proxy_urls,
        title=title,
        artist=artist,
        expected_duration_sec=expected_duration_sec,
    )
    if resolved.get("error") == "no_proxy":
        return {
            "ok": False,
            "error": "هیچ پروکسی فعالی در استخر سرور موجود نیست.",
        }
    raw_stream = resolved.get("stream_url")
    if raw_stream:
        proxied_url = build_signed_audio_proxy_url(raw_stream)
        # YouTube googlevideo URLs are IP-locked to the extracting host, so route through our signed proxy.
        is_ip_locked = "googlevideo.com" in raw_stream.lower()
        return {
            "ok": True,
            "stream_url": proxied_url if (is_ip_locked and proxied_url) else raw_stream,
            "fallback_url": None if is_ip_locked else proxied_url,
            "mode": "proxy" if is_ip_locked else "direct",
            "source": resolved.get("source") or "direct",
            "job_uid": None,
        }
    return {
        "ok": False,
        "error": "لینک پخش مستقیم این آهنگ در دسترس نیست. می‌توانید آن را دانلود کنید.",
    }


_AUDIO_PROXY_ALLOWED_SUFFIXES: tuple[str, ...] = (
    ".googlevideo.com",
    ".sndcdn.com",
    ".soundcloud.com",
    ".radiojavan.com",
    ".rjmedia.com",
    ".rj.app",
)


def is_allowed_audio_proxy_host(raw_url: str) -> bool:
    """Strict allowlist + public-IP SSRF guard for signed audio stream proxying."""
    from urllib.parse import urlsplit

    from bot.downloaders.providers.direct_file import is_safe_public_url

    if not is_safe_public_url(raw_url):
        return False
    host = (urlsplit(raw_url).hostname or "").lower().rstrip(".")
    return any(host == suf.lstrip(".") or host.endswith(suf) for suf in _AUDIO_PROXY_ALLOWED_SUFFIXES)


def _audio_proxy_secret() -> bytes:
    from bot.config import get_settings

    settings = get_settings()
    key = (settings.SESSION_ENCRYPTION_KEY or settings.BOT_TOKEN or "vexla").encode("utf-8")
    return key


def build_signed_audio_proxy_url(target_url: str, ttl_seconds: int = 1800) -> str | None:
    """Create a short-lived HMAC-signed relative URL for SSRF-guarded audio streaming."""
    import base64
    import hashlib
    import hmac
    import json
    import time

    if not is_allowed_audio_proxy_host(target_url):
        return None
    exp = int(time.time()) + max(60, ttl_seconds)
    raw = json.dumps({"u": target_url, "e": exp}, separators=(",", ":")).encode("utf-8")
    tok = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    sig = hmac.new(_audio_proxy_secret(), tok.encode("ascii"), hashlib.sha256).hexdigest()[:32]
    return f"/api/public/audio-stream?t={tok}&s={sig}"


def verify_signed_audio_proxy_token(tok: str, sig: str) -> str | None:
    import base64
    import hashlib
    import hmac
    import json
    import time

    if not tok or not sig:
        return None
    expected = hmac.new(_audio_proxy_secret(), tok.encode("ascii"), hashlib.sha256).hexdigest()[:32]
    if not hmac.compare_digest(expected, sig):
        return None
    padded = tok + "=" * (-len(tok) % 4)
    try:
        data = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
    except Exception:
        return None
    exp = int(data.get("e") or 0)
    url = str(data.get("u") or "").strip()
    if exp < int(time.time()) or not is_allowed_audio_proxy_host(url):
        return None
    return url
