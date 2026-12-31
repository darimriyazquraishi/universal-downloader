import os
import sys
import re
import math
import time
import json
import shutil
import ctypes
import subprocess
import threading
import unicodedata
import queue
import urllib.parse
import yt_dlp
import customtkinter as ctk
import tkinter as tk
from tkinter import filedialog, messagebox
from downloader_engine import build_video_format_options, ensure_compatible_mp4

# Resolve base directory (PyInstaller bundled vs source)
if getattr(sys, 'frozen', False):
    BASE_DIR = sys._MEIPASS
    EXE_DIR = os.path.dirname(os.path.abspath(sys.executable))
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
    EXE_DIR = os.path.dirname(os.path.abspath(__file__))

# Find FFmpeg binary dynamically
bundled_ffmpeg_meipass = os.path.join(BASE_DIR, "ffmpeg.exe")
local_ffmpeg = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ffmpeg.exe")
if os.path.exists(bundled_ffmpeg_meipass):
    FFMPEG_EXE = bundled_ffmpeg_meipass
elif os.path.exists(local_ffmpeg):
    FFMPEG_EXE = local_ffmpeg
else:
    try:
        import imageio_ffmpeg
        FFMPEG_EXE = imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        FFMPEG_EXE = shutil.which("ffmpeg")

# Application icon paths
ICON_PNG = os.path.join(BASE_DIR, "assets", "icon_gold.png")
ICON_ICO = os.path.join(BASE_DIR, "assets", "app_icon.ico")
if not os.path.exists(ICON_PNG):
    alt_png = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "icon_gold.png")
    if os.path.exists(alt_png):
        ICON_PNG = alt_png
if not os.path.exists(ICON_ICO):
    alt_ico = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "app_icon.ico")
    if os.path.exists(alt_ico):
        ICON_ICO = alt_ico

# Dynamic download directory and user settings
def get_default_download_dir():
    """Dynamically determine default download directory based on OS user Downloads folder."""
    user_downloads = os.path.join(os.path.expanduser("~"), "Downloads")
    if os.path.exists(user_downloads):
        return os.path.normpath(os.path.join(user_downloads, "Media Downloads"))
    return os.path.normpath(os.path.join(EXE_DIR, "downloads"))

def get_config_file():
    """Path to the user configuration file stored in %APPDATA% or ~/.universal_downloader."""
    appdata = os.getenv("APPDATA")
    if appdata and os.path.exists(appdata):
        cfg_dir = os.path.join(appdata, "UniversalDownloader")
    else:
        cfg_dir = os.path.join(os.path.expanduser("~"), ".universal_downloader")
    os.makedirs(cfg_dir, exist_ok=True)
    return os.path.join(cfg_dir, "settings.json")

def load_saved_destination():
    """Load previously selected destination or fall back to dynamic default."""
    try:
        cfg_file = get_config_file()
        if os.path.exists(cfg_file):
            with open(cfg_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                saved = data.get("download_dir")
                if saved and os.path.exists(saved):
                    return os.path.normpath(saved)
    except Exception:
        pass
    return get_default_download_dir()

def save_destination(dest_path):
    """Save the user's chosen destination path for future sessions."""
    try:
        cfg_file = get_config_file()
        with open(cfg_file, "w", encoding="utf-8") as f:
            json.dump({"download_dir": os.path.normpath(dest_path)}, f, indent=2)
    except Exception:
        pass

# Platform detection helper
def detect_platform(url):
    u = url.lower()
    if "mukaplay.com" in u or "muka-box.com" in u or "muka.com" in u:
        return "MukaPlay"
    elif "youtube.com" in u or "youtu.be" in u:
        return "YouTube"
    elif "instagram.com" in u:
        return "Instagram"
    elif "tiktok.com" in u:
        return "TikTok"
    elif "facebook.com" in u or "fb.watch" in u or "fb.com" in u:
        return "Facebook"
    elif "x.com" in u or "twitter.com" in u:
        return "X / Twitter"
    elif "reddit.com" in u or "redd.it" in u:
        return "Reddit"
    elif "pinterest.com" in u or "pin.it" in u:
        return "Pinterest"
    elif "vimeo.com" in u:
        return "Vimeo"
    elif "soundcloud.com" in u:
        return "SoundCloud"
    elif "twitch.tv" in u:
        return "Twitch"
    return "Universal Web"

def resolve_mukaplay_url(url):
    """
    Resolve Muka / MukaPlay dynamic share links to their underlying canonical media URL.
    Extracts embedded YouTube video ID or direct media stream from the MukaPlay share page.
    Returns (resolved_url, page_title).
    """
    if not url:
        return url, None
    u = str(url).strip()
    if not any(domain in u.lower() for domain in ["mukaplay.com", "muka-box.com", "muka.com"]):
        return u, None

    try:
        import ssl
        import urllib.request
        ctx = ssl.create_default_context()
        try:
            import certifi
            ca_bundle = certifi.where()
            if os.path.exists(ca_bundle):
                ctx.load_verify_locations(ca_bundle)
        except Exception:
            pass

        req = urllib.request.Request(u, headers={
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36'
        })
        with urllib.request.urlopen(req, context=ctx, timeout=12) as resp:
            html = resp.read().decode('utf-8', 'replace')

        og_title = None
        m_title = re.search(r'<meta\s+property=[\"\']og:title[\"\']\s+content=[\"\']([^\"\']+)[\"\']', html)
        if m_title:
            og_title = m_title.group(1).strip()

        m = re.search(r'\"ytData\"\s*:\s*\{([^}]+)\}', html)
        if m:
            block = '{' + m.group(1) + '}'
            try:
                data = json.loads(block)
                if data.get('i'):
                    return f"https://www.youtube.com/watch?v={data['i']}", (data.get('tl') or og_title)
            except Exception:
                pass
            m_id = re.search(r'\"i\"\s*:\s*\"([a-zA-Z0-9_-]{11})\"', block)
            if m_id:
                return f"https://www.youtube.com/watch?v={m_id.group(1)}", og_title

        m_yt_id = re.search(r'\"(?:videoId|ytId|youtubeId|video_id)\"\s*:\s*\"([a-zA-Z0-9_-]{11})\"', html)
        if m_yt_id:
            return f"https://www.youtube.com/watch?v={m_yt_id.group(1)}", og_title

        m_yt = re.search(r'i\.ytimg\.com/vi/([a-zA-Z0-9_-]{11})/', html)
        if m_yt:
            return f"https://www.youtube.com/watch?v={m_yt.group(1)}", og_title

        m_vid = re.search(r'<meta\s+property=[\"\']og:video(?::url)?[\"\']\s+content=[\"\']([^\"\']+)[\"\']', html)
        if m_vid:
            return m_vid.group(1), og_title

        m_src = re.search(r'<(?:video|audio|source)[^>]+src=[\"\'](https?://[^\"\']+)[\"\']', html)
        if m_src:
            return m_src.group(1), og_title

    except Exception:
        pass

    return u, None

def parse_url_structure(url):
    """Detect if a URL contains a single video, a playlist, or a video within a YouTube Mix/Radio."""
    if not url:
        return {
            "is_youtube": False,
            "video_id": None,
            "playlist_id": None,
            "is_mix": False,
            "has_both": False,
            "clean_video_url": None
        }

    canonical_url = url
    if any(domain in str(url).lower() for domain in ["mukaplay.com", "muka-box.com", "muka.com"]):
        resolved, _ = resolve_mukaplay_url(url)
        if resolved:
            canonical_url = resolved

    u = urllib.parse.urlparse(canonical_url)
    qs = urllib.parse.parse_qs(u.query)
    is_yt = 'youtube.com' in u.netloc or 'youtu.be' in u.netloc
    
    vid = None
    if is_yt:
        if 'youtu.be' in u.netloc:
            vid = u.path.strip('/')
        else:
            vid = qs.get('v', [None])[0]
            
    plist = qs.get('list', [None])[0]
    is_mix = bool(plist and plist.startswith(('RD', 'UL', 'TL', 'PU', 'LL')))
    has_both = bool(vid and plist)
    clean_vid_url = f"https://www.youtube.com/watch?v={vid}" if vid else None
    
    return {
        "is_youtube": is_yt,
        "video_id": vid,
        "playlist_id": plist,
        "is_mix": is_mix,
        "has_both": has_both,
        "clean_video_url": clean_vid_url
    }

def clean_url(url, remove_playlist=False):
    """Clean URL by removing tracking params, timestamps, and optionally playlist/mix IDs."""
    try:
        u = urllib.parse.urlparse(url)
        qs = urllib.parse.parse_qs(u.query)
        
        # Strip tracking & session params
        for param in ['si', 'pp', 'feature', 't', 'fbclid', 'igshid', 'utm_source', 'utm_medium', 'utm_campaign']:
            qs.pop(param, None)
            
        is_yt = 'youtube.com' in u.netloc or 'youtu.be' in u.netloc
        if is_yt:
            vid = qs.get('v', [None])[0]
            plist = qs.get('list', [None])[0]
            is_mix = bool(plist and plist.startswith(('RD', 'UL', 'TL', 'PU', 'LL')))
            
            if vid and (remove_playlist or is_mix):
                return f"https://www.youtube.com/watch?v={vid}"
                
        new_query = urllib.parse.urlencode(qs, doseq=True)
        return urllib.parse.urlunparse((u.scheme, u.netloc, u.path, u.params, new_query, u.fragment))
    except Exception:
        return url

# Register bundled Nothing-style dot-matrix (Doto) & industrial monospace (IBM Plex Mono) fonts privately on Windows
def _register_bundled_fonts():
    font_dir = os.path.join(BASE_DIR, "assets", "fonts")
    if not os.path.isdir(font_dir):
        font_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "fonts")
    loaded = []
    if sys.platform == "win32" and os.path.isdir(font_dir):
        try:
            for fname in ("Doto-Bold.ttf", "IBMPlexMono-Regular.ttf", "IBMPlexMono-SemiBold.ttf"):
                fpath = os.path.join(font_dir, fname)
                if os.path.exists(fpath):
                    ctypes.windll.gdi32.AddFontResourceExW(fpath, 0x10, 0)
                    loaded.append(fname)
        except Exception:
            pass
    return loaded

_LOADED_FONTS = _register_bundled_fonts()
FONT_DOT = "Doto ExtraBold" if "Doto-Bold.ttf" in _LOADED_FONTS else "Consolas"
FONT_DOT_SEMI = "Doto SemiBold" if "Doto-Bold.ttf" in _LOADED_FONTS else "Consolas"
FONT_FAMILY = "IBM Plex Mono" if "IBMPlexMono-Regular.ttf" in _LOADED_FONTS else "Consolas"
FONT_FAMILY_BOLD = "IBM Plex Mono SemiBold" if "IBMPlexMono-SemiBold.ttf" in _LOADED_FONTS else FONT_FAMILY


class DotMatrixDial(tk.Canvas):
    """Nothing OS / DeerFlow dot-matrix circular progress dial with centered Doto readout."""
    def __init__(self, master, size=144, bg="#141416", **kwargs):
        super().__init__(master, width=size, height=size, bg=bg, highlightthickness=0, bd=0, **kwargs)
        self.dial_size = size
        self.bg_col = bg
        self.pct = 0.0
        self.state_text = "READY"
        self.is_active = False
        self.is_paused = False
        self.draw()

    def set_progress(self, pct, state_text=None, active=None, paused=None):
        self.pct = max(0.0, min(100.0, float(pct)))
        if state_text is not None:
            self.state_text = state_text
        if active is not None:
            self.is_active = active
        if paused is not None:
            self.is_paused = paused
        self.draw()

    def draw(self):
        self.delete("all")
        cx = self.dial_size / 2.0
        cy = self.dial_size / 2.0
        outer_r = self.dial_size * 0.43
        inner_r = self.dial_size * 0.34
        outer_n = 32
        inner_n = 20

        lit_outer = int(round((self.pct / 100.0) * outer_n))
        lit_inner = int(round((self.pct / 100.0) * inner_n))

        # Outer dot ring
        for i in range(outer_n):
            ang = -math.pi / 2.0 + (2.0 * math.pi * i / outer_n)
            x = cx + outer_r * math.cos(ang)
            y = cy + outer_r * math.sin(ang)
            if lit_outer > 0 and i < lit_outer:
                if i >= max(0, lit_outer - 3):
                    col = "#E63B2E" if not self.is_paused else "#F59E0B"
                else:
                    col = "#F2F2F0"
                r = 2.4
            else:
                col = "#2A2A30"
                r = 1.9
            self.create_oval(x - r, y - r, x + r, y + r, fill=col, outline="")

        # Inner dot ring
        for i in range(inner_n):
            ang = -math.pi / 2.0 + (2.0 * math.pi * i / inner_n)
            x = cx + inner_r * math.cos(ang)
            y = cy + inner_r * math.sin(ang)
            if lit_inner > 0 and i < lit_inner:
                col = "#E63B2E" if (i == lit_inner - 1 and not self.is_paused) else "#B4B4BC"
                r = 1.8
            else:
                col = "#202026"
                r = 1.4
            self.create_oval(x - r, y - r, x + r, y + r, fill=col, outline="")

        # Centered dot-matrix percentage readout
        pct_str = f"{int(round(self.pct))}%"
        self.create_text(
            cx, cy - 6, text=pct_str,
            fill="#F2F2F0",
            font=(FONT_DOT, 22, "bold")
        )
        # Micro state label below percentage
        st_col = "#E63B2E" if self.is_active and not self.is_paused else ("#F59E0B" if self.is_paused else "#787882")
        self.create_text(
            cx, cy + 18, text=self.state_text.upper(),
            fill=st_col,
            font=(FONT_FAMILY, 8)
        )


class DotMatrixBars(tk.Canvas):
    """Nothing OS / DeerFlow dot-matrix bar meter (16x5 LED micro-dots)."""
    def __init__(self, master, width=220, height=44, bg="#141416", **kwargs):
        super().__init__(master, width=width, height=height, bg=bg, highlightthickness=0, bd=0, **kwargs)
        self.w = width
        self.h = height
        self.pct = 0.0
        self.active = False
        self.profile = [2, 3, 5, 3, 4, 5, 4, 2, 3, 4, 5, 3, 2, 4, 3, 5]
        self.draw()

    def set_progress(self, pct, active=False):
        self.pct = max(0.0, min(100.0, float(pct)))
        self.active = active
        self.draw()

    def draw(self):
        self.delete("all")
        cols = len(self.profile)
        rows = 5
        pad_x = 8
        pad_y = 6
        step_x = (self.w - 2 * pad_x) / max(1, cols - 1)
        step_y = (self.h - 2 * pad_y) / max(1, rows - 1)
        lit_cols = int(round((self.pct / 100.0) * cols))

        for c in range(cols):
            x = pad_x + c * step_x
            peak = self.profile[c]
            for r_idx in range(rows):
                y = self.h - pad_y - r_idx * step_y
                if c < lit_cols and r_idx < peak:
                    col = "#E63B2E" if r_idx >= peak - 1 else "#E4E4E7"
                    rad = 2.2
                elif r_idx < peak and not self.active and self.pct == 0:
                    col = "#24242A"
                    rad = 1.7
                else:
                    col = "#1D1D22"
                    rad = 1.5
                self.create_oval(x - rad, y - rad, x + rad, y + rad, fill=col, outline="")


class _FormatProxy:
    """Thin proxy preserving combo_format.get() / set() API while using tactile 1-click quality pills."""
    def __init__(self, initial_value):
        self._val = initial_value
        self._values = []

    def get(self):
        return self._val

    def set(self, val):
        self._val = val

    def configure(self, values=None, **kwargs):
        if values is not None:
            self._values = list(values)


class _ProgressProxy:
    """Proxy syncing progress_bar.set(0..1) calls into both DotMatrixDial and DotMatrixBars."""
    def __init__(self, dial, bars):
        self.dial = dial
        self.bars = bars
        self._v = 0.0

    def set(self, frac):
        self._v = max(0.0, min(1.0, float(frac)))
        pct = self._v * 100.0
        state = "DONE" if pct >= 99.9 else ("LIVE" if pct > 0 else "READY")
        self.dial.set_progress(pct, state_text=state, active=(0 < pct < 100), paused=False)
        self.bars.set_progress(pct, active=(0 < pct < 100))

def clean_filename(title, idx, max_len=75):
    """Sanitize title for FAT32 USB/SD MP3 player compatibility (ASCII only)."""
    title = unicodedata.normalize('NFKD', title)
    title = title.replace('|', '-').replace('/', '-').replace('\\', '-').replace(':', ' -')
    title = title.replace('?', '').replace('*', '').replace('"', '').replace('<', '').replace('>', '')
    title = title.replace('｜', '-').replace('／', '-').replace('＼', '-').replace('：', ' -')
    title = title.replace('@', '').replace('#', '')
    
    ascii_chars = [c for c in title if ord(c) < 128 and (c.isalnum() or c in ' -_()[].,&')]
    ascii_title = ''.join(ascii_chars)
    ascii_title = re.sub(r'\s+', ' ', ascii_title).strip(' .-_')
    
    if len(ascii_title) < 3:
        ascii_title = f"Track_{idx:03d}"
    elif len(ascii_title) > max_len:
        ascii_title = ascii_title[:max_len].rstrip(' .-_')
        
    return ascii_title

def get_core_title_key(title):
    t_clean = re.sub(r'\(.*?\)|\[.*?\]', '', title)
    t_clean = re.sub(r'\b(full video|lyric video|lyrics|lyrical|full song|official audio song|official audio|audio song|song|audio|hd|official|video|timeless classics|remastered|4k|reel|tiktok|post)\b', '', t_clean, flags=re.IGNORECASE)
    parts = re.split(r'[-|:]', t_clean)
    parts = [p.strip() for p in parts if p.strip()]
    if not parts:
        return re.sub(r'[^a-zA-Z0-9]', '', title.lower())
    candidate = re.sub(r'[^a-zA-Z0-9]', '', parts[0].lower())
    if len(candidate) < 3 and len(parts) > 1:
        candidate = re.sub(r'[^a-zA-Z0-9]', '', (parts[0] + parts[1]).lower())
    return candidate


class CTkTooltip:
    """Displays a sleek dark obsidian & gold 1-line tooltip when hovering for 2s+ or on long-press.
    Strict singleton manager guarantees at most ONE tooltip exists across the entire application."""
    _current_window = None
    _current_owner = None

    @classmethod
    def dismiss_active(cls):
        """Immediately destroys any currently visible tooltip across the entire app."""
        if cls._current_window:
            try:
                cls._current_window.destroy()
            except Exception:
                pass
            cls._current_window = None
            cls._current_owner = None

    def __init__(self, widget, text, delay_ms=650):
        self.widget = widget
        self.text = text
        self.delay_ms = delay_ms
        self.timer_id = None
        self.press_timer_id = None

        self.widget.bind("<Enter>", self.on_enter, add="+")
        self.widget.bind("<Leave>", self.on_leave, add="+")
        self.widget.bind("<ButtonPress-1>", self.on_press, add="+")
        self.widget.bind("<ButtonRelease-1>", self.on_release, add="+")

    def on_enter(self, event=None):
        # Entering any button immediately dismisses any older tooltip from another button
        if CTkTooltip._current_owner is not self:
            CTkTooltip.dismiss_active()
        self.schedule_tooltip()

    def on_leave(self, event=None):
        self.cancel_timer()
        try:
            x, y = self.widget.winfo_pointerxy()
            containing = self.widget.winfo_containing(x, y)
            if containing and str(containing).startswith(str(self.widget)):
                return  # Pointer is still within this widget's internal canvas or text label
        except Exception:
            pass
        if CTkTooltip._current_owner is self:
            CTkTooltip.dismiss_active()

    def on_press(self, event=None):
        self.cancel_timer()
        CTkTooltip.dismiss_active()
        if self.press_timer_id:
            try:
                self.widget.after_cancel(self.press_timer_id)
            except Exception:
                pass
        self.press_timer_id = self.widget.after(1800, self.show_tooltip)

    def on_release(self, event=None):
        if self.press_timer_id:
            try:
                self.widget.after_cancel(self.press_timer_id)
            except Exception:
                pass
            self.press_timer_id = None

    def schedule_tooltip(self):
        self.cancel_timer()
        self.timer_id = self.widget.after(self.delay_ms, self.show_tooltip)

    def cancel_timer(self):
        if self.timer_id:
            try:
                self.widget.after_cancel(self.timer_id)
            except Exception:
                pass
            self.timer_id = None

    def show_tooltip(self):
        # Destroy any previously active tooltip before creating a new one
        CTkTooltip.dismiss_active()
        if not self.text:
            return
        try:
            x = self.widget.winfo_rootx() + (self.widget.winfo_width() // 2)
            y = self.widget.winfo_rooty() + self.widget.winfo_height() + 8
        except Exception:
            return

        tw = tk.Toplevel(self.widget)
        tw.wm_overrideredirect(True)
        tw.wm_attributes("-topmost", True)

        frame = tk.Frame(tw, bg="#141417", highlightbackground="#2A2A30", highlightthickness=1)
        frame.pack()

        lbl = tk.Label(frame, text=self.text, bg="#141417", fg="#E4E4E7", font=(FONT_FAMILY, 9))
        lbl.pack(side="left", padx=10, pady=6)

        tw.update_idletasks()
        tip_w = tw.winfo_width()
        tip_h = tw.winfo_height()

        screen_w = tw.winfo_screenwidth()
        screen_h = tw.winfo_screenheight()
        pos_x = max(10, min(x - (tip_w // 2), screen_w - tip_w - 10))
        pos_y = y
        if pos_y + tip_h > screen_h - 20:
            pos_y = self.widget.winfo_rooty() - tip_h - 8

        tw.wm_geometry(f"+{pos_x}+{pos_y}")

        CTkTooltip._current_window = tw
        CTkTooltip._current_owner = self

    def hide_tooltip(self):
        if CTkTooltip._current_owner is self:
            CTkTooltip.dismiss_active()


class UniversalDownloaderApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        # Appearance & Geometry
        ctk.set_appearance_mode("Dark")
        ctk.set_default_color_theme("blue")
        self.title("Universal Downloader · YouTube, Muka, Instagram, TikTok, Facebook, X & 1000+ Sites")
        self.geometry("1160x820")
        self.minsize(1020, 720)

        # Set Window Titlebar and Taskbar Icon
        try:
            from PIL import Image, ImageTk
            if os.path.exists(ICON_PNG):
                ico_img = Image.open(ICON_PNG)
                self._app_icon_photo = ImageTk.PhotoImage(ico_img)
                self.wm_iconphoto(True, self._app_icon_photo)
            if os.path.exists(ICON_ICO):
                self.iconbitmap(ICON_ICO)
        except Exception:
            pass

        # Action Vector Icons
        self.icon_pause = None
        self.icon_resume = None
        self.icon_terminate = None

        # State Variables
        self.stop_event = threading.Event()
        self.pause_event = threading.Event()
        self.pause_event.set()
        self.is_paused = False
        self.download_thread = None
        self.analysis_thread = None
        self.log_queue = queue.Queue()
        self.current_analysis = None
        self.single_cache = None
        self.playlist_cache = None
        self.is_downloading = False
        self.current_mode = "video" # Default to video for multi-platform clips

        # Download Manager items state
        self.manager_items = {} # title -> dict(card_widget, status_lbl, path)

        # Format mappings
        self.video_formats = {
            "MP4 Video · Best Available Quality": "video_best",
            "MP4 Video · 1080p Full HD": "video_1080",
            "MP4 Video · 720p HD": "video_720",
            "MP4 Video · 480p": "video_480"
        }
        self.audio_formats = {
            "MP3 · Maximum Quality (320 kbps)": "mp3_320",
            "MP3 · High Quality (192 kbps)": "mp3_192",
            "MP3 · Standard / USB (128 kbps CBR, 44.1kHz, ID3v2.3)": "mp3_speaker",
            "M4A · Original Audio Stream": "m4a"
        }
        self.all_formats = {**self.video_formats, **self.audio_formats}

        # Build Vector Action Icons & UI Components
        self.init_action_icons()
        self.create_layout()
        self.load_initial_downloads()
        self.poll_log_queue()

        # Global dismiss for active tooltips upon clicks or window repositioning
        self.bind_all("<Button-1>", lambda _e: CTkTooltip.dismiss_active(), add="+")
        self.bind("<Configure>", lambda _e: CTkTooltip.dismiss_active(), add="+")

        # Handle clean exit
        self.protocol("WM_DELETE_WINDOW", self.on_closing)

    def init_action_icons(self):
        """Generate crisp monochrome vector icons for Pause, Resume, Terminate, and Brand mark."""
        try:
            from PIL import Image, ImageDraw
            ink = (244, 244, 245, 255)  # High-contrast #F4F4F5
            size = 48

            # 1. Pause: two crisp vertical bars
            img_p = Image.new('RGBA', (size, size), (0, 0, 0, 0))
            draw_p = ImageDraw.Draw(img_p)
            draw_p.rounded_rectangle([14, 12, 20, 36], radius=2, fill=ink)
            draw_p.rounded_rectangle([28, 12, 34, 36], radius=2, fill=ink)
            self.icon_pause = ctk.CTkImage(light_image=img_p, dark_image=img_p, size=(16, 16))

            # 2. Resume / Play: crisp triangle
            img_r = Image.new('RGBA', (size, size), (0, 0, 0, 0))
            draw_r = ImageDraw.Draw(img_r)
            draw_r.polygon([(16, 12), (36, 24), (16, 36)], fill=ink)
            self.icon_resume = ctk.CTkImage(light_image=img_r, dark_image=img_r, size=(16, 16))

            # 3. Terminate: crisp stop cross
            img_t = Image.new('RGBA', (size, size), (0, 0, 0, 0))
            draw_t = ImageDraw.Draw(img_t)
            draw_t.line([(15, 15), (33, 33)], fill=ink, width=4)
            draw_t.line([(33, 15), (15, 33)], fill=ink, width=4)
            self.icon_terminate = ctk.CTkImage(light_image=img_t, dark_image=img_t, size=(16, 16))

            # 4. Brand Download Glyph (White square with black downward arrow — matches Web App header)
            img_b = Image.new('RGBA', (size, size), (0, 0, 0, 0))
            draw_b = ImageDraw.Draw(img_b)
            draw_b.rounded_rectangle([2, 2, 46, 46], radius=10, fill=(255, 255, 255, 255))
            draw_b.line([(24, 12), (24, 30)], fill=(9, 9, 11, 255), width=4)
            draw_b.line([(16, 23), (24, 31), (32, 23)], fill=(9, 9, 11, 255), width=4)
            draw_b.line([(14, 36), (34, 36)], fill=(9, 9, 11, 255), width=4)
            self.icon_brand = ctk.CTkImage(light_image=img_b, dark_image=img_b, size=(22, 22))
        except Exception:
            self.icon_pause = None
            self.icon_resume = None
            self.icon_terminate = None
            self.icon_brand = None

    def create_layout(self):
        """
        v3.0.0 Nothing OS / DeerFlow Modular Dot-Matrix Bento Dashboard:
        - Matte dark charcoal canvas (#0B0B0D) + rounded bento tiles (#141416, radius 18px)
        - Authentic bundled Doto dot-matrix display font + IBM Plex Mono technical body
        - Signature hardware signal red-orange (#E63B2E) reserved for live status dots,
          active dot-matrix progress ring/bars, and primary Download transport action
        - Live DotMatrixDial + DotMatrixBars hardware telemetry widget
        - 1-click quality pills + humanized, plain-English UI copy
        """
        self.configure(fg_color="#0B0B0D")
        self.grid_rowconfigure(0, weight=0)
        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=1)

        # Style Tokens (v3.0.0 Nothing / DeerFlow Hardware Minimalism)
        self.tokens = {
            "bg": "#0B0B0D",
            "sidebar": "#141416",
            "tile": "#141416",
            "surface": "#0E0E10",
            "surface_elevated": "#1C1C20",
            "surface_hover": "#25252B",
            "border": "#232328",
            "border_strong": "#35353E",
            "text_primary": "#F2F2F0",
            "text_secondary": "#A1A1AA",
            "text_muted": "#7D7D88",
            # Primary selection pill (crisp white) & hardware signal red-orange
            "accent": "#F2F2F0",
            "accent_hover": "#DFDFDD",
            "accent_text_dark": "#0B0B0D",
            "signal": "#E63B2E",
            "signal_hover": "#F24C3F",
            "signal_subtle": "#261312",
            "signal_border": "#6E241E",
            # Semantic states
            "emerald": "#34D399",
            "amber": "#F59E0B",
            "danger": "#E63B2E",
            "danger_subtle": "#261312",
            "danger_border": "#6E241E",
            # Compatibility aliases
            "gold": "#F2F2F0",
            "gold_bright": "#F2F2F0",
            "gold_hover": "#DFDFDD",
            "gold_dark": "#25252B",
            "gold_subtle": "#1C1C20",
            "gold_border": "#232328",
            "gold_border_bright": "#35353E",
            "gold_text_dark": "#0B0B0D",
            "cyan": "#A1A1AA",
            "pill_bg": "#1C1C20",
        }

        # ---------------- 1. TOP DOT-MATRIX HEADER ----------------
        top_bar = ctk.CTkFrame(self, height=64, corner_radius=0, fg_color=self.tokens["bg"], border_width=0)
        top_bar.grid(row=0, column=0, sticky="ew", padx=20, pady=(12, 4))
        top_bar.grid_columnconfigure(1, weight=1)
        top_bar.grid_propagate(False)

        brand_col = ctk.CTkFrame(top_bar, fg_color="transparent")
        brand_col.grid(row=0, column=0, sticky="w")

        ctk.CTkLabel(
            brand_col, text="UNIVERSAL DOWNLOADER",
            font=ctk.CTkFont(family=FONT_DOT, size=22, weight="bold"),
            text_color=self.tokens["text_primary"]
        ).pack(anchor="w")

        sub_row = ctk.CTkFrame(brand_col, fg_color="transparent")
        sub_row.pack(anchor="w", pady=(1, 0))

        self.header_dot = tk.Canvas(sub_row, width=10, height=10, bg=self.tokens["bg"], highlightthickness=0, bd=0)
        self.header_dot.pack(side="left", padx=(0, 6), pady=(2, 0))
        self._header_dot_oval = self.header_dot.create_oval(2, 2, 8, 8, fill=self.tokens["signal"], outline="")

        self.lbl_header_status = ctk.CTkLabel(
            sub_row, text="Ready  ·  YouTube, Facebook, Instagram, TikTok, X, MUKA",
            font=ctk.CTkFont(family=FONT_FAMILY, size=10),
            text_color=self.tokens["text_muted"]
        )
        self.lbl_header_status.pack(side="left")

        ver_pill = ctk.CTkFrame(
            top_bar, corner_radius=12,
            fg_color=self.tokens["tile"],
            border_width=1, border_color=self.tokens["border"]
        )
        ver_pill.grid(row=0, column=2, sticky="e")
        ctk.CTkLabel(
            ver_pill, text="v3.0.0",
            font=ctk.CTkFont(family=FONT_FAMILY, size=10),
            text_color=self.tokens["text_secondary"]
        ).pack(padx=12, pady=4)

        # ---------------- 2. MODULAR BENTO WORKBENCH ----------------
        workbench = ctk.CTkFrame(self, corner_radius=0, fg_color=self.tokens["bg"])
        workbench.grid(row=1, column=0, sticky="nsew", padx=20, pady=(4, 18))
        workbench.grid_rowconfigure(0, weight=1)
        workbench.grid_columnconfigure(0, weight=0)  # Left Bento Tile: 04 LIBRARY
        workbench.grid_columnconfigure(1, weight=1)  # Right Bento Stack: 01, 02/03, 05

        # ---------------- BENTO TILE 04: LIBRARY (LEFT COLUMN) ----------------
        sidebar = ctk.CTkFrame(
            workbench, width=292, corner_radius=18,
            fg_color=self.tokens["tile"],
            border_width=1, border_color=self.tokens["border"]
        )
        sidebar.grid(row=0, column=0, sticky="nsew", padx=(0, 14))
        sidebar.grid_propagate(False)
        sidebar.grid_rowconfigure(1, weight=1)
        sidebar.grid_columnconfigure(0, weight=1)

        dm_header = ctk.CTkFrame(sidebar, fg_color="transparent")
        dm_header.grid(row=0, column=0, sticky="ew", padx=16, pady=(16, 8))
        dm_header.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            dm_header, text="04  LIBRARY",
            font=ctk.CTkFont(family=FONT_FAMILY, size=10),
            text_color=self.tokens["text_muted"]
        ).grid(row=0, column=0, sticky="w")

        self.lbl_dm_count = ctk.CTkLabel(
            dm_header, text="00",
            font=ctk.CTkFont(family=FONT_DOT, size=18, weight="bold"),
            text_color=self.tokens["text_primary"]
        )
        self.lbl_dm_count.grid(row=0, column=1, sticky="e")

        self.scroll_manager = ctk.CTkScrollableFrame(
            sidebar, corner_radius=0,
            fg_color="transparent",
            scrollbar_button_color="#26262C",
            scrollbar_button_hover_color="#3A3A44"
        )
        self.scroll_manager.grid(row=1, column=0, sticky="nsew", padx=8, pady=4)
        self.scroll_manager.grid_columnconfigure(0, weight=1)

        self.lbl_dm_empty = ctk.CTkLabel(
            self.scroll_manager, text="Nothing saved yet.\nPaste a link to start.",
            font=ctk.CTkFont(family=FONT_FAMILY, size=10),
            text_color=self.tokens["text_muted"], justify="center"
        )
        self.lbl_dm_empty.pack(pady=56)

        dm_footer = ctk.CTkFrame(sidebar, corner_radius=0, fg_color="transparent")
        dm_footer.grid(row=2, column=0, sticky="ew", padx=14, pady=(6, 14))
        dm_footer.grid_columnconfigure(0, weight=1)
        dm_footer.grid_columnconfigure(1, weight=0)

        btn_open_folder = ctk.CTkButton(
            dm_footer, text="Open folder", height=34, corner_radius=17,
            font=ctk.CTkFont(family=FONT_FAMILY_BOLD, size=10),
            fg_color=self.tokens["surface_elevated"], hover_color=self.tokens["surface_hover"],
            border_width=1, border_color=self.tokens["border"],
            text_color=self.tokens["text_primary"],
            command=self.open_current_destination
        )
        btn_open_folder.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        CTkTooltip(btn_open_folder, "Open your downloads folder.")

        btn_clear_dm = ctk.CTkButton(
            dm_footer, text="Clear", width=62, height=34, corner_radius=17,
            font=ctk.CTkFont(family=FONT_FAMILY, size=10),
            fg_color="transparent", hover_color=self.tokens["surface_elevated"],
            border_width=1, border_color=self.tokens["border"],
            text_color=self.tokens["text_muted"],
            command=self.clear_manager_list
        )
        btn_clear_dm.grid(row=0, column=1)
        CTkTooltip(btn_clear_dm, "Clear items from this list.")

        # ---------------- RIGHT BENTO STACK ----------------
        right_stack = ctk.CTkFrame(workbench, corner_radius=0, fg_color="transparent")
        right_stack.grid(row=0, column=1, sticky="nsew")
        right_stack.grid_columnconfigure(0, weight=1)
        right_stack.grid_rowconfigure(0, weight=0)  # Tile 01: SOURCE
        right_stack.grid_rowconfigure(1, weight=0)  # Row 2: Tile 02 (FORMAT) + Tile 03 (TRANSFER)
        right_stack.grid_rowconfigure(2, weight=1)  # Tile 05: LOG

        # -------- BENTO TILE 01: SOURCE LINK --------
        tile_source = ctk.CTkFrame(
            right_stack, corner_radius=18,
            fg_color=self.tokens["tile"],
            border_width=1, border_color=self.tokens["border"]
        )
        tile_source.grid(row=0, column=0, sticky="ew", pady=(0, 14))
        tile_source.grid_columnconfigure(0, weight=1)

        src_hdr = ctk.CTkFrame(tile_source, fg_color="transparent")
        src_hdr.pack(fill="x", padx=18, pady=(14, 8))

        ctk.CTkLabel(
            src_hdr, text="01  SOURCE",
            font=ctk.CTkFont(family=FONT_FAMILY, size=10),
            text_color=self.tokens["text_muted"]
        ).pack(side="left")

        self.lbl_an_badge = ctk.CTkLabel(
            src_hdr, text="Waiting for a link",
            font=ctk.CTkFont(family=FONT_FAMILY, size=10),
            text_color=self.tokens["text_muted"]
        )
        self.lbl_an_badge.pack(side="right")

        self.url_row = ctk.CTkFrame(tile_source, fg_color="transparent")
        self.url_row.pack(fill="x", padx=18, pady=(0, 14))
        url_row = self.url_row

        self.entry_url = ctk.CTkEntry(
            url_row, placeholder_text="Paste a link from YouTube, Facebook, Instagram, TikTok, or X...",
            height=42, corner_radius=12,
            border_width=1, border_color=self.tokens["border"],
            fg_color=self.tokens["surface"], text_color=self.tokens["text_primary"],
            placeholder_text_color=self.tokens["text_muted"],
            font=ctk.CTkFont(family=FONT_FAMILY, size=11)
        )
        self.entry_url.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.entry_url.bind("<Return>", lambda _event: self.trigger_analyze())

        btn_paste = ctk.CTkButton(
            url_row, text="Paste", width=70, height=42, corner_radius=12,
            font=ctk.CTkFont(family=FONT_FAMILY_BOLD, size=11),
            fg_color=self.tokens["surface_elevated"], hover_color=self.tokens["surface_hover"],
            border_width=1, border_color=self.tokens["border"],
            text_color=self.tokens["text_primary"], command=self.paste_from_clipboard
        )
        btn_paste.pack(side="left", padx=(0, 6))
        CTkTooltip(btn_paste, "Paste link from clipboard and check it.")

        self.btn_analyze = ctk.CTkButton(
            url_row, text="Check", width=76, height=42, corner_radius=12,
            font=ctk.CTkFont(family=FONT_FAMILY_BOLD, size=11),
            fg_color=self.tokens["surface_elevated"], hover_color=self.tokens["surface_hover"],
            border_width=1, border_color=self.tokens["border_strong"],
            text_color=self.tokens["text_primary"], command=self.trigger_analyze
        )
        self.btn_analyze.pack(side="left", padx=(0, 6))
        CTkTooltip(self.btn_analyze, "Check link details before downloading.")

        btn_clear = ctk.CTkButton(
            url_row, text="Clear", width=62, height=42, corner_radius=12,
            font=ctk.CTkFont(family=FONT_FAMILY, size=10),
            fg_color="transparent", hover_color=self.tokens["surface_elevated"],
            border_width=1, border_color=self.tokens["border"],
            text_color=self.tokens["text_muted"], command=self.clear_url_input
        )
        btn_clear.pack(side="left")
        CTkTooltip(btn_clear, "Clear the link field.")

        # Inline inspected preview inside Tile 01 (hidden until a link is checked — zero nested card)
        self.frame_analysis = ctk.CTkFrame(tile_source, fg_color="transparent")

        self.lbl_an_title = ctk.CTkLabel(
            self.frame_analysis, text="",
            font=ctk.CTkFont(family=FONT_FAMILY_BOLD, size=12),
            text_color=self.tokens["text_primary"], anchor="w", justify="left", wraplength=740
        )
        self.lbl_an_title.pack(fill="x", padx=18, pady=(0, 6))

        self.scope_row = ctk.CTkFrame(self.frame_analysis, fg_color="transparent")
        self.btn_scope_single = ctk.CTkButton(
            self.scope_row, text="This video", width=116, height=28, corner_radius=14,
            font=ctk.CTkFont(family=FONT_FAMILY_BOLD, size=10),
            fg_color=self.tokens["accent"], hover_color=self.tokens["accent_hover"],
            text_color=self.tokens["accent_text_dark"], command=lambda: self.switch_scope("single")
        )
        self.btn_scope_single.pack(side="left", padx=(0, 6))

        self.btn_scope_playlist = ctk.CTkButton(
            self.scope_row, text="Full playlist", width=116, height=28, corner_radius=14,
            font=ctk.CTkFont(family=FONT_FAMILY, size=10),
            fg_color=self.tokens["surface_elevated"], hover_color=self.tokens["surface_hover"],
            border_width=1, border_color=self.tokens["border"],
            text_color=self.tokens["text_secondary"], command=lambda: self.switch_scope("playlist")
        )
        self.btn_scope_playlist.pack(side="left")

        self.chips_row = ctk.CTkFrame(self.frame_analysis, fg_color="transparent")
        self.chips_row.pack(fill="x", padx=18, pady=(0, 14))
        self.chip_items = self.create_metric_pill(self.chips_row, "ITEMS", "0")
        self.chip_duration = self.create_metric_pill(self.chips_row, "LENGTH", "--")
        self.chip_size = self.create_metric_pill(self.chips_row, "SIZE", "--")
        self.chip_spec = self.create_metric_pill(self.chips_row, "OUTPUT", "MP4")
        self.frame_analysis.pack_forget()

        # -------- ROW 2: SPLIT 2-COLUMN BENTO (02 FORMAT + 03 TRANSFER) --------
        mid_grid = ctk.CTkFrame(right_stack, corner_radius=0, fg_color="transparent")
        mid_grid.grid(row=1, column=0, sticky="ew", pady=(0, 14))
        mid_grid.grid_columnconfigure(0, weight=6)  # Tile 02: FORMAT & SAVE
        mid_grid.grid_columnconfigure(1, weight=4)  # Tile 03: TRANSFER DIAL

        # --- BENTO TILE 02: FORMAT & TRANSPORT ---
        tile_format = ctk.CTkFrame(
            mid_grid, corner_radius=18,
            fg_color=self.tokens["tile"],
            border_width=1, border_color=self.tokens["border"]
        )
        tile_format.grid(row=0, column=0, sticky="nsew", padx=(0, 14))

        fmt_hdr = ctk.CTkFrame(tile_format, fg_color="transparent")
        fmt_hdr.pack(fill="x", padx=18, pady=(14, 10))

        ctk.CTkLabel(
            fmt_hdr, text="02  FORMAT",
            font=ctk.CTkFont(family=FONT_FAMILY, size=10),
            text_color=self.tokens["text_muted"]
        ).pack(side="left")

        segmented_switcher = ctk.CTkFrame(
            fmt_hdr, corner_radius=14,
            fg_color=self.tokens["surface"],
            border_width=1, border_color=self.tokens["border"]
        )
        segmented_switcher.pack(side="right")

        self.btn_mode_video = ctk.CTkButton(
            segmented_switcher, text="Video", width=68, height=26, corner_radius=12,
            font=ctk.CTkFont(family=FONT_FAMILY_BOLD, size=10),
            fg_color=self.tokens["accent"], hover_color=self.tokens["accent_hover"],
            text_color=self.tokens["accent_text_dark"], command=lambda: self.switch_mode("video")
        )
        self.btn_mode_video.pack(side="left", padx=2, pady=2)

        self.btn_mode_audio = ctk.CTkButton(
            segmented_switcher, text="Audio", width=68, height=26, corner_radius=12,
            font=ctk.CTkFont(family=FONT_FAMILY, size=10),
            fg_color="transparent", hover_color=self.tokens["surface_hover"],
            text_color=self.tokens["text_secondary"], command=lambda: self.switch_mode("audio")
        )
        self.btn_mode_audio.pack(side="left", padx=2, pady=2)

        # Compatibility proxy for combo_format + 1-click tactile quality pills
        self.combo_format = _FormatProxy("MP4 Video · Best Available Quality")
        self.combo_format.configure(values=list(self.video_formats.keys()))

        self.quality_grid = ctk.CTkFrame(tile_format, fg_color="transparent")
        self.quality_grid.pack(fill="x", padx=18, pady=(0, 8))
        for col in range(4):
            self.quality_grid.grid_columnconfigure(col, weight=1)

        self.quality_pills = {}
        self._render_quality_pills("video")

        self.lbl_format_hint = ctk.CTkLabel(
            tile_format, text="Plays everywhere · H.264 MP4 ready for After Effects",
            font=ctk.CTkFont(family=FONT_FAMILY, size=10),
            text_color=self.tokens["text_muted"], anchor="w"
        )
        self.lbl_format_hint.pack(fill="x", padx=18, pady=(0, 12))

        # Compact Save Location + Limit row
        save_row = ctk.CTkFrame(tile_format, fg_color="transparent")
        save_row.pack(fill="x", padx=18, pady=(0, 8))
        save_row.grid_columnconfigure(0, weight=3)
        save_row.grid_columnconfigure(1, weight=0)
        save_row.grid_columnconfigure(2, weight=1)

        initial_dest = load_saved_destination()
        self.entry_dest = ctk.CTkEntry(
            save_row, height=34, corner_radius=10,
            border_width=1, border_color=self.tokens["border"],
            fg_color=self.tokens["surface"], text_color=self.tokens["text_secondary"],
            font=ctk.CTkFont(family=FONT_FAMILY, size=10)
        )
        self.entry_dest.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        self.entry_dest.insert(0, initial_dest)
        self.entry_dest.bind("<FocusOut>", lambda _event: save_destination(self.entry_dest.get().strip()))

        btn_browse = ctk.CTkButton(
            save_row, text="Folder", width=66, height=34, corner_radius=10,
            font=ctk.CTkFont(family=FONT_FAMILY_BOLD, size=10),
            fg_color=self.tokens["surface_elevated"], hover_color=self.tokens["surface_hover"],
            border_width=1, border_color=self.tokens["border"],
            text_color=self.tokens["text_primary"], command=self.browse_folder
        )
        btn_browse.grid(row=0, column=1, padx=(0, 6))
        CTkTooltip(btn_browse, "Pick where files are saved.")

        self.entry_limit = ctk.CTkEntry(
            save_row, placeholder_text="Max items", height=34, corner_radius=10,
            border_width=1, border_color=self.tokens["border"],
            fg_color=self.tokens["surface"], text_color=self.tokens["text_primary"],
            placeholder_text_color=self.tokens["text_muted"],
            font=ctk.CTkFont(family=FONT_FAMILY, size=10)
        )
        self.entry_limit.grid(row=0, column=2, sticky="ew")

        self.var_ignore_dups = ctk.BooleanVar(value=True)
        self.chk_dups = ctk.CTkCheckBox(
            tile_format, text="Skip files I already have",
            variable=self.var_ignore_dups, corner_radius=5, checkbox_width=18, checkbox_height=18,
            font=ctk.CTkFont(family=FONT_FAMILY, size=10), text_color=self.tokens["text_secondary"],
            fg_color=self.tokens["signal"], hover_color=self.tokens["signal_hover"],
            checkmark_color="#FFFFFF", border_color=self.tokens["border_strong"]
        )
        self.chk_dups.pack(anchor="w", padx=18, pady=(0, 14))

        # Hardware Transport Control Row (Signal red-orange Download pill + circular Pause / Stop)
        action_row = ctk.CTkFrame(tile_format, fg_color="transparent")
        action_row.pack(fill="x", padx=18, pady=(0, 16))

        self.btn_download = ctk.CTkButton(
            action_row, text="DOWNLOAD", height=44, corner_radius=22,
            font=ctk.CTkFont(family=FONT_DOT, size=15, weight="bold"),
            fg_color=self.tokens["signal"], hover_color=self.tokens["signal_hover"],
            text_color="#FFFFFF", command=self.start_download
        )
        self.btn_download.pack(side="left", fill="x", expand=True, padx=(0, 10))
        CTkTooltip(self.btn_download, "Start downloading.")

        self.btn_pause = ctk.CTkButton(
            action_row, text="" if self.icon_pause else "II", image=self.icon_pause, width=44, height=44, corner_radius=22,
            font=ctk.CTkFont(family=FONT_FAMILY_BOLD, size=11),
            fg_color=self.tokens["surface"], hover_color=self.tokens["surface_hover"],
            border_width=1, border_color=self.tokens["border_strong"],
            text_color=self.tokens["text_primary"], state="disabled", command=self.toggle_pause
        )
        self.btn_pause.pack(side="left", padx=(0, 8))
        CTkTooltip(self.btn_pause, "Pause or resume.")

        self.btn_terminate = ctk.CTkButton(
            action_row, text="" if self.icon_terminate else "X", image=self.icon_terminate, width=44, height=44, corner_radius=22,
            font=ctk.CTkFont(family=FONT_FAMILY_BOLD, size=11),
            fg_color=self.tokens["surface"], hover_color=self.tokens["signal_subtle"],
            border_width=1, border_color=self.tokens["border_strong"],
            text_color=self.tokens["text_primary"], state="disabled", command=self.terminate_download
        )
        self.btn_terminate.pack(side="left")
        CTkTooltip(self.btn_terminate, "Stop this download.")
        self.btn_stop = self.btn_terminate

        # --- BENTO TILE 03: LIVE DOT-MATRIX TRANSFER DIAL ---
        tile_transfer = ctk.CTkFrame(
            mid_grid, corner_radius=18,
            fg_color=self.tokens["tile"],
            border_width=1, border_color=self.tokens["border"]
        )
        tile_transfer.grid(row=0, column=1, sticky="nsew")

        tr_hdr = ctk.CTkFrame(tile_transfer, fg_color="transparent")
        tr_hdr.pack(fill="x", padx=18, pady=(14, 4))

        ctk.CTkLabel(
            tr_hdr, text="03  TRANSFER",
            font=ctk.CTkFont(family=FONT_FAMILY, size=10),
            text_color=self.tokens["text_muted"]
        ).pack(side="left")

        self.lbl_progress_meta = ctk.CTkLabel(
            tr_hdr, text="0%",
            font=ctk.CTkFont(family=FONT_DOT, size=13, weight="bold"),
            text_color=self.tokens["signal"]
        )
        self.lbl_progress_meta.pack(side="right")

        # Centered Dot-Matrix Radial Progress Dial
        dial_wrap = ctk.CTkFrame(tile_transfer, fg_color="transparent")
        dial_wrap.pack(pady=(2, 2))
        self.dot_dial = DotMatrixDial(dial_wrap, size=136, bg=self.tokens["tile"])
        self.dot_dial.pack()

        # Dot-Matrix Signal Equalizer Strip (generous 18px side margins)
        bars_wrap = ctk.CTkFrame(tile_transfer, fg_color="transparent")
        bars_wrap.pack(pady=(2, 8), padx=18)
        self.dot_bars = DotMatrixBars(bars_wrap, width=168, height=34, bg=self.tokens["tile"])
        self.dot_bars.pack()

        self.progress_bar = _ProgressProxy(self.dot_dial, self.dot_bars)

        # Bottom Hardware Telemetry Strip (Status, Speed, ETA)
        self.lbl_progress_status = ctk.CTkLabel(
            tile_transfer, text="Ready",
            font=ctk.CTkFont(family=FONT_FAMILY, size=10),
            text_color=self.tokens["text_secondary"]
        )
        self.lbl_progress_status.pack(fill="x", padx=18, pady=(0, 4))

        hud_row = ctk.CTkFrame(tile_transfer, fg_color="transparent")
        hud_row.pack(fill="x", padx=18, pady=(0, 14))
        hud_row.grid_columnconfigure(0, weight=1)
        hud_row.grid_columnconfigure(1, weight=1)

        self.lbl_hud_speed = ctk.CTkLabel(
            hud_row, text="SPEED: --",
            font=ctk.CTkFont(family=FONT_FAMILY, size=9),
            text_color=self.tokens["text_muted"], anchor="w"
        )
        self.lbl_hud_speed.grid(row=0, column=0, sticky="w")

        self.lbl_hud_eta = ctk.CTkLabel(
            hud_row, text="ETA: --",
            font=ctk.CTkFont(family=FONT_FAMILY, size=9),
            text_color=self.tokens["text_muted"], anchor="e"
        )
        self.lbl_hud_eta.grid(row=0, column=1, sticky="e")

        # -------- BENTO TILE 05: COMPACT ACTIVITY LOG --------
        tile_log = ctk.CTkFrame(
            right_stack, corner_radius=18,
            fg_color=self.tokens["tile"],
            border_width=1, border_color=self.tokens["border"]
        )
        tile_log.grid(row=2, column=0, sticky="nsew")
        tile_log.grid_columnconfigure(0, weight=1)
        tile_log.grid_rowconfigure(1, weight=1)

        console_toolbar = ctk.CTkFrame(tile_log, fg_color="transparent", height=28)
        console_toolbar.grid(row=0, column=0, sticky="ew", padx=18, pady=(10, 4))
        console_toolbar.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            console_toolbar, text="05  LOG",
            font=ctk.CTkFont(family=FONT_FAMILY, size=10),
            text_color=self.tokens["text_muted"]
        ).grid(row=0, column=0, sticky="w")

        btn_clear_logs = ctk.CTkButton(
            console_toolbar, text="Clear", width=48, height=22, corner_radius=11,
            font=ctk.CTkFont(family=FONT_FAMILY, size=9),
            fg_color="transparent", hover_color=self.tokens["surface_elevated"],
            text_color=self.tokens["text_muted"], command=self.clear_logs
        )
        btn_clear_logs.grid(row=0, column=1, sticky="e")

        self.txt_terminal = ctk.CTkTextbox(
            tile_log, corner_radius=12, fg_color=self.tokens["surface"], text_color="#C8C8CE",
            border_width=1, border_color=self.tokens["border"],
            font=ctk.CTkFont(family=FONT_FAMILY, size=10),
            activate_scrollbars=True
        )
        self.txt_terminal.grid(row=1, column=0, sticky="nsew", padx=14, pady=(0, 14))

        self.append_log("Ready. Paste any link to start.")

    def _render_quality_pills(self, mode):
        """Render tactile 1-click quality pills for the active Video or Audio mode."""
        for w in self.quality_grid.winfo_children():
            w.destroy()
        self.quality_pills = {}

        if mode == "video":
            items = [
                ("Best", "MP4 Video · Best Available Quality"),
                ("1080p", "MP4 Video · 1080p Full HD"),
                ("720p", "MP4 Video · 720p HD"),
                ("480p", "MP4 Video · 480p"),
            ]
        else:
            items = [
                ("320k", "MP3 · Maximum Quality (320 kbps)"),
                ("192k", "MP3 · High Quality (192 kbps)"),
                ("128k", "MP3 · Standard / USB (128 kbps CBR, 44.1kHz, ID3v2.3)"),
                ("M4A", "M4A · Original Audio Stream"),
            ]

        active_label = self.combo_format.get()
        if active_label not in [lbl for _, lbl in items]:
            active_label = items[0][1]
            self.combo_format.set(active_label)

        for idx, (short_txt, full_label) in enumerate(items):
            is_sel = (full_label == active_label)
            btn = ctk.CTkButton(
                self.quality_grid,
                text=short_txt,
                height=34,
                corner_radius=10,
                font=ctk.CTkFont(family=FONT_FAMILY_BOLD if is_sel else FONT_FAMILY, size=10),
                fg_color=self.tokens["accent"] if is_sel else self.tokens["surface"],
                hover_color=self.tokens["accent_hover"] if is_sel else self.tokens["surface_hover"],
                border_width=0 if is_sel else 1,
                border_color=self.tokens["border"],
                text_color=self.tokens["accent_text_dark"] if is_sel else self.tokens["text_secondary"],
                command=lambda lbl=full_label: self._select_quality_pill(lbl),
            )
            btn.grid(row=0, column=idx, sticky="ew", padx=(0 if idx == 0 else 6, 0))
            self.quality_pills[full_label] = btn

    def _select_quality_pill(self, full_label):
        self.combo_format.set(full_label)
        for lbl, btn in self.quality_pills.items():
            is_sel = (lbl == full_label)
            btn.configure(
                font=ctk.CTkFont(family=FONT_FAMILY_BOLD if is_sel else FONT_FAMILY, size=10),
                fg_color=self.tokens["accent"] if is_sel else self.tokens["surface"],
                hover_color=self.tokens["accent_hover"] if is_sel else self.tokens["surface_hover"],
                border_width=0 if is_sel else 1,
                text_color=self.tokens["accent_text_dark"] if is_sel else self.tokens["text_secondary"],
            )
        self.on_format_changed(full_label)

    def create_metric_pill(self, parent, label, initial_val):
        """Minimalist inline hardware telemetry readout (label + crisp Doto/mono value)."""
        item = ctk.CTkFrame(parent, fg_color="transparent")
        item.pack(side="left", padx=(0, 18), pady=1)

        ctk.CTkLabel(
            item, text=label,
            font=ctk.CTkFont(family=FONT_FAMILY, size=9),
            text_color=self.tokens["text_muted"]
        ).pack(side="left", padx=(0, 6))

        val_lbl = ctk.CTkLabel(
            item, text=initial_val,
            font=ctk.CTkFont(family=FONT_FAMILY_BOLD, size=10),
            text_color=self.tokens["text_primary"]
        )
        val_lbl.pack(side="left")
        return val_lbl

    # ---------------- Download Manager Methods ----------------

    def add_manager_item(self, item_id, title, status_text, format_label="", filepath=None):
        """Add or update an item in the 04 LIBRARY bento tile."""
        if hasattr(self, 'lbl_dm_empty') and self.lbl_dm_empty.winfo_exists():
            self.lbl_dm_empty.pack_forget()

        if item_id in self.manager_items:
            data = self.manager_items[item_id]
            data["status_lbl"].configure(text=status_text)
            if "Saved" in status_text or "Done" in status_text:
                data["status_lbl"].configure(text_color=self.tokens["emerald"])
            elif "Downloading" in status_text:
                data["status_lbl"].configure(text_color=self.tokens["signal"])
            elif "Terminated" in status_text or "Stopped" in status_text:
                data["status_lbl"].configure(text_color=self.tokens["amber"])
            elif "Failed" in status_text:
                data["status_lbl"].configure(text_color=self.tokens["danger"])
            else:
                data["status_lbl"].configure(text_color=self.tokens["text_muted"])
            if filepath:
                data["path"] = filepath
            return

        card = ctk.CTkFrame(
            self.scroll_manager, corner_radius=12,
            fg_color=self.tokens["surface"],
            border_width=1, border_color=self.tokens["border"]
        )
        card.pack(fill="x", padx=4, pady=4)

        t_short = title if len(title) <= 28 else title[:26] + "..."
        lbl_t = ctk.CTkLabel(
            card, text=t_short,
            font=ctk.CTkFont(family=FONT_FAMILY_BOLD, size=10),
            text_color=self.tokens["text_primary"], anchor="w"
        )
        lbl_t.pack(fill="x", padx=10, pady=(8, 2))

        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(fill="x", padx=10, pady=(0, 6))

        fmt_short = format_label.split("·")[0].strip() if "·" in format_label else (format_label[:12] if format_label else "Media")
        ctk.CTkLabel(
            row, text=fmt_short,
            font=ctk.CTkFont(family=FONT_FAMILY, size=9),
            text_color=self.tokens["text_muted"], anchor="w"
        ).pack(side="left")

        status_color = self.tokens["emerald"] if "Saved" in status_text else self.tokens["signal"]
        lbl_status = ctk.CTkLabel(
            row, text=status_text,
            font=ctk.CTkFont(family=FONT_FAMILY_BOLD, size=9),
            text_color=status_color, anchor="e"
        )
        lbl_status.pack(side="right")

        act_row = ctk.CTkFrame(card, fg_color="transparent")
        act_row.pack(fill="x", padx=10, pady=(0, 8))

        btn_open_file = ctk.CTkButton(
            act_row, text="Open", height=26, corner_radius=13,
            font=ctk.CTkFont(family=FONT_FAMILY_BOLD, size=9),
            fg_color=self.tokens["surface_elevated"], hover_color=self.tokens["surface_hover"],
            border_width=1, border_color=self.tokens["border"],
            text_color=self.tokens["text_primary"],
            command=lambda i=item_id: self.open_manager_file(i)
        )
        btn_open_file.pack(side="left", fill="x", expand=True, padx=(0, 5))

        btn_open_folder = ctk.CTkButton(
            act_row, text="Folder", height=26, corner_radius=13,
            font=ctk.CTkFont(family=FONT_FAMILY, size=9),
            fg_color="transparent", hover_color=self.tokens["surface_hover"],
            border_width=1, border_color=self.tokens["border"],
            text_color=self.tokens["text_secondary"],
            command=lambda i=item_id: self.open_manager_folder(i)
        )
        btn_open_folder.pack(side="left", fill="x", expand=True)

        card.bind("<Double-Button-1>", lambda _e, i=item_id: self.open_manager_folder(i))
        lbl_t.bind("<Double-Button-1>", lambda _e, i=item_id: self.open_manager_file(i))

        self.manager_items[item_id] = {
            "card": card,
            "status_lbl": lbl_status,
            "path": filepath,
            "btn_open_file": btn_open_file,
            "btn_open_folder": btn_open_folder
        }

        self.update_manager_count()

    def update_manager_count(self):
        count = len(self.manager_items)
        self.lbl_dm_count.configure(text=f"{count:02d}")

    def clear_manager_list(self):
        for data in self.manager_items.values():
            data["card"].destroy()
        self.manager_items.clear()
        self.lbl_dm_count.configure(text="00")
        self.lbl_dm_empty.pack(pady=56)

    def open_current_destination(self):
        p = self.entry_dest.get().strip() or get_default_download_dir()
        try:
            os.makedirs(p, exist_ok=True)
            os.startfile(p)
        except Exception:
            messagebox.showinfo("Notice", f"Unable to open destination folder:\n{p}")

    def open_manager_file(self, item_id):
        """Open the downloaded media file with the system default player."""
        data = self.manager_items.get(item_id, {})
        target = data.get("path")
        if not target or not os.path.exists(target):
            dest = self.entry_dest.get().strip() or get_default_download_dir()
            for ext in ['.mp4', '.mp3', '.m4a', '.mkv', '.webm']:
                cand = os.path.join(dest, f"{item_id}{ext}")
                if os.path.exists(cand):
                    target = cand
                    data["path"] = cand
                    break
                cand_plain = os.path.join(dest, item_id)
                if os.path.exists(cand_plain):
                    target = cand_plain
                    data["path"] = cand_plain
                    break

        if target and os.path.exists(target):
            try:
                os.startfile(os.path.normpath(target))
            except Exception as e:
                messagebox.showerror("Error", f"Failed to open media file:\n{e}")
        else:
            messagebox.showinfo("Notice", "The media file is still downloading or was moved from destination.")

    def open_manager_folder(self, item_id):
        """Reveal and select the file in Windows File Explorer without sticking or freezing."""
        data = self.manager_items.get(item_id, {})
        target = data.get("path")
        dest = self.entry_dest.get().strip() or get_default_download_dir()

        if not target or not os.path.exists(target):
            for ext in ['.mp4', '.mp3', '.m4a', '.mkv', '.webm']:
                cand = os.path.join(dest, f"{item_id}{ext}")
                if os.path.exists(cand):
                    target = cand
                    data["path"] = cand
                    break

        if target and os.path.exists(target):
            try:
                import subprocess
                subprocess.Popen(f'explorer /select,"{os.path.normpath(target)}"')
                return
            except Exception:
                pass

        target_dir = os.path.dirname(target) if (target and os.path.exists(os.path.dirname(target))) else dest
        try:
            os.makedirs(target_dir, exist_ok=True)
            os.startfile(os.path.normpath(target_dir))
        except Exception as e:
            messagebox.showerror("Error", f"Failed to open destination folder:\n{e}")

    def locate_file(self, filepath):
        """Locate file or folder (double click handler)."""
        if filepath and os.path.exists(filepath):
            try:
                import subprocess
                subprocess.Popen(f'explorer /select,"{os.path.normpath(filepath)}"')
            except Exception:
                self.open_current_destination()
        else:
            self.open_current_destination()

    def load_initial_downloads(self):
        """Populate the download manager with existing recent downloads from destination folder."""
        dest = self.entry_dest.get().strip() or get_default_download_dir()
        try:
            if os.path.exists(dest):
                files = [f for f in os.listdir(dest) if f.lower().endswith(('.mp3', '.m4a', '.mp4', '.mkv', '.webm'))]
                # Sort by modification time descending
                files.sort(key=lambda f: os.path.getmtime(os.path.join(dest, f)), reverse=True)
                for f in files[:15]:
                    full_p = os.path.join(dest, f)
                    f_lower = f.lower()
                    if f_lower.endswith(('.mp4', '.mkv', '.webm', '.mov')):
                        if '[best]' in f_lower: fmt_tag = "MP4 · Best"
                        elif '[1080p]' in f_lower: fmt_tag = "MP4 · 1080p"
                        elif '[720p]' in f_lower: fmt_tag = "MP4 · 720p"
                        elif '[480p]' in f_lower: fmt_tag = "MP4 · 480p"
                        else: fmt_tag = "MP4 Video"
                    else:
                        if '[320k]' in f_lower: fmt_tag = "MP3 · 320k"
                        elif '[192k]' in f_lower: fmt_tag = "MP3 · 192k"
                        elif '[128k]' in f_lower: fmt_tag = "MP3 · 128k"
                        elif f_lower.endswith('.m4a'): fmt_tag = "AAC M4A"
                        else: fmt_tag = "MP3 Audio"
                    self.add_manager_item(f, f, "Saved", fmt_tag, full_p)
        except Exception:
            pass

    # ---------------- UI Event Handlers ----------------

    def switch_mode(self, mode):
        """Toggle between Video and Audio mode."""
        self.current_mode = mode
        if mode == "video":
            self.btn_mode_video.configure(
                fg_color=self.tokens["accent"],
                hover_color=self.tokens["accent_hover"],
                text_color=self.tokens["accent_text_dark"],
                font=ctk.CTkFont(family=FONT_FAMILY_BOLD, size=10)
            )
            self.btn_mode_audio.configure(
                fg_color="transparent",
                hover_color=self.tokens["surface_hover"],
                text_color=self.tokens["text_secondary"],
                font=ctk.CTkFont(family=FONT_FAMILY, size=10)
            )
            self.combo_format.configure(values=list(self.video_formats.keys()))
            self.combo_format.set("MP4 Video · Best Available Quality")
            self._render_quality_pills("video")
            self.on_format_changed("MP4 Video · Best Available Quality")
        else:
            self.btn_mode_audio.configure(
                fg_color=self.tokens["accent"],
                hover_color=self.tokens["accent_hover"],
                text_color=self.tokens["accent_text_dark"],
                font=ctk.CTkFont(family=FONT_FAMILY_BOLD, size=10)
            )
            self.btn_mode_video.configure(
                fg_color="transparent",
                hover_color=self.tokens["surface_hover"],
                text_color=self.tokens["text_secondary"],
                font=ctk.CTkFont(family=FONT_FAMILY, size=10)
            )
            self.combo_format.configure(values=list(self.audio_formats.keys()))
            self.combo_format.set("MP3 · Maximum Quality (320 kbps)")
            self._render_quality_pills("audio")
            self.on_format_changed("MP3 · Maximum Quality (320 kbps)")

    def paste_from_clipboard(self):
        try:
            txt = self.clipboard_get().strip()
            if txt:
                self.entry_url.delete(0, "end")
                self.entry_url.insert(0, txt)
                if txt.startswith("http://") or txt.startswith("https://"):
                    self.trigger_analyze()
        except Exception:
            pass

    def clean_url_input(self):
        url = self.entry_url.get().strip()
        if url:
            cleaned = clean_url(url, remove_playlist=True)
            self.entry_url.delete(0, "end")
            self.entry_url.insert(0, cleaned)
            self.append_log("[SYS] URL sanitized: stripped tracking parameters & mix radio playlist.")
            self.trigger_analyze()

    def clear_url_input(self):
        self.entry_url.delete(0, "end")
        self.current_analysis = None
        self.single_cache = None
        self.playlist_cache = None
        self.frame_analysis.pack_forget()
        if hasattr(self, "lbl_an_badge"):
            self.lbl_an_badge.configure(text="Waiting for a link", text_color=self.tokens["text_muted"])
        self.append_log("Cleared link.")

    def switch_scope(self, scope):
        if not self.current_analysis or not self.current_analysis.get("has_both"):
            return
        url = self.current_analysis.get("original_url") or self.entry_url.get().strip()
        if scope == "single":
            self.current_analysis["active_scope"] = "single"
            self.btn_scope_single.configure(
                fg_color=self.tokens["gold"],
                hover_color=self.tokens["gold_hover"],
                text_color=self.tokens["gold_text_dark"]
            )
            self.btn_scope_playlist.configure(
                fg_color=self.tokens["surface_elevated"],
                hover_color=self.tokens["surface_hover"],
                text_color=self.tokens["text_secondary"]
            )
            if self.single_cache:
                self.current_analysis = self.single_cache
                self.update_analysis_meta(self.single_cache)
        else:
            self.current_analysis["active_scope"] = "playlist"
            self.btn_scope_single.configure(
                fg_color=self.tokens["surface_elevated"],
                hover_color=self.tokens["surface_hover"],
                text_color=self.tokens["text_secondary"]
            )
            self.btn_scope_playlist.configure(
                fg_color=self.tokens["gold"],
                hover_color=self.tokens["gold_hover"],
                text_color=self.tokens["gold_text_dark"]
            )
            if self.playlist_cache:
                self.current_analysis = self.playlist_cache
                self.update_analysis_meta(self.playlist_cache)
            else:
                self.lbl_an_title.configure(text="Fetching full playlist metadata...")
                def worker():
                    try:
                        res = self.fetch_analysis(url, scope="playlist")
                        self.playlist_cache = res
                        self.after(0, lambda: self.on_playlist_loaded(res))
                    except Exception as e:
                        self.after(0, lambda: self.append_log(f"[ERR] Failed to load playlist: {e}"))
                threading.Thread(target=worker, daemon=True).start()

    def on_playlist_loaded(self, res):
        if self.current_analysis and self.current_analysis.get("active_scope") == "playlist":
            self.current_analysis = res
            self.update_analysis_meta(res)
            self.append_log(f"[OK] Full playlist loaded: '{res['title']}' ({res['track_count']} item(s), {res['duration_str']})")

    def on_format_changed(self, choice):
        selected_code = self.all_formats.get(choice, "video_best")

        if selected_code.startswith("video_"):
            q_txt = selected_code.replace("video_", "").upper()
            self.lbl_format_hint.configure(
                text=f"{q_txt} MP4 · H.264 + AAC-LC · works in After Effects and all players"
            )
        else:
            if selected_code == "mp3_speaker":
                self.lbl_format_hint.configure(
                    text="128k MP3 · plain filenames for car stereos and USB players"
                )
            elif selected_code == "m4a":
                self.lbl_format_hint.configure(text="Original M4A audio without re-encoding")
            else:
                self.lbl_format_hint.configure(text=f"{selected_code.replace('mp3_', '')}k MP3 · 44.1 kHz stereo")

        if self.current_analysis:
            self.update_analysis_meta(self.current_analysis)

    def set_destination(self, path):
        norm_path = os.path.normpath(path)
        self.entry_dest.delete(0, "end")
        self.entry_dest.insert(0, norm_path)
        save_destination(norm_path)
        self.append_log(f"[DIR] Destination set: {norm_path}")

    def browse_folder(self):
        curr = self.entry_dest.get().strip() or get_default_download_dir()
        selected = filedialog.askdirectory(initialdir=curr, title="Select Download Folder")
        if selected:
            self.set_destination(selected)

    def append_log(self, msg):
        self.log_queue.put(msg)

    def poll_log_queue(self):
        while not self.log_queue.empty():
            msg = self.log_queue.get_nowait()
            t_str = time.strftime("%H:%M:%S")
            self.txt_terminal.insert("end", f"[{t_str}] {msg}\n")
            self.txt_terminal.see("end")
        self.after(80, self.poll_log_queue)

    def clear_logs(self):
        self.txt_terminal.delete("1.0", "end")
        self.append_log("[SYS] Activity log cleared.")

    # ---------------- Link Analysis (Universal) ----------------

    def trigger_analyze(self):
        url = self.entry_url.get().strip()
        if not url:
            messagebox.showwarning("Notice", "Please paste a video or audio link first.")
            return

        platform_name = detect_platform(url)
        self.btn_analyze.configure(state="disabled", text="Checking")
        self.lbl_an_badge.configure(text=f"Checking {platform_name}...", text_color=self.tokens["signal"])
        self.append_log(f"Checking {platform_name} link...")

        def worker():
            try:
                res = self.fetch_analysis(url, scope="single")
                self.after(0, lambda: self.on_analysis_success(res))
            except Exception as e:
                self.after(0, lambda: self.on_analysis_error(str(e)))

        self.analysis_thread = threading.Thread(target=worker, daemon=True)
        self.analysis_thread.start()

    def fetch_analysis(self, url, scope=None):
        platform = detect_platform(url)
        target_url = url
        muka_title = None
        if platform == "MukaPlay":
            resolved_url, muka_title = resolve_mukaplay_url(url)
            if resolved_url:
                target_url = resolved_url

        parsed = parse_url_structure(target_url)

        active_scope = "single"
        if parsed["has_both"]:
            if scope == "playlist":
                active_scope = "playlist"
                target_url = url
            else:
                active_scope = "single"
                target_url = parsed["clean_video_url"]
        elif scope == "single" and parsed["clean_video_url"]:
            active_scope = "single"
            target_url = parsed["clean_video_url"]

        ydl_opts = {
            'quiet': True,
            'extract_flat': (active_scope == "playlist"),
            'http_headers': {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36'
            }
        }
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(target_url, download=False)
            is_playlist = 'entries' in info and bool(info.get('entries'))
            entries = [e for e in info.get('entries', []) if e] if is_playlist else [info]

            valid = []
            total_dur = 0
            for e in entries:
                if not e:
                    continue
                t = e.get('title') or info.get('title') or muka_title or f"{platform} Media"
                dur = e.get('duration') or 0
                item_url = e.get('webpage_url') or e.get('url') or e.get('original_url')
                if not item_url:
                    if ('youtube' in url.lower() or 'youtu.be' in url.lower()) and e.get('id'):
                        item_url = f"https://www.youtube.com/watch?v={e['id']}"
                    else:
                        item_url = target_url
                valid.append({
                    'id': e.get('id') or str(len(valid) + 1),
                    'title': t,
                    'duration': dur,
                    'url': item_url,
                    'platform': platform
                })
                total_dur += dur

            total_hours = total_dur / 3600
            if total_hours >= 1:
                dur_str = f"{int(total_hours)}h {int((total_dur%3600)/60)}m"
            elif total_dur >= 60:
                dur_str = f"{int(total_dur/60)}m {int(total_dur%60)}s"
            elif total_dur > 0:
                dur_str = f"{int(total_dur)}s"
            else:
                dur_str = "Media Clip"

            media_title = info.get('title') or muka_title or (valid[0]['title'] if valid else f"{platform} Media")

            return {
                "title": media_title,
                "platform": platform,
                "is_playlist": is_playlist,
                "has_both": parsed["has_both"],
                "is_mix": parsed["is_mix"],
                "active_scope": active_scope,
                "clean_video_url": parsed["clean_video_url"],
                "playlist_id": parsed["playlist_id"],
                "original_url": url,
                "target_url": target_url,
                "track_count": len(valid),
                "duration_str": dur_str,
                "total_duration": total_dur,
                "items": valid
            }

    def on_analysis_success(self, res):
        self.current_analysis = res
        self.single_cache = res
        self.btn_analyze.configure(state="normal", text="Check")
        self.frame_analysis.pack(fill="x", after=self.url_row)

        if res.get("has_both"):
            self.scope_row.pack(fill="x", padx=18, pady=(0, 8))
            self.btn_scope_single.configure(
                fg_color=self.tokens["accent"],
                text_color=self.tokens["accent_text_dark"]
            )
            self.btn_scope_playlist.configure(
                fg_color=self.tokens["surface_elevated"],
                text_color=self.tokens["text_secondary"]
            )
        else:
            self.scope_row.pack_forget()

        self.update_analysis_meta(res)
        self.append_log(f"Found {res['platform']} media: {res['title']} ({res['duration_str']})")

    def update_analysis_meta(self, res):
        chosen_format = self.all_formats.get(self.combo_format.get(), "video_best")
        dur = res["total_duration"]
        platform = res.get("platform", "Media")

        if chosen_format.startswith("video_"):
            if chosen_format in ("video_720", "video_480"):
                mb = max(5.0, (320000 * max(10, dur)) / (1024 * 1024))
            else:
                mb = max(10.0, (580000 * max(10, dur)) / (1024 * 1024))
            est_str = f"{mb/1024:.2f} GB" if mb >= 1024 else f"{mb:.1f} MB"
            profile_str = f"{chosen_format.replace('video_', '').upper()} MP4"
        elif chosen_format == "mp3_320":
            mb = max(2.0, (40000 * max(10, dur)) / (1024 * 1024))
            est_str = f"{mb/1024:.2f} GB" if mb >= 1024 else f"{mb:.1f} MB"
            profile_str = "320k MP3"
        elif chosen_format == "mp3_192":
            mb = max(1.5, (24000 * max(10, dur)) / (1024 * 1024))
            est_str = f"{mb/1024:.2f} GB" if mb >= 1024 else f"{mb:.1f} MB"
            profile_str = "192k MP3"
        elif chosen_format == "m4a":
            mb = max(1.0, (16000 * max(10, dur)) / (1024 * 1024))
            est_str = f"{mb/1024:.2f} GB" if mb >= 1024 else f"{mb:.1f} MB"
            profile_str = "AAC M4A"
        else:
            mb = max(1.0, (16000 * max(10, dur)) / (1024 * 1024))
            est_str = f"{mb/1024:.2f} GB" if mb >= 1024 else f"{mb:.1f} MB"
            profile_str = "128k CBR MP3"

        self.lbl_an_badge.configure(text=f"{platform} · Ready", text_color=self.tokens["emerald"])
        self.lbl_an_title.configure(text=res['title'])
        self.chip_items.configure(text=f"{res['track_count']}")
        self.chip_duration.configure(text=res['duration_str'])
        self.chip_size.configure(text=est_str)
        self.chip_spec.configure(text=profile_str)

    def on_analysis_error(self, err):
        self.btn_analyze.configure(state="normal", text="Check")
        self.lbl_an_badge.configure(text="Could not read link", text_color=self.tokens["danger"])
        self.append_log(f"Could not read link: {err}")

    # ---------------- Universal Download Engine ----------------

    def start_download(self):
        url = self.entry_url.get().strip()
        if not url:
            messagebox.showwarning("Notice", "Please paste a media link before downloading.")
            return

        dest_dir = self.entry_dest.get().strip()
        if not dest_dir:
            dest_dir = get_default_download_dir()
        save_destination(dest_dir)

        chosen_label = self.combo_format.get()
        download_type = self.all_formats.get(chosen_label, "video_best")
        ignore_dups = self.var_ignore_dups.get()

        max_tracks = 0
        limit_txt = self.entry_limit.get().strip()
        if limit_txt.isdigit():
            max_tracks = int(limit_txt)

        self.is_downloading = True
        self.is_paused = False
        self.stop_event.clear()
        self.pause_event.set()
        self.btn_download.configure(state="disabled")
        if self.icon_pause:
            self.btn_pause.configure(state="normal", image=self.icon_pause, text="")
        else:
            self.btn_pause.configure(state="normal", text="❚❚")
        self.btn_terminate.configure(state="normal")
        self.progress_bar.set(0)
        self.lbl_progress_status.configure(text="Initializing universal download engine...")
        self.lbl_hud_speed.configure(text="SPEED: --")
        self.lbl_hud_eta.configure(text="ETA: --")
        self.lbl_progress_meta.configure(text="0%")

        params = {
            "url": url,
            "dest_dir": dest_dir,
            "download_type": download_type,
            "ignore_dups": ignore_dups,
            "max_tracks": max_tracks,
            "format_label": chosen_label
        }

        self.download_thread = threading.Thread(target=self.run_download_worker, args=(params,), daemon=True)
        self.download_thread.start()

    def toggle_pause(self):
        """Pause or resume the active download task."""
        if not self.is_downloading:
            return
        if not self.is_paused:
            self.is_paused = True
            self.pause_event.clear()
            if self.icon_resume:
                self.btn_pause.configure(image=self.icon_resume, text="")
            else:
                self.btn_pause.configure(text="▶")
            self.lbl_progress_status.configure(text="Download paused")
            self.lbl_hud_speed.configure(text="SPEED: PAUSED")
            self.lbl_hud_eta.configure(text="ETA: --")
            self.append_log("[USER] Download paused.")
        else:
            self.is_paused = False
            self.pause_event.set()
            if self.icon_pause:
                self.btn_pause.configure(image=self.icon_pause, text="")
            else:
                self.btn_pause.configure(text="❚❚")
            self.lbl_progress_status.configure(text="Resuming download...")
            self.lbl_hud_speed.configure(text="SPEED: RESUMING")
            self.append_log("[USER] Download resumed.")

    def terminate_download(self):
        """Cancel and terminate the active download, cleaning up staging files."""
        if self.is_downloading:
            self.stop_event.set()
            self.pause_event.set()
            self.append_log("[USER] Download cancellation/termination requested.")
            self.lbl_progress_status.configure(text="Terminating download...")

    # Compatibility alias
    stop_download = terminate_download

    def run_download_worker(self, params):
        url = params["url"]
        dest_dir = params["dest_dir"]
        download_type = params["download_type"]
        ignore_dups = params["ignore_dups"]
        max_tracks = params["max_tracks"]
        format_label = params.get("format_label", "")

        os.makedirs(dest_dir, exist_ok=True)

        is_video = download_type.startswith("video_")
        is_speaker = (download_type == "mp3_speaker")
        video_quality = download_type.replace("video_", "") if is_video else "best"
        bitrate = "320" if download_type == "mp3_320" else ("192" if download_type == "mp3_192" else "128")

        if is_video:
            if video_quality == 'best':
                q_tag = "Best"
                q_tier = "best"
            elif video_quality == '1080':
                q_tag = "1080p"
                q_tier = "1080"
            elif video_quality == '720':
                q_tag = "720p"
                q_tier = "720"
            elif video_quality == '480':
                q_tag = "480p"
                q_tier = "480"
            else:
                q_tag = video_quality.upper()
                q_tier = video_quality.lower()
        else:
            if download_type == "mp3_320":
                q_tag = "320k"
                q_tier = "320"
            elif download_type == "mp3_192":
                q_tag = "192k"
                q_tier = "192"
            elif download_type == "mp3_speaker":
                q_tag = "128k"
                q_tier = "128"
            elif download_type == "m4a":
                q_tag = "m4a"
                q_tier = "m4a"
            else:
                q_tag = "128k"
                q_tier = "128"

        platform = detect_platform(url)
        self.append_log(f"[QUEUE] Platform detected: {platform}")
        self.append_log(f"[QUEUE] Target directory: {dest_dir}")
        self.append_log(f"[QUEUE] Format profile: {download_type} ({q_tag})")

        # Smart target URL resolution: Single video vs Playlist vs External platforms (MukaPlay)
        target_download_url = url
        if hasattr(self, 'current_analysis') and self.current_analysis:
            if self.current_analysis.get("target_url"):
                target_download_url = self.current_analysis.get("target_url")
            elif self.current_analysis.get("has_both") and self.current_analysis.get("active_scope") == "single":
                target_download_url = self.current_analysis.get("clean_video_url") or url
        elif platform == "MukaPlay":
            resolved_url, _ = resolve_mukaplay_url(target_download_url)
            if resolved_url:
                target_download_url = resolved_url
        else:
            parsed = parse_url_structure(url)
            if parsed.get("is_mix") and parsed.get("clean_video_url"):
                # Auto-guard against dynamic radio mixes when user didn't explicitly inspect & switch to playlist
                target_download_url = parsed["clean_video_url"]

        # Extract info
        ydl_opts = {
            'quiet': True,
            'extract_flat': True,
            'http_headers': {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36'
            }
        }
        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(target_download_url, download=False)
        except Exception as e:
            self.append_log(f"[ERR] Failed to extract URL info: {e}")
            self.after(0, self.finish_download)
            return

        is_playlist = 'entries' in info and bool(info.get('entries'))
        entries = [e for e in info.get('entries', []) if e] if is_playlist else [info]

        # Scan existing files for duplicate check with quality awareness
        if is_video:
            existing_files = [f for f in os.listdir(dest_dir) if f.lower().endswith(('.mp4', '.mkv', '.webm', '.mov', '.avi'))]
        else:
            existing_files = [f for f in os.listdir(dest_dir) if f.lower().endswith(('.mp3', '.m4a', '.opus', '.aac', '.flac'))]

        existing_records_by_key = {}
        max_idx = 0
        for f in existing_files:
            m = re.match(r'^(\d+)\s*-\s*(.+)\.[a-z0-9]+$', f, re.IGNORECASE)
            if m:
                num = int(m.group(1))
                if num > max_idx:
                    max_idx = num
                raw_title = m.group(2)
            else:
                raw_title = os.path.splitext(f)[0]

            k = get_core_title_key(raw_title)

            # Check for explicit quality tag in filename: e.g. [1080p], [720p], [Best], [320k]
            m_tag = re.search(r'\[(best|2160p?|4k|1440p?|1080p?|720p?|480p?|360p?|320k|192k|128k|m4a)\]', f, re.IGNORECASE)
            detected_tag = None
            if m_tag:
                raw_tag = m_tag.group(1).lower()
                if raw_tag in ('best', '2160', '2160p', '4k', '1440', '1440p'):
                    detected_tag = 'best'
                elif '1080' in raw_tag:
                    detected_tag = '1080'
                elif '720' in raw_tag:
                    detected_tag = '720'
                elif '480' in raw_tag:
                    detected_tag = '480'
                elif '320' in raw_tag:
                    detected_tag = '320'
                elif '192' in raw_tag:
                    detected_tag = '192'
                elif '128' in raw_tag:
                    detected_tag = '128'
                elif 'm4a' in raw_tag:
                    detected_tag = 'm4a'

            if k not in existing_records_by_key:
                existing_records_by_key[k] = []
            existing_records_by_key[k].append({
                'filename': f,
                'filepath': os.path.join(dest_dir, f),
                'tag': detected_tag,
                'is_video': is_video
            })

        queue_items = []
        seen_keys = set()
        for idx, e in enumerate(entries, 1):
            if not e:
                continue
            t = e.get('title') or info.get('title') or f"{platform}_Track_{idx}"
            vid = e.get('id') or str(idx)
            dur = e.get('duration') or 0
            item_url = e.get('webpage_url') or e.get('url') or e.get('original_url')
            if not item_url:
                if ('youtube' in url.lower() or 'youtu.be' in url.lower()) and e.get('id'):
                    item_url = f"https://www.youtube.com/watch?v={e['id']}"
                else:
                    item_url = target_download_url

            k = get_core_title_key(t)
            is_dup = False
            dup_reason = ""

            if ignore_dups and k in existing_records_by_key:
                for rec in existing_records_by_key[k]:
                    # If this existing file didn't have a tag in its name, probe it on-demand
                    if rec['tag'] is None and is_video and os.path.exists(rec['filepath']):
                        try:
                            run_kw = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" and hasattr(subprocess, "CREATE_NO_WINDOW") else {}
                            probe_res = subprocess.run([FFMPEG_EXE, '-i', rec['filepath']], capture_output=True, text=True, timeout=1, **run_kw)
                            m_res = re.search(r'(\d{3,4})x(\d{3,4})', probe_res.stderr)
                            if m_res:
                                w_val, h_val = int(m_res.group(1)), int(m_res.group(2))
                                tier = min(w_val, h_val)
                                if tier > 1080: rec['tag'] = 'best'
                                elif tier >= 900: rec['tag'] = '1080'
                                elif tier >= 600: rec['tag'] = '720'
                                elif tier >= 400: rec['tag'] = '480'
                                else: rec['tag'] = '360'
                        except Exception:
                            pass

                    # Compare requested quality profile
                    if is_video:
                        if rec['tag'] == q_tier:
                            is_dup = True
                            dup_reason = f"Existing ({q_tag}): {rec['filename']}"
                            break
                        elif q_tier == 'best' and rec['tag'] in ('best', '2160', '4k'):
                            is_dup = True
                            dup_reason = f"Existing (Best): {rec['filename']}"
                            break
                    else:
                        if rec['tag'] == q_tier:
                            is_dup = True
                            dup_reason = f"Existing ({q_tag}): {rec['filename']}"
                            break
                        elif rec['tag'] is None:
                            if (download_type == 'm4a' and rec['filename'].lower().endswith('.m4a')) or \
                               (download_type.startswith('mp3') and rec['filename'].lower().endswith('.mp3')):
                                is_dup = True
                                dup_reason = f"Existing Audio: {rec['filename']}"
                                break

            if is_dup:
                self.append_log(f"[SKIP] {dup_reason}")
                continue

            if k in seen_keys:
                self.append_log(f"[SKIP] Duplicate in batch: {t}")
                continue

            seen_keys.add(k)
            queue_items.append({'id': vid, 'title': t, 'duration': dur, 'url': item_url, 'key': k})
            if max_tracks > 0 and len(queue_items) >= max_tracks:
                break

        total_queue = len(queue_items)
        self.append_log(f"[QUEUE] {total_queue} item(s) queued for download.")

        if total_queue == 0:
            self.append_log(f"[OK] All requested items already exist in destination ({format_label}).")
            self.after(0, self.finish_download)
            return

        current_idx = 0
        def progress_hook(d):
            if self.stop_event.is_set():
                raise yt_dlp.utils.DownloadCancelled("Download cancelled by user.")
            while not self.pause_event.is_set():
                if self.stop_event.is_set():
                    raise yt_dlp.utils.DownloadCancelled("Download cancelled by user.")
                time.sleep(0.15)
            if getattr(self, 'is_paused', False):
                return
            if d.get('status') == 'downloading':
                total = d.get('total_bytes') or d.get('total_bytes_estimate') or 0
                downloaded = d.get('downloaded_bytes') or 0
                speed = d.get('speed') or 0
                speed_str = f"{speed / (1024*1024):.1f} MB/s" if speed else ""
                eta = d.get('eta') or 0
                eta_str = f"{eta}s" if eta else ""
                if total > 0:
                    sub_pct = (downloaded / total) * 100
                    base_pct = ((current_idx - 1) / total_queue) * 100
                    total_pct = min(99.9, base_pct + (sub_pct / total_queue))
                    self.after(0, lambda: self.update_progress_ui(total_pct, speed_str, eta_str))

        def postprocessor_hook(d):
            if self.stop_event.is_set():
                raise yt_dlp.utils.DownloadCancelled("Download cancelled by user.")
            while not self.pause_event.is_set():
                if self.stop_event.is_set():
                    raise yt_dlp.utils.DownloadCancelled("Download cancelled by user.")
                time.sleep(0.15)

        start_num = max_idx + 1
        downloaded_count = 0

        for i, item in enumerate(queue_items):
            if self.stop_event.is_set():
                self.append_log("[STOP] Download process interrupted by user.")
                break

            while not self.pause_event.is_set():
                if self.stop_event.is_set():
                    break
                time.sleep(0.15)
            if self.stop_event.is_set():
                break

            current_idx = i + 1
            track_num = start_num + i
            cleaned = clean_filename(item['title'], track_num)
            ext_target = "mp4" if is_video else ("m4a" if download_type == "m4a" else "mp3")
            track_prefix = f"{track_num:03d} - " if total_queue > 1 else ""

            if is_video:
                # Video files always carry their resolution profile tag for clean distinction
                clean_title = re.sub(r'\s*\[(best|2160p?|4k|1440p?|1080p?|720p?|480p?|360p?|320k|192k|128k|m4a)\]$', '', cleaned, flags=re.IGNORECASE)
                filename_base = f"{track_prefix}{clean_title} [{q_tag}]"
            else:
                # For audio: if an existing untagged file exists with different bitrate, tag it to avoid collision
                plain_path = os.path.join(dest_dir, f"{track_prefix}{cleaned}.{ext_target}")
                if os.path.exists(plain_path):
                    clean_title = re.sub(r'\s*\[(320k|192k|128k|m4a)\]$', '', cleaned, flags=re.IGNORECASE)
                    filename_base = f"{track_prefix}{clean_title} [{q_tag}]"
                else:
                    filename_base = f"{track_prefix}{cleaned}"

            full_target_path = os.path.join(dest_dir, f"{filename_base}.{ext_target}")

            # Register in Download Manager
            self.after(0, lambda name=filename_base, fmt=format_label: self.add_manager_item(name, name, "Downloading", fmt))

            self.after(0, lambda n=current_idx, t=total_queue, name=item['title']: self.lbl_progress_status.configure(
                text=f"[{n}/{t}] Processing: {name[:55]}"
            ))
            self.append_log(f"[GET] [{current_idx}/{total_queue}] {item['title']}")

            if is_video:
                fmt_opts = build_video_format_options(video_quality, has_ffmpeg=bool(FFMPEG_EXE))

                opts = {
                    'quiet': True,
                    'no_warnings': True,
                    'ffmpeg_location': FFMPEG_EXE,
                    'format': fmt_opts['format'],
                    'format_sort': fmt_opts['format_sort'],
                    'merge_output_format': 'mp4',
                    'outtmpl': os.path.join(dest_dir, f"{filename_base}.%(ext)s"),
                    'overwrites': True,
                    'progress_hooks': [progress_hook],
                    'postprocessor_hooks': [postprocessor_hook],
                    'http_headers': {
                        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36'
                    }
                }
            else:
                postprocessors = []
                postprocessor_args = []
                if is_speaker:
                    postprocessors.append({'key': 'FFmpegExtractAudio', 'preferredcodec': 'mp3', 'preferredquality': '128'})
                    postprocessor_args = ['-ar', '44100', '-ac', '2', '-id3v2_version', '3', '-write_id3v1', '1', '-vn']
                elif download_type == 'm4a':
                    postprocessors.append({'key': 'FFmpegExtractAudio', 'preferredcodec': 'm4a', 'preferredquality': '128'})
                else:
                    postprocessors.append({'key': 'FFmpegExtractAudio', 'preferredcodec': 'mp3', 'preferredquality': bitrate})
                    postprocessor_args = ['-ar', '44100', '-id3v2_version', '3', '-vn']

                opts = {
                    'quiet': True,
                    'no_warnings': True,
                    'ffmpeg_location': FFMPEG_EXE,
                    'format': 'bestaudio/best',
                    'outtmpl': os.path.join(dest_dir, f"{filename_base}.%(ext)s"),
                    'overwrites': True,
                    'progress_hooks': [progress_hook],
                    'postprocessor_hooks': [postprocessor_hook],
                    'postprocessors': postprocessors,
                    'postprocessor_args': postprocessor_args,
                    'http_headers': {
                        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36'
                    }
                }

            try:
                target_download_url = item.get('url') or url
                with yt_dlp.YoutubeDL(opts) as ydl:
                    ydl.download([target_download_url])

                actual_saved_path = full_target_path
                if is_video:
                    if not os.path.exists(actual_saved_path):
                        for cand in os.listdir(dest_dir):
                            if cand.startswith(filename_base) and not cand.endswith(('.part', '.ytdl')):
                                actual_saved_path = os.path.join(dest_dir, cand)
                                break
                    if FFMPEG_EXE and os.path.exists(actual_saved_path):
                        self.after(0, lambda n=current_idx, t=total_queue: self.lbl_progress_status.configure(
                            text=f"[{n}/{t}] Converting to H.264 MP4..."
                        ))
                        ensure_compatible_mp4(actual_saved_path, FFMPEG_EXE, log_cb=self.append_log)

                downloaded_count += 1
                self.append_log(f"Saved: {filename_base}")
                self.after(0, lambda name=filename_base, p=actual_saved_path: self.add_manager_item(name, name, "Saved", format_label, p))
            except Exception as e:
                if self.stop_event.is_set():
                    try:
                        for f in os.listdir(dest_dir):
                            if f.startswith(filename_base) and (f.endswith('.part') or f.endswith('.ytdl')):
                                try:
                                    os.remove(os.path.join(dest_dir, f))
                                except Exception:
                                    pass
                    except Exception:
                        pass
                    self.after(0, lambda name=filename_base: self.add_manager_item(name, name, "Stopped", format_label))
                    self.append_log(f"Stopped: {item['title']}")
                    break
                self.append_log(f"Failed ({item['title']}): {e}")
                self.after(0, lambda name=filename_base: self.add_manager_item(name, name, "Failed", format_label))

        self.append_log(f"Done. Saved {downloaded_count} item(s).")
        self.after(0, self.finish_download)

    def update_progress_ui(self, pct, speed, eta):
        if getattr(self, 'is_paused', False):
            self.lbl_hud_speed.configure(text="SPEED: PAUSED")
            self.lbl_hud_eta.configure(text="ETA: --")
            return
        self.progress_bar.set(pct / 100.0)
        self.lbl_progress_meta.configure(text=f"{round(pct)}%")
        if speed:
            self.lbl_hud_speed.configure(text=f"SPEED: {speed}")
        if eta:
            self.lbl_hud_eta.configure(text=f"ETA: {eta}")

    def finish_download(self):
        self.is_downloading = False
        self.is_paused = False
        self.pause_event.set()
        self.btn_download.configure(state="normal")
        if self.icon_pause:
            self.btn_pause.configure(state="disabled", image=self.icon_pause, text="")
        else:
            self.btn_pause.configure(state="disabled", text="II")
        self.btn_terminate.configure(state="disabled")
        if self.stop_event.is_set():
            self.lbl_progress_status.configure(text="Stopped")
            if hasattr(self, "dot_dial"):
                self.dot_dial.set_progress(0, state_text="STOPPED", active=False, paused=False)
        else:
            self.lbl_progress_status.configure(text="Done")
            self.progress_bar.set(1.0)
            self.lbl_progress_meta.configure(text="100%")
        self.lbl_hud_speed.configure(text="SPEED: --")
        self.lbl_hud_eta.configure(text="ETA: --")

    def on_closing(self):
        if self.is_downloading:
            if messagebox.askyesno("Exit", "A download is currently running. Are you sure you want to exit?"):
                self.stop_event.set()
                self.pause_event.set()
                self.destroy()
        else:
            self.destroy()


# Compatibility alias
YouTubeDownloaderApp = UniversalDownloaderApp

if __name__ == '__main__':
    app = UniversalDownloaderApp()
    app.mainloop()
