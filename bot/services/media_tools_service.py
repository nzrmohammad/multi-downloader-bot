"""Media utility services: MediaInfo probe card, 10s teaser generator, and Reader-Mode Article-to-PDF."""
from __future__ import annotations

import asyncio
import html
import json
import re
import textwrap
import zipfile
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw

from bot.downloaders.media_pipeline import _run_ffmpeg
from bot.downloaders.providers.direct_file import build_safe_http_client, is_safe_public_url
from bot.services.creative_studio import _HTML_TAG_RE, _SCRIPT_STYLE_RE, _resolve_font


def _inspect_zip_info(file_path: Path) -> dict[str, Any] | None:
    """Return structured archive metadata when file_path is a valid ZIP archive, else None."""
    if not zipfile.is_zipfile(file_path):
        return None
    try:
        with zipfile.ZipFile(file_path, "r") as zf:
            files = [info for info in zf.infolist() if not info.is_dir()]
            total_uncompressed = sum(info.file_size for info in files)
            entries = [
                {"name": Path(info.filename).name or info.filename, "size_bytes": info.file_size}
                for info in files[:10]
            ]
            return {
                "is_archive": True,
                "format_name": "zip",
                "duration_sec": None,
                "size_bytes": file_path.stat().st_size,
                "bitrate_kbps": None,
                "video": None,
                "audio": None,
                "archive_entries_count": len(files),
                "archive_uncompressed_bytes": total_uncompressed,
                "archive_entries": entries,
            }
    except zipfile.BadZipFile:
        return None


async def probe_media_info(file_path: Path, timeout_sec: int = 20) -> dict[str, Any]:
    """Inspect real container/stream metadata via ffprobe, or archive contents for ZIP files."""
    zip_info = await asyncio.to_thread(_inspect_zip_info, file_path)
    if zip_info is not None:
        return zip_info

    proc = await asyncio.create_subprocess_exec(
        "ffprobe",
        "-v",
        "error",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(file_path),
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        out, err = await asyncio.wait_for(proc.communicate(), timeout=timeout_sec)
    except TimeoutError:
        proc.kill()
        await proc.wait()
        raise RuntimeError("زمان بررسی فایل (ffprobe) به پایان رسید.") from None

    if proc.returncode != 0:
        err_text = err.decode("utf-8", errors="ignore").lower()
        if "invalid data found" in err_text or "moov atom not found" in err_text:
            raise RuntimeError("فرمت این فایل رسانه‌ای نیست یا توسط MediaInfo پشتیبانی نمی‌شود.")
        raise RuntimeError("بررسی مشخصات فنی این فایل انجام نشد.")

    data = json.loads(out.decode("utf-8", errors="ignore") or "{}")
    fmt = data.get("format") or {}
    streams = data.get("streams") or []
    a_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
    cover_stream = next(
        (
            s
            for s in streams
            if s.get("codec_type") == "video"
            and (
                (s.get("disposition") or {}).get("attached_pic") == 1
                or (a_stream is not None and str(s.get("codec_name") or "").lower() in ("mjpeg", "png", "bmp", "webp"))
            )
        ),
        None,
    )
    v_stream = next(
        (s for s in streams if s.get("codec_type") == "video" and s is not cover_stream),
        None,
    )

    fps: float | None = None
    if v_stream and v_stream.get("r_frame_rate") and "/" in str(v_stream["r_frame_rate"]):
        num, den = str(v_stream["r_frame_rate"]).split("/", 1)
        try:
            if float(den) > 0:
                val = round(float(num) / float(den), 2)
                fps = val if 0 < val <= 240 else None
        except ValueError:
            fps = None

    return {
        "format_name": str(fmt.get("format_name") or ""),
        "duration_sec": round(float(fmt.get("duration") or 0), 2) or None,
        "size_bytes": int(fmt.get("size") or file_path.stat().st_size),
        "bitrate_kbps": round(int(fmt.get("bit_rate") or 0) / 1000) or None,
        "cover": {
            "width": int(cover_stream.get("width") or 0),
            "height": int(cover_stream.get("height") or 0),
        }
        if cover_stream
        else None,
        "video": {
            "codec": str(v_stream.get("codec_name") or ""),
            "width": int(v_stream.get("width") or 0),
            "height": int(v_stream.get("height") or 0),
            "fps": fps,
        }
        if v_stream
        else None,
        "audio": {
            "codec": str(a_stream.get("codec_name") or ""),
            "sample_rate": int(a_stream.get("sample_rate") or 0),
            "channels": int(a_stream.get("channels") or 0),
        }
        if a_stream
        else None,
    }


async def create_preview_teaser(
    video_path: Path,
    work_dir: Path,
    *,
    start_sec: int = 0,
    duration_sec: int = 10,
    as_gif: bool = False,
) -> Path:
    """Create a short preview MP4 teaser or animated GIF clip from a video."""
    dur = max(2, min(30, int(duration_sec or 10)))
    start = max(0, int(start_sec or 0))
    if as_gif:
        out = work_dir / f"{video_path.stem}_teaser.gif"
        await _run_ffmpeg([
            "-ss", str(start),
            "-t", str(dur),
            "-i", str(video_path),
            "-vf", "fps=10,scale=480:-1:flags=lanczos",
            "-y",
            str(out),
        ])
        return out
    out = work_dir / f"{video_path.stem}_teaser.mp4"
    await _run_ffmpeg([
        "-ss", str(start),
        "-t", str(dur),
        "-i", str(video_path),
        "-vf", "scale='min(720,iw)':-2",
        "-c:v", "libx264", "-preset", "fast", "-crf", "26",
        "-c:a", "aac", "-b:a", "96k",
        "-movflags", "+faststart",
        "-y",
        str(out),
    ])
    return out


def _shape_rtl(text: str) -> str:
    """Reshape Arabic/Persian text when optional shaping libs are installed."""
    if not text:
        return text
    try:
        import arabic_reshaper  # type: ignore[import-not-found]
        from bidi.algorithm import get_display  # type: ignore[import-not-found]

        return get_display(arabic_reshaper.reshape(text))
    except ImportError:
        return text


def _render_text_pages_pdf(title: str, body_text: str, out_pdf: Path, *, source_url: str = "") -> Path:
    """Render clean A4 Reader-Mode pages into a PDF using Pillow (zero extra dependencies)."""
    w, h = 1240, 1754  # A4 @ 150 DPI
    margin = 90
    title_font = _resolve_font(34, prefer_body=True)
    body_font = _resolve_font(22, prefer_body=True)
    meta_font = _resolve_font(16, prefer_body=True)

    wrapped_lines: list[str] = []
    for para in body_text.splitlines():
        clean_p = para.strip()
        if not clean_p:
            wrapped_lines.append("")
            continue
        wrapped_lines.extend(textwrap.wrap(clean_p, width=78))

    line_h = 34
    first_page_capacity = max(10, (h - margin * 2 - 140) // line_h)
    other_page_capacity = max(10, (h - margin * 2 - 40) // line_h)

    chunks: list[list[str]] = []
    idx = 0
    cap = first_page_capacity
    while idx < len(wrapped_lines) or not chunks:
        chunks.append(wrapped_lines[idx : idx + cap])
        idx += cap
        cap = other_page_capacity
        if len(chunks) >= 12:
            break

    pages: list[Image.Image] = []
    for p_idx, lines in enumerate(chunks):
        img = Image.new("RGB", (w, h), (255, 255, 255))
        draw = ImageDraw.Draw(img)
        y = margin
        if p_idx == 0:
            draw.text((margin, y), _shape_rtl((title or "Article")[:70]), font=title_font, fill=(17, 24, 39))
            y += 56
            if source_url:
                draw.text((margin, y), source_url[:100], font=meta_font, fill=(100, 116, 139))
                y += 34
            draw.line([(margin, y), (w - margin, y)], fill=(226, 232, 240), width=2)
            y += 28
        for ln in lines:
            if ln:
                draw.text((margin, y), _shape_rtl(ln), font=body_font, fill=(30, 41, 59))
            y += line_h
        pages.append(img)

    pages[0].save(str(out_pdf), "PDF", resolution=150.0, save_all=True, append_images=pages[1:])
    for p in pages:
        p.close()
    return out_pdf


_DOMAIN_LIKE_RE = re.compile(
    r"^(?:www\.)?[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+(?::\d{1,5})?(?:/\S*)?$"
)


async def render_article_to_pdf(
    url_or_text: str,
    work_dir: Path,
    *,
    title: str = "",
    proxy_url: str | None = None,
) -> tuple[Path, str]:
    """Fetch a public webpage in Reader Mode (or raw text) and export a clean multi-page PDF."""
    import httpx

    raw = (url_or_text or "").strip()
    if not raw:
        raise ValueError("لینک مقاله یا متن الزامی است.")

    target_url = ""
    if raw.startswith(("http://", "https://")):
        target_url = raw
    elif " " not in raw and _DOMAIN_LIKE_RE.match(raw):
        target_url = f"https://{raw}"

    source_url = ""
    extracted_title = title.strip()
    body_text = raw
    if target_url:
        if not await asyncio.to_thread(is_safe_public_url, target_url):
            raise ValueError("آدرس لینک نامعتبر، ناامن یا مسدود است.")
        source_url = target_url
        if not proxy_url:
            raise RuntimeError("پروکسی فعالی در استخر موجود نیست. دریافت صفحه بدون پروکسی مجاز نیست.")
        try:
            async with build_safe_http_client(timeout=20.0, proxy_url=proxy_url) as client:
                async with client.stream(
                    "GET",
                    target_url,
                    headers={"User-Agent": "Mozilla/5.0 VexlaReader"},
                ) as resp:
                    if resp.status_code >= 400:
                        raise ValueError(f"دریافت صفحه ناموفق بود (کد {resp.status_code}).")
                    ctype = (resp.headers.get("Content-Type") or "").lower()
                    if ctype and not any(t in ctype for t in ("text/", "html", "xml", "json")):
                        raise ValueError("آدرس واردشده یک صفحه متنی یا مقاله نیست.")
                    chunks: list[bytes] = []
                    total = 0
                    async for ch in resp.aiter_bytes():
                        total += len(ch)
                        chunks.append(ch)
                        if total >= 512_000:
                            break
                    page_html = b"".join(chunks)[:512_000].decode(resp.encoding or "utf-8", errors="ignore")
        except ValueError:
            raise
        except (httpx.HTTPError, OSError) as exc:
            raise ValueError("دریافت صفحه از این آدرس ناموفق بود. لطفاً لینک معتبر وارد کنید.") from exc
        if not extracted_title:
            m_title = re.search(r"<title[^>]*>(.*?)</title>", page_html, re.IGNORECASE | re.DOTALL)
            if m_title:
                extracted_title = " ".join(html.unescape(m_title.group(1)).split())[:80]
        cleaned = _SCRIPT_STYLE_RE.sub(" ", page_html)
        cleaned = cleaned.replace("</p>", "\n\n").replace("<br>", "\n").replace("<br/>", "\n")
        cleaned = _HTML_TAG_RE.sub(" ", cleaned)
        body_text = "\n".join(line.strip() for line in html.unescape(cleaned).splitlines() if line.strip())
        if not body_text.strip():
            raise ValueError("متن قابل استخراجی در این صفحه پیدا نشد.")

    out_pdf = work_dir / "article_reader.pdf"
    await asyncio.to_thread(
        _render_text_pages_pdf,
        extracted_title or "Article",
        body_text[:15_000],
        out_pdf,
        source_url=source_url,
    )
    return out_pdf, (extracted_title or "Article")


_LRC_LINE_RE = re.compile(r"\[(\d{1,2}):(\d{2})(?:\.(\d{1,3}))?\]\s*(.*)")


def parse_lrc_lyrics(lrc_text: str) -> list[dict[str, object]]:
    """Parse timestamped LRC lyrics into sorted {time_sec, text} entries."""
    entries: list[dict[str, object]] = []
    for raw_line in (lrc_text or "").splitlines():
        m = _LRC_LINE_RE.match(raw_line.strip())
        if not m:
            continue
        mins = int(m.group(1))
        secs = int(m.group(2))
        frac_raw = m.group(3) or "0"
        frac = int(frac_raw) / (10 ** len(frac_raw))
        text = m.group(4).strip()
        if not text:
            continue
        entries.append({"time_sec": round(mins * 60 + secs + frac, 2), "text": text})
    entries.sort(key=lambda x: float(x["time_sec"]))
    return entries[:300]


_NOISE_TAG_RE = re.compile(
    r"[\(\[\{][^)\]\}]*(?:official|audio|video|music|lyrics?|lyric|hq|hd|4k|mv|ft\.?|feat\.?|remaster|clip|live|version|موزیک|ویدیو|متن|کامل)[^)\]\}]*[\)\]\}]",
    re.IGNORECASE,
)
_TOPIC_SUFFIX_RE = re.compile(r"\s*-\s*topic\s*$|\bvevo\b", re.IGNORECASE)


def _clean_lyrics_text_part(raw: str) -> str:
    cleaned = _NOISE_TAG_RE.sub(" ", raw or "")
    cleaned = _TOPIC_SUFFIX_RE.sub(" ", cleaned)
    cleaned = cleaned.split("|", 1)[0]
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" -–—•·")
    return cleaned


def _build_lyrics_queries(title: str, artist: str) -> tuple[str, str, list[str]]:
    clean_title = _clean_lyrics_text_part(title)
    clean_artist = _clean_lyrics_text_part(artist)
    if not clean_artist and " - " in clean_title:
        clean_artist, clean_title = [p.strip() for p in clean_title.split(" - ", 1)]
    elif " - " in clean_title:
        left, right = [p.strip() for p in clean_title.split(" - ", 1)]
        if left and right:
            clean_title = right
            if not clean_artist or clean_artist.lower() in left.lower():
                clean_artist = left

    queries: list[str] = []
    for candidate in (
        f"{clean_artist} {clean_title}".strip(),
        clean_title,
        f"{clean_title} {clean_artist}".strip(),
    ):
        if candidate and candidate not in queries:
            queries.append(candidate)
    return clean_title, clean_artist, queries


def _norm_lyrics_tokens(text: str) -> set[str]:
    cleaned = re.sub(r"[^\w\u0600-\u06FF]+", " ", (text or "").lower())
    return {tok for tok in cleaned.split() if len(tok) >= 2}


def _score_lrclib_candidate(
    row: dict[str, Any],
    clean_title: str,
    clean_artist: str,
    duration_sec: int | None,
) -> float:
    """Score an LRCLIB result against expected title/artist/duration; return -1 if mismatched."""
    r_title = str(row.get("trackName") or "").strip()
    r_artist = str(row.get("artistName") or "").strip()
    if not r_title:
        return -1.0

    t_low = clean_title.lower().strip()
    rt_low = r_title.lower().strip()
    t_tokens = _norm_lyrics_tokens(clean_title)
    rt_tokens = _norm_lyrics_tokens(r_title)
    title_overlap = len(t_tokens & rt_tokens) / max(1, len(t_tokens)) if t_tokens else 0.0

    if t_low and (rt_low == t_low):
        title_score = 50.0
    elif t_low and (t_low in rt_low or rt_low in t_low):
        title_score = 35.0
    elif title_overlap >= 0.5:
        title_score = 25.0 * title_overlap
    else:
        return -1.0

    artist_score = 0.0
    if clean_artist:
        a_low = clean_artist.lower().strip()
        ra_low = r_artist.lower().strip()
        a_tokens = _norm_lyrics_tokens(clean_artist)
        ra_tokens = _norm_lyrics_tokens(r_artist)
        if ra_low == a_low or (a_low in ra_low or ra_low in a_low):
            artist_score = 40.0
        elif a_tokens & ra_tokens:
            artist_score = 25.0 * (len(a_tokens & ra_tokens) / max(1, len(a_tokens)))
        else:
            # Reject completely unrelated artist matches instead of returning wrong-song lyrics.
            return -1.0

    dur_score = 0.0
    r_dur = float(row.get("duration") or 0)
    if duration_sec and duration_sec > 0 and r_dur > 0:
        diff = abs(r_dur - float(duration_sec))
        if diff <= 8:
            dur_score = 15.0
        elif diff <= 20:
            dur_score = 5.0
        elif diff > 45:
            return -1.0

    synced_bonus = 8.0 if str(row.get("syncedLyrics") or "").strip() else 0.0
    return title_score + artist_score + dur_score + synced_bonus


async def fetch_song_lyrics(
    title: str,
    artist: str = "",
    *,
    duration_sec: int | None = None,
    timeout_sec: int = 12,
    proxy_url: str | None = None,
) -> dict[str, object] | None:
    """Fetch best-matching synced (LRC) or plain lyrics from LRCLIB with strict match scoring."""
    clean_title, clean_artist, queries = _build_lyrics_queries(title, artist)
    if not queries:
        return None
    if not proxy_url:
        return None

    async with build_safe_http_client(timeout=timeout_sec, proxy_url=proxy_url) as client:
        best_score = -1.0
        best_payload: dict[str, object] | None = None

        for query in queries:
            try:
                resp = await client.get(
                    "https://lrclib.net/api/search",
                    params={"q": query},
                    headers={"User-Agent": "Vexla/1.0"},
                )
            except Exception:
                continue
            if resp.status_code != 200:
                continue
            items = resp.json()
            if not isinstance(items, list):
                continue
            for item in items:
                if not isinstance(item, dict):
                    continue
                synced_raw = str(item.get("syncedLyrics") or "").strip()
                plain = str(item.get("plainLyrics") or "").strip()
                if not synced_raw and not plain:
                    continue
                score = _score_lrclib_candidate(item, clean_title, clean_artist, duration_sec)
                if score < 30.0 or score <= best_score:
                    continue
                synced_lines = parse_lrc_lyrics(synced_raw) if synced_raw else []
                fallback_text = plain or "\n".join(str(ln["text"]) for ln in synced_lines)
                if not fallback_text:
                    continue
                best_score = score
                best_payload = {
                    "track_name": str(item.get("trackName") or clean_title),
                    "artist_name": str(item.get("artistName") or clean_artist),
                    "lyrics": fallback_text[:3800],
                    "synced_lines": synced_lines,
                }
        if best_payload is not None:
            return best_payload

        if clean_artist and clean_title:
            from urllib.parse import quote

            try:
                ovh_resp = await client.get(
                    f"https://api.lyrics.ovh/v1/{quote(clean_artist)}/{quote(clean_title)}",
                    headers={"User-Agent": "Vexla/1.0"},
                )
                if ovh_resp.status_code == 200:
                    ovh_text = str((ovh_resp.json() or {}).get("lyrics") or "").strip()
                    if ovh_text:
                        return {
                            "track_name": clean_title,
                            "artist_name": clean_artist,
                            "lyrics": ovh_text[:3800],
                            "synced_lines": [],
                        }
            except Exception:
                return None
    return None
