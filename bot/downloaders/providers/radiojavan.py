"""RadioJavan MP3, podcast, music video & artist/album playlist downloader plugin."""
from __future__ import annotations

import html
import re

import httpx

from bot.downloaders.base import (
    BaseDownloader,
    DownloadContext,
    DownloadRequest,
    DownloadResult,
    MediaMetadata,
    PlaylistEntry,
    ProgressCallback,
    ProviderCapabilities,
    QualityOption,
)
from bot.downloaders.ytdlp_helper import (
    fetch_og_metadata,
    run_music_search_pipeline,
    run_ytdlp_pipeline,
)

_RJ_RE = re.compile(
    r"(?:https?://)?(?:www\.)?(?:radiojavan\.com|rj\.app)/(?:mp3s/mp3|podcasts/podcast|videos/video|song|m|v)/([A-Za-z0-9\-_]+)",
    re.IGNORECASE,
)
_RJ_COLLECTION_RE = re.compile(
    r"(?:https?://)?(?:www\.)?(?:radiojavan\.com|rj\.app)/(?:mp3s/browse/artist|artist|album|playlists/playlist|playlist)/([A-Za-z0-9\-_%+]+)",
    re.IGNORECASE,
)
_RJ_TRACK_LINK_RE = re.compile(
    r"""href=["']((?:https?://(?:www\.)?(?:radiojavan\.com|rj\.app))?/(?:mp3s/mp3|song)/([A-Za-z0-9\-_]+))["']""",
    re.IGNORECASE,
)


def _humanize_rj_slug(slug: str) -> str:
    return html.unescape(slug).replace("-", " ").replace("_", " ").strip().title()[:120]


async def _extract_rj_playlist_entries(url: str, limit: int = 30, proxy_url: str | None = None) -> list[PlaylistEntry]:
    from bot.downloaders.providers.direct_file import build_safe_http_client

    entries: list[PlaylistEntry] = []
    seen: set[str] = set()
    try:
        async with build_safe_http_client(
            timeout=httpx.Timeout(12.0, connect=8.0),
            proxy_url=proxy_url,
            headers={"User-Agent": "Mozilla/5.0"},
        ) as client:
            resp = await client.get(url)
            if resp.status_code != 200:
                return []
            for raw_href, slug in _RJ_TRACK_LINK_RE.findall(resp.text):
                if slug in seen:
                    continue
                seen.add(slug)
                full_url = raw_href if raw_href.startswith("http") else f"https://www.radiojavan.com{raw_href}"
                entries.append(PlaylistEntry(id=slug, title=_humanize_rj_slug(slug), url=full_url))
                if len(entries) >= limit:
                    break
    except Exception:
        return []
    return entries


class RadioJavanDownloader(BaseDownloader):
    platform_id = "radiojavan"
    display_name = "RadioJavan"
    accent_color = "#D946EF"
    supported_patterns = (
        re.compile(r"(?:https?://)?(?:www\.)?(?:radiojavan\.com|rj\.app)/", re.IGNORECASE),
    )
    capabilities = ProviderCapabilities(
        supports_video=True,
        supports_audio=True,
        supports_playlist=True,
        supports_auth_options=False,
        supported_formats=("mp3", "m4a", "flac", "voice", "mp4", "thumbnail"),
    )

    async def extract(self, url: str, ctx: DownloadContext) -> MediaMetadata:
        from bot.downloaders.ytdlp_helper import estimate_audio_format_sizes, extract_ytdlp_info

        col_match = _RJ_COLLECTION_RE.search(url)
        if col_match:
            slug = col_match.group(1)
            title = _humanize_rj_slug(slug)
            thumb = None
            entries = await _extract_rj_playlist_entries(url, limit=30, proxy_url=ctx.proxy_url)
            try:
                og_title, og_thumb, _ = await fetch_og_metadata(url, proxy_url=ctx.proxy_url)
                if og_title:
                    title = og_title.split("|")[0].strip()[:120] or title
                if og_thumb:
                    thumb = og_thumb
            except Exception:
                pass
            if not entries:
                try:
                    info = await extract_ytdlp_info(url, proxy_url=ctx.proxy_url, allow_playlist=True)
                    for idx, e in enumerate(info.get("entries") or []):
                        if not isinstance(e, dict):
                            continue
                        eurl = str(e.get("url") or "").strip()
                        if not eurl:
                            continue
                        eid = str(e.get("id") or f"rj_{idx}")
                        entries.append(PlaylistEntry(id=eid, title=str(e.get("title") or eid)[:120], url=eurl))
                        if len(entries) >= 30:
                            break
                except Exception:
                    pass
            return MediaMetadata(
                platform=self.platform_id,
                media_id=slug[:64],
                title=title,
                source_url=url,
                thumbnail_url=thumb,
                is_playlist=True,
                entries=entries,
                qualities=[
                    QualityOption(id="mp3", label="MP3 320kbps + کاور", ext="mp3"),
                    QualityOption(id="m4a", label="M4A AAC", ext="m4a"),
                ],
            )

        m = _RJ_RE.search(url)
        media_id = m.group(1) if m else str(abs(hash(url)))
        title = _humanize_rj_slug(media_id)
        thumb = None
        duration: int | None = None
        try:
            info = await extract_ytdlp_info(url, proxy_url=ctx.proxy_url)
            if info.get("title"):
                title = str(info["title"])[:120]
            thumb = info.get("thumbnail")
            duration = int(info.get("duration") or 0) or None
        except Exception:
            try:
                og_title, og_thumb, _ = await fetch_og_metadata(url, proxy_url=ctx.proxy_url)
                if og_title:
                    title = og_title.split("|")[0].strip()[:120] or title
                if og_thumb:
                    thumb = og_thumb
            except Exception:
                pass

        audio_sizes = estimate_audio_format_sizes(duration)
        return MediaMetadata(
            platform=self.platform_id,
            media_id=media_id,
            title=title,
            source_url=url,
            thumbnail_url=thumb,
            duration_sec=duration,
            qualities=[
                QualityOption(id="mp3", label="MP3 320kbps + کاور", ext="mp3", filesize_mb=audio_sizes["mp3"]),
                QualityOption(id="m4a", label="M4A AAC", ext="m4a", filesize_mb=audio_sizes["m4a"]),
                QualityOption(id="best", label="ویدیو (در صورت موزیک‌ویدیو)", ext="mp4"),
            ],
        )

    async def download(
        self,
        req: DownloadRequest,
        ctx: DownloadContext,
        progress: ProgressCallback,
    ) -> DownloadResult:
        meta = req.metadata or await self.extract(req.url, ctx)
        if req.target_format == "original":
            req.target_format = "mp3" if req.quality in ("mp3", "audio") else "mp4" if "/video" in req.url else "mp3"
        try:
            return await run_ytdlp_pipeline(
                req.url,
                req,
                ctx,
                progress,
                format_spec="bestaudio/best" if req.target_format in ("mp3", "m4a", "flac", "voice") else "best",
                default_title=meta.title,
                title_override=meta.title,
                thumb_override=meta.thumbnail_url,
            )
        except Exception:
            is_audio = req.target_format in ("mp3", "m4a", "flac", "voice")
            if is_audio:
                return await run_music_search_pipeline(
                    meta.title,
                    req,
                    ctx,
                    progress,
                    default_title=meta.title,
                    title_override=meta.title,
                    thumb_override=meta.thumbnail_url,
                )
            return await run_ytdlp_pipeline(
                f"ytsearch1:{meta.title}",
                req,
                ctx,
                progress,
                format_spec="best",
                default_title=meta.title,
                title_override=meta.title,
                thumb_override=meta.thumbnail_url,
            )
