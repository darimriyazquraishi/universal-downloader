# Universal Downloader (v3.0.0)

Media downloader and transcoder for the web browser, Windows desktop, and Android, built with Astro v5, Tailwind CSS v4, FastAPI, CustomTkinter, Kivy, yt-dlp, and FFmpeg.

[![Version](https://img.shields.io/badge/Version-3.0.0-E63B2E.svg)](https://github.com/darimriyazquraishi/universal-downloader)
[![Web](https://img.shields.io/badge/Platform-Web%20App%20(Astro%20v5)-orange.svg?logo=astro)](frontend)
[![Windows](https://img.shields.io/badge/Platform-Windows%20x64%20(EXE)-blue.svg?logo=windows)](https://github.com/darimriyazquraishi/universal-downloader/releases)
[![Android](https://img.shields.io/badge/Platform-Android%20(APK)-green.svg?logo=android)](https://github.com/darimriyazquraishi/universal-downloader/releases)
[![License](https://img.shields.io/badge/License-MIT-brightgreen.svg)](LICENSE)

## Platforms

| Platform | Interface | Stack | Details |
| :--- | :--- | :--- | :--- |
| Web app | Browser and PWA | Astro v5, Tailwind CSS v4, FastAPI | Exact file size inspection, video thumbnails, Spotify and YouTube playlists as ZIP, TikTok and Instagram downloads |
| Windows desktop | Standalone `.exe` | CustomTkinter, Python, bundled FFmpeg | Matte dot-matrix bento UI, H.264 and AAC-LC MP4 compatibility for Adobe After Effects and desktop players, pause and stop controls |
| Android app | Native `.apk` | Kivy, Android MediaStore, SAF | Matching dot-matrix bento UI, target API 36, 16 KB page alignment, Android share-menu support, H.264 pre-muxed selection |

## What changed in v3.0.0

- Video compatibility for After Effects and standard players: Desktop and web downloads inspect streams with FFmpeg and convert AV1, VP9, 10-bit video, or HE-AAC audio into H.264 (`yuv420p`) and AAC-LC (`48 kHz`) with `faststart`. Streams that are already H.264 and AAC-LC are remuxed without re-encoding. Android selects pre-muxed H.264 MP4 streams when available.
- Portrait resolution selection: 1080p, 720p, and 480p presets evaluate the shorter video edge so vertical Reels, Shorts, and TikToks download at full 1080x1920 instead of dropping to a lower tier.
- Minimalist dot-matrix UI: Both the Windows desktop client (`gui_app.py`) and Android app (`main.py`) use a dark charcoal canvas (`#0B0B0D`), rounded bento tiles (`#141416`), signal red-orange controls (`#E63B2E`), and bundled `Doto` and `IBM Plex Mono` fonts.
- Web app cleanup: Split hero layout with link inspection on the left, supported platform icons on the right, auto-scroll to results, thumbnails on every video, exact stream sizes, and all placeholder ad slots removed.

## Supported sources

- YouTube videos, Shorts, and playlists (MP4 video or MP3/M4A audio, plus ZIP archives for playlists).
- Spotify tracks and playlists (metadata and cover art via embed API, matched to audio streams and saved as 320 kbps MP3 with ID3 tags, or ZIP for playlists).
- Facebook Reels and videos, Instagram Reels, TikTok (watermark-free), X / Twitter, SoundCloud, and sites supported by `yt-dlp`.

## Running locally

### Web app

```powershell
# Windows launcher
.\web_app\run_web.bat
```

Or run the backend directly:

```bash
python web_app/server.py
```

For frontend development:

```bash
cd frontend
npm install
npm run dev
```

Open `http://127.0.0.1:8000` in your browser.

### Docker (web app)

```bash
cd web_app
docker compose up -d --build
```

### Windows desktop app

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-desktop.txt
python gui_app.py
```

To build the standalone Windows executable:

```bash
python build_exe.py
```

### Android APK

Android builds run via GitHub Actions in `.github/workflows/build_apk.yml` using Buildozer on Ubuntu 22.04 with Android SDK 36 and NDK r28c.

## Repository layout

```text
universal-downloader/
├── frontend/                  # Astro v5 + Tailwind CSS v4 web UI
├── web_app/                   # FastAPI backend, Dockerfile, launcher
├── assets/                    # App icons, Android manifests, bundled Doto & IBM Plex Mono fonts
├── gui_app.py                 # Windows desktop client (CustomTkinter)
├── main.py                    # Android mobile app (Kivy)
├── downloader_engine.py       # Shared URL inspection, format selection, and MP4 compatibility engine
├── build_exe.py               # PyInstaller Windows build script
├── buildozer.spec             # Android packaging configuration (v3.0.0, API 36, NDK r28c)
├── tests/                     # Regression and 16 KB ELF alignment tests
└── README.md
```

## License

Released under the MIT License. Intended for personal offline playback, backup, and fair-use study of public media.
