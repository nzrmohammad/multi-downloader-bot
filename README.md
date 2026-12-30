<p align="center">
  <img src="docs/assets/banner.png" alt="Vexla — Modular Subscription Multi-Downloader Bot & Mini App" width="100%">
</p>

# 🚀 Vexla — Modular Subscription Multi-Downloader Bot & Mini App

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.12%2B-blue.svg?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.12+" />
  <img src="https://img.shields.io/badge/Framework-aiogram%203.34%2B-2C8EBB.svg?style=for-the-badge&logo=telegram" alt="aiogram 3.34+" />
  <img src="https://img.shields.io/badge/Frontend-Preact%20%2B%20Vite%20%2B%20Tailwind-6366F1.svg?style=for-the-badge&logo=preact&logoColor=white" alt="Preact + Vite" />
  <img src="https://img.shields.io/badge/Database-PostgreSQL%2016%20%7C%20Redis%207-blueviolet.svg?style=for-the-badge&logo=postgresql" alt="PostgreSQL & Redis" />
  <img src="https://img.shields.io/badge/Queue-ARQ%20%2B%20FFmpeg%20Async-success.svg?style=for-the-badge" alt="ARQ & FFmpeg" />
  <img src="https://img.shields.io/badge/Plugins-31%20Built--In%20Providers-E1306C.svg?style=for-the-badge" alt="31 Built-In Providers" />
</p>

<p align="center">
  <b>Production-Grade, Plugin-First Subscription Multi-Downloader Telegram Bot, Distributed ARQ Media Worker Pool, Social-to-Channel Auto-Publisher, Access Governance, and iOS Liquid Glass Telegram Mini App.</b>
</p>

---

## 📖 Table of Contents
- [⚡ Key Highlights](#-key-highlights)
- [🌐 Supported Platforms (31 Built-In Plugins)](#-supported-platforms-31-built-in-plugins)
- [✨ Core Capabilities](#-core-capabilities)
- [🏛 System Architecture](#-system-architecture)
- [🔌 Adding a New Downloader Plugin (DRY)](#-adding-a-new-downloader-plugin-dry)
- [🚀 Production Deployment & Multi-Docker Guide](#-production-deployment--multi-docker-guide)
- [🔓 Removing the 50 MB Bot Limit (Local Bot API & Safety)](#-removing-the-50-mb-bot-limit-local-bot-api--safety)
- [🛡 Anti-Ban, Gluetun, WARP, Opera Proxy & Psiphon Isolation](#-anti-ban-gluetun-warp-opera-proxy--psiphon-isolation)
- [🧰 Docker Operations, Logs & Cheat Sheet](#-docker-operations-logs--cheat-sheet)
- [🔄 Updating, Backup & Restore Guide](#-updating-backup--restore-guide)
- [⏰ Background Schedulers](#-background-schedulers)
- [🧪 Testing, Design Token Guards & Quality Assurance](#-testing-design-token-guards--quality-assurance)

---

## ⚡ Key Highlights

- **🔌 Plugin-First Auto-Discovery Registry**: Every downloader inherits from `BaseDownloader` inside `bot/downloaders/providers/` and shares unified pipelines (`run_ytdlp_pipeline` & SSRF-safe HTTP validation). Dropping in a new provider automatically exposes it in Telegram routing, the Mini App, and Admin plugin controls.
- **📱 iOS Liquid Glass Mini App (`Preact + TypeScript + Vite + Tailwind`)**:
  - Strict `tokens.css` Single Source of Truth (Dark/Light themes, Remnabot-calibrated radii for Glass & Classic modes, authentic iOS 17 toggle switches, 5 accent color swatches, bilingual FA/EN UI with Vazirmatn typography, Jalali/Gregorian dates, and route-level lazy loading).
  - Unified custom bottom-sheet pickers (`OptionPickerModal` & `PickerField`, zero native `<select>` dialogs), GPU-smooth enter/exit modal animations (zero full-tree `filter: blur` repaints, low-perf/mobile WebView optimized), live Iranian Shetab bank BIN detection (`bankBins.ts`, guarded in CI against `bot/services/bank_bins.py`), and instant optimistic provider toggles.
  - Real-time Server-Sent Events (`SSE`) progress streaming, **Creative Studio**, **Music / Podcast / Academic Paper Search**, **Library & Community Mixes**, and an **Admin Command Center** (separate General / Access Control / Default Limits sections, sponsor channel modals, and Remnabot-style User Detail sheets).
- **📡 Social-to-Channel Auto-Publisher & Monitoring**:
  - Monitor **Instagram Profiles** (`instagram.com/username/` or `ig:@username`), **X/Twitter Profiles**, **RSS/Atom Feeds**, and video channels with **per-username customization** (Posts/Reels, Stories, Live broadcast alerts, Bio changes, Notify-Only vs Auto-Download, and custom alert headers).
  - Built-in **Admin Moderation Queue** (`✅ Approve` / `❌ Reject`), **AI Auto-Translation**, **Scheduled Daily Digests**, **1-Click Channel Bundles**, and **n8n/Zapier Webhooks**.
- **🔐 Security, Access Governance & Operational Hardening**:
  - **Salted `v2:` PBKDF2-HMAC-SHA256 Encryption** (200k iterations, legacy fallback in `decrypt_secret`) for IG cookies & MTProto sessions, strict `presets_json` allowlist, upload path confinement, and `urlsplit`-validated CORS.
  - **Web & Webhook Safety**: `is_banned` & `token_version` guard on both `/api/user/*` and `/api/admin/*`, global non-dict JSON rejection (`400`), fail-closed `/metrics` when token is unset, future `auth_date` rejection, dedicated `processed_bank_sms` table (permanent SHA-256 deduplication), `UNIQUE` constraints on `CryptoInvoice.tx_hash`, `TopupRequest.tracking_code` and `WalletLedger(kind, reference)` for Stars/birthday idempotency, atomic gift/paylink/birthday/refund transactions, `POST /api/admin/backup/download` (password never sent in URL), CSV formula-injection protection, and disk-cached chunked HTTP `206` Range streaming.
  - **Strict Proxy-Only Law (No Direct VPS IP Egress)**: All media downloads, stream resolvers, search (`music`/`podcast`/`docs`/`stock`), watchers, article/lyrics fetchers, and Canary probes fail closed (`NoHealthyProxyError` / HTTP `503`) if no healthy proxy exists in the pool — never leaking your host VPS IP.
  - **Maintenance Mode + Notify-Me** (custom message, ETA, and automatic resume notifications when lifted), **Graceful Drain Mode**, **Invite-Only + Waitlist** (`INV-XXXXXX` codes & user invite quotas), **Emergency VIP-Only Gate**, and **Per-User Anti-Spam Cooldown**.
- **🛡 Anti-Ban, Deduplication & Operational Resilience**:
  - **Modern `yt-dlp` Extraction Stack**: Bundles `yt-dlp[default,curl-cffi,deno]` (`yt-dlp-ejs`, `deno`, `brotli`, `pycryptodomex`, `websockets`) + `bgutil-ytdlp-pot-provider` (`--profile pot`), `H.264/avc1` Telegram-native format preference, concurrent HLS/DASH fragments (`concurrent_fragment_downloads`), anti-throttle reconnect (`throttledratelimit`), persistent `ytdlp_cache` volume, and live Admin runtime version diagnostics (`yt-dlp`, `ejs`, `deno`, `curl_cffi`, `ffmpeg`, `pot`).
  - **Multi-Engine Fallback + Dedicated `proxy_nodes` SQL Pool** (11 isolated VPN/proxy sidecars including **WARP**, **Gluetun**, **Opera Proxy**, **Psiphon**, **Hide.me**, **Windscribe**, **NordVPN**, **Lantern**, **Geph5**, plus optional **`bgutil-pot`**) with per-row `with_for_update()` locking, live speedtests, latency timeline charts, **per-service Canary proxy matrix testing** (`POST /api/admin/health/canary/{platform_id}/proxies`), **Spotify/Apple Music → SoundCloud (`scsearch1:`) audio fallback**, **2-Level Cache & SHA-256 Deduplication**, and encrypted full-DB JSON/ZIP backups.

---

## 🌐 Supported Platforms (31 Built-In Plugins)

| Category | Platforms | Capabilities |
| :--- | :--- | :--- |
| **Social & Short Video** | **Instagram** (Posts, Reels, Stories, Profiles & Live), **TikTok**, **Threads**, **Twitter / X**, **Facebook**, **Pinterest**, **Reddit**, **Social Video Extra** (`Kick`, `Rumble`, `Odysee`, `BitChute`, `Bandcamp`, `Mixcloud`, `Audiomack`, `VK`, `Rutube`, `OK.ru`, `Imgur`, `Giphy`, `Tenor`, `Streamable`, `Bluesky`, `Tumblr`, `LinkedIn`, `Namasha`, `Tamasha`) | Multi-slide Carousels, GIFs, PDF export, Encrypted IG Session Pool, Profile/Live Watcher |
| **Video Streaming** | **YouTube**, **Aparat**, **Twitch** | Up to 4K, Shorts, Live VODs, Audio extract, Trimming, Smart Compression |
| **Music & Audio Spaces** | **Spotify**, **Apple Music**, **SoundCloud**, **YouTube Music**, **RadioJavan**, **Podcasts (RSS / Apple)**, **Clubhouse** | Tracklist selection, Cover & ID3 tags, FLAC/MP3 320k/M4A, Clubhouse room/replay audio, Global Search |
| **Stock, Creative & Design** | **Free Stock** (`Pexels`, `Unsplash`, `Pixabay`, `Coverr`, `Mixkit`, `Wikimedia`, `NASA`), **Creative Assets** (`Freesound`, `Jamendo`, `Iconify`, `SVG Repo`, `LottieFiles`), **Design & Cloud** (`Dribbble`, `Behance`, `ArtStation`, `DeviantArt`, `Google Drive`, `Dropbox`, `GitHub Gist`, `Pastebin`), **Fonts & Open Edu** (`Google Fonts`, `Project Gutenberg`, `MIT OCW`, `PeerTube`) | Official API-backed Live Stock Search (`/stock`, inline `@bot stock`, Mini App panel), royalty-free photos/videos/audio/SVGs, open fonts & ebooks |
| **Academy, Open Archives & Apps** | **Academy/Edu** (`Vimeo`, `TED`, `Coursera`, `Udemy`, `KhanAcademy`, `Dailymotion`, `Bilibili`), **Documents** (`arXiv`, `PDF`, `EPUB`, `DOCX`, `PPTX`, `XLSX`), **Open Science & Books** (`DOI`, `Semantic Scholar`, `PubMed/PMC`, `OpenLibrary`, `Zenodo`), **Open Archives** (`GitHub Releases`, `Archive.org`, `SlideShare`, `RSS`), **F-Droid** (open-source APKs) | Educational video streams, direct arXiv/Open-Access PDFs, SSRF-safe document/APK fetching, open-source releases |
| **Telegram & Direct / P2P** | **Telegram** (Public & Restricted), **Direct File** (HTTP/HTTPS), **Torrent / Magnet**, **18+ Gate (`adult_18`)** | MTProto Userbot Pool, Local Bot API up to 2 GB, configurable auto-delete privacy timer (`adult_18`) |

---

## ✨ Core Capabilities

- **🎬 Async FFmpeg Media Toolbox, Creative Studio & Web Utilities**:
  - **Quality selection (`360p`–`4K`, `Best Audio`, `FLAC`) & YouTube Smart Controls**: Bidirectional conversion (`MP4` with **H.264/avc1 priority** for seamless Telegram/iOS playback, `MP3 320k`, `M4A`, `FLAC`, Telegram `.ogg` Voice Note, `1:1` Video Note, VP9 `.webm` Video Sticker, animated GIF, Thumbnail, Carousel-to-PDF), clickable **Video Chapters** (auto-fills trim range), and optional **SponsorBlock** removal (`sponsor`, `intro`, `outro`, `selfpromo`, `interaction`).
  - Time-range **Trimming**, target-MB **Smart Compression**, Creator Watermarking (`/watermark`), **Voice/Audio FX**, **Karaoke Vocal Removal**, **Video-to-GIF**, **Auto Telegram Sticker Pack Creator**, and **Image Tools**.
  - **Live Free Stock Search**: `/stock`, inline `@bot stock <query>`, and the Mini App Stock panel powered by official `Pexels`, `Unsplash`, `Pixabay`, and `Freesound` API keys configured in Admin Settings.
  - **Reader-Mode Article → PDF, MediaInfo (`ffprobe`) & 10s Preview Teaser (`MP4`/`GIF`)**: Built directly into the Mini App Home & Library tools (`POST /api/user/studio/article-pdf`, `/api/user/tools/mediainfo`, `/api/user/tools/teaser`). *Note: For proper Persian/Arabic RTL glyph shaping inside generated PDFs, optionally install `arabic-reshaper` and `python-bidi`.*
  - **PWA Share Target & Chrome/Edge MV3 Extension (`browser_extension/`)**: Share links straight from mobile OS share sheets (`/?share_url=...`) or send the active browser tab with one click (enforces `https:` or `localhost` origin and `http(s)` tabs only, auto-switches EN/FA).
- **🧠 Pro AI Suite**:
  - **`/shazam`**: Recognize tracks from voice notes, audio, or clips with 1-tap search/download.
  - **`/transcript` & `/summary`**: Speech-to-text, `.srt` subtitle export, and AI summaries + post translation via Whisper/LLM-compatible APIs.
- **🤖 Channel Bridge & Managed Group Rules**:
  - **Channel Auto-Forward & Re-Brand Bridge**: Mirror posts between channels with persistent delayed publishing (`ScheduledPost`), link stripping, and custom captions.
  - **Per-Group Policies (`/group_config`)**: Enforce allowed platforms, max file MB, VIP-only gate, admin tags, and optional UX flags (`autodelete=on`, `credit=on`, `dedup_reply=on` to remove raw link messages, credit the sender, or reply to earlier duplicate messages in the same group).
- **Cloud Upload, Archive Tools & Delivery Polish**:
  - **Rclone Cloud Fallback**: Configure `RCLONE_REMOTE` (and optional `RCLONE_CONFIG_PATH` / `RCLONE_MAX_FILE_MB`) to automatically upload oversized non-adult files to Google Drive, S3, OneDrive, or any Rclone remote.
  - **Safe Archive Extraction & Filename Affixes**: `bot/services/archive_service.py` provides traversal/symlink/zip-bomb-guarded `.zip`/`.tar*` extraction plus per-user `filename_prefix` / `filename_suffix` renaming before delivery.
  - **Global `FLOOD_WAIT` Auto-Retry**: `FloodWaitRetryMiddleware` retries all Telegram Bot API calls cleanly on HTTP `420` responses.
  - **Customizable Inline Action Buttons & Auto-Delete**: Per-user toggles in Settings -> Downloads (`btn_source_url`, `btn_quick_mp3`, `btn_file_info`, `auto_delete_sec`).
  - **Optional `aria2c` Acceleration, Torrent Selection & Playwright Fallback**: Set `ARIA2C_ENABLED=true` (`ARIA2C_MAX_CONNS=8`) for multi-connection direct downloads, pass `selected_files` / `seed_ratio` on magnet downloads, or enable `PLAYWRIGHT_FALLBACK_ENABLED=true` (when Playwright is installed) for JS-only media players.
  - **MTProto Userbot Proxy**: `python scripts/gen_userbot_session.py --proxy socks5://host:port` supports SOCKS5/SOCKS4/HTTP when generating sessions from restricted networks.
  - **GHCR Prebuilt Docker Image**: `.github/workflows/docker-publish.yml` publishes `ghcr.io/<owner>/<repo>:latest` for fast `docker compose pull` updates.
- **💳 Monetization, Verification & Growth**:
  - **Phone Verification Gate**, **Card-to-Card + Bank SMS Auto-Approval**, **Telegram Stars (`XTR`)**, and **On-Chain Crypto (`TON` / `TRX`)**.
  - **Add-on Packs**, **Team/Family Seats**, **Lucky Wheel**, **Daily Streaks**, **Loyalty XP & Achievements**, **Gift Drops**, **Pay-for-Me Links**, **Sponsor Channels**, **Community Mixes**, and **Reseller API** (`/api/v1/reseller/*`).
- **📊 Dual-Sided Analytics & Queue Operations**:
  - **User Reports**: Personal 30-day sparkline, Wrapped card PNG, CSV history export, and Watchers.
  - **Admin Ops**: **Smart Dual Queue (`QUEUE_DOWNLOAD_LIMIT=4` / `QUEUE_UPLOAD_LIMIT=2`) & ARQ Queue Inspector** (live active/failed jobs with Retry, Cancel, and **Force Start** bypass at `POST /api/admin/ops/jobs/{job_uid}/force-start`), **Proxy & Server Speedtest Chart**, **Canary Health**, Detailed CSV/Nightly Telemetry Reports, and Audit Logs.

---

## 🏛 System Architecture

```text
Multi_Downloader/
├── alembic/                      # Async PostgreSQL/SQLite migrations (single squashed 0001_initial_schema)
├── browser_extension/            # Chrome/Edge Manifest V3 quick-send extension (bilingual EN/FA)
├── bot/
│   ├── main.py                   # aiogram Bot + aiohttp Mini App + Background Schedulers
│   ├── worker.py                 # ARQ Media Worker Pool + Stale temp cleanup cron
│   ├── config.py                 # Pydantic v2 settings (.env)
│   ├── db/
│   │   ├── models.py             # SQLAlchemy 2.x ORM models
│   │   └── repositories/         # Isolated DB access layer
│   ├── middlewares/              # Update-unwrapping RateLimit, BanCheck & AccessGate (Maintenance/Invite-Only)
│   ├── downloaders/
│   │   ├── base.py               # BaseDownloader ABC + ProviderCapabilities
│   │   ├── registry.py           # Auto-discovery plugin registry
│   │   ├── ytdlp_helper.py       # Unified DRY run_ytdlp_pipeline() + EJS/deno/PO Token/curl-cffi/H.264 + SoundCloud audio fallback
│   │   ├── media_pipeline.py     # Async FFmpeg media & PDF pipeline
│   │   ├── session_pool.py       # Encrypted IG Session & Proxy Pool
│   │   ├── userbot_pool.py       # Encrypted MTProto Userbot Pool
│   │   └── providers/            # 31 modular platform plugins
│   ├── handlers/                 # Bot routers (start, downloader, wallet, plans, ai_tools, payment_stars, referral, channel_bridge, admin)
│   ├── services/                 # Quotas, billing, crypto, Shazam, Whisper, Creative Studio, Social/IG Monitor, Access Policy, Bridge, Groups, Backups, Reports
│   └── web/                      # aiohttp API (User, Admin, Public Mix, Reseller X-API-Key, SSE, Bank SMS, JSON error middleware)
├── deploy/nginx.conf             # Production Nginx SSL + Webhook + SSE config
├── docker/opera-proxy/           # Native Go multi-stage build for Opera Proxy
├── docker/psiphon/               # Native Alpine multi-stage build for Psiphon ConsoleClient
├── docs/assets/banner.png        # Project hero banner
├── frontend/                     # Preact + TypeScript + Vite + Tailwind Mini App
│   └── src/styles/tokens.css     # Single Source of Truth for Dark/Light iOS Liquid Glass tokens
├── scripts/                      # Interactive Userbot session generator & CLI helpers
└── tests/                        # Automated pytest suite + Design Token, DRY & Alembic guards
```

---

## 🔌 Adding a New Downloader Plugin (DRY)

1. Create `bot/downloaders/providers/myservice.py` subclassing `BaseDownloader`.
2. Define `platform_id`, `display_name`, `accent_color`, `supported_patterns`, and `capabilities`.
3. Implement `extract(...)` and delegate `download(...)` to `run_ytdlp_pipeline(...)` in `bot/downloaders/ytdlp_helper.py` (or SSRF-checked streaming for direct documents).
4. Add URL matching & behavior tests in `tests/`.

---

## 🚀 Production Deployment & Multi-Docker Guide

### Hardware Requirements
| Tier | CPU | RAM | Disk | Notes |
| :--- | :--- | :--- | :--- | :--- |
| **Minimum / Staging** | 2 vCPU | 2–4 GB | 25–30 GB SSD | Light traffic, without heavy concurrent 2 GB Local Bot API transcodes |
| **Recommended Production** | 4 vCPU | 4–8 GB | 50–80 GB NVMe | Full Docker stack (`postgres`, `redis`, `bot`, `worker`, `telegram-bot-api` up to 2 GB) |

### Step 1: Telegram BotFather & Supergroup Forum Topics
1. Create a bot via `@BotFather` (`BOT_TOKEN`) and enable Inline Mode (`/setinline`).
2. Obtain `TG_API_ID` and `TG_API_HASH` from [my.telegram.org](https://my.telegram.org) for **Local Bot API** and **MTProto Userbots**.
3. Create an Admin Supergroup with **Topics** enabled, promote the bot to admin, and record topic IDs (`ADMIN_TOPIC_TOPUPS`, `ADMIN_TOPIC_ORDERS`, `ADMIN_TOPIC_SUPPORT`, `ADMIN_TOPIC_ALERTS`, `ADMIN_TOPIC_REPORTS`, `ADMIN_TOPIC_CRYPTO`, `ADMIN_TOPIC_BACKUPS`, `ADMIN_TOPIC_SMS_LOGS`).

### Step 2: Environment Configuration (`.env`)
```bash
cp .env.example .env
```
Configure only the essential bootstrap keys in `.env`: `BOT_TOKEN`, `ADMIN_IDS`, `ADMIN_CHAT_ID`, `WEB_APP_URL`, `POSTGRES_PASSWORD`, `SESSION_ENCRYPTION_KEY`, and `TG_API_ID` / `TG_API_HASH` (plus optional tunnel secrets such as `PROTON_WG_PRIVATE_KEY`).

> **Everything Else Lives in the Admin Panel:** Card-to-Card details, bank SMS webhook secret, Telegram Stars & Crypto (`TON`/`TRX` + Toncenter key), Admin Forum Topics, Force-Join & Archive channels, free quotas, Reseller/Gift Drop pricing, proxy fallback URLs (`WARP`/`Gluetun`/`Opera`/`Psiphon`), Cobalt/Piped fallbacks, Canary alerts, and Pro AI keys (`AudD`/`Whisper`/`LLM`) are all editable live inside **Admin -> Settings & Pools** with zero container restarts.

> **Multi-Docker Co-Tenancy:** [`docker-compose.yml`](docker-compose.yml) sets `name: vexla` for isolated networks/volumes and keeps `telegram-bot-api` internal (`http://telegram-bot-api:8081`) with zero host port conflict on `8081`. If another stack already uses port `8080`, set `WEB_PORT=8095` (or any free port) in `.env` and match `proxy_pass` inside [`deploy/nginx.conf`](deploy/nginx.conf).

### Step 3: Nginx Reverse Proxy & SSL (SSE-Ready)
```bash
sudo cp deploy/nginx.conf /etc/nginx/sites-available/vexla.conf
# Replace tma.yourdomain.com (and port if WEB_PORT != 8080)
sudo ln -s /etc/nginx/sites-available/vexla.conf /etc/nginx/sites-enabled/
sudo certbot --nginx -d tma.yourdomain.com
sudo nginx -t && sudo systemctl reload nginx
```
> [`deploy/nginx.conf`](deploy/nginx.conf) disables proxy buffering on `/api/user/progress` so real-time SSE download progress streams cleanly.

### Step 4: Launch with Docker Compose (Local Bot API + ARQ Workers + Optional Tunnels)
```bash
# Standard stack:
docker compose up -d --build

# Recommended isolated anti-ban stack (WARP + Gluetun sidecars):
docker compose --profile warp --profile gluetun up -d --build

# Full 4-tunnel anti-ban stack (WARP + Gluetun + Opera Proxy + Psiphon):
docker compose --profile warp --profile gluetun --profile opera --profile psiphon up -d --build
```
On startup, Alembic migrations run automatically on PostgreSQL, bot slash commands & the `MenuButtonWebApp` button are registered in Telegram, and ARQ worker pools start consuming media jobs.

### Step 5: Generate MTProto Userbot Session (Optional — Private Telegram Links)
```bash
python scripts/gen_userbot_session.py
```
Paste the generated `session_string` into **Mini App -> Admin -> Pools -> Telegram MTProto Userbot**.

---

## 🔓 Removing the 50 MB Bot Limit (Local Bot API & Safety)

Telegram enforces a **50 MB upload cap** on bots using the standard public cloud endpoint (`https://api.telegram.org`). Meanwhile, free user accounts are also governed by `FREE_MAX_FILE_MB` (default `50` MB). If a download exceeds 50 MB, you will see `Error · Size Limit`.

### 1. Why `TG_API_ID` & `TG_API_HASH` Are Completely Safe
- Obtaining `TG_API_ID` and `TG_API_HASH` from [my.telegram.org](https://my.telegram.org) (**API development tools**) only registers an **application identifier** for the official open-source `aiogram/telegram-bot-api` server included in [`docker-compose.yml`](docker-compose.yml).
- **Your personal Telegram account is NOT logged in**, no personal user session is created, and all bot uploads run exclusively through your `BOT_TOKEN`. There is **zero ban risk** to your personal Telegram account.
- **Bonus stability**: Local Bot API also prevents intermittent `ClientConnectorError: Cannot connect to host api.telegram.org:443 [Connection reset by peer]` errors on VPS hosts.

### 2. Enabling 2 GB Uploads in `.env`
```dotenv
TG_API_ID=your_numeric_api_id
TG_API_HASH=your_api_hash_hex
TELEGRAM_LOCAL_API_ENABLED=true

# Optional: raise the free-tier cap above 50 MB (paid Plus=500 MB, VIP=2000 MB)
FREE_MAX_FILE_MB=200
```
*(If you prefer staying on the public Cloud API with `TELEGRAM_LOCAL_API_ENABLED=false` and your VPS experiences connection resets to `api.telegram.org:443`, you can set `TELEGRAM_PROXY_URL=http://gluetun:8888` or `socks5://warp:1080` in `.env` — supported via `aiohttp-socks`.)*

Then recreate the containers:
```bash
docker compose --profile warp --profile gluetun up -d --build
```

---

## 🛡 Anti-Ban, Gluetun, WARP, Opera Proxy & Psiphon Isolation

Datacenter VPS IPs are frequently rate-limited or blocked (`403 Forbidden`, `429 Too Many Requests`, `"Sign in to confirm you're not a bot"`) by **YouTube**, **Instagram**, **Reddit**, **Adult/18+ sites**, and **X/Twitter**. Vexla never downloads blocked streams directly from your host IP when proxies are configured and supports **eleven isolated VPN/proxy sidecars** that run side-by-side:

| Sidecar Service | Profile | Internal Proxy Endpoint | Notes |
| :--- | :--- | :--- | :--- |
| **`warp`** | `warp` | `socks5://warp:1080` | Cloudflare WARP WireGuard tunnel |
| **`windscribe`** | `windscribe` | `http://windscribe:8888` | Dedicated Windscribe sidecar via Gluetun (WireGuard or OpenVPN) |
| **`nordvpn`** | `nordvpn` | `http://nordvpn:8888` | Dedicated NordVPN sidecar via Gluetun (WireGuard/NordLynx or OpenVPN) |
| **`hideme`** | `hideme` | `socks5://hideme:1080` | Native `eventure/hide.client.linux` + `microsocks` (WireGuard, unlimited free data) |
| **`hideme-2`** | `hideme2` | `socks5://hideme-2:1080` | Optional 2nd isolated Hide.me account/location |
| **`lantern`** | `lantern` | `socks5://lantern:1080` | Official `getlantern/lantern-headless` (`http://lantern:18080` also exposed); free tier rate-limited |
| **`geph`** | `geph` | `socks5://geph:9909` | Headless `geph5-client` (`http://geph:9910` also exposed); requires `docker/geph/config.yml` credentials |
| **`gluetun`** | `gluetun` | `http://gluetun:8888` | ProtonVPN / 30+ VPN providers (WireGuard or OpenVPN) |
| **`gluetun-2`** | `gluetun2` | `http://gluetun-2:8888` | Optional 2nd isolated VPN account (e.g. 2nd Proton or custom provider) |
| **`opera-proxy`** | `opera` | `http://opera-proxy:18080` | Unlimited data native `opera-proxy` build (`-country EU/US/AS`) |
| **`psiphon`** | `psiphon` | `socks5://psiphon:1080` | Native `psiphon-tunnel-core` build (`http://psiphon:8080` also exposed); best as censorship/analysis fallback (~2 Mbps free speed cap) |

### Host Isolation Guarantee (Co-Hosting Safe)
All sidecars (`warp`, `windscribe`, `nordvpn`, `hideme`, `hideme-2`, `lantern`, `geph`, `gluetun`, `gluetun-2`, `opera-proxy`, `psiphon`) in [`docker-compose.yml`](docker-compose.yml):
- Run strictly inside the private `vexla` Docker bridge network.
- Do **NOT** use `network_mode: host` and do **NOT** expose proxy ports on your VPS public IP.
- Leave SSH, Nginx, PostgreSQL, and co-hosted projects (such as **Remnawave** or **3x-ui**) **100% untouched**.

### Setup Guide: ProtonVPN WireGuard inside Gluetun (`--profile gluetun`)
1. Sign in at [account.protonvpn.com](https://account.protonvpn.com) -> **Downloads** -> **WireGuard configuration**.
2. Select **GNU/Linux**, choose a server (free tier supports **Netherlands**, **US**, **Japan**, **Romania**, **Poland**), generate the config, and copy the `PrivateKey = ...` value.
3. Add to `.env`:
   ```dotenv
   OUTBOUND_PROXY_URL=http://gluetun:8888
   GLUETUN_VPN_PROVIDER=protonvpn
   GLUETUN_VPN_TYPE=wireguard
   PROTON_WG_PRIVATE_KEY=YOUR_WIREGUARD_PRIVATE_KEY
   PROTON_FREE_ONLY=on
   PROTON_SERVER_COUNTRIES=Netherlands
   ```
   *(For paid ProtonVPN Plus plans, set `PROTON_FREE_ONLY=off`.)*
4. Launch both sidecars together:
   ```bash
   docker compose --profile warp --profile gluetun up -d --build
   ```
5. Verify **strict host isolation** (your host IP stays unchanged while `worker` exits via ProtonVPN and WARP):
   ```bash
   # Host IP (unchanged):
   curl -s https://ifconfig.me; echo

   # Gluetun ProtonVPN exit IP inside worker:
   docker compose exec worker curl -s -x http://gluetun:8888 https://ifconfig.me; echo

   # Cloudflare WARP exit IP inside worker:
   docker compose exec worker curl -s --socks5-hostname warp:1080 https://ifconfig.me; echo
   ```

### Setup Guide: Dedicated Windscribe & NordVPN Sidecars (`--profile windscribe` / `--profile nordvpn`)
Both **Windscribe** and **NordVPN** run on `qmcgaw/gluetun:latest` inside the isolated Docker bridge network with separate volumes (`windscribe_data`, `nordvpn_data`):

```dotenv
# Windscribe (http://windscribe:8888) — requires WireGuard or OpenVPN credentials (typically Pro/Build-a-Plan)
WINDSCRIBE_VPN_TYPE=wireguard
WINDSCRIBE_WG_PRIVATE_KEY=YOUR_WINDSCRIBE_WG_PRIVATE_KEY
WINDSCRIBE_WG_ADDRESSES=10.x.x.x/32
WINDSCRIBE_WG_PRESHARED_KEY=
WINDSCRIBE_SERVER_REGIONS=Netherlands

# NordVPN (http://nordvpn:8888) — WireGuard/NordLynx private key or OpenVPN service credentials
NORDVPN_VPN_TYPE=wireguard
NORDVPN_WG_PRIVATE_KEY=YOUR_NORDVPN_WG_PRIVATE_KEY
NORDVPN_SERVER_COUNTRIES=Netherlands
```

*(For OpenVPN, set `*_VPN_TYPE=openvpn` and fill `*_OPENVPN_USER` / `*_OPENVPN_PASSWORD`.)*

```bash
docker compose --profile windscribe --profile nordvpn up -d
```

Then register them in **Admin -> Pools -> Native Sidecars** (1-click) or set fallback URLs (`windscribe_proxy_url`, `nordvpn_proxy_url`) under **Admin -> Settings -> General -> Anti-Ban & AI**.

### Setup Guide: Hide.me Sidecars (`--profile hideme` / `--profile hideme2`)
`docker/hideme/` compiles the official **`eventure/hide.client.linux`** WireGuard CLI (with pinned `CA.pem`) and pairs it with **`microsocks`** inside the isolated Docker bridge network (no `ip netns` needed on the host, automatic reconnect, and `microsocks` stops immediately whenever the tunnel drops).

```dotenv
# Primary Hide.me sidecar (socks5://hideme:1080)
HIDEME_SERVER=free-nl
HIDEME_TOKEN=                # Preferred: pre-generated access token
HIDEME_USERNAME=             # Or provide username + password to fetch token on first boot
HIDEME_PASSWORD=

# Optional 2nd Hide.me sidecar (socks5://hideme-2:1080 — separate account or Pro plan)
HIDEME2_SERVER=free-us
HIDEME2_TOKEN=
HIDEME2_USERNAME=
HIDEME2_PASSWORD=
```

```bash
docker compose --profile hideme up -d --build
# Or both side-by-side:
docker compose --profile hideme --profile hideme2 up -d --build
```

Then register `Hide.me 1` / `Hide.me 2` with 1 click under **Admin -> Pools -> Native Sidecars**, or configure fallback URLs (`hideme_proxy_url`, `hideme2_proxy_url`) under **Admin -> Settings -> General -> Anti-Ban & AI**.

*(Free Hide.me accounts have unlimited bandwidth with 1 simultaneous connection per account; Pro supports up to 10 simultaneous connections.)*

### Setup Guide: Lantern & Geph5 Sidecars (`--profile lantern` / `--profile geph`)
- **Lantern (`socks5://lantern:1080` / `http://lantern:18080`)**: Uses the official `getlantern/lantern-headless:latest` image with persistent state in `lantern_data:/data`. No credentials are required for the free tier (subject to Lantern's built-in speed/bandwidth limits).
  ```bash
  docker compose --profile lantern up -d
  ```
- **Geph5 (`socks5://geph:9909` / `http://geph:9910`)**: Uses `icealtria/geph5-client:latest` mounted with `docker/geph/config.yml`.
  ```bash
  cp docker/geph/config.example.yml docker/geph/config.yml
  # Edit docker/geph/config.yml with your Geph username/password
  docker compose --profile geph up -d
  ```
  *(Note: Geph free accounts are speed-capped; Geph Plus removes the throttle.)*

Then register `Lantern` / `Geph5` with 1 click under **Admin -> Pools -> Native Sidecars**, or set fallback URLs (`lantern_proxy_url`, `geph_proxy_url`) under **Admin -> Settings -> Infra**.

### Running All 4 Tunnels Together (WARP + Gluetun + Opera + Psiphon)
1. In `.env`, only enter VPN credentials/region options needed by the containers themselves (`PROTON_WG_PRIVATE_KEY`, optional `OPERA_PROXY_COUNTRY`, `PSIPHON_REGION`).
2. Launch all 4 sidecars alongside the main stack:
   ```bash
   docker compose --profile warp --profile gluetun --profile opera --profile psiphon up -d --build
   ```
   *(Include `--profile gluetun2` if you also run a 2nd Gluetun VPN account.)*
3. Manage routing live from the **Admin Panel** (zero `.env` edits needed):
   - **Method A — Admin Proxy Pool (Recommended: Round-Robin + 1-Click Registration)**:
     Open **Admin -> Pools -> Proxies & WARP**, click **Status of Tunnels**, and tap **WARP / Opera / Psiphon** (plus `http://gluetun:8888`) to register them into the rotating pool. Vexla distributes downloads across healthy tunnels and quarantines blocked IPs automatically.
   - **Method B — Fallback URLs inside Admin -> Settings -> General -> Anti-Ban & AI**:
     Configure `warp_proxy_url` (`socks5://warp:1080`), `outbound_proxy_url` (`http://gluetun:8888`), `opera_proxy_url` (`http://opera-proxy:18080`), and `psiphon_proxy_url` (`socks5://psiphon:1080`) directly in Admin Settings (`WARP` -> `Gluetun` -> `Opera` -> `Psiphon`).

### Other Supported VPN & Proxy Providers (Beyond ProtonVPN)
Gluetun natively supports **30+ VPN providers** and custom WireGuard/OpenVPN tunnels inside the exact same isolated `http://gluetun:8888` sidecar:

| Provider / Type | `GLUETUN_VPN_PROVIDER` | Notes |
| :--- | :--- | :--- |
| **ProtonVPN** *(Free / Plus)* | `protonvpn` | Supports WireGuard (`PROTON_WG_PRIVATE_KEY`) + `PROTON_FREE_ONLY=on/off` |
| **Mullvad** | `mullvad` | Native WireGuard (`WIREGUARD_PRIVATE_KEY` + `WIREGUARD_ADDRESSES`) |
| **NordVPN / Surfshark / Windscribe** | `nordvpn` / `surfshark` / `windscribe` | Native Gluetun provider integrations with WireGuard or OpenVPN |
| **Private Internet Access / IVPN / CyberGhost** | `pia` / `ivpn` / `cyberghost` | Built-in server lists and country filtering |
| **Custom WireGuard (`.conf`)** | `custom` | Works with *any* VPS, Remnawave/Marzban exit node, or WireGuard provider by mounting `wg0.conf` at `/gluetun/wireguard/wg0.conf` |
| **Residential / ISP SOCKS5 Proxies** | *(No Gluetun needed)* | Add directly in **Admin -> Pools -> Proxy Rotator** (`socks5://user:pass@ip:port`) — best for Instagram & strict 403 sites |

### Running Multiple VPN Accounts Side-by-Side (Multi-Gluetun Pool)
A single Gluetun container maintains one VPN tunnel, so [`docker-compose.yml`](docker-compose.yml) also includes an optional second isolated sidecar (**`gluetun-2`**, profile `gluetun2`) with its own `gluetun2_data` volume and internal proxy endpoint at `http://gluetun-2:8888`:

1. Configure your second account in `.env` (for example, **Windscribe** or a **2nd ProtonVPN** account):
   ```dotenv
   GLUETUN2_VPN_PROVIDER=windscribe
   GLUETUN2_VPN_TYPE=wireguard
   GLUETUN2_WG_PRIVATE_KEY=YOUR_SECOND_WG_PRIVATE_KEY
   GLUETUN2_WG_ADDRESSES=10.x.x.x/32
   GLUETUN2_WG_PRESHARED_KEY=
   GLUETUN2_SERVER_REGIONS=Netherlands
   ```
   *(For OpenVPN providers/tiers, set `GLUETUN2_VPN_TYPE=openvpn` with `GLUETUN2_OPENVPN_USER` & `GLUETUN2_OPENVPN_PASSWORD`. For a 2nd ProtonVPN account, set `GLUETUN2_VPN_PROVIDER=protonvpn`, `GLUETUN2_WG_PRIVATE_KEY=...`, `GLUETUN2_FREE_ONLY=on`, and `GLUETUN2_SERVER_COUNTRIES=United States`.)*
2. Start all tunnels together:
   ```bash
   docker compose --profile warp --profile gluetun --profile gluetun2 up -d --build
   ```
3. Register all endpoints in **Admin -> Pools -> Proxy Rotator**:
   - `http://gluetun:8888`
   - `http://gluetun-2:8888`
   - `socks5://warp:1080`
   Vexla rotates Round-Robin across every tunnel and automatically quarantines any blocked IP with zero downtime.

### Additional Anti-Ban & `yt-dlp` Extraction Defenses
- **Browser TLS Impersonation (`curl-cffi`) & EJS/Deno Runtime**: Built on `yt-dlp[default,curl-cffi,deno]` (`yt-dlp-ejs`, `deno`, `pycryptodomex`, `brotli`, `websockets`). When `curl-cffi` impersonation is active, manual `User-Agent` headers are omitted so TLS fingerprints stay coherent; structured warnings route through `_YtdlpLogger` instead of being silently dropped.
- **Optional YouTube PO Token Sidecar (`--profile pot`)**: Run `brainicism/bgutil-ytdlp-pot-provider` internally inside Docker (`http://bgutil-pot:4416`, never exposed on host ports) and set `YTDLP_POT_BASE_URL=http://bgutil-pot:4416` in `.env` (paired with `bgutil-ytdlp-pot-provider>=2.0.0` installed automatically in the image).
  ```bash
  docker compose --profile pot up -d
  ```
  *(Note: PO Tokens improve extraction reliability alongside cookies, though heavily blacklisted datacenter IP ranges may still require a clean/residential proxy.)*
- **Music Search Fallback (`Spotify` / `Apple Music` → `SoundCloud`)**: `run_music_search_pipeline()` tries `ytsearch1: ... official audio`, then `ytsearch1: ...`, and automatically falls back to `scsearch1:` (SoundCloud) if YouTube triggers Bot Check or extraction errors.
- **Speed, Anti-Throttle & Persistent Cache**: Controlled via `.env` defaults (`YTDLP_CONCURRENT_FRAGMENTS=4`, `YTDLP_THROTTLED_RATE_KBPS=100`, `YTDLP_CACHE_DIR=/app/data/ytdlp_cache` backed by the named `ytdlp_cache` Docker volume). Live extractor versions (`yt-dlp`, `yt-dlp-ejs`, `deno`, `curl_cffi`, `ffmpeg`, `bgutil-pot`) and a 1-click **Clear `yt-dlp` Cache** button (`POST /api/admin/telemetry/cleanup-ytdlp`) are displayed under **Admin -> Overview -> Server**.
- **Automatic Proxy Harvester & Speedtest**: Enable `AUTO_PROXY_FETCH_ENABLED=true` or use **Admin -> Pools -> Auto-Fetch** to periodically refresh verified proxies while keeping manual/sidecar proxies intact.
- **Request Throttling & Instant Cache**: `YTDLP_SLEEP_REQUESTS=0.75`, **Telegram `file_id` MediaCache**, and **In-Flight Deduplication** serve repeat requests with zero external hits.
- **Canary Alert Hygiene**: Hourly automated Canary alerts are muted by default (`CANARY_ALERTS_ENABLED=false`) to prevent false datacenter alerts until a dedicated topic is ready; when enabled, each new Canary message automatically deletes the previous alert in `ADMIN_TOPIC_ALERTS`.
- **Official `yt-dlp` Maintenance Notes**:
  - **FFmpeg**: Debian's default `ffmpeg` works for standard deployments; if you hit muxing or codec regressions, check the live version in **Admin -> Overview -> Server** or swap to static builds from [`yt-dlp/FFmpeg-Builds`](https://github.com/yt-dlp/FFmpeg-Builds).
  - **Nightly channel**: If YouTube changes extraction faster than the latest stable release, test nightly inside the image with `pip install -U --pre "yt-dlp[default,curl-cffi,deno]"`.

#### Exporting YouTube Cookies Safely (Anti-Rotation Method)
YouTube rotates cookies on active browser tabs and can rate-limit or restrict heavily automated accounts. Follow the official `yt-dlp` export flow:
1. Use a **dedicated secondary (burner) account** — never your personal/main Google account, and never public/shared cookie files from the internet.
2. Open a fresh **Incognito / Private** browser window and sign in to YouTube.
3. In that **same single tab**, navigate to `https://www.youtube.com/robots.txt`.
4. Export `youtube.com` cookies in **Netscape (`cookies.txt`)** format using a trusted extension (such as *Get cookies.txt LOCALLY*).
5. **Close the Incognito window immediately** so the session stays inactive and YouTube does not rotate the exported cookies.
6. Upload the cookies in **Admin -> Pools** (recommended: Vexla decrypts a fresh per-job temp copy inside `work_dir` and deletes it afterwards). Avoid sharing a single writable `YOUTUBE_COOKIES_FILE` across concurrent jobs, because `yt-dlp` updates the cookie jar on exit.
7. Keep your proxy/tunnel region reasonably consistent with the account's login location to reduce suspicious-session challenges.

---

## 🧰 Docker Operations, Logs & Cheat Sheet

### Build, Start & Update Commands
```bash
# Full 4-tunnel stack build & start (WARP + Gluetun + Opera Proxy + Psiphon)
docker compose --profile warp --profile gluetun --profile opera --profile psiphon up -d --build

# Or all 5 tunnels including 2nd Gluetun VPN account
docker compose --profile warp --profile gluetun --profile gluetun2 --profile opera --profile psiphon up -d --build

# Start without rebuilding images
docker compose --profile warp --profile gluetun --profile opera --profile psiphon up -d

# Fast update after code/frontend edits (builds shared vexla-app image ONCE, leaves tunnels untouched)
docker compose build bot && docker compose --profile warp --profile gluetun --profile opera --profile psiphon up -d --no-build bot worker

# Restart only a tunnel container (e.g., after changing server country or key)
docker compose --profile warp --profile gluetun --profile opera --profile psiphon up -d --force-recreate gluetun
docker compose --profile warp --profile gluetun --profile opera --profile psiphon up -d --force-recreate opera-proxy
docker compose --profile warp --profile gluetun --profile opera --profile psiphon up -d --force-recreate psiphon

# Check running containers & healthcheck status
docker compose --profile warp --profile gluetun --profile gluetun2 --profile opera --profile psiphon ps
```

### Viewing Live Logs
*(All services in [`docker-compose.yml`](docker-compose.yml) rotate logs automatically at `10m × 3` files via `json-file`.)*
```bash
# Follow Bot & Mini App API logs
docker compose logs -f --tail=100 bot

# Follow ARQ Media Worker logs (downloads, FFmpeg, proxy rotation)
docker compose logs -f --tail=100 worker

# Follow database, Redis & Local Bot API logs
docker compose logs -f --tail=50 postgres redis telegram-bot-api

# Follow VPN/proxy & PO Token sidecar logs
docker compose logs -f --tail=50 warp gluetun gluetun-2 windscribe nordvpn
docker compose logs -f --tail=50 opera-proxy psiphon hideme hideme-2 lantern geph bgutil-pot

# Filter errors/warnings across bot & worker from the last hour
docker compose logs --since=1h bot worker | grep -iE "error|traceback|exception|NoHealthyProxy|failed"

# View timestamps with logs
docker compose logs -t --tail=200 worker
```

### Shell, Diagnostics, Stop & Cleanup Commands
```bash
# Smoke-test host IP isolation and all 11 optional proxy/VPN sidecars at once
sh scripts/smoke_tunnels.sh

# Or probe individual proxy exit IPs from inside the worker container
docker compose exec worker curl -s -x http://gluetun:8888 https://ifconfig.me; echo
docker compose exec worker curl -s -x http://gluetun-2:8888 https://ifconfig.me; echo
docker compose exec worker curl -s --socks5-hostname warp:1080 https://ifconfig.me; echo
docker compose exec worker curl -s -x http://opera-proxy:18080 https://ifconfig.me; echo
docker compose exec worker curl -s --socks5-hostname psiphon:1080 https://ifconfig.me; echo
docker compose exec worker curl -s --socks5-hostname hideme:1080 https://ifconfig.me; echo
docker compose exec worker curl -s --socks5-hostname lantern:1080 https://ifconfig.me; echo
docker compose exec worker curl -s --socks5-hostname geph:9909 https://ifconfig.me; echo

# Check API health, PostgreSQL & Redis readiness
curl -sf http://127.0.0.1:${WEB_PORT:-8080}/health; echo
docker compose exec postgres pg_isready -U ${POSTGRES_USER:-multidl}
docker compose exec redis redis-cli ping

# Stop all containers cleanly (preserves PostgreSQL, Redis & tunnel volumes)
docker compose --profile warp --profile gluetun --profile gluetun2 --profile opera --profile psiphon down

# Remove dangling unused Docker build cache / old images safely
docker image prune -f
```
> **Warning:** Never run `docker compose down -v` in production — `-v` deletes named volumes (`pg_data`, `redis_data`, `gluetun_data`, `psiphon_data`, `hideme_data`, `lantern_data`).

---

## 🔄 Updating, Backup & Restore Guide

### 1. Safe Zero-Surprise Update Procedure
Always take a backup **before** updating (see Section 2 below), then update only what changed:

```bash
# Step 1: Take a quick PostgreSQL backup before updating
mkdir -p backups
docker compose exec -T postgres pg_dump -U "${POSTGRES_USER:-multidl}" -d "${POSTGRES_DB:-multidl}" \
  | gzip > "backups/pre_update_$(date +%Y%m%d_%H%M%S).sql.gz"

# Step 2: Pull latest code (if deployed from Git)
git pull --ff-only

# Step 3A: Rebuild shared app image once and restart bot + worker (leaves tunnels untouched)
docker compose build bot
docker compose up -d --no-build bot worker

# Step 3B (Alternative): If using prebuilt GHCR images instead of building locally
# docker compose pull bot worker && docker compose up -d bot worker

# Step 4: Verify startup, Alembic auto-migration & health
docker compose ps
docker compose logs --tail=50 bot worker
curl -sf http://127.0.0.1:${WEB_PORT:-8080}/health; echo
```
> **Note:** On startup, `bot.main` runs `alembic upgrade head` automatically. If you changed `.env` values or want to refresh a single tunnel image:
> ```bash
> docker compose --profile gluetun pull gluetun && docker compose --profile gluetun up -d gluetun
> ```

### 2. Updating `yt-dlp` Quickly (Without Full Rebuild)
When YouTube/Instagram changes extraction rules, rebuild `bot` to pull the latest `yt-dlp[default,curl-cffi,deno]`, or clear the `yt-dlp` cache from **Admin -> Overview -> Server**:
```bash
docker compose build --no-cache bot && docker compose up -d --no-build bot worker
docker compose exec bot python -c "import yt_dlp; print(yt_dlp.version.__version__)"
```

### 3. Backup & Restore — Option A: Built-In Encrypted Mini App Backups (Recommended)
1. **Manual Download**: Open **Admin -> Settings -> Backup & Restore**, enter an optional password (sent securely in the `POST /api/admin/backup/download` JSON body — never in the URL), and download `vexla_backup_*.zip` (Fernet-encrypted JSON + SHA-256 `manifest.json`).
   - Covered tables include `users`, `wallets`, `wallet_ledger`, `plans`, `subscriptions`, `orders`, `coupons`, `topup_requests`, `processed_bank_sms`, `crypto_invoices`, `proxy_nodes`, `providers`, `ig_sessions`, `tg_userbot_sessions`, `ai_usage_logs`, `app_settings`, `admin_logs`, and all automation/community tables.
2. **Automatic Daily Backups**: `auto_backup_loop` runs every 24 hours and sends an encrypted archive to `ADMIN_TOPIC_BACKUPS` (and optionally mirrors it to `BACKUP_WEBHOOK_URL`).
3. **Preview & Restore**:
   - Upload the `.zip` file (with password if used) and click **پیش‌نمایش** to verify record counts and the **SHA-256** badge before restoring.
   - **Merge**: Safely upserts records into an existing DB, automatically remaps `plan_id` / `gift_code_id` when local auto-increment IDs differ, and resets PostgreSQL serial sequences.
   - **Replace**: Replaces all backed-up tables with the archive and resets PostgreSQL serial sequences.
   - A local pre-restore safety snapshot is saved automatically before every restore operation.

### 4. Backup & Restore — Option B: PostgreSQL CLI (`pg_dump` / `psql`)
Use this for bare-metal server migrations or full point-in-time backups:

```bash
# Backup PostgreSQL database (compressed SQL dump)
mkdir -p backups
docker compose exec -T postgres pg_dump -U "${POSTGRES_USER:-multidl}" -d "${POSTGRES_DB:-multidl}" \
  | gzip > "backups/vexla_$(date +%Y%m%d_%H%M%S).sql.gz"

# Also back up .env and user uploads (keep .env encrypted & strictly private!)
cp .env "backups/env_$(date +%Y%m%d_%H%M%S).bak"
chmod 600 backups/env_*.bak
docker run --rm -v vexla_app_uploads:/data -v "$(pwd)/backups:/backup" alpine \
  tar czf "/backup/uploads_$(date +%Y%m%d_%H%M%S).tar.gz" -C /data .
```

**Restoring from a `.sql.gz` dump:**
```bash
# Stop bot & worker first so nothing writes during restore
docker compose stop bot worker

# Restore (for a clean target DB)
gunzip -c backups/vexla_YYYYMMDD_HHMMSS.sql.gz \
  | docker compose exec -T postgres psql -U "${POSTGRES_USER:-multidl}" -d "${POSTGRES_DB:-multidl}"

# Restart bot & worker and verify health
docker compose start bot worker
docker compose logs --tail=50 bot worker
```

**Optional daily server cron (`crontab -e`) keeping the last 14 days:**
```cron
30 3 * * * cd /opt/Multi_Downloader && mkdir -p backups && docker compose exec -T postgres pg_dump -U multidl -d multidl | gzip > backups/vexla_$(date +\%Y\%m\%d).sql.gz && find backups -name 'vexla_*.sql.gz' -mtime +14 -delete
```

### 5. Quick Troubleshooting
| Symptom | What to Check | Fix |
| :--- | :--- | :--- |
| **HTTP `503` / `NoHealthyProxyError`** | Proxy-Only Law failed closed because no healthy proxy exists | Check `sh scripts/smoke_tunnels.sh`, start a tunnel (`--profile warp` / `--profile gluetun`), and register/unquarantine nodes in **Admin -> Pools** |
| **Bot stuck / webhook not receiving updates** | `BOT_UPDATE_MODE="webhook"` requires `WEB_ENABLED=true` and valid HTTPS `WEB_APP_URL` | Check `docker compose logs --tail=50 bot` and `nginx -t && systemctl status nginx` |
| **Downloads > 50 MB fail** | Standard Telegram Cloud API cap or free-tier `FREE_MAX_FILE_MB` | Enable `TELEGRAM_LOCAL_API_ENABLED=true` with `TG_API_ID`/`TG_API_HASH` and check plan file limits |
| **Slow uploads or high temp disk** | Orphan temp files or stuck queue | Inspect `docker compose logs --tail=100 worker`, check **Admin -> Overview -> Server**, or run **Clear `yt-dlp` Cache** |
| **Database migration issue** | Inspect `alembic_version` and startup logs | `docker compose logs --tail=100 bot` and `docker compose exec bot alembic current` |

---

## ⏰ Background Schedulers

| Task | Schedule | Purpose |
| :--- | :--- | :--- |
| `expiry_loop` | Every 30 min | Sends 24h pre-expiry reminders, runs wallet auto-renewals, and expires lapsed plans |
| `crypto_watcher_loop` | Every 45 sec | Polls Toncenter (`TON`) and TronGrid (`TRX`) to auto-credit pending crypto invoices |
| `media_watcher_loop` | Every 15 min | Polls X/Instagram/RSS/video watchers, emits moderation/live/bio alerts & flushes Daily Digests |
| `scheduled_publisher_loop` | Every 60 sec | Executes scheduled channel & bot publishing jobs at the configured time |
| `retention_loop` | Every 12 hours | Dispatches smart re-engagement and renewal offers for inactive/expiring users |
| `canary_health_loop` | Every 1 hour | Runs disk guard and (when `CANARY_ALERTS_ENABLED=true`) synthetic Canary checks, auto-deleting prior Canary alerts |
| `auto_proxy_sync_loop` | Every 6 hours | Harvests, latency-tests, and refreshes rotating public/custom proxies when enabled |
| `auto_backup_loop` | Every 24 hours | Exports Fernet-encrypted JSON database archives to `ADMIN_TOPIC_BACKUPS` |
| `nightly_report_loop` | Every 24 hours | Sends executive download, revenue, and disk telemetry reports to `ADMIN_TOPIC_REPORTS` |
| `cleanup_stale_temp_dirs` | Every 30 min | Purges orphaned temporary job directories inside `DOWNLOAD_TEMP_DIR` |

---

## 🧪 Testing, Design Token Guards & Quality Assurance

```bash
# 1. Build & type-check Preact Mini App
cd frontend && npm ci && npm run build && cd ..

# 2. Python linting & static security scan
ruff check bot/ alembic/ tests/ scripts/
bandit -r bot/ scripts/ -ll -q -x bot/web/dist

# 3. Full pytest suite (282 tests: Design Token SSOT, DRY, Security, Proxy-Only, Regression Invariants & Alembic guards)
pytest -q --tb=short
```

---

## 📄 License

Distributed under the MIT License. See repository configuration and [`AGENTS.md`](AGENTS.md) for engineering standards.
