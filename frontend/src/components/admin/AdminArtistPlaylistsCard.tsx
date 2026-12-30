import { useEffect, useState } from "preact/hooks";
import { Disc3, ListMusic, Loader2, Pencil, Plus, Trash2 } from "lucide-preact";
import { AccordionGroup } from "../AccordionGroup";
import { FieldLabel } from "../FieldLabel";
import { SheetModal } from "../SheetModal";
import { api } from "../../lib/api";
import { isSafeHttpUrl } from "../../lib/format";
import { hapticImpact, hapticNotify } from "../../lib/telegram";
import type { ArtistPlaylistItem } from "../../types";

interface Props {
  open: boolean;
  onToggle: () => void;
  onNotify: (msg: string, isError?: boolean) => void;
}

const EMPTY_FORM: ArtistPlaylistItem = {
  slug: "",
  name_fa: "",
  name_en: "",
  subtitle_fa: "",
  subtitle_en: "",
  accent: "#6366F1",
  cover_url: "",
  search_query: "",
  source_url: "",
};

function parseTracksText(raw: string): { title: string; url: string }[] {
  const out: { title: string; url: string }[] = [];
  for (const line of raw.split(/\r?\n/)) {
    const clean = line.trim();
    if (!clean) continue;
    if (clean.includes("|")) {
      const [tPart, uPart] = clean.split("|", 2);
      const url = (uPart || "").trim();
      if (isSafeHttpUrl(url)) {
        out.push({ title: (tPart || "").trim() || url, url });
      }
    } else if (isSafeHttpUrl(clean)) {
      out.push({ title: clean.split("/").pop() || clean, url: clean });
    }
  }
  return out;
}

function formatTracksText(tracks?: { title: string; url: string }[]): string {
  if (!tracks || tracks.length === 0) return "";
  return tracks.map((tr) => `${tr.title} | ${tr.url}`).join("\n");
}

export function AdminArtistPlaylistsCard({ open, onToggle, onNotify }: Props) {
  const [items, setItems] = useState<ArtistPlaylistItem[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [modalOpen, setModalOpen] = useState(false);
  const [editingSlug, setEditingSlug] = useState<string | null>(null);
  const [form, setForm] = useState<ArtistPlaylistItem>(EMPTY_FORM);
  const [tracksText, setTracksText] = useState("");

  async function loadArtists() {
    setLoading(true);
    try {
      const res = await api.get<{ ok: boolean; artists: ArtistPlaylistItem[] }>("/api/admin/artist-playlists");
      setItems(res.artists || []);
      setLoaded(true);
    } catch (err) {
      onNotify((err as Error).message, true);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    if (open && !loaded && !loading) {
      void loadArtists();
    }
  }, [open, loaded, loading]);

  function openNewModal() {
    hapticImpact("light");
    setEditingSlug(null);
    setForm({ ...EMPTY_FORM });
    setTracksText("");
    setModalOpen(true);
  }

  function openEditModal(item: ArtistPlaylistItem) {
    hapticImpact("light");
    setEditingSlug(item.slug);
    setForm({
      slug: item.slug,
      name_fa: item.name_fa || "",
      name_en: item.name_en || "",
      subtitle_fa: item.subtitle_fa || "",
      subtitle_en: item.subtitle_en || "",
      accent: item.accent || "#6366F1",
      cover_url: item.cover_url || "",
      search_query: item.search_query || "",
      source_url: item.source_url || "",
    });
    setTracksText(formatTracksText(item.tracks));
    setModalOpen(true);
  }

  async function saveArtist() {
    if (!form.name_fa.trim()) {
      onNotify("نام فارسی هنرمند یا پلی‌لیست الزامی است", true);
      return;
    }
    setSaving(true);
    hapticImpact("medium");
    try {
      await api.post("/api/admin/artist-playlists", {
        ...form,
        slug: editingSlug || form.slug.trim() || undefined,
        tracks: parseTracksText(tracksText),
      });
      hapticNotify("success");
      onNotify("پلی‌لیست منتخب ذخیره شد");
      setModalOpen(false);
      await loadArtists();
    } catch (err) {
      hapticNotify("error");
      onNotify((err as Error).message, true);
    } finally {
      setSaving(false);
    }
  }

  async function removeArtist(slug: string) {
    setSaving(true);
    hapticImpact("light");
    try {
      await api.del(`/api/admin/artist-playlists/${encodeURIComponent(slug)}`);
      hapticNotify("success");
      onNotify("پلی‌لیست حذف شد");
      await loadArtists();
    } catch (err) {
      hapticNotify("error");
      onNotify((err as Error).message, true);
    } finally {
      setSaving(false);
    }
  }

  return (
    <>
      <AccordionGroup
        title="آرشیو خواننده‌ها و پلی‌لیست‌های منتخب"
        subtitle="مدیریت لینک مرجع Spotify، Apple، YouTube و RadioJavan"
        badge={loaded ? `${items.length} مورد` : undefined}
        badgeTone={loaded && items.length > 0 ? "accent" : "muted"}
        color="indigo"
        icon={ListMusic}
        open={open}
        onToggle={onToggle}
      >
        <div class="space-y-2.5 text-body">
          <div class="flex items-center justify-between gap-2">
            <span class="field-hint">
              در صورت وارد نکردن لینک مرجع، لیست آثار از طریق عبارت جستجو به‌صورت زنده دریافت می‌شود
            </span>
            <button
              type="button"
              onClick={openNewModal}
              class="btn-teal-action btn-sm btn-pill shrink-0 inline-flex items-center gap-1"
            >
              <Plus size={14} />
              <span>افزودن</span>
            </button>
          </div>

          {loading ? (
            <div class="inset-box p-4 flex items-center justify-center gap-2 text-meta text-secondary">
              <Loader2 size={14} class="animate-spin text-accent" />
              <span>در حال بارگذاری...</span>
            </div>
          ) : items.length === 0 ? (
            <div class="inset-box p-4 text-center text-meta text-secondary">
              پلی‌لیست منتخبی ثبت نشده است
            </div>
          ) : (
            <div class="space-y-1.5">
              {items.map((item) => (
                <div key={item.slug} class="inset-box px-3 py-2.5 flex items-center gap-2.5">
                  <div
                    class="w-9 h-9 rounded-xl flex items-center justify-center shrink-0 text-on-accent overflow-hidden"
                    style={{ backgroundColor: item.accent || "var(--accent)" }}
                  >
                    {isSafeHttpUrl(item.cover_url) ? (
                      <img src={item.cover_url!} alt={item.name_fa} class="w-full h-full object-cover" loading="lazy" />
                    ) : (
                      <Disc3 size={16} />
                    )}
                  </div>
                  <div class="min-w-0 flex-1">
                    <div class="font-bold text-meta truncate text-primary">{item.name_fa}</div>
                    <div dir="ltr" class="text-badge text-secondary truncate text-start">
                      {item.source_url || item.search_query || item.slug}
                    </div>
                  </div>
                  <div class="flex items-center gap-1.5 shrink-0">
                    <button
                      type="button"
                      onClick={() => openEditModal(item)}
                      aria-label="ویرایش"
                      class="btn-icon-sm badge-info"
                    >
                      <Pencil size={12} />
                    </button>
                    <button
                      type="button"
                      disabled={saving}
                      onClick={() => removeArtist(item.slug)}
                      aria-label="حذف"
                      class="btn-icon-sm badge-danger"
                    >
                      <Trash2 size={12} />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </AccordionGroup>

      <SheetModal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        title={editingSlug ? "ویرایش پلی‌لیست منتخب" : "افزودن پلی‌لیست منتخب"}
        icon={ListMusic}
        iconColor="indigo"
        busy={saving}
      >
        <div class="space-y-3">
          <div class="grid grid-cols-2 gap-2">
            <div class="space-y-1">
              <FieldLabel label="نام فارسی" inline />
              <input
                type="text"
                value={form.name_fa}
                onInput={(e) => setForm({ ...form, name_fa: (e.target as HTMLInputElement).value })}
                placeholder="داریوش اقبالی"
                class="input-base text-body"
              />
            </div>
            <div class="space-y-1">
              <FieldLabel label="نام انگلیسی" optional optionalText="اختیاری" />
              <input
                type="text"
                dir="ltr"
                value={form.name_en}
                onInput={(e) => setForm({ ...form, name_en: (e.target as HTMLInputElement).value })}
                placeholder="Dariush"
                class="input-base text-body text-start"
              />
            </div>
          </div>

          <div class="grid grid-cols-2 gap-2">
            <div class="space-y-1">
              <FieldLabel label="زیرعنوان فارسی" optional optionalText="اختیاری" />
              <input
                type="text"
                value={form.subtitle_fa || ""}
                onInput={(e) => setForm({ ...form, subtitle_fa: (e.target as HTMLInputElement).value })}
                placeholder="گلچین آثار ماندگار"
                class="input-base text-body"
              />
            </div>
            <div class="space-y-1">
              <FieldLabel label="شناسه (slug)" optional optionalText="اختیاری" />
              <input
                type="text"
                dir="ltr"
                disabled={Boolean(editingSlug)}
                value={form.slug}
                onInput={(e) => setForm({ ...form, slug: (e.target as HTMLInputElement).value })}
                placeholder="dariush"
                class="input-base text-body font-mono text-start disabled:opacity-60"
              />
            </div>
          </div>

          <div class="space-y-1">
            <FieldLabel label="لینک پلی‌لیست مرجع (Spotify / Apple / YouTube / RadioJavan)" optional optionalText="اختیاری" />
            <input
              type="url"
              dir="ltr"
              value={form.source_url || ""}
              onInput={(e) => setForm({ ...form, source_url: (e.target as HTMLInputElement).value })}
              placeholder="https://open.spotify.com/playlist/..."
              class="input-base text-body text-start"
            />
          </div>

          <div class="space-y-1">
            <FieldLabel label="عبارت جستجوی جایگزین" optional optionalText="اختیاری" />
            <input
              type="text"
              dir="ltr"
              value={form.search_query || ""}
              onInput={(e) => setForm({ ...form, search_query: (e.target as HTMLInputElement).value })}
              placeholder="Dariush Eghbali best songs"
              class="input-base text-body text-start"
            />
          </div>

          <div class="grid grid-cols-2 gap-2 items-end">
            <div class="space-y-1">
              <FieldLabel label="لینک تصویر کاور" optional optionalText="اختیاری" />
              <input
                type="url"
                dir="ltr"
                value={form.cover_url || ""}
                onInput={(e) => setForm({ ...form, cover_url: (e.target as HTMLInputElement).value })}
                placeholder="https://..."
                class="input-base text-body text-start"
              />
            </div>
            <div class="space-y-1">
              <FieldLabel label="رنگ کارت" inline />
              <div class="inset-box px-2.5 py-1.5 flex items-center gap-2">
                <input
                  type="color"
                  value={form.accent || "#6366F1"}
                  onInput={(e) => setForm({ ...form, accent: (e.target as HTMLInputElement).value })}
                  class="w-7 h-7 rounded-md border-0 bg-transparent cursor-pointer shrink-0"
                />
                <span dir="ltr" class="text-meta font-mono text-secondary">{form.accent || "#6366F1"}</span>
              </div>
            </div>
          </div>

          <div class="space-y-1">
            <FieldLabel label="آهنگ‌های دلخواه (هر خط: عنوان | لینک)" optional optionalText="اختیاری" />
            <textarea
              dir="ltr"
              rows={4}
              value={tracksText}
              onInput={(e) => setTracksText((e.target as HTMLTextAreaElement).value)}
              placeholder={"Dariush - Shaghayegh | https://www.radiojavan.com/mp3s/mp3/...\nhttps://open.spotify.com/track/..."}
              class="input-base text-meta font-mono text-start"
            />
          </div>

          <button
            type="button"
            disabled={saving || !form.name_fa.trim()}
            onClick={saveArtist}
            class="btn-teal-action btn-md btn-pill w-full inline-flex items-center justify-center gap-1.5"
          >
            {saving ? <Loader2 size={14} class="animate-spin" /> : <Plus size={14} />}
            <span>{editingSlug ? "ذخیره تغییرات" : "ثبت پلی‌لیست"}</span>
          </button>
        </div>
      </SheetModal>
    </>
  );
}
