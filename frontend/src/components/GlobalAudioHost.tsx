import { useEffect, useRef, useState } from "preact/hooks";
import { FloatingAudioPlayer } from "./FloatingAudioPlayer";
import { api } from "../lib/api";
import { isSafeMediaUrl } from "../lib/format";
import {
  getGlobalStream,
  setGlobalStream,
  subscribeGlobalStream,
  type GlobalStreamState,
} from "../lib/globalPlayer";
import type { ArtistTrackItem, DownloadJobItem } from "../types";

async function resolveStreamForTrack(track: ArtistTrackItem) {
  return api.post<{
    ok: boolean;
    stream_url: string;
    fallback_url?: string | null;
    error?: string;
  }>("/api/user/artist-playlists/stream", {
    url: track.url,
    title: track.title,
    artist: track.artist,
    duration_sec: track.duration_sec,
  });
}

export function GlobalAudioHost({ onNotify }: { onNotify: (msg: string, isError?: boolean) => void }) {
  const [state, setState] = useState<GlobalStreamState | null>(() => getGlobalStream());
  const jumpSeqRef = useRef(0);

  useEffect(() => subscribeGlobalStream(setState), []);

  // Silently warm/prefetch the next track so Next / auto-advance starts instantaneously.
  useEffect(() => {
    if (!state) return;
    const nextTrack = state.tracks[state.index + 1];
    if (!nextTrack) return;
    const timer = window.setTimeout(() => {
      void resolveStreamForTrack(nextTrack).catch(() => {});
    }, 1500);
    return () => window.clearTimeout(timer);
  }, [state?.tracks, state?.index]);

  if (!state) return null;
  const currentTrack = state.tracks[state.index];
  if (!currentTrack) return null;

  const jobLike: DownloadJobItem = {
    job_uid: currentTrack.cached_job_uid || `stream-${currentTrack.id}`,
    platform: currentTrack.platform,
    title: currentTrack.title,
    source_url: currentTrack.url,
    thumbnail_url: currentTrack.thumbnail_url,
    media_type: "audio",
    target_format: "mp3",
    quality: "audio",
    status: "done",
    progress: 100,
    file_size_bytes: 0,
    has_file_id: true,
    error_message: null,
    created_at: "",
  };

  async function jumpTo(nextIdx: number) {
    if (!state) return;
    const nextTrack = state.tracks[nextIdx];
    if (!nextTrack) return;
    const seq = ++jumpSeqRef.current;
    const snapshot = state;
    try {
      const res = await resolveStreamForTrack(nextTrack);
      if (jumpSeqRef.current !== seq || getGlobalStream() !== snapshot) return;
      if (!res.ok || !isSafeMediaUrl(res.stream_url)) {
        onNotify(
          res.error || (snapshot.lang === "en" ? "Unable to stream this track" : "پخش مستقیم این آهنگ ممکن نیست"),
          true,
        );
        return;
      }
      setGlobalStream({
        ...snapshot,
        index: nextIdx,
        streamUrl: res.stream_url,
        fallbackUrl: isSafeMediaUrl(res.fallback_url) ? res.fallback_url! : null,
      });
    } catch (err) {
      if (jumpSeqRef.current !== seq || getGlobalStream() !== snapshot) return;
      onNotify((err as Error).message, true);
    }
  }

  return (
    <FloatingAudioPlayer
      job={jobLike}
      lang={state.lang}
      artistName={currentTrack.artist}
      streamUrl={state.streamUrl}
      fallbackStreamUrl={state.fallbackUrl || undefined}
      hasPrev={state.index > 0}
      hasNext={state.index < state.tracks.length - 1}
      onPrev={() => {
        if (state.index > 0) void jumpTo(state.index - 1);
      }}
      onNext={() => {
        if (state.index < state.tracks.length - 1) void jumpTo(state.index + 1);
      }}
      onClose={() => setGlobalStream(null)}
    />
  );
}
