import { useEffect, useState } from "preact/hooks";
import { Clapperboard, Film, Info, Loader2 } from "lucide-preact";
import { SheetModal } from "../SheetModal";
import { api } from "../../lib/api";
import { triggerBlobDownload } from "../../lib/download";
import { fmtBytes, fmtDuration } from "../../lib/format";
import type { Lang } from "../../lib/i18n";
import type { DownloadJobItem } from "../../types";

interface ArchiveEntry {
  name: string;
  size_bytes: number;
}

interface MediaInfoPayload {
  is_archive?: boolean;
  format_name?: string;
  duration_sec?: number | null;
  size_bytes?: number;
  bitrate_kbps?: number | null;
  archive_entries_count?: number;
  archive_uncompressed_bytes?: number;
  archive_entries?: ArchiveEntry[];
  cover?: { width: number; height: number } | null;
  video?: { codec: string; width: number; height: number; fps: number | null } | null;
  audio?: { codec: string; sample_rate: number; channels: number } | null;
}

interface Props {
  job: DownloadJobItem | null;
  lang: Lang;
  onClose: () => void;
  onNotify: (msg: string, isErr?: boolean) => void;
}

export function LibraryMediaToolsModal({ job, lang, onClose, onNotify }: Props) {
  const [loadingInfo, setLoadingInfo] = useState(false);
  const [info, setInfo] = useState<MediaInfoPayload | null>(null);
  const [infoErr, setInfoErr] = useState("");
  const [busyTeaser, setBusyTeaser] = useState<"mp4" | "gif" | null>(null);

  useEffect(() => {
    if (!job) {
      setInfo(null);
      setInfoErr("");
      setLoadingInfo(false);
      return;
    }
    let cancelled = false;
    setLoadingInfo(true);
    setInfo(null);
    setInfoErr("");
    api
      .post<{ ok: boolean; mediainfo: MediaInfoPayload }>("/api/user/tools/mediainfo", { job_uid: job.job_uid })
      .then((res) => {
        if (!cancelled) setInfo(res.mediainfo);
      })
      .catch((err) => {
        if (!cancelled) {
          setInfoErr(
            (err as Error).message ||
              (lang === "en" ? "Failed to read media info" : "خطا در خواندن اطلاعات فایل"),
          );
        }
      })
      .finally(() => {
        if (!cancelled) setLoadingInfo(false);
      });
    return () => {
      cancelled = true;
    };
  }, [job?.job_uid, lang]);

  async function downloadTeaser(asGif: boolean) {
    if (!job || busyTeaser) return;
    setBusyTeaser(asGif ? "gif" : "mp4");
    try {
      const blob = await api.postBlob("/api/user/tools/teaser", {
        job_uid: job.job_uid,
        as_gif: asGif,
        duration_sec: 10,
      });
      triggerBlobDownload(blob, `teaser_${job.job_uid}.${asGif ? "gif" : "mp4"}`);
      onNotify(lang === "en" ? "Teaser downloaded" : "تیزر ۱۰ ثانیه‌ای دانلود شد");
    } catch (err) {
      onNotify((err as Error).message, true);
    } finally {
      setBusyTeaser(null);
    }
  }

  const isZipJob = Boolean(job && ((job.target_format || "").toLowerCase() === "zip" || info?.is_archive));
  const isVideoJob = Boolean(job && job.media_type === "video" && !isZipJob);
  const modalTitle = isZipJob
    ? lang === "en"
      ? "ZIP archive details"
      : "جزئیات بسته ZIP"
    : isVideoJob
      ? lang === "en"
        ? "Video specs and teaser"
        : "جزئیات و تیزر ویدیو"
      : job?.media_type === "audio" || job?.media_type === "voice"
        ? lang === "en"
          ? "Audio file specs"
          : "مشخصات فایل صوتی"
        : lang === "en"
          ? "File details"
          : "مشخصات فایل";
  const sectionLabel = isZipJob
    ? lang === "en"
      ? "Archive contents"
      : "مشخصات بسته"
    : lang === "en"
      ? "Technical specs"
      : "مشخصات فنی فایل";

  return (
    <SheetModal
      open={Boolean(job)}
      title={modalTitle}
      onClose={onClose}
    >
      {job && (
        <div class="space-y-3 text-body">
          <div class="inset-box p-3 space-y-2">
            <div class="flex items-center gap-1.5 font-semibold text-meta text-accent">
              <Info size={14} />
              <span>{sectionLabel}</span>
            </div>
            {loadingInfo ? (
              <div class="flex items-center gap-2 text-meta text-secondary py-2">
                <Loader2 size={14} class="animate-spin" />
                <span>{lang === "en" ? "Probing file" : "در حال بررسی فایل"}</span>
              </div>
            ) : infoErr ? (
              <div class="text-meta text-status-danger">{infoErr}</div>
            ) : info ? (
              info.is_archive ? (
                <div class="space-y-2 text-meta">
                  <div class="grid grid-cols-2 gap-1.5">
                    <div class="text-secondary">{lang === "en" ? "Format" : "فرمت"}: <strong class="text-primary"><bdi dir="ltr">{(info.format_name || "zip").toUpperCase()}</bdi></strong></div>
                    <div class="text-secondary">{lang === "en" ? "Archive size" : "حجم بسته"}: <strong class="text-primary tabular-nums"><bdi dir="ltr">{fmtBytes(info.size_bytes || 0)}</bdi></strong></div>
                    <div class="text-secondary">{lang === "en" ? "Files" : "تعداد فایل"}: <strong class="text-primary tabular-nums">{info.archive_entries_count ?? 0}</strong></div>
                    <div class="text-secondary">{lang === "en" ? "Uncompressed" : "حجم بازشده"}: <strong class="text-primary tabular-nums"><bdi dir="ltr">{fmtBytes(info.archive_uncompressed_bytes || 0)}</bdi></strong></div>
                  </div>
                  {info.archive_entries && info.archive_entries.length > 0 && (
                    <div class="border-t border-subtle pt-2 space-y-1 max-h-40 overflow-y-auto">
                      {info.archive_entries.map((entry, idx) => (
                        <div key={`${entry.name}-${idx}`} dir="ltr" class="flex items-center justify-between gap-2 text-badge">
                          <span class="truncate text-primary">{entry.name}</span>
                          <span class="text-secondary tabular-nums shrink-0">{fmtBytes(entry.size_bytes)}</span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              ) : (
                <div class="grid grid-cols-2 gap-1.5 text-meta">
                  <div class="text-secondary">{lang === "en" ? "Size" : "حجم"}: <strong class="text-primary tabular-nums"><bdi dir="ltr">{fmtBytes(info.size_bytes || 0)}</bdi></strong></div>
                  <div class="text-secondary">{lang === "en" ? "Duration" : "مدت"}: <strong class="text-primary tabular-nums"><bdi dir="ltr">{fmtDuration(info.duration_sec || 0) || "—"}</bdi></strong></div>
                  <div class="text-secondary">{lang === "en" ? "Bitrate" : "بیت‌ریت"}: <strong class="text-primary tabular-nums"><bdi dir="ltr">{info.bitrate_kbps ? `${info.bitrate_kbps} kbps` : "—"}</bdi></strong></div>
                  <div class="text-secondary">{lang === "en" ? "Container" : "فرمت"}: <strong class="text-primary"><bdi dir="ltr">{info.format_name || "—"}</bdi></strong></div>
                  {info.cover && !info.video && info.cover.width > 0 && (
                    <div class="text-secondary">{lang === "en" ? "Cover" : "کاور"}: <strong class="text-primary tabular-nums"><bdi dir="ltr">{info.cover.width}×{info.cover.height}</bdi></strong></div>
                  )}
                  {info.video && (
                    <>
                      <div class="text-secondary">{lang === "en" ? "Resolution" : "رزولوشن"}: <strong class="text-primary tabular-nums"><bdi dir="ltr">{info.video.width}×{info.video.height}</bdi></strong></div>
                      <div class="text-secondary">{lang === "en" ? "Video" : "ویدیو"}: <strong class="text-primary"><bdi dir="ltr">{info.video.codec}{info.video.fps ? ` (${info.video.fps} fps)` : ""}</bdi></strong></div>
                    </>
                  )}
                  {info.audio && (
                    <div class="col-span-2 text-secondary">
                      {lang === "en" ? "Audio" : "صوت"}: <strong class="text-primary"><bdi dir="ltr">{info.audio.codec} · {info.audio.sample_rate} Hz · {info.audio.channels}ch</bdi></strong>
                    </div>
                  )}
                </div>
              )
            ) : null}
          </div>

          {isVideoJob && (
            <div class="space-y-2">
              <div class="text-meta font-bold text-secondary">
                {lang === "en" ? "Generate 10s Preview" : "ساخت تیزر ۱۰ ثانیه‌ای"}
              </div>
              <div class="grid grid-cols-2 gap-2">
                <button
                  type="button"
                  disabled={Boolean(busyTeaser)}
                  onClick={() => downloadTeaser(false)}
                  class="btn-accent btn-md flex items-center justify-center gap-1.5"
                >
                  {busyTeaser === "mp4" ? <Loader2 size={14} class="animate-spin" /> : <Film size={14} />}
                  <span>{lang === "en" ? "Teaser MP4" : "تیزر MP4"}</span>
                </button>
                <button
                  type="button"
                  disabled={Boolean(busyTeaser)}
                  onClick={() => downloadTeaser(true)}
                  class="badge-info rounded-control py-2 px-3 text-meta font-bold flex items-center justify-center gap-1.5"
                >
                  {busyTeaser === "gif" ? <Loader2 size={14} class="animate-spin" /> : <Clapperboard size={14} />}
                  <span>{lang === "en" ? "Preview GIF" : "گیف پیش‌نمایش"}</span>
                </button>
              </div>
            </div>
          )}
        </div>
      )}
    </SheetModal>
  );
}
