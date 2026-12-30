import { useEffect, useRef, useState } from "preact/hooks";
import {
  ChevronDown,
  FileText,
  Film,
  Loader2,
  Maximize2,
  Minimize2,
  Moon,
  Music2,
  Pause,
  Play,
  Repeat,
  RotateCcw,
  RotateCw,
  SkipBack,
  SkipForward,
  Volume2,
  VolumeX,
  X,
} from "lucide-preact";
import { SheetModal } from "./SheetModal";
import { SegmentedBar } from "./settings/SettingControls";
import { api } from "../lib/api";
import { cleanMediaTitle, fmtDuration } from "../lib/format";
import { createT, type Lang } from "../lib/i18n";
import { hapticImpact } from "../lib/telegram";
import type { DownloadJobItem } from "../types";

const SPEEDS = [0.75, 1, 1.25, 1.5, 2] as const;
const SLEEP_OPTS = [0, 15, 30, 60] as const;

interface SyncedLine {
  time_sec: number;
  text: string;
}

interface LyricsPayload {
  lyrics: string;
  synced_lines: SyncedLine[];
}

interface Props {
  job: DownloadJobItem | null;
  lang: Lang;
  artistName?: string;
  streamUrl: string;
  fallbackStreamUrl?: string;
  hasNext: boolean;
  hasPrev?: boolean;
  onNext: () => void;
  onPrev?: () => void;
  onClose: () => void;
}

export function FloatingAudioPlayer({
  job,
  lang,
  artistName,
  streamUrl,
  fallbackStreamUrl,
  hasNext,
  hasPrev = false,
  onNext,
  onPrev,
  onClose,
}: Props) {
  const [mediaErr, setMediaErr] = useState(false);
  const [activeSrc, setActiveSrc] = useState(streamUrl);
  const [usedFallback, setUsedFallback] = useState(false);
  const [isPlaying, setIsPlaying] = useState(false);
  const [currentTime, setCurrentTime] = useState(0);
  const [durationSec, setDurationSec] = useState(0);
  const [looping, setLooping] = useState(false);
  const [muted, setMuted] = useState(false);
  const [speedIdx, setSpeedIdx] = useState(1);
  const [sleepMin, setSleepMin] = useState<number>(0);

  const [minimized, setMinimized] = useState(false);
  const [focusMode, setFocusMode] = useState(false);
  const [lyricsOpen, setLyricsOpen] = useState(false);
  const [lyricsLoading, setLyricsLoading] = useState(false);
  const [lyricsData, setLyricsData] = useState<LyricsPayload | null>(null);
  const [lyricsErr, setLyricsErr] = useState("");

  const mediaRef = useRef<HTMLMediaElement | null>(null);
  const activeLineRef = useRef<HTMLButtonElement | null>(null);
  const speed = SPEEDS[speedIdx];

  useEffect(() => {
    if (sleepMin <= 0) return;
    const id = window.setTimeout(() => {
      mediaRef.current?.pause();
      setSleepMin(0);
    }, sleepMin * 60_000);
    return () => window.clearTimeout(id);
  }, [sleepMin]);

  function skipBy(deltaSec: number) {
    const el = mediaRef.current;
    if (!el || !Number.isFinite(el.currentTime)) return;
    const maxT = Number.isFinite(el.duration) ? el.duration : el.currentTime + deltaSec;
    el.currentTime = Math.max(0, Math.min(maxT, el.currentTime + deltaSec));
  }

  function seekTo(sec: number) {
    const el = mediaRef.current;
    if (!el) return;
    const clamped = Math.max(0, Number.isFinite(el.duration) && el.duration > 0 ? Math.min(el.duration, sec) : sec);
    el.currentTime = clamped;
    setCurrentTime(clamped);
  }

  function togglePlayPause() {
    const el = mediaRef.current;
    if (!el) return;
    hapticImpact("light");
    if (el.paused) {
      el.play().catch(() => {});
    } else {
      el.pause();
    }
  }

  useEffect(() => {
    setMediaErr(false);
    setActiveSrc(streamUrl);
    setUsedFallback(false);
    setCurrentTime(0);
    setDurationSec(0);
    setIsPlaying(false);
    setLyricsData(null);
    setLyricsErr("");
    if (job && job.media_type !== "video") {
      if (lyricsOpen || focusMode) {
        void fetchLyrics(cleanMediaTitle(job.title), artistName || "", undefined);
      }
    } else {
      setMinimized(false);
      setFocusMode(false);
    }
  }, [job?.job_uid, streamUrl]);

  function handleMediaError() {
    if (!usedFallback && fallbackStreamUrl && fallbackStreamUrl !== activeSrc) {
      setUsedFallback(true);
      setActiveSrc(fallbackStreamUrl);
      return;
    }
    setMediaErr(true);
    setIsPlaying(false);
  }

  useEffect(() => {
    if (mediaRef.current) {
      mediaRef.current.playbackRate = speed;
      mediaRef.current.loop = looping;
      mediaRef.current.muted = muted;
    }
  }, [speed, looping, muted, job?.job_uid]);

  const lyricsReqRef = useRef(0);

  async function fetchLyrics(title: string, artist: string, durSec?: number) {
    const seq = ++lyricsReqRef.current;
    setLyricsLoading(true);
    setLyricsErr("");
    try {
      const res = await api.post<{
        ok: boolean;
        lyrics: string;
        synced_lines?: SyncedLine[];
      }>("/api/user/tools/lyrics", {
        title,
        artist,
        duration_sec: durSec && durSec > 0 ? Math.round(durSec) : undefined,
      });
      if (lyricsReqRef.current !== seq) return;
      setLyricsData({
        lyrics: res.lyrics || "",
        synced_lines: Array.isArray(res.synced_lines) ? res.synced_lines : [],
      });
    } catch (err) {
      if (lyricsReqRef.current !== seq) return;
      setLyricsErr((err as Error).message);
    } finally {
      if (lyricsReqRef.current === seq) {
        setLyricsLoading(false);
      }
    }
  }

  function toggleLyrics() {
    hapticImpact("light");
    const next = !lyricsOpen;
    setLyricsOpen(next);
    if (next && job && !lyricsData && !lyricsLoading) {
      void fetchLyrics(cleanMediaTitle(job.title), artistName || "", durationSec);
    }
  }

  function toggleFocusMode() {
    hapticImpact("light");
    const next = !focusMode;
    setFocusMode(next);
    if (next && job && job.media_type !== "video") {
      setLyricsOpen(true);
      if (!lyricsData && !lyricsLoading) {
        void fetchLyrics(cleanMediaTitle(job.title), artistName || "", durationSec);
      }
    }
  }

  const syncedLines = lyricsData?.synced_lines || [];
  let activeLineIdx = -1;
  if (syncedLines.length > 0) {
    for (let i = 0; i < syncedLines.length; i += 1) {
      if (syncedLines[i].time_sec <= currentTime + 0.25) {
        activeLineIdx = i;
      } else {
        break;
      }
    }
  }

  useEffect(() => {
    if (!minimized && (lyricsOpen || focusMode) && activeLineIdx >= 0 && activeLineRef.current) {
      activeLineRef.current.scrollIntoView({ behavior: "smooth", block: "center" });
    }
  }, [activeLineIdx, lyricsOpen, focusMode, minimized]);

  if (!job) return null;
  const t = createT(lang);
  const isVideo = job.media_type === "video";
  const title = cleanMediaTitle(job.title);
  const showLyricsPanel = !isVideo && (focusMode || lyricsOpen);
  const progressPct = durationSec > 0 ? Math.min(100, Math.round((currentTime / durationSec) * 100)) : 0;

  const handleCloseAll = () => {
    setMinimized(false);
    setFocusMode(false);
    onClose();
  };

  const handleTimeUpdate = (el: HTMLMediaElement) => {
    setCurrentTime(el.currentTime || 0);
    if (el.duration && Number.isFinite(el.duration) && el.duration > 0) {
      setDurationSec(el.duration);
    }
  };

  return (
    <>
      {/* Persistent audio element mounted outside modal so Minimize keeps playback uninterrupted */}
      {!isVideo && (
        <audio
          ref={(el) => {
            mediaRef.current = el;
          }}
          key={job.job_uid}
          preload="auto"
          autoplay
          loop={looping}
          muted={muted}
          onPlay={() => setIsPlaying(true)}
          onPause={() => setIsPlaying(false)}
          onLoadedMetadata={(e) => {
            const d = e.currentTarget.duration;
            if (d && Number.isFinite(d) && d > 0) setDurationSec(d);
          }}
          onEnded={looping ? undefined : onNext}
          onTimeUpdate={(e) => handleTimeUpdate(e.currentTarget)}
          onError={handleMediaError}
          class="hidden"
          src={activeSrc}
        />
      )}

      {/* Docked Mini-Player bar when minimized (solid elevated surface, zero bleed-through) */}
      {!isVideo && minimized && (
        <div class="fixed bottom-20 inset-x-3 z-40 max-w-md mx-auto anim-pop">
          <div
            class="rounded-card overflow-hidden shadow-lg border border-subtle"
            style={{ backgroundColor: "var(--bg-elevated)" }}
          >
            <div class="h-0.5 w-full bg-inset">
              <div
                class="h-full bg-accent-solid transition-[width] duration-300"
                style={{ width: `${progressPct}%` }}
              />
            </div>
            <div class="px-2.5 py-2 flex items-center gap-2.5">
              <button
                type="button"
                onClick={() => {
                  hapticImpact("light");
                  setMinimized(false);
                }}
                class="flex items-center gap-2.5 min-w-0 flex-1 text-start"
              >
                {job.thumbnail_url ? (
                  <img
                    src={job.thumbnail_url}
                    alt={title}
                    class="w-10 h-10 rounded-xl object-cover shrink-0 border border-subtle"
                  />
                ) : (
                  <div class="w-10 h-10 rounded-xl bg-accent-soft text-accent flex items-center justify-center shrink-0">
                    <Music2 size={16} />
                  </div>
                )}
                <div class="min-w-0 flex-1 space-y-0.5">
                  <div dir="auto" class="text-meta font-semibold text-primary truncate bidi-plain">
                    {title}
                  </div>
                  <div dir="ltr" class="text-badge text-secondary tabular-nums flex items-center gap-1.5 min-w-0">
                    <span class="shrink-0">
                      {fmtDuration(currentTime)} / {durationSec > 0 ? fmtDuration(durationSec) : "--:--"}
                    </span>
                    {artistName && <span class="truncate opacity-80">{artistName}</span>}
                  </div>
                </div>
              </button>

              <div class="flex items-center gap-1 shrink-0">
                <button
                  type="button"
                  onClick={togglePlayPause}
                  aria-label={isPlaying ? "Pause" : "Play"}
                  class="btn-icon-lg-round bg-accent-solid text-on-accent"
                >
                  {isPlaying ? <Pause size={14} /> : <Play size={14} />}
                </button>
                {hasNext && (
                  <button
                    type="button"
                    onClick={() => {
                      hapticImpact("light");
                      onNext();
                    }}
                    aria-label="Next"
                    class="btn-icon-sm badge-muted text-primary"
                  >
                    <SkipForward size={14} />
                  </button>
                )}
                <button
                  type="button"
                  onClick={handleCloseAll}
                  aria-label="Close"
                  class="btn-icon-sm badge-muted text-secondary"
                >
                  <X size={14} />
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      <SheetModal
        open={Boolean(job) && (isVideo || !minimized)}
        onClose={handleCloseAll}
        title={t("player_playing")}
        icon={isVideo ? Film : Music2}
        iconColor={isVideo ? "blue" : "cyan"}
        size="lg"
        tall
        headerActions={
          !isVideo ? (
            <div class="flex items-center gap-1">
              <button
                type="button"
                onClick={() => {
                  hapticImpact("light");
                  setMinimized(true);
                }}
                aria-label={lang === "en" ? "Minimize player" : "کوچک‌کردن پخش‌کننده"}
                title={lang === "en" ? "Minimize player" : "کوچک‌کردن پخش‌کننده"}
                class="btn-icon-sm badge-muted text-secondary"
              >
                <ChevronDown size={14} />
              </button>
              <button
                type="button"
                onClick={toggleFocusMode}
                aria-label={
                  focusMode
                    ? lang === "en"
                      ? "Exit focus mode"
                      : "خروج از حالت تمرکز"
                    : lang === "en"
                      ? "Focus mode"
                      : "حالت تمرکز"
                }
                title={
                  focusMode
                    ? lang === "en"
                      ? "Exit focus mode"
                      : "خروج از حالت تمرکز"
                    : lang === "en"
                      ? "Focus mode"
                      : "حالت تمرکز"
                }
                class={`btn-icon-sm transition-colors ${
                  focusMode ? "bg-accent-solid text-on-accent" : "badge-muted text-secondary"
                }`}
              >
                {focusMode ? <Minimize2 size={14} /> : <Maximize2 size={14} />}
              </button>
            </div>
          ) : undefined
        }
      >
        <div class="space-y-4 pb-2">
          {mediaErr ? (
            <div class="inset-box p-6 text-center space-y-1.5">
              <div class="text-body font-semibold text-status-danger">
                {lang === "en" ? "Unable to stream this file right now." : "پخش مستقیم این فایل ممکن نیست."}
              </div>
            </div>
          ) : isVideo ? (
            <div class="space-y-3">
              <div class="inset-box overflow-hidden flex items-center justify-center">
                <video
                  ref={(el) => {
                    mediaRef.current = el;
                  }}
                  key={job.job_uid}
                  controls
                  autoplay
                  playsInline
                  loop={looping}
                  muted={muted}
                  onEnded={looping ? undefined : onNext}
                  onTimeUpdate={(e) => handleTimeUpdate(e.currentTarget)}
                  onError={handleMediaError}
                  class="w-full max-h-72 bg-surface"
                  src={activeSrc}
                />
              </div>
              <div
                dir="auto"
                class="text-center font-semibold text-body leading-relaxed text-primary line-clamp-2 bidi-plain"
              >
                {title}
              </div>
            </div>
          ) : (
            <>
              {/* Modern Blurred Cover Hero Card */}
              <div class="playlist-hero-blur inset-box p-5 space-y-4">
                {job.thumbnail_url && (
                  <div
                    class="playlist-hero-bg"
                    style={{ backgroundImage: `url(${job.thumbnail_url})`, opacity: focusMode ? 0.42 : 0.32 }}
                    aria-hidden="true"
                  />
                )}
                <div class="relative flex justify-center">
                  {job.thumbnail_url ? (
                    <img
                      src={job.thumbnail_url}
                      alt={title}
                      class={`${
                        focusMode ? "w-56 h-56" : "w-48 h-48"
                      } rounded-3xl object-cover shadow-lg border border-subtle`}
                    />
                  ) : (
                    <div
                      class={`${
                        focusMode ? "w-52 h-52" : "w-44 h-44"
                      } rounded-card bg-accent-soft text-accent flex items-center justify-center border border-subtle`}
                    >
                      <Music2 size={40} />
                    </div>
                  )}
                </div>

                <div class="relative space-y-1 text-center">
                  <div
                    dir="auto"
                    class="font-semibold text-title leading-relaxed text-primary line-clamp-2 bidi-plain"
                  >
                    {title}
                  </div>
                  {artistName && (
                    <div dir="auto" class="text-meta text-secondary truncate">
                      {artistName}
                    </div>
                  )}
                </div>

                {/* Single Unified Interactive Seek Bar */}
                <div class="relative space-y-1.5" dir="ltr">
                  <input
                    type="range"
                    min={0}
                    max={durationSec > 0 ? Math.floor(durationSec) : 100}
                    value={durationSec > 0 ? Math.min(Math.floor(currentTime), Math.floor(durationSec)) : 0}
                    disabled={durationSec <= 0}
                    onInput={(e) => seekTo(Number((e.target as HTMLInputElement).value))}
                    aria-label={lang === "en" ? "Seek position" : "جستجو در زمان آهنگ"}
                    class="w-full h-1.5 rounded-full cursor-pointer"
                    style={{ accentColor: "var(--accent)" }}
                  />
                  <div class="flex items-center justify-between text-badge font-semibold text-secondary tabular-nums">
                    <span>{fmtDuration(currentTime)}</span>
                    <span>{durationSec > 0 ? fmtDuration(durationSec) : "--:--"}</span>
                  </div>
                </div>

                {/* Hero Play/Pause + Transport Row */}
                <div class="relative flex items-center justify-center gap-3">
                  {hasPrev && onPrev ? (
                    <button
                      type="button"
                      onClick={() => {
                        hapticImpact("light");
                        onPrev();
                      }}
                      aria-label="Previous"
                      class="btn-icon-lg-round badge-muted text-primary"
                    >
                      <SkipBack size={16} />
                    </button>
                  ) : (
                    <span class="w-9 h-9" aria-hidden="true" />
                  )}

                  {!focusMode && (
                    <button
                      type="button"
                      onClick={() => {
                        hapticImpact("light");
                        skipBy(-15);
                      }}
                      aria-label="-15s"
                      class="btn-icon-lg-round inset-box text-secondary"
                    >
                      <RotateCcw size={14} />
                    </button>
                  )}

                  <button
                    type="button"
                    onClick={togglePlayPause}
                    aria-label={isPlaying ? "Pause" : "Play"}
                    class="w-12 h-12 rounded-full bg-accent-solid text-on-accent flex items-center justify-center shadow-lg transition-transform active:scale-95"
                  >
                    {isPlaying ? <Pause size={20} /> : <Play size={20} />}
                  </button>

                  {!focusMode && (
                    <button
                      type="button"
                      onClick={() => {
                        hapticImpact("light");
                        skipBy(15);
                      }}
                      aria-label="+15s"
                      class="btn-icon-lg-round inset-box text-secondary"
                    >
                      <RotateCw size={14} />
                    </button>
                  )}

                  {hasNext ? (
                    <button
                      type="button"
                      onClick={() => {
                        hapticImpact("light");
                        onNext();
                      }}
                      aria-label="Next"
                      class="btn-icon-lg-round badge-accent"
                    >
                      <SkipForward size={16} />
                    </button>
                  ) : (
                    <span class="w-9 h-9" aria-hidden="true" />
                  )}
                </div>
              </div>

              {/* Synced Lyrics Toggle & View */}
              <div class="space-y-2">
                {!focusMode && (
                  <div class="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={toggleLyrics}
                      class={`flex-1 py-2 px-3 rounded-card text-meta font-semibold flex items-center justify-center gap-1.5 transition-colors ${
                        lyricsOpen ? "badge-accent" : "inset-box text-secondary"
                      }`}
                    >
                      <FileText size={14} />
                      <span>{lang === "en" ? "Synced Lyrics" : "متن آهنگ"}</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        hapticImpact("light");
                        setLooping((v) => !v);
                      }}
                      aria-label="Loop"
                      class={`w-10 h-9 rounded-card flex items-center justify-center transition-colors shrink-0 ${
                        looping ? "bg-accent-solid text-on-accent" : "inset-box text-secondary"
                      }`}
                    >
                      <Repeat size={14} />
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        hapticImpact("light");
                        setMuted((v) => !v);
                      }}
                      aria-label={muted ? "Unmute" : "Mute"}
                      class={`w-10 h-9 rounded-card flex items-center justify-center transition-colors shrink-0 ${
                        muted ? "badge-danger" : "inset-box text-secondary"
                      }`}
                    >
                      {muted ? <VolumeX size={14} /> : <Volume2 size={14} />}
                    </button>
                  </div>
                )}

                {showLyricsPanel && (
                  <div class={`inset-box p-3 ${focusMode ? "max-h-72" : "max-h-56"} overflow-y-auto space-y-2 text-center`}>
                    {lyricsLoading ? (
                      <div class="py-6 flex items-center justify-center gap-2 text-meta text-secondary">
                        <Loader2 size={14} class="animate-spin text-accent" />
                        <span>{lang === "en" ? "Loading lyrics..." : "در حال دریافت متن آهنگ..."}</span>
                      </div>
                    ) : lyricsErr ? (
                      <div class="py-5 text-meta text-secondary">{lyricsErr}</div>
                    ) : syncedLines.length > 0 ? (
                      <div class="space-y-2 py-2">
                        {syncedLines.map((line, idx) => {
                          const isActive = idx === activeLineIdx;
                          return (
                            <button
                              key={`${line.time_sec}-${idx}`}
                              ref={isActive ? activeLineRef : undefined}
                              type="button"
                              dir="auto"
                              onClick={() => seekTo(line.time_sec)}
                              class={`w-full text-center px-2 py-1.5 rounded-control transition-colors leading-relaxed ${
                                isActive
                                  ? "text-accent font-semibold text-body bg-accent-soft"
                                  : "text-secondary text-meta opacity-70 hover:opacity-100"
                              }`}
                            >
                              {line.text}
                            </button>
                          );
                        })}
                      </div>
                    ) : lyricsData?.lyrics ? (
                      <div dir="auto" class="text-meta leading-relaxed whitespace-pre-line text-secondary py-1">
                        {lyricsData.lyrics}
                      </div>
                    ) : (
                      <div class="py-5 text-meta text-secondary">
                        {lang === "en" ? "No lyrics found." : "متن این آهنگ پیدا نشد."}
                      </div>
                    )}
                  </div>
                )}
              </div>

              {!focusMode && (
                <div class="space-y-2.5 pt-1 border-t border-subtle">
                  <SegmentedBar
                    dir="ltr"
                    compact
                    columns={5}
                    options={SPEEDS.map((s, idx) => ({ id: String(idx), label: `${s}x` }))}
                    value={String(speedIdx)}
                    onChange={(next) => setSpeedIdx(Number(next))}
                  />
                  <div class="flex items-center justify-between gap-3 text-badge text-secondary">
                    <span class="inline-flex items-center gap-1 font-semibold whitespace-nowrap shrink-0">
                      <Moon size={12} class="text-accent shrink-0" />
                      <span>{lang === "en" ? "Sleep Timer" : "تایمر خواب"}</span>
                    </span>
                    <div class="flex-1 min-w-0">
                      <SegmentedBar
                        dir="ltr"
                        compact
                        columns={4}
                        options={SLEEP_OPTS.map((m) => ({
                          id: String(m),
                          label: m === 0 ? (lang === "en" ? "Off" : "خاموش") : `${m}m`,
                        }))}
                        value={String(sleepMin)}
                        onChange={(next) => setSleepMin(Number(next))}
                      />
                    </div>
                  </div>
                </div>
              )}
            </>
          )}
        </div>
      </SheetModal>
    </>
  );
}
