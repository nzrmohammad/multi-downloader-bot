import { useEffect, useRef, useState } from "preact/hooks";
import { CheckSquare, Disc3, Download, ListMusic, Loader2, Play, Square, Volume2 } from "lucide-preact";
import { SheetModal } from "../SheetModal";
import { IosToggleRow, SegmentedBar } from "../settings/SettingControls";
import { api } from "../../lib/api";
import { cleanMediaTitle, fmtDuration, isSafeMediaUrl } from "../../lib/format";
import { getGlobalStream, setGlobalStream, subscribeGlobalStream } from "../../lib/globalPlayer";
import { createT, type Lang } from "../../lib/i18n";
import { hapticImpact, hapticNotify } from "../../lib/telegram";
import type { ArtistPlaylistItem, ArtistTrackItem } from "../../types";

interface Props {
  lang: Lang;
  layout?: "strip" | "grid";
  sectionTitle?: string;
  showDivider?: boolean;
  onRefreshJobs?: () => void;
  onNotify: (msg: string, isError?: boolean) => void;
}

export function ArtistPlaylistsSection({
  lang,
  layout = "strip",
  sectionTitle,
  showDivider = true,
  onRefreshJobs,
  onNotify,
}: Props) {
  const t = createT(lang);
  const [artists, setArtists] = useState<ArtistPlaylistItem[]>([]);
  const [selectedArtist, setSelectedArtist] = useState<ArtistPlaylistItem | null>(null);
  const [trackMode, setTrackMode] = useState<"songs" | "remixes">("songs");
  const [tracks, setTracks] = useState<ArtistTrackItem[]>([]);
  const [loadingTracks, setLoadingTracks] = useState(false);
  const trackReqRef = useRef(0);
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());
  const [packZip, setPackZip] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [resolvingId, setResolvingId] = useState<string | null>(null);
  const [activeTrackId, setActiveTrackId] = useState<string | null>(() => {
    const cur = getGlobalStream();
    return cur ? cur.tracks[cur.index]?.id || null : null;
  });

  useEffect(
    () =>
      subscribeGlobalStream((st) => {
        setActiveTrackId(st ? st.tracks[st.index]?.id || null : null);
      }),
    [],
  );

  useEffect(() => {
    api
      .get<{ ok: boolean; artists: ArtistPlaylistItem[] }>("/api/user/artist-playlists")
      .then((res) => setArtists(res.artists || []))
      .catch(() => {});
  }, []);

  async function loadArtistTracks(artist: ArtistPlaylistItem, mode: "songs" | "remixes") {
    const seq = ++trackReqRef.current;
    setTracks([]);
    setSelectedIds(new Set());
    setLoadingTracks(true);
    try {
      const res = await api.get<{ ok: boolean; tracks: ArtistTrackItem[] }>(
        `/api/user/artist-playlists/${encodeURIComponent(artist.slug)}/tracks?limit=60&mode=${mode}`,
      );
      if (trackReqRef.current !== seq) return;
      setTracks(res.tracks || []);
    } catch (err) {
      if (trackReqRef.current !== seq) return;
      hapticNotify("error");
      onNotify((err as Error).message, true);
    } finally {
      if (trackReqRef.current === seq) {
        setLoadingTracks(false);
      }
    }
  }

  async function openArtist(artist: ArtistPlaylistItem) {
    hapticImpact("light");
    setSelectedArtist(artist);
    setTrackMode("songs");
    await loadArtistTracks(artist, "songs");
  }

  async function switchTrackMode(nextMode: "songs" | "remixes") {
    if (!selectedArtist || nextMode === trackMode) return;
    setTrackMode(nextMode);
    await loadArtistTracks(selectedArtist, nextMode);
  }

  function toggleTrack(id: string) {
    hapticImpact("light");
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) {
        next.delete(id);
      } else {
        const cap = packZip ? 15 : 30;
        if (next.size >= cap) return prev;
        next.add(id);
      }
      return next;
    });
  }

  function selectFirstTen() {
    hapticImpact("light");
    const cap = packZip ? 10 : Math.min(10, tracks.length);
    setSelectedIds(new Set(tracks.slice(0, cap).map((tr) => tr.id)));
  }

  function toggleSelectAll() {
    hapticImpact("light");
    const cap = packZip ? 15 : 30;
    const slice = tracks.slice(0, cap);
    const allSelected = slice.length > 0 && slice.every((tr) => selectedIds.has(tr.id));
    setSelectedIds(allSelected ? new Set() : new Set(slice.map((tr) => tr.id)));
  }

  async function downloadSelected() {
    const items = tracks.filter((tr) => selectedIds.has(tr.id));
    if (items.length === 0 || submitting) return;
    setSubmitting(true);
    hapticImpact("medium");
    try {
      const res = await api.post<{ count: number }>("/api/user/download-batch", {
        items: items.map((tr) => ({
          id: tr.id,
          title: tr.title,
          url: tr.url,
          thumbnail_url: tr.thumbnail_url,
        })),
        quality: "audio",
        target_format: "mp3",
        pack_zip: packZip,
      });
      hapticNotify("success");
      onNotify(t("batch_queued_toast", { count: res.count }));
      setSelectedIds(new Set());
      onRefreshJobs?.();
    } catch (err) {
      hapticNotify("error");
      onNotify((err as Error).message, true);
    } finally {
      setSubmitting(false);
    }
  }

  async function playTrackAt(index: number) {
    const track = tracks[index];
    if (!track || resolvingId) return;
    setResolvingId(track.id);
    hapticImpact("light");
    try {
      const res = await api.post<{
        ok: boolean;
        stream_url: string;
        fallback_url?: string | null;
        mode: "cached" | "direct" | "proxy";
        source?: string;
        error?: string;
      }>("/api/user/artist-playlists/stream", {
        url: track.url,
        title: track.title,
        artist: track.artist,
        duration_sec: track.duration_sec,
      });
      if (!res.ok || !isSafeMediaUrl(res.stream_url)) {
        onNotify(res.error || (lang === "en" ? "Direct stream unavailable" : "پخش مستقیم در دسترس نیست"), true);
        return;
      }
      setGlobalStream({
        tracks,
        index,
        streamUrl: res.stream_url,
        fallbackUrl: isSafeMediaUrl(res.fallback_url) ? res.fallback_url! : null,
        lang,
      });
    } catch (err) {
      hapticNotify("error");
      onNotify((err as Error).message, true);
    } finally {
      setResolvingId(null);
    }
  }

  if (artists.length === 0) return null;

  const maxCap = packZip ? 15 : 30;
  const selectableSlice = tracks.slice(0, maxCap);
  const allMaxSelected = selectableSlice.length > 0 && selectableSlice.every((tr) => selectedIds.has(tr.id));

  const wrapperClass =
    layout === "grid"
      ? "glass-card rounded-card p-3.5 space-y-2.5"
      : `space-y-2 ${showDivider ? "pt-2 border-t border-subtle" : ""}`;

  const listClass =
    layout === "grid"
      ? "grid grid-cols-2 gap-2"
      : "flex gap-2 overflow-x-auto snap-x snap-mandatory no-scrollbar pb-1";

  return (
    <>
      <div class={wrapperClass}>
        <div class="flex items-center justify-between gap-2">
          <span class="text-meta font-bold flex items-center gap-1.5 text-primary">
            <ListMusic size={14} class="text-accent shrink-0" />
            <span>{sectionTitle || (layout === "grid" ? t("public_playlists_title") : t("artist_archive_title"))}</span>
          </span>
          <span dir="ltr" class="badge-muted badge-pill tabular-nums">
            {artists.length}
          </span>
        </div>

        <div class={listClass}>
          {artists.map((artist) => {
            const label = lang === "en" ? artist.name_en : artist.name_fa;
            const sub = lang === "en" ? artist.subtitle_en : artist.subtitle_fa;
            const customCount = artist.tracks?.length || 0;
            return (
              <button
                key={artist.slug}
                type="button"
                onClick={() => openArtist(artist)}
                class={`${layout === "grid" ? "w-full" : "snap-start shrink-0 w-40"} inset-box p-2.5 flex items-center gap-2.5 text-start transition-transform active:scale-95 min-w-0`}
              >
                <div
                  class="w-10 h-10 rounded-xl flex items-center justify-center shrink-0 text-on-accent overflow-hidden"
                  style={{ backgroundColor: artist.accent || "var(--accent)" }}
                >
                  {isSafeMediaUrl(artist.cover_url) ? (
                    <img src={artist.cover_url!} alt={label} class="w-full h-full object-cover" loading="lazy" />
                  ) : (
                    <Disc3 size={20} />
                  )}
                </div>
                <div class="min-w-0 flex-1">
                  <div class="text-meta font-bold truncate text-primary">{label}</div>
                  <div class="text-badge text-secondary truncate mt-0.5">
                    {customCount > 0 ? `${customCount} ${lang === "en" ? "tracks" : "آهنگ"}` : sub}
                  </div>
                </div>
              </button>
            );
          })}
        </div>
      </div>

      <SheetModal
        open={Boolean(selectedArtist)}
        onClose={() => setSelectedArtist(null)}
        title={selectedArtist ? (lang === "en" ? selectedArtist.name_en : selectedArtist.name_fa) : ""}
        subtitle={
          selectedArtist
            ? (lang === "en" ? selectedArtist.subtitle_en : selectedArtist.subtitle_fa) || undefined
            : undefined
        }
        icon={ListMusic}
        iconColor="indigo"
        size="lg"
      >
        <div class="space-y-3">
          <SegmentedBar
            options={[
              { id: "songs" as const, label: t("artist_tab_songs") },
              { id: "remixes" as const, label: t("artist_tab_remixes") },
            ]}
            value={trackMode}
            onChange={(m) => {
              void switchTrackMode(m);
            }}
            columns={2}
            compact
          />

          {loadingTracks ? (
            <div class="inset-box p-6 flex items-center justify-center gap-2 text-body text-secondary">
              <Loader2 size={16} class="animate-spin text-accent" />
              <span>{lang === "en" ? "Loading tracks..." : "در حال دریافت لیست آهنگ‌ها..."}</span>
            </div>
          ) : tracks.length === 0 ? (
            <div class="inset-box p-6 text-center text-body text-secondary">
              {lang === "en" ? "No tracks available right now." : "فعلاً آهنگی برای این پلی‌لیست یافت نشد."}
            </div>
          ) : (
            <>
              <div class="flex items-center justify-between gap-2 text-meta">
                <span class="font-semibold text-secondary tabular-nums">
                  {selectedIds.size}/{selectableSlice.length}
                </span>
                <div class="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={selectFirstTen}
                    class="badge-muted badge-pill-md font-semibold"
                  >
                    {t("artist_select_first10")}
                  </button>
                  <button
                    type="button"
                    onClick={toggleSelectAll}
                    class="text-accent font-semibold"
                  >
                    {allMaxSelected ? t("deselect_all") : t("select_all")}
                  </button>
                </div>
              </div>

              <div class="max-h-72 overflow-y-auto space-y-1.5 pe-0.5">
                {tracks.map((tr, idx) => {
                  const checked = selectedIds.has(tr.id);
                  const isPlaying = activeTrackId === tr.id;
                  return (
                    <div
                      key={tr.id}
                      dir="ltr"
                      class={`inset-box px-2.5 py-2 flex items-center gap-2.5 text-body ${
                        isPlaying ? "border border-accent" : ""
                      }`}
                    >
                      <button
                        type="button"
                        disabled={resolvingId === tr.id}
                        onClick={() => playTrackAt(idx)}
                        aria-label={lang === "en" ? "Play online" : "پخش آنلاین"}
                        class={`btn-icon shrink-0 ${isPlaying ? "bg-accent-solid text-on-accent" : "badge-accent"}`}
                      >
                        {resolvingId === tr.id ? (
                          <Loader2 size={14} class="animate-spin" />
                        ) : isPlaying ? (
                          <Volume2 size={14} />
                        ) : (
                          <Play size={14} />
                        )}
                      </button>

                      <button
                        type="button"
                        onClick={() => toggleTrack(tr.id)}
                        class="min-w-0 flex-1 text-start"
                      >
                        <div dir="auto" class="font-semibold text-meta truncate text-primary bidi-plain">
                          {cleanMediaTitle(tr.title)}
                        </div>
                        <div class="text-badge text-secondary flex items-center gap-1.5 mt-0.5 min-w-0">
                          <span class="truncate">{tr.artist}</span>
                          {tr.duration_sec && (
                            <span class="tabular-nums shrink-0 opacity-80">{fmtDuration(tr.duration_sec)}</span>
                          )}
                          {tr.is_cached && (
                            <span class="badge-success badge-pill shrink-0">
                              {lang === "en" ? "Cached" : "کش"}
                            </span>
                          )}
                        </div>
                      </button>

                      <button
                        type="button"
                        onClick={() => toggleTrack(tr.id)}
                        aria-label={tr.title}
                        class="shrink-0 flex items-center justify-center p-1"
                      >
                        {checked ? (
                          <CheckSquare size={16} class="text-accent" />
                        ) : (
                          <Square size={16} class="text-secondary opacity-60" />
                        )}
                      </button>
                    </div>
                  );
                })}
              </div>

              <div class="pt-1 border-t border-subtle">
                <IosToggleRow
                  title={t("pack_zip_label")}
                  checked={packZip}
                  onToggle={() => setPackZip((v) => !v)}
                />
              </div>

              <button
                type="button"
                disabled={submitting || selectedIds.size === 0}
                onClick={downloadSelected}
                class="w-full py-3 rounded-card font-semibold text-subhead bg-accent-solid text-on-accent flex items-center justify-center gap-2 transition-transform active:scale-95 disabled:opacity-50"
              >
                {submitting ? <Loader2 size={16} class="animate-spin" /> : <Download size={16} />}
                <span>{t("download_batch_btn", { count: selectedIds.size })}</span>
              </button>
            </>
          )}
        </div>
      </SheetModal>
    </>
  );
}
