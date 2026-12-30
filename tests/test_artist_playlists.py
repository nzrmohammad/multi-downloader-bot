"""Tests for curated artist playlists, RadioJavan playlists, trending dedup, and direct audio streaming."""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from bot.db.models import DownloadJob
from bot.db.repositories.download_repo import DownloadRepository
from bot.downloaders.providers.radiojavan import _RJ_COLLECTION_RE, RadioJavanDownloader
from bot.services.artist_catalog_service import (
    DEFAULT_ARTIST_PLAYLISTS,
    delete_artist_playlist,
    fetch_artist_tracks,
    list_artist_playlists,
    resolve_track_stream,
    upsert_artist_playlist,
)
from bot.services.music_search import MusicSearchHit, resolve_direct_audio_url, search_music


def test_radiojavan_supports_playlist_and_collection_urls():
    provider = RadioJavanDownloader()
    assert provider.capabilities.supports_playlist is True
    assert _RJ_COLLECTION_RE.search("https://www.radiojavan.com/mp3s/browse/artist/Dariush")
    assert _RJ_COLLECTION_RE.search("https://www.radiojavan.com/playlists/playlist/classic-iranian")
    assert _RJ_COLLECTION_RE.search("https://rj.app/album/Siavash-Ghomayshi-Ghoroob")


@pytest.mark.asyncio
async def test_search_music_routes_playlist_kind():
    fake_hit = MusicSearchHit(
        id="PL123",
        title="Best of Dariush",
        artist="Music Archive",
        duration_sec=None,
        thumbnail_url=None,
        url="https://www.youtube.com/playlist?list=PL123",
        kind="playlist",
    )
    with patch("bot.services.music_search.search_playlists", new=AsyncMock(return_value=[fake_hit])) as mock_pl:
        hits = await search_music("داریوش", limit=5, kind="playlist")
    mock_pl.assert_awaited_once_with("داریوش", limit=5, proxy_url=None)
    assert len(hits) == 1
    assert hits[0].kind == "playlist"


@pytest.mark.asyncio
async def test_artist_catalog_defaults_crud_and_stream_resolution(db_session_factory):
    async with db_session_factory() as db_session:
        items = await list_artist_playlists(db_session)
        slugs = {it["slug"] for it in items}
        assert "dariush" in slugs
        assert "siavash-ghomayshi" in slugs
        assert len(items) == len(DEFAULT_ARTIST_PLAYLISTS)
        assert len(DEFAULT_ARTIST_PLAYLISTS) >= 15
        for expected in ("mahasti", "homeyra", "vigen", "sattar", "habib", "fereydoun-foroughi"):
            assert expected in slugs

        created = await upsert_artist_playlist(
            db_session,
            {
                "slug": "test-artist",
                "name_fa": "تست هنرمند",
                "name_en": "Test Artist",
                "search_query": "Test Artist best songs",
            },
        )
        assert created["slug"] == "test-artist"
        assert any(it["slug"] == "test-artist" for it in await list_artist_playlists(db_session))
        assert await delete_artist_playlist(db_session, "test-artist") is True

        # Reject unsafe javascript: URLs, neutralize malformed CSS colors, and filter unsafe custom tracks
        with pytest.raises(ValueError):
            await upsert_artist_playlist(
                db_session,
                {"slug": "bad-cover", "name_fa": "تست", "cover_url": "javascript:alert(1)"},
            )
        safe_item = await upsert_artist_playlist(
            db_session,
            {
                "slug": "safe-accent",
                "name_fa": "تست",
                "accent": "red;background:url(x)",
                "tracks": [
                    {"title": "Bad", "url": "javascript:alert(1)"},
                    {"title": "Shaghayegh", "url": "https://www.radiojavan.com/mp3s/mp3/Dariush-Shaghayegh"},
                ],
            },
        )
        assert safe_item["accent"] == "#6366F1"
        assert len(safe_item["tracks"]) == 1
        assert safe_item["tracks"][0]["title"] == "Shaghayegh"

        _, custom_tracks = await fetch_artist_tracks(db_session, 12345, "safe-accent")
        assert len(custom_tracks) == 1
        assert custom_tracks[0]["title"] == "Shaghayegh"
        await delete_artist_playlist(db_session, "safe-accent")

        with patch(
            "bot.services.artist_catalog_service.resolve_direct_audio_url",
            new=AsyncMock(return_value={"stream_url": "https://cdn.example.com/song.mp3", "source": "radiojavan"}),
        ):
            stream_res = await resolve_track_stream(db_session, 12345, "https://www.radiojavan.com/mp3s/mp3/Dariush-Test")
        assert stream_res["ok"] is True
        assert stream_res["mode"] == "direct"
        assert stream_res["source"] == "radiojavan"
        assert stream_res["stream_url"] == "https://cdn.example.com/song.mp3"

        # Cached user job path takes precedence over external CDN extraction
        fake_job = SimpleNamespace(source_url="https://www.radiojavan.com/mp3s/mp3/Dariush-Cached", job_uid="job_abc")
        with (
            patch(
                "bot.services.artist_catalog_service._find_user_cached_job_map",
                new=AsyncMock(return_value={fake_job.source_url: fake_job.job_uid}),
            ),
            patch("bot.services.artist_catalog_service.resolve_direct_audio_url", new=AsyncMock()) as mock_direct,
        ):
            cached_res = await resolve_track_stream(db_session, 12345, fake_job.source_url)
        mock_direct.assert_not_called()
        assert cached_res["ok"] is True
        assert cached_res["mode"] == "cached"
        assert cached_res["stream_url"] == "/api/user/jobs/job_abc/stream"


@pytest.mark.asyncio
async def test_resolve_direct_audio_requires_proxy_and_falls_back_to_soundcloud():
    # Proxy-only law: never emit direct server-IP requests when no proxy is configured.
    with patch("bot.services.music_search._extract_audio_url_with_ytdlp", new=AsyncMock()) as mock_ext:
        denied = await resolve_direct_audio_url(
            "https://music.youtube.com/watch?v=denied1",
            title="Test",
            artist="Artist",
        )
    mock_ext.assert_not_called()
    assert denied.get("error") == "no_proxy"
    assert denied.get("stream_url") is None

    async def _fake_extract(target: str, *, proxy_url=None, expected_duration_sec=None, cookies_file=None):
        assert proxy_url is not None  # strictly proxy-only
        if target.startswith("scsearch2:") and proxy_url == "http://proxy2:8888":
            return "https://cf-media.sndcdn.com/track.mp3"
        return None

    with patch("bot.services.music_search._extract_audio_url_with_ytdlp", side_effect=_fake_extract):
        res = await resolve_direct_audio_url(
            "https://music.youtube.com/watch?v=abc123",
            proxy_urls=["http://proxy1:8888", "http://proxy2:8888"],
            title="Shaghayegh",
            artist="Dariush",
            expected_duration_sec=280,
        )
    assert res["source"] == "soundcloud"
    assert res["stream_url"] == "https://cf-media.sndcdn.com/track.mp3"


def test_preview_and_m3u8_streams_are_rejected():
    from bot.services.music_search import _is_preview_or_bad_stream

    assert _is_preview_or_bad_stream("https://cf-hls-media.sndcdn.com/playlist.m3u8", 220, 220) is True
    assert _is_preview_or_bad_stream("https://api.soundcloud.com/tracks/1/preview/audio.mp3", 30, 220) is True
    assert _is_preview_or_bad_stream("https://cf-media.sndcdn.com/full.mp3", 25, 220) is True
    assert _is_preview_or_bad_stream("https://cf-media.sndcdn.com/full.mp3", 220, 220) is False


@pytest.mark.asyncio
async def test_trending_media_deduplicates_identical_tracks(db_session_factory):
    async with db_session_factory() as session:
        session.add_all(
            [
                DownloadJob(
                    job_uid="t1",
                    user_telegram_id=100,
                    platform="spotify",
                    source_url="https://open.spotify.com/track/771WNq1?si=aaa",
                    title="Kheily Sakhte",
                    target_format="mp3",
                    quality="audio",
                    status="done",
                ),
                DownloadJob(
                    job_uid="t2",
                    user_telegram_id=101,
                    platform="spotify",
                    source_url="https://open.spotify.com/track/771WNq1?si=bbb",
                    title="Kheily Sakhte",
                    target_format="mp3",
                    quality="audio",
                    status="done",
                ),
            ]
        )
        await session.flush()
        items = await DownloadRepository(session).get_trending_media(days=7, limit=8)
    assert len(items) == 1
    assert items[0]["count"] == 2
    assert items[0]["title"] == "Kheily Sakhte"


@pytest.mark.asyncio
async def test_artist_tracks_separate_original_songs_and_remixes(db_session_factory):
    fake_hits = [
        MusicSearchHit(
            id="s1",
            title="Dariush - Shaghayegh",
            artist="Dariush - Topic",
            duration_sec=280,
            thumbnail_url=None,
            url="https://www.youtube.com/watch?v=s1",
            kind="music",
        ),
        MusicSearchHit(
            id="r1",
            title="Dariush Nonstop DJ Remix Mix 2026",
            artist="DJ Mix",
            duration_sec=1800,
            thumbnail_url=None,
            url="https://www.youtube.com/watch?v=r1",
            kind="music",
        ),
        MusicSearchHit(
            id="r2",
            title="ریمیکس شاد داریوش",
            artist="Persian Mix",
            duration_sec=420,
            thumbnail_url=None,
            url="https://www.youtube.com/watch?v=r2",
            kind="music",
        ),
    ]
    async with db_session_factory() as session:
        with (
            patch("bot.services.artist_catalog_service.search_official_artist_songs", new=AsyncMock(return_value=[])),
            patch("bot.services.artist_catalog_service.search_music", new=AsyncMock(return_value=fake_hits)),
        ):
            _, songs = await fetch_artist_tracks(session, 1, "dariush", limit=10, mode="songs", proxy_url="http://1.2.3.4:8080")
            _, remixes = await fetch_artist_tracks(session, 1, "dariush", limit=10, mode="remixes", proxy_url="http://1.2.3.4:8080")

    assert [t["id"] for t in songs] == ["s1"]
    assert {t["id"] for t in remixes} == {"r1", "r2"}


def test_parse_lrc_lyrics_returns_sorted_synced_lines():
    from bot.services.media_tools_service import _build_lyrics_queries, parse_lrc_lyrics

    lrc = "[00:12.50] خط دوم\n[00:05.00] خط اول\n[01:02.125] خط سوم\n[00:20.00] "
    parsed = parse_lrc_lyrics(lrc)
    assert parsed == [
        {"time_sec": 5.0, "text": "خط اول"},
        {"time_sec": 12.5, "text": "خط دوم"},
        {"time_sec": 62.12, "text": "خط سوم"},
    ]
    title, artist, queries = _build_lyrics_queries(
        "Siavash Ghomayshi - Ghabe Shishei (Official Audio) | سیاوش قمیشی",
        "Siavash Ghomayshi - Topic",
    )
    assert title == "Ghabe Shishei"
    assert artist == "Siavash Ghomayshi"
    assert "Siavash Ghomayshi Ghabe Shishei" in queries


def test_signed_audio_proxy_allowlist_and_artist_count():
    from urllib.parse import parse_qs, urlsplit

    from bot.services.artist_catalog_service import (
        build_signed_audio_proxy_url,
        verify_signed_audio_proxy_token,
    )

    assert len(DEFAULT_ARTIST_PLAYLISTS) >= 30
    assert build_signed_audio_proxy_url("http://127.0.0.1/secret") is None
    with patch("bot.downloaders.providers.direct_file.is_safe_public_url", return_value=True):
        assert build_signed_audio_proxy_url("https://evil.example.com/a.mp3") is None
        signed = build_signed_audio_proxy_url("https://cf-media.sndcdn.com/demo.mp3")
        assert signed is not None
        qs = parse_qs(urlsplit(signed).query)
        assert verify_signed_audio_proxy_token(qs["t"][0], qs["s"][0]) == "https://cf-media.sndcdn.com/demo.mp3"
        assert verify_signed_audio_proxy_token(qs["t"][0], "bad_sig") is None


def test_lrclib_scoring_rejects_wrong_artist_and_duration():
    from bot.services.media_tools_service import _score_lrclib_candidate

    wrong_artist = {
        "trackName": "Ghabe Shishei",
        "artistName": "Completely Different Singer",
        "duration": 250,
        "syncedLyrics": "[00:01.00] wrong",
    }
    wrong_dur = {
        "trackName": "Ghabe Shishei",
        "artistName": "Siavash Ghomayshi",
        "duration": 60,
        "syncedLyrics": "[00:01.00] short",
    }
    exact = {
        "trackName": "Ghabe Shishei",
        "artistName": "Siavash Ghomayshi",
        "duration": 258,
        "syncedLyrics": "[00:01.00] right",
    }
    assert _score_lrclib_candidate(wrong_artist, "Ghabe Shishei", "Siavash Ghomayshi", 260) < 0
    assert _score_lrclib_candidate(wrong_dur, "Ghabe Shishei", "Siavash Ghomayshi", 260) < 0
    assert _score_lrclib_candidate(exact, "Ghabe Shishei", "Siavash Ghomayshi", 260) >= 90
