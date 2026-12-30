"""Unified discovery search service (Music, Playlists, YouTube Videos & Podcasts)."""
from __future__ import annotations

import asyncio
import re
import time
from dataclasses import dataclass
from urllib.parse import quote_plus

import httpx
import yt_dlp


@dataclass(slots=True)
class MusicSearchHit:
    id: str
    title: str
    artist: str
    duration_sec: int | None
    thumbnail_url: str | None
    url: str
    kind: str = "music"


_RJ_MP3_HOST_RE = re.compile(r"https?://[^\"'\s<>]+\.mp3(?:\?[^\"'\s<>]*)?", re.IGNORECASE)
_REMIX_MIX_RE = re.compile(
    r"(?:remix|ریمیکس|non[\s\-]*stop|نان[\s\u200c]*استاپ|mashup|میشاپ|\bdj\b|دی[\s\u200c]?جی|"
    r"megamix|مگامیکس|medley|میکس|\bmix\b|پادکست|podcast|full\s*album|آلبوم\s*کامل|"
    r"best\s*of|گلچین|compilation|karaoke|کارائوکه|بی[\s\u200c]*کلام|instrumental|"
    r"اینسترومنتال|\bcover\b|کاور|1\s*hour|2\s*hour|one\s*hour|ساعته)",
    re.IGNORECASE,
)


def is_remix_or_mix_track(title: str, duration_sec: int | None = None) -> bool:
    """Return True for remixes, DJ mixes, nonstop compilations, covers, or long (>10m) videos."""
    if duration_sec is not None and duration_sec > 600:
        return True
    return bool(_REMIX_MIX_RE.search(title or ""))


def _extract_ytdlp_entries(target: str, opts: dict) -> list[dict]:
    with yt_dlp.YoutubeDL(opts) as ydl:
        res = ydl.extract_info(target, download=False) or {}
        return list(res.get("entries") or [])


def _pick_best_thumb(entry: dict) -> str | None:
    thumbs = entry.get("thumbnails") or []
    return thumbs[-1].get("url") if thumbs else entry.get("thumbnail")


async def search_music(
    query: str,
    limit: int = 5,
    kind: str = "music",
    *,
    raw_query: bool = False,
    proxy_url: str | None = None,
) -> list[MusicSearchHit]:
    """Search YouTube (music, playlists, or video), Apple Podcasts, or academic papers matching the query."""
    clean = query.strip()
    if not clean:
        return []
    if kind == "podcast":
        return await search_podcasts(clean, limit=limit)
    if kind == "docs":
        return await search_edu_docs(clean, limit=limit)
    if kind == "playlist":
        return await search_playlists(clean, limit=limit, proxy_url=proxy_url)

    opts: dict = {
        "quiet": True,
        "no_warnings": True,
        "extract_flat": True,
        "skip_download": True,
    }
    if proxy_url:
        opts["proxy"] = proxy_url
    search_q = clean if raw_query or kind != "music" else f"{clean} official audio"
    entries = await asyncio.to_thread(_extract_ytdlp_entries, f"ytsearch{limit}:{search_q}", opts)
    hits: list[MusicSearchHit] = []
    for e in entries:
        vid = e.get("id")
        if not vid:
            continue
        raw_url = str(e.get("url") or f"https://www.youtube.com/watch?v={vid}")
        hits.append(
            MusicSearchHit(
                id=str(vid),
                title=str(e.get("title") or "Unknown")[:120],
                artist=str(e.get("uploader") or e.get("channel") or ""),
                duration_sec=int(e.get("duration") or 0) or None,
                thumbnail_url=_pick_best_thumb(e),
                url=raw_url,
                kind=kind,
            )
        )
    return hits


async def search_playlists(query: str, limit: int = 6, *, proxy_url: str | None = None) -> list[MusicSearchHit]:
    """Search YouTube playlists matching an artist or theme without downloading media."""
    clean = query.strip()
    if not clean:
        return []
    search_url = f"https://www.youtube.com/results?search_query={quote_plus(clean)}&sp=EgIQAw%3D%3D"
    opts: dict = {
        "quiet": True,
        "no_warnings": True,
        "extract_flat": True,
        "skip_download": True,
        "playlistend": limit,
    }
    if proxy_url:
        opts["proxy"] = proxy_url
    try:
        entries = await asyncio.to_thread(_extract_ytdlp_entries, search_url, opts)
    except Exception:
        return []

    hits: list[MusicSearchHit] = []
    for e in entries:
        pid = str(e.get("id") or "").strip()
        raw_url = str(e.get("url") or "").strip()
        if not pid and not raw_url:
            continue
        if not raw_url.startswith("http"):
            raw_url = f"https://www.youtube.com/playlist?list={pid}"
        hits.append(
            MusicSearchHit(
                id=pid or raw_url[-16:],
                title=str(e.get("title") or "Playlist")[:120],
                artist=str(e.get("uploader") or e.get("channel") or "YouTube Playlist"),
                duration_sec=None,
                thumbnail_url=_pick_best_thumb(e),
                url=raw_url,
                kind="playlist",
            )
        )
        if len(hits) >= limit:
            break
    return hits


async def search_official_artist_songs(
    artist_name: str,
    limit: int = 60,
    *,
    proxy_url: str | None = None,
) -> list[MusicSearchHit]:
    """Fetch official, deduplicated studio songs for an artist via the public iTunes Search API."""
    from bot.downloaders.providers.direct_file import build_safe_http_client

    clean = artist_name.strip()
    if not clean:
        return []
    try:
        async with build_safe_http_client(timeout=httpx.Timeout(12.0, connect=8.0), proxy_url=proxy_url) as client:
            resp = await client.get(
                "https://itunes.apple.com/search",
                params={"term": clean, "media": "music", "entity": "song", "limit": min(max(limit * 2, 40), 150)},
            )
            if resp.status_code != 200:
                return []
            rows = (resp.json() or {}).get("results") or []
    except Exception:
        return []

    artist_low = clean.lower()
    artist_tokens = [tok for tok in re.split(r"[\s\-_.]+", artist_low) if len(tok) >= 3]
    seen_titles: set[str] = set()
    hits: list[MusicSearchHit] = []
    for r in rows:
        if not isinstance(r, dict):
            continue
        track_name = str(r.get("trackName") or "").strip()
        track_artist = str(r.get("artistName") or "").strip()
        if not track_name or not track_artist:
            continue
        # Ensure track actually belongs to this artist (avoids random compilations/covers).
        ta_low = track_artist.lower()
        if artist_tokens and not any(tok in ta_low for tok in artist_tokens):
            continue
        dur_ms = int(r.get("trackTimeMillis") or 0)
        dur_sec = (dur_ms // 1000) or None
        if is_remix_or_mix_track(track_name, dur_sec):
            continue
        norm_title = re.sub(r"\s*\([^)]*\)\s*", " ", track_name).strip().lower()
        norm_title = re.sub(r"\s+", " ", norm_title)
        if not norm_title or norm_title in seen_titles:
            continue
        seen_titles.add(norm_title)
        art = str(r.get("artworkUrl100") or "").replace("100x100bb", "600x600bb") or None
        track_url = str(r.get("trackViewUrl") or "").strip()
        if not track_url.startswith("http"):
            continue
        hits.append(
            MusicSearchHit(
                id=f"it-{r.get('trackId') or len(hits)}",
                title=track_name[:120],
                artist=track_artist[:80],
                duration_sec=dur_sec,
                thumbnail_url=art,
                url=track_url,
                kind="music",
            )
        )
        if len(hits) >= limit:
            break
    return hits


def _is_preview_or_bad_stream(url: str, duration_sec: float | int | None, expected_duration_sec: int | None) -> bool:
    low = url.lower()
    if "/preview/" in low or ".m3u8" in low or "playlist.m3u8" in low:
        return True
    dur = float(duration_sec or 0)
    if dur > 0:
        if expected_duration_sec and expected_duration_sec >= 60 and dur < min(45, expected_duration_sec * 0.5):
            return True
        if not expected_duration_sec and dur <= 35:
            return True
    return False


def _pick_stream_from_info(info: dict, expected_duration_sec: int | None) -> str | None:
    info_dur = info.get("duration")
    direct = str(info.get("url") or "").strip()
    if direct.startswith("http") and not _is_preview_or_bad_stream(direct, info_dur, expected_duration_sec):
        return direct
    for fmt in reversed(info.get("formats") or []):
        furl = str(fmt.get("url") or "").strip()
        if (
            furl.startswith("http")
            and fmt.get("acodec") not in (None, "none")
            and not _is_preview_or_bad_stream(furl, info_dur, expected_duration_sec)
        ):
            return furl
    return None


async def _extract_audio_url_with_ytdlp(
    target: str,
    *,
    proxy_url: str | None = None,
    expected_duration_sec: int | None = None,
    cookies_file=None,
) -> str | None:
    from bot.downloaders.ytdlp_helper import _build_ytdlp_base_opts

    opts = _build_ytdlp_base_opts(cookies_file=cookies_file, proxy_url=proxy_url, target_url=target)
    opts.update(
        {
            "skip_download": True,
            "format": "bestaudio[ext=m4a][protocol^=http]/bestaudio[ext=mp3][protocol^=http]/bestaudio[protocol^=http]/bestaudio/best",
            "noplaylist": True,
            "ignoreerrors": True,
            "socket_timeout": 12,
            "retries": 1,
            "extractor_retries": 1,
        }
    )

    def _run_extract() -> str | None:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(target, download=False) or {}
            if "entries" in info and info["entries"]:
                for entry in info["entries"]:
                    if not isinstance(entry, dict):
                        continue
                    picked = _pick_stream_from_info(entry, expected_duration_sec)
                    if picked:
                        return picked
                return None
            return _pick_stream_from_info(info, expected_duration_sec)

    try:
        return await asyncio.to_thread(_run_extract)
    except Exception:
        return None


_STREAM_CACHE: dict[str, tuple[float, dict[str, str | None]]] = {}
_STREAM_CACHE_TTL_SEC = 900.0
_STREAM_CACHE_MAX = 200


async def resolve_direct_audio_url(
    url: str,
    proxy_url: str | None = None,
    *,
    proxy_urls: list[str] | None = None,
    title: str | None = None,
    artist: str | None = None,
    expected_duration_sec: int | None = None,
    cookies_file=None,
) -> dict[str, str | None]:
    """Resolve a FULL-LENGTH audio stream URL strictly through configured proxies (never direct server IP)."""
    clean = url.strip().replace("music.youtube.com", "www.youtube.com")
    is_catalog_meta_url = "music.apple.com" in clean.lower() or "open.spotify.com" in clean.lower()
    search_term = " ".join(p.strip() for p in (artist or "", title or "") if p and p.strip()).strip()
    if not clean and not search_term:
        return {"stream_url": None, "source": None}

    proxies: list[str] = []
    for raw_p in [*(proxy_urls or []), proxy_url]:
        p = (raw_p or "").strip()
        if p and p not in proxies:
            proxies.append(p)
    # Fail closed: NEVER issue direct server-IP egress without a proxy.
    if not proxies:
        return {"stream_url": None, "source": None, "error": "no_proxy"}

    cache_key = (f"q:{search_term.lower()}" if is_catalog_meta_url or not clean else clean)
    now = time.monotonic()
    cached = _STREAM_CACHE.get(cache_key)
    if cached and cached[0] > now:
        return dict(cached[1])

    def _remember(result: dict[str, str | None]) -> dict[str, str | None]:
        if len(_STREAM_CACHE) >= _STREAM_CACHE_MAX:
            expired = [k for k, (exp, _) in _STREAM_CACHE.items() if exp <= now]
            for k in expired[:64] or list(_STREAM_CACHE.keys())[:32]:
                _STREAM_CACHE.pop(k, None)
        _STREAM_CACHE[cache_key] = (now + _STREAM_CACHE_TTL_SEC, dict(result))
        return result

    if clean and ("radiojavan.com" in clean.lower() or "rj.app" in clean.lower()):
        for p_url in proxies:
            direct_rj = await _resolve_radiojavan_mp3_url(clean, proxy_url=p_url)
            if direct_rj:
                return _remember({"stream_url": direct_rj, "source": "radiojavan"})

    candidates: list[tuple[str, str, str]] = []
    # Rotate strictly across healthy proxies; NEVER add proxy_url=None.
    if clean and not is_catalog_meta_url:
        for p_url in proxies:
            candidates.append((clean, "direct", p_url))
    if search_term:
        for p_url in proxies:
            candidates.append((f"ytsearch2:{search_term} audio", "direct", p_url))
        for p_url in proxies:
            candidates.append((f"scsearch2:{search_term}", "soundcloud", p_url))

    for target, fallback_src, p_url in candidates:
        stream_url = await _extract_audio_url_with_ytdlp(
            target,
            proxy_url=p_url,
            expected_duration_sec=expected_duration_sec,
            cookies_file=cookies_file,
        )
        if stream_url:
            lower = stream_url.lower()
            if "radiojavan" in lower or "rjmedia" in lower:
                src = "radiojavan"
            elif "sndcdn" in lower or "soundcloud" in lower or fallback_src == "soundcloud":
                src = "soundcloud"
            else:
                src = fallback_src
            return _remember({"stream_url": stream_url, "source": src})

    return {"stream_url": None, "source": None}


async def _resolve_radiojavan_mp3_url(url: str, proxy_url: str | None = None) -> str | None:
    from bot.downloaders.providers.direct_file import build_safe_http_client

    try:
        async with build_safe_http_client(
            timeout=httpx.Timeout(10.0, connect=6.0),
            proxy_url=proxy_url,
            headers={"User-Agent": "Mozilla/5.0"},
        ) as client:
            resp = await client.get(url)
            if resp.status_code != 200:
                return None
            match = _RJ_MP3_HOST_RE.search(resp.text)
            return match.group(0) if match else None
    except Exception:
        return None


async def search_podcasts(query: str, limit: int = 6, *, proxy_url: str | None = None) -> list[MusicSearchHit]:
    """Search podcasts via iTunes Search API returning playable Apple Podcasts / RSS links."""
    clean = query.strip()
    if not clean or not proxy_url:
        return []
    from bot.downloaders.providers.direct_file import build_safe_http_client

    try:
        async with build_safe_http_client(timeout=12.0, proxy_url=proxy_url) as client:
            resp = await client.get(
                "https://itunes.apple.com/search",
                params={"term": clean, "media": "podcast", "limit": limit},
            )
            resp.raise_for_status()
            rows = resp.json().get("results") or []
    except Exception:
        return []

    hits: list[MusicSearchHit] = []
    for r in rows:
        pod_url = str(r.get("collectionViewUrl") or r.get("feedUrl") or "").strip()
        if not pod_url:
            continue
        hits.append(
            MusicSearchHit(
                id=str(r.get("collectionId") or r.get("trackId") or pod_url[-12:]),
                title=str(r.get("collectionName") or r.get("trackName") or "Podcast")[:120],
                artist=str(r.get("artistName") or ""),
                duration_sec=None,
                thumbnail_url=r.get("artworkUrl600") or r.get("artworkUrl100"),
                url=pod_url,
                kind="podcast",
            )
        )
    return hits


async def search_edu_docs(query: str, limit: int = 6, *, proxy_url: str | None = None) -> list[MusicSearchHit]:
    """Search open academic papers & downloadable PDFs via arXiv public Atom API."""
    import html
    import re

    clean = query.strip()
    if not clean or not proxy_url:
        return []
    from bot.downloaders.providers.direct_file import build_safe_http_client

    try:
        async with build_safe_http_client(timeout=12.0, proxy_url=proxy_url) as client:
            resp = await client.get(
                "https://export.arxiv.org/api/query",
                params={"search_query": f"all:{clean}", "start": 0, "max_results": limit},
            )
            resp.raise_for_status()
            xml_text = resp.text
    except Exception:
        return []

    hits: list[MusicSearchHit] = []
    for entry_xml in re.findall(r"<entry>([\s\S]*?)</entry>", xml_text):
        id_m = re.search(r"<id>(.*?)</id>", entry_xml)
        title_m = re.search(r"<title>([\s\S]*?)</title>", entry_xml)
        authors = [html.unescape(a.strip()) for a in re.findall(r"<author>\s*<name>(.*?)</name>", entry_xml)]
        raw_id = html.unescape(id_m.group(1).strip()) if id_m else ""
        title = re.sub(r"\s+", " ", html.unescape(title_m.group(1)).strip()) if title_m else "Paper"
        pdf_url = raw_id.replace("/abs/", "/pdf/")
        if pdf_url and not pdf_url.endswith(".pdf"):
            pdf_url = f"{pdf_url}.pdf"
        if pdf_url:
            hits.append(
                MusicSearchHit(
                    id=raw_id.rsplit("/", 1)[-1] or title[:24],
                    title=title[:120],
                    artist=", ".join(a for a in authors if a)[:80] or "arXiv",
                    duration_sec=None,
                    thumbnail_url=None,
                    url=pdf_url,
                    kind="docs",
                )
            )
    return hits
