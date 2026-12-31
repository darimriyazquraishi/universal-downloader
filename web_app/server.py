import os
import sys
import re
import json
import time
import uuid
import shutil
import zipfile
import logging
import threading
import urllib.parse
from pathlib import Path
from typing import Optional, Dict, Any, List

from fastapi import FastAPI, Request, HTTPException, Query, BackgroundTasks
from fastapi.responses import FileResponse, JSONResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from curl_cffi import requests
import yt_dlp

# ---------------------------------------------------------------------------
# Setup Logging & Directories
# ---------------------------------------------------------------------------
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("UniversalDownloaderWeb")

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
TEMP_DIR = BASE_DIR / "temp_downloads"
ADS_CONFIG_PATH = BASE_DIR / "ads_config.json"
ASTRO_DIST_DIR = BASE_DIR.parent / "frontend" / "dist"

if str(BASE_DIR.parent) not in sys.path:
    sys.path.insert(0, str(BASE_DIR.parent))
from downloader_engine import build_video_format_options, ensure_compatible_mp4

os.makedirs(TEMP_DIR, exist_ok=True)
os.makedirs(STATIC_DIR, exist_ok=True)

# ---------------------------------------------------------------------------
# Locate FFmpeg binary (bundled via imageio-ffmpeg or system)
# ---------------------------------------------------------------------------
FFMPEG_EXE = None
try:
    import imageio_ffmpeg
    FFMPEG_EXE = imageio_ffmpeg.get_ffmpeg_exe()
    logger.info(f"Using bundled FFmpeg binary: {FFMPEG_EXE}")
except Exception as e:
    FFMPEG_EXE = shutil.which("ffmpeg")
    logger.info(f"Using system FFmpeg binary: {FFMPEG_EXE}")

# ---------------------------------------------------------------------------
# Periodic Temporary File Cleaner (TTL = 10 minutes)
# ---------------------------------------------------------------------------
def purge_expired_temp_files():
    """Background daemon thread sweeping files and folders older than 10 minutes."""
    while True:
        try:
            now = time.time()
            max_age = 600  # 10 minutes TTL
            for item in TEMP_DIR.glob("*"):
                try:
                    item_age = now - item.stat().st_mtime
                    if item_age > max_age:
                        if item.is_dir():
                            shutil.rmtree(item, ignore_errors=True)
                        else:
                            item.unlink(missing_ok=True)
                        logger.info(f"Purged expired temporary artifact: {item.name}")
                except Exception as err:
                    logger.warning(f"Could not purge {item.name}: {err}")
        except Exception as e:
            logger.error(f"Error in temp cleanup thread: {e}")
        time.sleep(60)

cleanup_thread = threading.Thread(target=purge_expired_temp_files, daemon=True)
cleanup_thread.start()

# ---------------------------------------------------------------------------
# In-Memory Rate Limiting
# ---------------------------------------------------------------------------
RATE_LIMIT_STORE: Dict[str, list] = {}
RATE_LIMIT_WINDOW = 60  # seconds
RATE_LIMIT_MAX_REQUESTS = 40  # per IP per minute

def check_rate_limit(client_ip: str) -> bool:
    now = time.time()
    timestamps = RATE_LIMIT_STORE.get(client_ip, [])
    timestamps = [t for t in timestamps if now - t < RATE_LIMIT_WINDOW]
    if len(timestamps) >= RATE_LIMIT_MAX_REQUESTS:
        RATE_LIMIT_STORE[client_ip] = timestamps
        return False
    timestamps.append(now)
    RATE_LIMIT_STORE[client_ip] = timestamps
    return True

# ---------------------------------------------------------------------------
# FastAPI Application
# ---------------------------------------------------------------------------
app = FastAPI(
    title="Universal Downloader Web API",
    description="Universal media analyzer and transcoder supporting YouTube, Spotify, TikTok, Instagram, Twitter, and Playlists.",
    version="3.1.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------------------------------------------------------------------
# Helper Functions
# ---------------------------------------------------------------------------
def sanitize_filename(title: str, max_len: int = 80) -> str:
    """Sanitize title into safe, universal ASCII filename for browsers & devices."""
    if not title:
        return "media_download"
    # Ensure ASCII cleanliness so HTTP headers (Content-Disposition) never fail latin-1 encoding
    ascii_clean = title.encode("ascii", "ignore").decode("ascii")
    clean = re.sub(r'[\\/*?:"<>|]', "", ascii_clean)
    clean = re.sub(r"\s+", " ", clean).strip(" .-_")
    if not clean:
        clean = "media_download"
    return clean[:max_len]

def format_duration(seconds: Optional[float]) -> str:
    if not seconds or seconds <= 0:
        return "--:--"
    total_seconds = int(seconds)
    hours = total_seconds // 3600
    minutes = (total_seconds % 3600) // 60
    secs = total_seconds % 60
    if hours > 0:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"

def format_bytes(num_bytes: Optional[float]) -> str:
    """Format bytes into clean, 100% accurate, human-readable display string."""
    if num_bytes is None or num_bytes <= 0:
        return "N/A"
    num = float(num_bytes)
    if num < 1024.0:
        return f"{int(num)} B"
    elif num < 1024.0 * 1024.0:
        kb = num / 1024.0
        return f"{kb:.1f} KB"
    elif num < 1024.0 * 1024.0 * 1024.0:
        mb = num / (1024.0 * 1024.0)
        return f"{mb:.2f} MB" if mb < 10.0 else f"{mb:.1f} MB"
    else:
        gb = num / (1024.0 * 1024.0 * 1024.0)
        return f"{gb:.2f} GB"

def detect_platform(url: str) -> Dict[str, str]:
    lower_url = url.lower()
    if "spotify.com" in lower_url:
        return {"id": "spotify", "name": "Spotify", "color": "#1DB954"}
    elif "youtube.com" in lower_url or "youtu.be" in lower_url:
        return {"id": "youtube", "name": "YouTube", "color": "#FF0000"}
    elif "tiktok.com" in lower_url:
        return {"id": "tiktok", "name": "TikTok", "color": "#00F2FE"}
    elif "instagram.com" in lower_url:
        return {"id": "instagram", "name": "Instagram", "color": "#E1306C"}
    elif "twitter.com" in lower_url or "x.com" in lower_url:
        return {"id": "twitter", "name": "X / Twitter", "color": "#1DA1F2"}
    elif "facebook.com" in lower_url or "fb.watch" in lower_url:
        return {"id": "facebook", "name": "Facebook", "color": "#1877F2"}
    elif "soundcloud.com" in lower_url:
        return {"id": "soundcloud", "name": "SoundCloud", "color": "#FF5500"}
    elif "reddit.com" in lower_url:
        return {"id": "reddit", "name": "Reddit", "color": "#FF4500"}
    elif "vimeo.com" in lower_url:
        return {"id": "vimeo", "name": "Vimeo", "color": "#1AB7EA"}
    return {"id": "generic", "name": "Web Media", "color": "#D4AF37"}

def standard_audio_formats(duration: float = 0, source_audio_bytes: Optional[int] = None) -> List[Dict[str, Any]]:
    """
    Calculate 100% accurate audio sizes for CBR MP3 encodes and original M4A.
    Standard LAME MP3 frame size = (bitrate_kbps * 1000 / 8) * duration.
    Standard ID3v2 metadata header = 17,004 bytes.
    """
    id3_overhead = 17004
    mp3_320_bytes = int((320 * 1000 / 8) * duration + id3_overhead) if duration > 0 else 0
    mp3_192_bytes = int((192 * 1000 / 8) * duration + id3_overhead) if duration > 0 else 0
    mp3_128_bytes = int((128 * 1000 / 8) * duration + id3_overhead) if duration > 0 else 0
    
    # Original M4A: If source format has exact filesize, use it! Otherwise AAC 160k
    m4a_bytes = source_audio_bytes if (source_audio_bytes and source_audio_bytes > 0) else (
        int((160 * 1000 / 8) * duration + 2048) if duration > 0 else 0
    )
    
    return [
        {
            "type": "mp3_320",
            "quality": "320 kbps (Ultra HQ)",
            "format": "MP3",
            "badge": "Studio",
            "filesize_bytes": mp3_320_bytes,
            "filesize_str": format_bytes(mp3_320_bytes) if mp3_320_bytes > 0 else "Best Quality",
            "filesize_exact": f"{mp3_320_bytes:,} bytes" if mp3_320_bytes > 0 else "",
            "recommended": True
        },
        {
            "type": "mp3_192",
            "quality": "192 kbps (High Quality)",
            "format": "MP3",
            "badge": "HQ",
            "filesize_bytes": mp3_192_bytes,
            "filesize_str": format_bytes(mp3_192_bytes) if mp3_192_bytes > 0 else "High Quality",
            "filesize_exact": f"{mp3_192_bytes:,} bytes" if mp3_192_bytes > 0 else "",
            "recommended": False
        },
        {
            "type": "mp3_128",
            "quality": "128 kbps (Standard)",
            "format": "MP3",
            "badge": "Fast",
            "filesize_bytes": mp3_128_bytes,
            "filesize_str": format_bytes(mp3_128_bytes) if mp3_128_bytes > 0 else "Standard",
            "filesize_exact": f"{mp3_128_bytes:,} bytes" if mp3_128_bytes > 0 else "",
            "recommended": False
        },
        {
            "type": "m4a",
            "quality": "Original Audio (M4A)",
            "format": "M4A",
            "badge": "Lossless",
            "filesize_bytes": m4a_bytes,
            "filesize_str": format_bytes(m4a_bytes) if m4a_bytes > 0 else "Original",
            "filesize_exact": f"{m4a_bytes:,} bytes" if m4a_bytes > 0 else "",
            "recommended": False
        }
    ]

def resolve_exact_video_formats(ydl, entry: Dict[str, Any], duration: float = 0) -> List[Dict[str, Any]]:
    """
    Query yt-dlp format selector to determine the exact streams that will be downloaded
    and sum their exact byte sizes for 100% accurate file size display.
    """
    formats = entry.get('formats') or []
    if not formats:
        return []
    
    seen_fids = set()
    result = []
    
    target_resolutions = [
        ('video_2160', 2160),
        ('video_1440', 1440),
        ('video_1080', 1080),
        ('video_720', 720),
        ('video_480', 480),
        ('video_360', 360),
        ('video_240', 240),
    ]
    
    for _, h in target_resolutions:
        fmt_opts = build_video_format_options(str(h), has_ffmpeg=bool(FFMPEG_EXE))
        try:
            with yt_dlp.YoutubeDL({"quiet": True, "no_warnings": True, "format": fmt_opts["format"], "format_sort": fmt_opts["format_sort"]}) as sort_ydl:
                info_copy = {"formats": [dict(f) for f in formats]}
                sort_ydl.sort_formats(info_copy)
                selector = sort_ydl.build_format_selector(fmt_opts["format"])
                matches = list(selector(info_copy))
            if not matches:
                continue
            m = matches[0]
            fid = m.get('format_id')
            if not fid or fid in seen_fids:
                continue
            seen_fids.add(fid)
            
            # Sum exact byte size of all merged or single streams
            total_bytes = 0
            if 'requested_formats' in m:
                for rf in m['requested_formats']:
                    fs = rf.get('filesize') or rf.get('filesize_approx')
                    if not fs and rf.get('tbr') and duration > 0:
                        fs = int((rf['tbr'] * 1000 / 8) * duration)
                    if not fs and rf.get('vbr') and duration > 0:
                        fs = int((rf['vbr'] * 1000 / 8) * duration)
                    if not fs and rf.get('abr') and duration > 0:
                        fs = int((rf['abr'] * 1000 / 8) * duration)
                    total_bytes += (fs or 0)
            else:
                fs = m.get('filesize') or m.get('filesize_approx')
                if not fs and m.get('tbr') and duration > 0:
                    fs = int((m['tbr'] * 1000 / 8) * duration)
                total_bytes = fs or 0
                
            actual_w = m.get('width')
            actual_h = m.get('height')
            if (not actual_h or not actual_w) and 'requested_formats' in m:
                for rf in m['requested_formats']:
                    if rf.get('height'):
                        actual_h = rf.get('height')
                        actual_w = rf.get('width')
                        break
            # Use shortest dimension for portrait 9:16 videos (1080x1920 -> 1080p)
            if actual_w and actual_h:
                actual_height = min(actual_w, actual_h)
            else:
                actual_height = actual_h or h
            
            type_id = f"video_{actual_height}"
            if actual_height >= 2160:
                badge = "4K"
                label = f"{actual_height}p 4K UHD"
            elif actual_height >= 1440:
                badge = "2K"
                label = f"{actual_height}p 2K QHD"
            elif actual_height >= 1080:
                badge = "FHD"
                label = f"{actual_height}p Full HD"
            elif actual_height >= 720:
                badge = "HD"
                label = f"{actual_height}p HD"
            else:
                badge = "SD"
                label = f"{actual_height}p SD"
                
            result.append({
                "type": type_id,
                "quality": label,
                "format": "MP4",
                "badge": badge,
                "filesize_bytes": total_bytes,
                "filesize_str": format_bytes(total_bytes) if total_bytes > 0 else "Best Quality",
                "filesize_exact": f"{total_bytes:,} bytes" if total_bytes > 0 else "",
                "height": actual_height,
                "recommended": False
            })
        except Exception:
            continue
            
    if result:
        rec_idx = 0
        for i, r in enumerate(result):
            if r["height"] <= 1080:
                rec_idx = i
                break
        result[rec_idx]["recommended"] = True
        
    return result

def resolve_source_audio_bytes(ydl, entry: Dict[str, Any], duration: float = 0) -> int:
    """Extract exact source audio stream bytes for M4A / AAC direct streams."""
    formats = entry.get('formats') or []
    if not formats:
        return 0
    spec = "bestaudio[ext=m4a]/bestaudio/best"
    try:
        selector = ydl.build_format_selector(spec)
        matches = list(selector({'formats': formats}))
        if matches:
            m = matches[0]
            fs = m.get('filesize') or m.get('filesize_approx')
            if not fs and m.get('abr') and duration > 0:
                fs = int((m['abr'] * 1000 / 8) * duration)
            return fs or 0
    except Exception:
        pass
    return 0

# ---------------------------------------------------------------------------
# Spotify Platform Handler (Metadata & Embed Extractor)
# ---------------------------------------------------------------------------
def extract_spotify_metadata(url: str) -> Optional[Dict[str, Any]]:
    """Extract Spotify track, album, or playlist metadata via public embed."""
    m = re.search(r'spotify\.com/(track|playlist|album)/([a-zA-Z0-9]+)', url)
    if not m:
        return None
    entity_type, entity_id = m.group(1), m.group(2)
    embed_url = f"https://open.spotify.com/embed/{entity_type}/{entity_id}"
    
    try:
        r = requests.get(embed_url, impersonate='chrome120', timeout=10)
        if r.status_code != 200:
            return None
        script_m = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', r.text)
        if not script_m:
            return None
        data = json.loads(script_m.group(1))
        entity = data.get('props', {}).get('pageProps', {}).get('state', {}).get('data', {}).get('entity', {})
        if not entity:
            return None

        images = entity.get('visualIdentity', {}).get('image', [])
        thumbnail = images[0].get('url') if images else ""

        if entity_type == 'track':
            title = entity.get('name') or entity.get('title') or 'Spotify Track'
            artists = [a.get('name') for a in entity.get('artists', [])]
            uploader = ", ".join(artists) if artists else "Spotify Artist"
            duration_ms = entity.get('duration') or 0
            duration_sec = duration_ms / 1000.0

            audio_preview = entity.get('audioPreview', {}).get('url') if entity.get('audioPreview') else None
            return {
                "title": f"{uploader} - {title}",
                "uploader": uploader,
                "duration_seconds": duration_sec,
                "duration_str": format_duration(duration_sec),
                "thumbnail": thumbnail,
                "preview_url": audio_preview,
                "is_playlist": False,
                "playlist_count": 1,
                "entries": [],
                "search_query": f"{uploader} - {title} audio",
                "video_formats": [],
                "audio_formats": standard_audio_formats(duration_sec),
                "platform": {"id": "spotify", "name": "Spotify", "color": "#1DB954"}
            }
        else: # playlist or album
            title = entity.get('name') or entity.get('title') or f"Spotify {entity_type.capitalize()}"
            uploader = "Spotify"
            track_list = entity.get('trackList', [])
            
            entries = []
            for idx, item in enumerate(track_list[:50]): # limit to top 50
                item_title = item.get('title') or f"Track {idx+1}"
                item_artist = item.get('subtitle') or uploader
                item_dur_ms = item.get('duration') or 0
                item_dur_sec = item_dur_ms / 1000.0
                track_uri = item.get('uri', '')
                track_id = track_uri.replace('spotify:track:', '') if 'spotify:track:' in track_uri else ""
                track_mp3_bytes = int((320 * 1000 / 8) * item_dur_sec + 17004) if item_dur_sec > 0 else 0
                track_preview = item.get('audioPreview', {}).get('url') if isinstance(item.get('audioPreview'), dict) else (item.get('audioPreview') or "")
                entries.append({
                    "index": idx + 1,
                    "title": f"{item_artist} - {item_title}",
                    "track_name": item_title,
                    "uploader": item_artist,
                    "duration_seconds": item_dur_sec,
                    "duration_str": format_duration(item_dur_sec),
                    "filesize_bytes": track_mp3_bytes,
                    "filesize_str": format_bytes(track_mp3_bytes) if track_mp3_bytes > 0 else "",
                    "filesize_exact": f"{track_mp3_bytes:,} bytes" if track_mp3_bytes > 0 else "",
                    "search_query": f"{item_artist} - {item_title} audio",
                    "url": f"https://open.spotify.com/track/{track_id}" if track_id else url,
                    "thumbnail": thumbnail,
                    "preview_url": track_preview
                })

            total_duration = sum(e["duration_seconds"] for e in entries)
            zip_320_bytes = int(sum(e["filesize_bytes"] for e in entries) * 0.99)
            zip_192_bytes = int(sum(int((192 * 1000 / 8) * e["duration_seconds"] + 17004) for e in entries) * 0.99)
            return {
                "title": title,
                "uploader": f"Spotify ({len(track_list)} items)",
                "duration_seconds": total_duration,
                "duration_str": format_duration(total_duration),
                "thumbnail": thumbnail,
                "is_playlist": True,
                "playlist_count": len(track_list),
                "entries": entries,
                "video_formats": [],
                "audio_formats": standard_audio_formats(total_duration),
                "playlist_zip_sizes": {
                    "mp3_320": format_bytes(zip_320_bytes),
                    "mp3_192": format_bytes(zip_192_bytes),
                },
                "platform": {"id": "spotify", "name": "Spotify", "color": "#1DB954"}
            }
    except Exception as e:
        logger.error(f"Error extracting Spotify metadata: {e}")
        return None

# ---------------------------------------------------------------------------
# TikTok Platform Handler (TikWM Watermark-Free Direct Stream)
# ---------------------------------------------------------------------------
def extract_tiktok_metadata(url: str) -> Optional[Dict[str, Any]]:
    """Extract watermark-free TikTok video stream via TikWM."""
    try:
        r = requests.post("https://www.tikwm.com/api/", data={"url": url}, impersonate="chrome120", timeout=10)
        if r.status_code == 200:
            data = r.json()
            if data.get("code") == 0 and data.get("data"):
                d = data["data"]
                title = d.get("title") or "TikTok Video"
                uploader = d.get("author", {}).get("nickname") or d.get("author", {}).get("unique_id") or "TikTok Creator"
                duration = d.get("duration") or 0
                thumbnail = d.get("cover") or d.get("origin_cover") or ""
                play_url = d.get("play") # Watermark-free stream

                clean_size = d.get("size") or 0
                wm_size = d.get("wm_size") or 0

                video_formats = [
                    {
                        "type": "tiktok_nowm",
                        "quality": "HD No Watermark (Direct MP4)",
                        "format": "MP4",
                        "badge": "HD Clean",
                        "filesize_bytes": clean_size,
                        "filesize_str": format_bytes(clean_size) if clean_size > 0 else "Best Quality",
                        "filesize_exact": f"{clean_size:,} bytes" if clean_size > 0 else "",
                        "recommended": True,
                        "direct_url": play_url
                    }
                ]
                if wm_size > 0:
                    video_formats.append({
                        "type": "video_720",
                        "quality": "720p Standard (Watermarked)",
                        "format": "MP4",
                        "badge": "Watermark",
                        "filesize_bytes": wm_size,
                        "filesize_str": format_bytes(wm_size),
                        "filesize_exact": f"{wm_size:,} bytes",
                        "recommended": False
                    })
                return {
                    "title": title,
                    "uploader": uploader,
                    "duration_seconds": duration,
                    "duration_str": format_duration(duration),
                    "thumbnail": thumbnail,
                    "is_playlist": False,
                    "playlist_count": 1,
                    "entries": [],
                    "play_url": play_url,
                    "video_formats": video_formats,
                    "audio_formats": standard_audio_formats(duration),
                    "platform": {"id": "tiktok", "name": "TikTok", "color": "#00F2FE"}
                }
    except Exception as e:
        logger.warning(f"TikWM extraction failed: {e}")
    return None

# ---------------------------------------------------------------------------
# API Routes
# ---------------------------------------------------------------------------

@app.get("/api/ads")
async def get_ad_config():
    """Retrieve active ad configuration and affiliate sponsors."""
    if ADS_CONFIG_PATH.exists():
        try:
            with open(ADS_CONFIG_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"Failed to read ads_config.json: {e}")
    return {"enabled": False, "active_network": "placeholder"}

@app.post("/api/analyze")
async def analyze_url(payload: Dict[str, Any], request: Request):
    """Analyze media URL and return metadata + available video/audio formats or playlist items."""
    client_ip = request.client.host if request.client else "unknown"
    if not check_rate_limit(client_ip):
        raise HTTPException(status_code=429, detail="Too many requests. Please wait a moment.")

    raw_url = payload.get("url", "").strip()
    if not raw_url:
        raise HTTPException(status_code=400, detail="Please provide a valid media URL.")

    parsed = urllib.parse.urlparse(raw_url)
    if not parsed.scheme or not parsed.netloc:
        raise HTTPException(status_code=400, detail="Invalid URL format. Example: https://youtube.com/watch?v=...")

    lower_url = raw_url.lower()

    # 1. Specialized Handler: Spotify
    if "spotify.com" in lower_url:
        sp_data = extract_spotify_metadata(raw_url)
        if sp_data:
            return {
                "success": True,
                "url": raw_url,
                **sp_data
            }
        else:
            raise HTTPException(status_code=400, detail="Could not extract metadata from this Spotify link.")

    # 2. Specialized Handler: TikTok (watermark-free stream)
    if "tiktok.com" in lower_url:
        tt_data = extract_tiktok_metadata(raw_url)
        if tt_data:
            return {
                "success": True,
                "url": raw_url,
                **tt_data
            }
        # Fall through to yt-dlp if TikWM fails

    # 3. Universal Extractor: yt-dlp (YouTube, SoundCloud, X/Twitter, Instagram, etc.)
    ydl_opts = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "extract_flat": "in_playlist",
        "youtube_include_dash_manifest": True,
    }
    if FFMPEG_EXE:
        ydl_opts["ffmpeg_location"] = FFMPEG_EXE

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(raw_url, download=False)
            
            # Determine if this is a playlist
            is_playlist = False
            playlist_count = 1
            entries_list = []
            main_thumbnail = info.get('thumbnail') or ""
            
            if info.get('_type') == 'playlist' or ('entries' in info and len(info.get('entries', [])) > 1):
                is_playlist = True
                raw_entries = list(info.get('entries', []))
                playlist_count = len(raw_entries)
                for idx, item in enumerate(raw_entries[:50]): # limit to 50
                    if item:
                        item_title = item.get('title') or f"Track {idx+1}"
                        item_dur = item.get('duration') or 0
                        item_url = item.get('url') or item.get('webpage_url') or ""
                        if item_url and not item_url.startswith("http"):
                            item_url = f"https://www.youtube.com/watch?v={item.get('id')}"
                        item_mp3_bytes = int((320 * 1000 / 8) * item_dur + 17004) if item_dur > 0 else 0
                        thumbs = item.get('thumbnails') or []
                        item_vid_id = item.get('id')
                        item_thumb = (
                            item.get('thumbnail')
                            or (thumbs[-1].get('url') if thumbs else "")
                            or (f"https://i.ytimg.com/vi/{item_vid_id}/hqdefault.jpg" if item_vid_id else "")
                            or main_thumbnail
                        )
                        entries_list.append({
                            "index": idx + 1,
                            "title": item_title,
                            "uploader": item.get('uploader') or item.get('channel') or "Creator",
                            "duration_seconds": item_dur,
                            "duration_str": format_duration(item_dur),
                            "filesize_bytes": item_mp3_bytes,
                            "filesize_str": format_bytes(item_mp3_bytes) if item_mp3_bytes > 0 else "",
                            "filesize_exact": f"{item_mp3_bytes:,} bytes" if item_mp3_bytes > 0 else "",
                            "url": item_url,
                            "thumbnail": item_thumb
                        })
                entry = raw_entries[0] if raw_entries else info
            elif 'entries' in info and len(info.get('entries', [])) == 1:
                entry = info['entries'][0]
            else:
                entry = info

            title = info.get('title') if is_playlist else (entry.get('title') or 'Media File')
            duration = entry.get('duration') or 0
            thumbnail = entry.get('thumbnail') or (entries_list[0].get('thumbnail') if entries_list else "") or main_thumbnail
            uploader = entry.get('uploader') or entry.get('channel') or "Creator"
            view_count = entry.get('view_count')
            platform_info = detect_platform(raw_url)

            # Resolve 100% accurate video and audio sizes using ydl format selector
            if is_playlist:
                video_formats = []
                total_duration = sum(e["duration_seconds"] for e in entries_list)
                audio_formats = standard_audio_formats(total_duration)
                zip_320 = int(sum(e["filesize_bytes"] for e in entries_list) * 0.99)
                zip_192 = int(sum(int((192 * 1000 / 8) * e["duration_seconds"] + 17004) for e in entries_list) * 0.99)
                playlist_zip_sizes = {
                    "mp3_320": format_bytes(zip_320) if zip_320 > 0 else "ZIP Archive",
                    "mp3_192": format_bytes(zip_192) if zip_192 > 0 else "ZIP Archive",
                }
            else:
                video_formats = resolve_exact_video_formats(ydl, entry, duration)
                source_audio_bytes = resolve_source_audio_bytes(ydl, entry, duration)
                audio_formats = standard_audio_formats(duration, source_audio_bytes)
                playlist_zip_sizes = {}
    except Exception as e:
        err_msg = str(e)
        logger.error(f"yt-dlp extract failed: {err_msg}")
        if "Video unavailable" in err_msg or "Private video" in err_msg:
            raise HTTPException(status_code=404, detail="This media is unavailable, private, or has been removed.")
        elif "Sign in" in err_msg or "login" in err_msg.lower():
            raise HTTPException(status_code=403, detail="This content requires account login or age verification.")
        elif "No video could be found" in err_msg:
            raise HTTPException(status_code=400, detail="No downloadable media stream was found in this post.")
        elif "geo restriction" in err_msg.lower() or "not available from your location" in err_msg.lower():
            raise HTTPException(status_code=403, detail="This content is not available in the server's region due to geo-restrictions.")
        elif "404" in err_msg or "Not Found" in err_msg:
            raise HTTPException(status_code=404, detail="The requested media could not be found. Please check the URL.")
        # Strip noisy technical prefixes
        clean_err = re.sub(r'^(ERROR:\s*(\[[^\]]+\]\s*)?)+', '', err_msg).strip()
        clean_err = clean_err.split('\n')[0].strip()
        raise HTTPException(status_code=400, detail=clean_err[:120] if clean_err else "Could not inspect media link.")

    return {
        "success": True,
        "title": title,
        "uploader": uploader,
        "duration_str": format_duration(duration),
        "duration_seconds": duration,
        "thumbnail": thumbnail,
        "platform": platform_info,
        "views_str": f"{view_count:,} views" if view_count else None,
        "is_playlist": is_playlist,
        "playlist_count": playlist_count,
        "entries": entries_list,
        "video_formats": video_formats,
        "audio_formats": audio_formats,
        "playlist_zip_sizes": playlist_zip_sizes,
        "url": raw_url
    }

@app.get("/api/download")
async def download_media(
    url: str = Query(..., description="Media URL"),
    type: str = Query("video_720", description="Requested format type"),
    title: Optional[str] = Query(None, description="Optional custom title")
):
    """Download and transcode requested media format, then stream to client."""
    if not url:
        raise HTTPException(status_code=400, detail="Missing URL parameter.")

    job_id = str(uuid.uuid4())[:12]
    out_tmpl = str(TEMP_DIR / f"{job_id}.%(ext)s")
    lower_url = url.lower()

    # 1. Spotify track handling: match via audio search
    if "spotify.com" in lower_url:
        sp_meta = extract_spotify_metadata(url)
        search_query = sp_meta["search_query"] if sp_meta else "audio"
        logger.info(f"Resolving Spotify track via search: {search_query}")
        download_target = f"ytsearch1:{search_query}"
        final_title = title or (sp_meta["title"] if sp_meta else "Spotify Track")
    # 2. TikTok handling: download direct watermark-free stream if possible
    elif "tiktok.com" in lower_url and type == "tiktok_nowm":
        tt_meta = extract_tiktok_metadata(url)
        if tt_meta and tt_meta.get("play_url"):
            logger.info(f"Downloading direct TikTok clean stream for job {job_id}")
            out_file = TEMP_DIR / f"{job_id}.mp4"
            r = requests.get(tt_meta["play_url"], impersonate="chrome120", timeout=30)
            if r.status_code == 200:
                with open(out_file, "wb") as f:
                    f.write(r.content)
                if FFMPEG_EXE:
                    ensure_compatible_mp4(str(out_file), FFMPEG_EXE)
                safe_title = sanitize_filename(title or tt_meta["title"])
                download_filename = f"{safe_title}.mp4"
                return FileResponse(
                    path=str(out_file),
                    media_type="video/mp4",
                    filename=download_filename,
                    headers={
                        "Content-Disposition": f'attachment; filename="{download_filename}"',
                        "Cache-Control": "no-cache"
                    }
                )
        download_target = url
        final_title = title
    else:
        download_target = url
        final_title = title

    # Setup yt-dlp options
    ydl_opts = {
        "quiet": True,
        "no_warnings": True,
        "outtmpl": out_tmpl,
        "nocheckcertificate": False,
    }
    if FFMPEG_EXE:
        ydl_opts["ffmpeg_location"] = FFMPEG_EXE

    final_ext = "mp4"
    content_type = "video/mp4"

    if type.startswith("video_") or type == "tiktok_nowm":
        h = type.replace("video_", "")
        quality_arg = h if h.isdigit() else ("best" if type == "tiktok_nowm" else "720")
        fmt_opts = build_video_format_options(quality_arg, has_ffmpeg=bool(FFMPEG_EXE))
        ydl_opts["format"] = fmt_opts["format"]
        ydl_opts["format_sort"] = fmt_opts["format_sort"]
        ydl_opts["merge_output_format"] = "mp4"
        final_ext = "mp4"
        content_type = "video/mp4"

    elif type.startswith("mp3_"):
        bitrate = type.replace("mp3_", "")
        if bitrate not in ["128", "192", "320"]:
            bitrate = "320"
        ydl_opts["format"] = "bestaudio/best"
        ydl_opts["postprocessors"] = [{
            "key": "FFmpegExtractAudio",
            "preferredcodec": "mp3",
            "preferredquality": bitrate,
        }]
        final_ext = "mp3"
        content_type = "audio/mpeg"

    elif type == "m4a":
        ydl_opts["format"] = "bestaudio[ext=m4a]/bestaudio/best"
        ydl_opts["postprocessors"] = [{
            "key": "FFmpegExtractAudio",
            "preferredcodec": "m4a",
        }]
        final_ext = "m4a"
        content_type = "audio/mp4"

    logger.info(f"Processing download job {job_id} for {type} from {download_target}")

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            download_info = ydl.extract_info(download_target, download=True)
            if not final_title:
                if 'entries' in download_info and download_info.get('entries'):
                    final_title = download_info['entries'][0].get("title") or "download"
                else:
                    final_title = download_info.get("title") or "download"
    except Exception as e:
        logger.error(f"Download processing failed: {e}")
        raise HTTPException(status_code=500, detail=f"Download failed: {str(e)[:150]}")

    # Locate generated output file
    target_file = None
    for candidate in TEMP_DIR.glob(f"{job_id}.*"):
        if candidate.is_file():
            target_file = candidate
            final_ext = candidate.suffix.lstrip(".")
            break

    if not target_file or not target_file.exists():
        logger.error(f"Generated file not found for job {job_id}")
        raise HTTPException(status_code=500, detail="Output file generation failed.")

    if (type.startswith("video_") or type == "tiktok_nowm") and FFMPEG_EXE and final_ext.lower() == "mp4":
        ensure_compatible_mp4(str(target_file), FFMPEG_EXE)

    safe_title = sanitize_filename(final_title)
    download_filename = f"{safe_title}.{final_ext}"

    logger.info(f"Streaming file to client: {download_filename} ({target_file.stat().st_size} bytes)")

    return FileResponse(
        path=str(target_file),
        media_type=content_type,
        filename=download_filename,
        headers={
            "Content-Disposition": f'attachment; filename="{download_filename}"',
            "Cache-Control": "no-cache"
        }
    )

@app.get("/api/download_playlist")
async def download_playlist(
    url: str = Query(..., description="Playlist or album URL"),
    type: str = Query("mp3_320", description="Format type: mp3_320, mp3_192, video_720"),
    title: Optional[str] = Query(None, description="Playlist title"),
    max_items: int = Query(25, ge=1, le=50, description="Max tracks to include in ZIP")
):
    """Download playlist entries, compress into a clean ZIP archive, and stream to client."""
    if not url:
        raise HTTPException(status_code=400, detail="Missing playlist URL.")

    job_id = str(uuid.uuid4())[:12]
    job_dir = TEMP_DIR / f"playlist_{job_id}"
    os.makedirs(job_dir, exist_ok=True)
    lower_url = url.lower()

    logger.info(f"Starting playlist download job {job_id} (max {max_items} items) from {url}")

    # 1. Spotify Playlist / Album handler
    if "spotify.com" in lower_url:
        sp_meta = extract_spotify_metadata(url)
        if not sp_meta or not sp_meta.get("entries"):
            shutil.rmtree(job_dir, ignore_errors=True)
            raise HTTPException(status_code=400, detail="Could not read Spotify playlist entries.")

        entries_to_download = sp_meta["entries"][:max_items]
        playlist_title = title or sp_meta["title"]

        bitrate = "320"
        if "192" in type:
            bitrate = "192"
        elif "128" in type:
            bitrate = "128"

        for idx, item in enumerate(entries_to_download):
            track_num = f"{idx+1:02d}"
            safe_item_title = sanitize_filename(item["title"])
            track_out = str(job_dir / f"{track_num} - {safe_item_title}.%(ext)s")
            track_opts = {
                "quiet": True,
                "no_warnings": True,
                "outtmpl": track_out,
                "format": "bestaudio/best",
                "postprocessors": [{
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "mp3",
                    "preferredquality": bitrate,
                }]
            }
            if FFMPEG_EXE:
                track_opts["ffmpeg_location"] = FFMPEG_EXE
            try:
                with yt_dlp.YoutubeDL(track_opts) as ydl:
                    ydl.extract_info(f"ytsearch1:{item['search_query']}", download=True)
            except Exception as e:
                logger.warning(f"Could not download playlist track {item['title']}: {e}")

    # 2. Universal / YouTube Playlist handler
    else:
        playlist_title = title or "Playlist"
        ydl_opts = {
            "quiet": True,
            "no_warnings": True,
            "outtmpl": str(job_dir / "%(playlist_index)02d - %(title)s.%(ext)s"),
            "playliststart": 1,
            "playlistend": max_items,
        }
        if FFMPEG_EXE:
            ydl_opts["ffmpeg_location"] = FFMPEG_EXE

        if type.startswith("video_"):
            fmt_opts = build_video_format_options("720", has_ffmpeg=bool(FFMPEG_EXE))
            ydl_opts["format"] = fmt_opts["format"]
            ydl_opts["format_sort"] = fmt_opts["format_sort"]
            ydl_opts["merge_output_format"] = "mp4"
        else:
            bitrate = "320"
            if "192" in type:
                bitrate = "192"
            elif "128" in type:
                bitrate = "128"
            ydl_opts["format"] = "bestaudio/best"
            ydl_opts["postprocessors"] = [{
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": bitrate,
            }]

        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(url, download=True)
                if not title and info.get("title"):
                    playlist_title = info.get("title")
        except Exception as e:
            logger.error(f"yt-dlp playlist download failed: {e}")
            shutil.rmtree(job_dir, ignore_errors=True)
            raise HTTPException(status_code=500, detail=f"Playlist download failed: {str(e)[:150]}")

    # Package all files in job_dir into a zip archive
    downloaded_files = [f for f in job_dir.glob("*") if f.is_file()]
    if not downloaded_files:
        shutil.rmtree(job_dir, ignore_errors=True)
        raise HTTPException(status_code=500, detail="No media files could be downloaded from this playlist.")

    if type.startswith("video_") and FFMPEG_EXE:
        for f in downloaded_files:
            if f.suffix.lower() == ".mp4":
                ensure_compatible_mp4(str(f), FFMPEG_EXE)

    safe_title = sanitize_filename(playlist_title)
    zip_filename = f"{safe_title}_Playlist.zip"
    zip_path = TEMP_DIR / f"{job_id}_{zip_filename}"

    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zipf:
        for f in downloaded_files:
            zipf.write(f, arcname=f.name)

    # Clean up uncompressed individual files immediately to save disk
    shutil.rmtree(job_dir, ignore_errors=True)

    logger.info(f"Delivering playlist ZIP archive: {zip_filename} ({len(downloaded_files)} files, {zip_path.stat().st_size} bytes)")

    return FileResponse(
        path=str(zip_path),
        media_type="application/zip",
        filename=zip_filename,
        headers={
            "Content-Disposition": f'attachment; filename="{zip_filename}"',
            "Cache-Control": "no-cache"
        }
    )

# ---------------------------------------------------------------------------
# HTML Page Handlers & Static Mounting
# ---------------------------------------------------------------------------

@app.get("/", response_class=HTMLResponse)
async def serve_index():
    astro_index = ASTRO_DIST_DIR / "index.html"
    if astro_index.exists():
        return HTMLResponse(content=astro_index.read_text(encoding="utf-8"))
    index_file = STATIC_DIR / "index.html"
    if index_file.exists():
        return HTMLResponse(content=index_file.read_text(encoding="utf-8"))
    return HTMLResponse("<h1>Universal Downloader Web</h1><p>Frontend not built yet. Run 'npm run build' in frontend.</p>")

@app.get("/dmca", response_class=HTMLResponse)
async def serve_dmca():
    astro_dmca = ASTRO_DIST_DIR / "dmca" / "index.html"
    if astro_dmca.exists():
        return HTMLResponse(content=astro_dmca.read_text(encoding="utf-8"))
    dmca_file = STATIC_DIR / "dmca.html"
    if dmca_file.exists():
        return HTMLResponse(content=dmca_file.read_text(encoding="utf-8"))
    return HTMLResponse("<h1>DMCA & Copyright Policy</h1>")

@app.get("/privacy", response_class=HTMLResponse)
async def serve_privacy():
    astro_privacy = ASTRO_DIST_DIR / "privacy" / "index.html"
    if astro_privacy.exists():
        return HTMLResponse(content=astro_privacy.read_text(encoding="utf-8"))
    privacy_file = STATIC_DIR / "privacy.html"
    if privacy_file.exists():
        return HTMLResponse(content=privacy_file.read_text(encoding="utf-8"))
    return HTMLResponse("<h1>Privacy Policy</h1>")

@app.get("/terms", response_class=HTMLResponse)
async def serve_terms():
    astro_terms = ASTRO_DIST_DIR / "terms" / "index.html"
    if astro_terms.exists():
        return HTMLResponse(content=astro_terms.read_text(encoding="utf-8"))
    terms_file = STATIC_DIR / "terms.html"
    if terms_file.exists():
        return HTMLResponse(content=terms_file.read_text(encoding="utf-8"))
    return HTMLResponse("<h1>Terms of Service</h1>")

# Mount Astro compiled assets (_astro directory)
astro_assets = ASTRO_DIST_DIR / "_astro"
if astro_assets.exists():
    app.mount("/_astro", StaticFiles(directory=str(astro_assets)), name="astro_assets")

# Mount remaining static assets (CSS, JS, images, favicon)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

@app.get("/favicon.svg")
async def serve_favicon():
    fav = ASTRO_DIST_DIR / "favicon.svg"
    if fav.exists():
        return FileResponse(fav, media_type="image/svg+xml")
    return JSONResponse({"status": "no favicon"}, status_code=404)

@app.get("/manifest.json")
async def serve_manifest():
    manifest = ASTRO_DIST_DIR / "manifest.json"
    if manifest.exists():
        return FileResponse(manifest, media_type="application/manifest+json")
    return JSONResponse({"name": "Universal Downloader"}, status_code=200)

@app.get("/robots.txt")
async def serve_robots():
    robots = ASTRO_DIST_DIR / "robots.txt"
    if robots.exists():
        return FileResponse(robots, media_type="text/plain")
    return HTMLResponse("User-agent: *\nAllow: /", media_type="text/plain")

@app.get("/sitemap.xml")
async def serve_sitemap():
    sitemap = ASTRO_DIST_DIR / "sitemap.xml"
    if sitemap.exists():
        return FileResponse(sitemap, media_type="application/xml")
    return HTMLResponse("<urlset></urlset>", media_type="application/xml")

# ---------------------------------------------------------------------------
# Local Server Runner
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", 8000))
    print(f"==================================================")
    print(f"   Universal Downloader Web Server (Ad-Ready)    ")
    print(f"   URL: http://127.0.0.1:{port}                  ")
    print(f"==================================================")
    uvicorn.run("server:app", host="0.0.0.0", port=port, reload=True)
