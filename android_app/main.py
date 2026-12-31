import os
import sys
import re
import math
import json
import time
import shutil
import threading
import unicodedata
import subprocess

# Configure secure Mozilla CA bundle via certifi for robust TLS certificate validation
try:
    import certifi
    ca_bundle = certifi.where()
    if ca_bundle and os.path.exists(ca_bundle):
        os.environ.setdefault('SSL_CERT_FILE', ca_bundle)
        os.environ.setdefault('REQUESTS_CA_BUNDLE', ca_bundle)
except Exception:
    pass

# Configure mobile simulation viewport and high-performance fluid rendering
from kivy.config import Config
Config.set('graphics', 'width', '412')
Config.set('graphics', 'height', '860')
Config.set('graphics', 'resizable', '1')
Config.set('graphics', 'maxfps', '0')
Config.set('graphics', 'multisamples', '2')
Config.set('input', 'mouse', 'mouse,multitouch_on_demand')
Config.set('kivy', 'scroll_distance', '6')
Config.set('kivy', 'scroll_timeout', '180')

import kivy
# Ensure Kivy's ProcessingStream never breaks yt-dlp logger and error reporting
try:
    from kivy.logger import Logger, ProcessingStream
except Exception:
    import logging
    Logger = logging.getLogger("UniversalDownloader")
    class _BufferProxy:
        def __init__(self, ps):
            self.ps = ps
        def write(self, b):
            try:
                if isinstance(b, bytes):
                    b = b.decode('utf-8', 'replace')
                return self.ps.write(b)
            except Exception:
                return 0
        def flush(self):
            try:
                return self.ps.flush()
            except Exception:
                pass

    ProcessingStream._line_accumulator = ''
    def _safe_ps_write(self, s):
        try:
            if isinstance(s, bytes):
                s = s.decode('utf-8', 'replace')
            s = getattr(self, '_line_accumulator', '') + s
            lines = s.split('\n')
            for line in lines[:-1]:
                self.func('%s: %s' % (self.channel, line))
            self._line_accumulator = lines[-1]
        except Exception:
            pass

    ProcessingStream.write = _safe_ps_write
    ProcessingStream.buffer = property(lambda self: _BufferProxy(self))
except Exception:
    pass

from kivy.app import App
from kivy.core.window import Window
from kivy.metrics import dp, sp
from kivy.core.text import LabelBase
from kivy.clock import Clock
from kivy.graphics import Color, RoundedRectangle, Line, Rectangle, Ellipse
from kivy.animation import Animation
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.anchorlayout import AnchorLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.gridlayout import GridLayout
from kivy.uix.screenmanager import ScreenManager, Screen, SlideTransition, FadeTransition, CardTransition
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.uix.textinput import TextInput
from kivy.uix.widget import Widget
from kivy.uix.progressbar import ProgressBar
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.image import Image

# Icon Paths
ICON_GOLD_PATH = os.path.join(os.path.dirname(__file__), "assets", "icon_gold.png")
ICON_APP_PATH = os.path.join(os.path.dirname(__file__), "assets", "icon.png")

# Import modular download engine
sys.path.insert(0, os.path.dirname(__file__))
import downloader_engine as engine

# Register Nothing-style Dot-Matrix (Doto) & Industrial Monospace (IBM Plex Mono) Fonts
_FONTS_DIR = os.path.join(os.path.dirname(__file__), "assets", "fonts")
_DOT_FONT_PATH = os.path.join(_FONTS_DIR, "Doto-Bold.ttf")
_MONO_REG_PATH = os.path.join(_FONTS_DIR, "IBMPlexMono-Regular.ttf")
_MONO_BOLD_PATH = os.path.join(_FONTS_DIR, "IBMPlexMono-SemiBold.ttf")
_SEBINO_PATH = os.path.join(_FONTS_DIR, "Sebino-Soft-Regular.ttf")

if os.path.exists(_DOT_FONT_PATH):
    LabelBase.register(name="Doto", fn_regular=_DOT_FONT_PATH, fn_bold=_DOT_FONT_PATH)
    FONT_DOT = "Doto"
else:
    FONT_DOT = "Roboto"

if os.path.exists(_MONO_REG_PATH):
    LabelBase.register(
        name="PlexMono",
        fn_regular=_MONO_REG_PATH,
        fn_bold=_MONO_BOLD_PATH if os.path.exists(_MONO_BOLD_PATH) else _MONO_REG_PATH,
    )
    FONT_FAMILY = "PlexMono"
elif os.path.exists(_SEBINO_PATH):
    LabelBase.register(name="Sebino", fn_regular=_SEBINO_PATH)
    FONT_FAMILY = "Sebino"
else:
    FONT_FAMILY = "Roboto"

# Check Android Environment & PyJNIus
try:
    from jnius import autoclass, PythonJavaClass, java_method
    from android.permissions import request_permissions, Permission
    PythonActivity = autoclass('org.kivy.android.PythonActivity')
    Intent = autoclass('android.content.Intent')
    Uri = autoclass('android.net.Uri')
    IS_ANDROID = True
except Exception:
    IS_ANDROID = False
    autoclass = None
    class PythonJavaClass:
        pass
    def java_method(sig):
        return lambda f: f

# v3.0.0 Nothing OS / DeerFlow Hardware Minimalism Palette
COLOR_BG = [0.043, 0.043, 0.051, 1.0]         # Matte Charcoal Canvas #0B0B0D
COLOR_NAV_BG = [0.055, 0.055, 0.063, 0.98]    # Matte Bottom Nav #0E0E10
COLOR_SURFACE = [0.078, 0.078, 0.086, 1.0]    # Bento Tile Surface #141416
COLOR_SURFACE_ALT = [0.055, 0.055, 0.063, 1.0]  # Recessed Well #0E0E10
COLOR_SURFACE_BTN = [0.110, 0.110, 0.125, 1.0]  # Quiet Button Surface #1C1C20
COLOR_BORDER = [0.137, 0.137, 0.157, 1.0]     # Hairline Border #232328
COLOR_BORDER_STRONG = [0.208, 0.208, 0.243, 1.0]  # Strong Border #35353E
COLOR_SIGNAL = [0.902, 0.231, 0.180, 1.0]     # Signal Red-Orange #E63B2E
COLOR_SIGNAL_LIGHT = [0.949, 0.298, 0.247, 1.0]  # Pressed Signal #F24C3F
COLOR_GOLD = [0.949, 0.949, 0.941, 1.0]       # Crisp Warm White Selection #F2F2F0
COLOR_GOLD_LIGHT = [0.875, 0.875, 0.867, 1.0] # Pressed White #DFDFDD
COLOR_GOLD_DARK = [0.208, 0.208, 0.243, 1.0]
COLOR_TEXT_WHITE = [0.949, 0.949, 0.941, 1.0] # Primary Ink #F2F2F0
COLOR_TEXT_MUTED = [0.557, 0.557, 0.600, 1.0] # Technical Gray #8E8E99 (>= 5.5:1)
COLOR_GREEN = [0.204, 0.827, 0.600, 1.0]      # Semantic Saved #34D399
COLOR_DANGER = [0.902, 0.231, 0.180, 1.0]     # Semantic Error #E63B2E


# Vector Icon for crisp navigation rendering
class VectorIcon(Widget):
    """Draws razor-sharp canvas vector icons to guarantee zero missing glyphs."""
    def __init__(self, icon_type="download", is_active=False, size_px=22, **kwargs):
        super().__init__(**kwargs)
        self.icon_type = icon_type
        self.is_active = is_active
        self.size_hint = (None, None)
        self.size = (dp(size_px), dp(size_px))
        self.bind(pos=self.redraw, size=self.redraw)

    def set_active(self, active):
        self.is_active = active
        self.redraw()

    def set_icon_type(self, icon_type):
        self.icon_type = icon_type
        self.redraw()

    def redraw(self, *args):
        self.canvas.clear()
        cx = self.x + self.width / 2.0
        cy = self.y + self.height / 2.0
        c = COLOR_GOLD if self.is_active else COLOR_TEXT_MUTED

        with self.canvas:
            Color(*c)
            if self.icon_type == "download":
                Line(circle=(cx, cy, dp(10)), width=dp(1.4))
                Line(points=[cx, cy + dp(4), cx, cy - dp(3)], width=dp(1.8))
                Line(points=[cx - dp(4), cy, cx, cy - dp(4), cx + dp(4), cy], width=dp(1.8))
            elif self.icon_type == "manager":
                Line(points=[cx - dp(7), cy + dp(4), cx + dp(7), cy + dp(4)], width=dp(1.6))
                Line(points=[cx - dp(7), cy, cx + dp(7), cy], width=dp(1.6))
                Line(points=[cx - dp(7), cy - dp(4), cx + dp(7), cy - dp(4)], width=dp(1.6))
                Ellipse(pos=(cx - dp(10), cy + dp(3)), size=(dp(3), dp(3)))
                Ellipse(pos=(cx - dp(10), cy - dp(1)), size=(dp(3), dp(3)))
                Ellipse(pos=(cx - dp(10), cy - dp(5)), size=(dp(3), dp(3)))
            elif self.icon_type == "settings":
                Line(circle=(cx, cy, dp(9)), width=dp(1.4))
                Ellipse(pos=(cx - dp(2.5), cy - dp(2.5)), size=(dp(5), dp(5)))
                Line(points=[cx, cy + dp(5), cx, cy + dp(9)], width=dp(1.6))
                Line(points=[cx, cy - dp(5), cx, cy - dp(9)], width=dp(1.6))
                Line(points=[cx - dp(5), cy, cx - dp(9), cy], width=dp(1.6))
                Line(points=[cx + dp(5), cy, cx + dp(9), cy], width=dp(1.6))
            elif self.icon_type == "pause":
                Line(points=[cx - dp(3.5), cy - dp(6.5), cx - dp(3.5), cy + dp(6.5)], width=dp(2.4), cap="round")
                Line(points=[cx + dp(3.5), cy - dp(6.5), cx + dp(3.5), cy + dp(6.5)], width=dp(2.4), cap="round")
            elif self.icon_type in ("resume", "play"):
                Line(points=[cx - dp(4), cy - dp(6.5), cx + dp(5.5), cy, cx - dp(4), cy + dp(6.5), cx - dp(4), cy - dp(6.5)], width=dp(2.0), close=True, joint="round")
            elif self.icon_type in ("terminate", "cross"):
                Line(points=[cx - dp(5.5), cy - dp(5.5), cx + dp(5.5), cy + dp(5.5)], width=dp(2.2), cap="round")
                Line(points=[cx - dp(5.5), cy + dp(5.5), cx + dp(5.5), cy - dp(5.5)], width=dp(2.2), cap="round")


# Reusable Styled Components
class CardBox(BoxLayout):
    """Matte hardware bento tile with 18dp rounded corners and 1dp hairline border."""
    def __init__(self, bg_color=COLOR_SURFACE, border_color=COLOR_BORDER, radius=18, **kwargs):
        super().__init__(**kwargs)
        self.bg_color = bg_color
        self.border_color = border_color
        self.radius = dp(radius)
        with self.canvas.before:
            self.col_border = Color(*self.border_color)
            self.rect_border = RoundedRectangle(pos=self.pos, size=self.size, radius=[self.radius])
            self.col_bg = Color(*self.bg_color)
            self.rect_bg = RoundedRectangle(
                pos=(self.pos[0] + dp(1), self.pos[1] + dp(1)),
                size=(max(0, self.size[0] - dp(2)), max(0, self.size[1] - dp(2))),
                radius=[max(0, self.radius - dp(1))]
            )
        self.bind(pos=self._update_canvas, size=self._update_canvas)

    def _update_canvas(self, *args):
        self.rect_border.pos = self.pos
        self.rect_border.size = self.size
        self.rect_bg.pos = (self.pos[0] + dp(1), self.pos[1] + dp(1))
        self.rect_bg.size = (max(0, self.size[0] - dp(2)), max(0, self.size[1] - dp(2)))


class StudioProgressBar(Widget):
    """Nothing OS / DeerFlow dot-matrix LED progress meter (20 micro-dots)."""
    def __init__(self, max=100, value=0, **kwargs):
        kwargs.setdefault('size_hint_y', None)
        kwargs.setdefault('height', dp(18))
        super().__init__(**kwargs)
        self._max = max
        self._value = value
        self.bind(pos=self._redraw, size=self._redraw)

    @property
    def value(self):
        return self._value

    @value.setter
    def value(self, val):
        self._value = max(0.0, min(float(self._max), float(val)))
        self._redraw()

    def _redraw(self, *args):
        self.canvas.clear()
        cols = 20
        ratio = (self._value / self._max) if self._max else 0.0
        lit = int(round(ratio * cols))
        w = max(dp(40), self.width)
        pad_x = dp(6)
        step = (w - 2 * pad_x) / max(1, cols - 1)
        cy = self.y + self.height / 2.0
        with self.canvas:
            for i in range(cols):
                cx = self.x + pad_x + i * step
                if lit > 0 and i < lit:
                    if i >= max(0, lit - 2):
                        Color(*COLOR_SIGNAL)
                    else:
                        Color(*COLOR_TEXT_WHITE)
                    r = dp(3.0)
                else:
                    Color(0.18, 0.18, 0.21, 1.0)
                    r = dp(2.2)
                Ellipse(pos=(cx - r, cy - r), size=(r * 2, r * 2))


class GoldButton(ButtonBehavior, BoxLayout):
    """Hardware minimalist pill button (signal red-orange CTA, crisp white active, or matte dark secondary)."""
    def __init__(self, text="", is_outline=False, is_signal=False, height_dp=46, radius_dp=14, font_name=None, tooltip="", **kwargs):
        kwargs['size_hint_y'] = None
        kwargs['height'] = dp(height_dp)
        super().__init__(**kwargs)
        self.text = text
        self.is_outline = is_outline
        self.is_signal = is_signal
        self.radius_dp = radius_dp
        self.orientation = "horizontal"
        self.padding = [dp(10), dp(4)]

        self._compute_colors()

        with self.canvas.before:
            self.canvas_bg = Color(*self.normal_bg)
            self.rect_bg = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(self.radius_dp)])
            self.canvas_border = Color(*self.border_col)
            self.line_border = Line(
                rounded_rectangle=(self.pos[0], self.pos[1], max(1, self.size[0]), max(1, self.size[1]), dp(self.radius_dp)),
                width=dp(1.0) if self.is_outline else 0.001
            )
        self.bind(pos=self._update_canvas, size=self._update_canvas)

        self.lbl = Label(
            text=self.text,
            font_name=font_name or (FONT_DOT if self.is_signal else FONT_FAMILY),
            font_size="14sp" if self.is_signal else "12.5sp",
            bold=True,
            color=self.text_col,
            halign="center",
            valign="middle"
        )
        self.lbl.bind(size=self.lbl.setter('text_size'))
        self.add_widget(self.lbl)

    def _compute_colors(self):
        if self.is_signal:
            self.normal_bg = COLOR_SIGNAL
            self.pressed_bg = COLOR_SIGNAL_LIGHT
            self.border_col = [0, 0, 0, 0]
            self.text_col = [1.0, 1.0, 1.0, 1.0]
        elif self.is_outline:
            self.normal_bg = COLOR_SURFACE_BTN
            self.pressed_bg = [0.16, 0.16, 0.19, 1.0]
            self.border_col = COLOR_BORDER_STRONG
            self.text_col = COLOR_TEXT_WHITE
        else:
            self.normal_bg = COLOR_GOLD
            self.pressed_bg = COLOR_GOLD_LIGHT
            self.border_col = [0, 0, 0, 0]
            self.text_col = [0.043, 0.043, 0.051, 1.0]

    def _update_canvas(self, *args):
        self.rect_bg.pos = self.pos
        self.rect_bg.size = self.size
        w = max(1, self.size[0])
        h = max(1, self.size[1])
        self.line_border.rounded_rectangle = (self.pos[0], self.pos[1], w, h, dp(self.radius_dp))
        self.line_border.width = dp(1.0) if self.is_outline else 0.001

    def on_press(self):
        self.canvas_bg.rgba = self.pressed_bg
        Clock.unschedule(self._auto_reset)
        Clock.schedule_once(self._auto_reset, 0.5)

    def _auto_reset(self, *args):
        self.reset_state()

    def on_release(self):
        self.reset_state()

    def on_touch_up(self, touch):
        res = super().on_touch_up(touch)
        self.reset_state()
        return res

    def reset_state(self):
        Clock.unschedule(self._auto_reset)
        Animation.stop_all(self.canvas_bg)
        self.canvas_bg.rgba = self.normal_bg

    def set_outline(self, is_outline):
        self.is_outline = is_outline
        self._compute_colors()
        self.canvas_border.rgba = self.border_col
        self.canvas_bg.rgba = self.normal_bg
        self.lbl.color = self.text_col
        self._update_canvas()

    def set_text(self, text):
        self.text = text
        self.lbl.text = text


class IconButton(ButtonBehavior, BoxLayout):
    """Circular hardware transport icon button (Pause / Stop)."""
    def __init__(self, icon_type="pause", is_outline=True, height_dp=48, width_dp=48, tooltip="", **kwargs):
        kwargs['size_hint'] = (None, None)
        kwargs['size'] = (dp(width_dp), dp(height_dp))
        super().__init__(**kwargs)
        self.icon_type = icon_type
        self.is_outline = is_outline
        self.radius_dp = height_dp / 2.0
        self.orientation = "horizontal"
        self.padding = dp(4)

        self.normal_bg = COLOR_SURFACE_ALT if is_outline else COLOR_SIGNAL
        self.pressed_bg = [0.16, 0.16, 0.19, 1.0] if is_outline else COLOR_SIGNAL_LIGHT
        self.border_col = COLOR_BORDER_STRONG if is_outline else [0, 0, 0, 0]

        with self.canvas.before:
            self.canvas_bg = Color(*self.normal_bg)
            self.rect_bg = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(self.radius_dp)])
            self.canvas_border = Color(*self.border_col)
            self.line_border = Line(
                rounded_rectangle=(self.pos[0], self.pos[1], max(1, self.size[0]), max(1, self.size[1]), dp(self.radius_dp)),
                width=dp(1.0) if is_outline else 0.001
            )
        self.bind(pos=self._update_canvas, size=self._update_canvas)

        self.anchor = AnchorLayout(anchor_x="center", anchor_y="center")
        self.v_icon = VectorIcon(icon_type=self.icon_type, is_active=True, size_px=18)
        self.anchor.add_widget(self.v_icon)
        self.add_widget(self.anchor)

    def _update_canvas(self, *args):
        self.rect_bg.pos = self.pos
        self.rect_bg.size = self.size
        w = max(1, self.size[0])
        h = max(1, self.size[1])
        self.line_border.rounded_rectangle = (self.pos[0], self.pos[1], w, h, dp(self.radius_dp))
        self.line_border.width = dp(1.0) if self.is_outline else 0.001

    def set_icon(self, icon_type):
        self.icon_type = icon_type
        self.v_icon.set_icon_type(icon_type)

    def on_press(self):
        self.canvas_bg.rgba = self.pressed_bg
        Clock.unschedule(self._auto_reset)
        Clock.schedule_once(self._auto_reset, 0.5)

    def _auto_reset(self, *args):
        self.reset_state()

    def on_release(self):
        self.reset_state()

    def on_touch_up(self, touch):
        res = super().on_touch_up(touch)
        self.reset_state()
        return res

    def reset_state(self):
        Clock.unschedule(self._auto_reset)
        Animation.stop_all(self.canvas_bg)
        self.canvas_bg.rgba = self.normal_bg


class NavButton(ButtonBehavior, BoxLayout):
    """Bottom navigation bar button."""
    def __init__(self, title="", icon_type="download", target_screen="", tooltip="", app_ref=None, **kwargs):
        super().__init__(**kwargs)
        self.orientation = "vertical"
        self.target_screen = target_screen
        self.app_ref = app_ref
        self.padding = [dp(2), dp(4)]
        self.spacing = dp(2)
        self.is_active = False

        self.box_icon = AnchorLayout(size_hint_y=0.6, anchor_x="center", anchor_y="center")
        with self.box_icon.canvas.before:
            self.pill_col = Color(0.83, 0.69, 0.22, 0.0)
            self.pill_rect = RoundedRectangle(pos=self.box_icon.pos, size=(dp(54), dp(28)), radius=[dp(14)])
        self.box_icon.bind(pos=self._update_pill, size=self._update_pill)

        self.v_icon = VectorIcon(icon_type=icon_type, is_active=False, size_px=20)
        self.box_icon.add_widget(self.v_icon)
        self.add_widget(self.box_icon)

        self.lbl_text = Label(
            text=title,
            font_name=FONT_FAMILY,
            font_size="11sp",
            color=COLOR_TEXT_MUTED,
            size_hint_y=0.4
        )
        self.add_widget(self.lbl_text)

    def _update_pill(self, *args):
        pw, ph = dp(54), dp(28)
        self.pill_rect.pos = (self.box_icon.x + (self.box_icon.width - pw) / 2, self.box_icon.y + (self.box_icon.height - ph) / 2)
        self.pill_rect.size = (pw, ph)

    def set_active(self, active):
        self.is_active = active
        self.v_icon.set_active(active)
        Animation.stop_all(self.pill_col)
        if active:
            Animation(rgba=[1.0, 1.0, 1.0, 0.12], duration=0.16, t='out_quad').start(self.pill_col)
            self.lbl_text.color = COLOR_TEXT_WHITE
        else:
            Animation(rgba=[0, 0, 0, 0], duration=0.14).start(self.pill_col)
            self.lbl_text.color = COLOR_TEXT_MUTED

    def on_release(self):
        if self.app_ref:
            self.app_ref.switch_screen(self.target_screen)


# ==========================================================
# SCREEN 1: HOME / DOWNLOADER
# ==========================================================
class HomeScreen(Screen):
    def __init__(self, app_ref, **kwargs):
        super().__init__(**kwargs)
        self.app_ref = app_ref
        self.active_analysis = None
        self.single_cache = None
        self.playlist_cache = None
        self.selected_format = "video_best"
        self.is_downloading = False
        self.stop_event = threading.Event()
        self.pause_event = threading.Event()
        self.pause_event.set()
        self.is_paused = False

        root = BoxLayout(orientation="vertical", padding=[dp(16), dp(44), dp(16), dp(78)], spacing=dp(12))

        # Nothing-Style Dot-Matrix Header (Safe from notch / status bar)
        hdr = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(52), spacing=dp(10))
        hdr_text = BoxLayout(orientation="vertical", spacing=dp(2))
        lbl_brand = Label(
            text="UNIVERSAL DOWNLOADER",
            font_name=FONT_DOT,
            font_size="19sp",
            bold=True,
            color=COLOR_TEXT_WHITE,
            size_hint_y=None,
            height=dp(28),
            halign="left",
            valign="middle"
        )
        lbl_brand.bind(size=lbl_brand.setter('text_size'))
        lbl_sub = Label(
            text="Ready  ·  YouTube, Facebook, Instagram, TikTok, X  ·  v3.0",
            font_name=FONT_FAMILY,
            font_size="10sp",
            color=COLOR_TEXT_MUTED,
            size_hint_y=None,
            height=dp(18),
            halign="left",
            valign="middle"
        )
        lbl_sub.bind(size=lbl_sub.setter('text_size'))
        hdr_text.add_widget(lbl_brand)
        hdr_text.add_widget(lbl_sub)
        hdr.add_widget(hdr_text)
        root.add_widget(hdr)

        # Scrollable Content
        scroll = ScrollView(
            size_hint=(1, 1),
            do_scroll_x=False,
            scroll_distance=dp(6),
            scroll_timeout=180,
            smooth_scroll_end=16,
            bar_width=0
        )
        content = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(12))
        content.bind(minimum_height=content.setter('height'))

        # Bento Tile 01: SOURCE
        card_input = CardBox(orientation="vertical", padding=dp(14), spacing=dp(10), size_hint_y=None)
        card_input.bind(minimum_height=card_input.setter('height'))
        lbl_in_title = Label(
            text="01  SOURCE",
            font_name=FONT_FAMILY,
            font_size="10.5sp",
            color=COLOR_TEXT_MUTED,
            size_hint_y=None,
            height=dp(18),
            halign="left",
            valign="middle"
        )
        lbl_in_title.bind(size=lbl_in_title.setter('text_size'))
        card_input.add_widget(lbl_in_title)

        input_wrap = CardBox(
            bg_color=COLOR_SURFACE_ALT,
            border_color=COLOR_BORDER,
            radius=12,
            padding=[dp(4), dp(2)],
            size_hint_y=None,
            height=dp(46)
        )
        self.input_url = TextInput(
            hint_text="Paste a link...",
            font_name=FONT_FAMILY,
            font_size="12.5sp",
            multiline=False,
            size_hint_y=None,
            height=dp(42),
            background_normal="",
            background_active="",
            background_color=[0, 0, 0, 0],
            foreground_color=COLOR_TEXT_WHITE,
            hint_text_color=COLOR_TEXT_MUTED,
            cursor_color=COLOR_SIGNAL,
            padding=[dp(10), dp(11)]
        )
        self.input_url.bind(text=self.on_url_text_change)
        input_wrap.add_widget(self.input_url)
        card_input.add_widget(input_wrap)

        actions_row = BoxLayout(orientation="horizontal", spacing=dp(8), size_hint_y=None, height=dp(38))
        self.btn_paste = GoldButton(text="Paste", is_outline=True, height_dp=38, radius_dp=12, size_hint_x=0.34)
        self.btn_paste.bind(on_release=self.action_paste)

        self.btn_inspect = GoldButton(text="Check", is_outline=True, height_dp=38, radius_dp=12, size_hint_x=0.40)
        self.btn_inspect.bind(on_release=self.action_inspect)

        self.btn_clear = GoldButton(text="Clear", is_outline=True, height_dp=38, radius_dp=12, size_hint_x=0.26)
        self.btn_clear.bind(on_release=self.action_clear_input)

        actions_row.add_widget(self.btn_paste)
        actions_row.add_widget(self.btn_inspect)
        actions_row.add_widget(self.btn_clear)
        card_input.add_widget(actions_row)
        content.add_widget(card_input)

        # Inspection Results Card (Dynamic)
        self.card_inspect = CardBox(orientation="vertical", padding=dp(12), spacing=dp(8), size_hint_y=None)
        self.card_inspect.bind(minimum_height=self.card_inspect.setter('height'))
        
        self.badge_platform = Label(
            text="WAITING FOR LINK",
            font_name="Roboto",
            font_size="11sp",
            bold=True,
            color=COLOR_GOLD,
            size_hint_y=None,
            height=dp(22),
            halign="left",
            valign="middle"
        )
        self.badge_platform.bind(size=self.badge_platform.setter('text_size'))
        self.card_inspect.add_widget(self.badge_platform)

        self.lbl_inspect_title = Label(
            text="No media inspected yet",
            font_name=FONT_FAMILY,
            font_size="13.5sp",
            bold=True,
            color=COLOR_TEXT_WHITE,
            size_hint_y=None,
            height=dp(36),
            halign="left",
            valign="middle"
        )
        self.lbl_inspect_title.bind(size=self.lbl_inspect_title.setter('text_size'))
        self.card_inspect.add_widget(self.lbl_inspect_title)

        # Scope Selector (Visible when link has both a single video AND a playlist/mix)
        self.row_scope = BoxLayout(orientation="horizontal", spacing=dp(8), size_hint_y=None, height=0, opacity=0.0)
        self.row_scope.disabled = True
        self.btn_scope_single = GoldButton(text="THIS VIDEO ONLY", is_outline=False, height_dp=36, size_hint_x=0.5, tooltip="Download only this single video, ignoring playlist/mix tracks.")
        self.btn_scope_single.bind(on_release=lambda *_: self.switch_scope("single"))
        self.btn_scope_playlist = GoldButton(text="FULL PLAYLIST", is_outline=True, height_dp=36, size_hint_x=0.5, tooltip="Download all media tracks in the full playlist or radio mix.")
        self.btn_scope_playlist.bind(on_release=lambda *_: self.switch_scope("playlist"))
        self.row_scope.add_widget(self.btn_scope_single)
        self.row_scope.add_widget(self.btn_scope_playlist)
        self.card_inspect.add_widget(self.row_scope)

        # Metrics row
        row_chips = BoxLayout(orientation="horizontal", spacing=dp(6), size_hint_y=None, height=dp(26))
        self.chip_items = Label(text="-- items", font_name=FONT_FAMILY, font_size="11.5sp", color=COLOR_TEXT_MUTED)
        self.chip_dur = Label(text="-- duration", font_name=FONT_FAMILY, font_size="11.5sp", color=COLOR_TEXT_MUTED)
        self.chip_size = Label(text="-- size", font_name=FONT_FAMILY, font_size="11.5sp", color=COLOR_TEXT_MUTED)
        row_chips.add_widget(self.chip_items)
        row_chips.add_widget(self.chip_dur)
        row_chips.add_widget(self.chip_size)
        self.card_inspect.add_widget(row_chips)
        content.add_widget(self.card_inspect)

        # Bento Tile 02: FORMAT
        card_format = CardBox(orientation="vertical", padding=dp(14), spacing=dp(10), size_hint_y=None)
        card_format.bind(minimum_height=card_format.setter('height'))

        row_fmt_head = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(32), spacing=dp(8))
        lbl_fmt_head = Label(
            text="02  FORMAT",
            font_name=FONT_FAMILY,
            font_size="10.5sp",
            color=COLOR_TEXT_MUTED,
            size_hint_x=None,
            width=dp(120),
            halign="left",
            valign="middle"
        )
        lbl_fmt_head.bind(size=lbl_fmt_head.setter('text_size'))
        row_fmt_head.add_widget(lbl_fmt_head)
        row_fmt_head.add_widget(Widget())

        box_switcher = BoxLayout(orientation="horizontal", spacing=dp(6), size_hint=(None, None), size=(dp(156), dp(30)))
        self.btn_mode_video = GoldButton(text="Video", is_outline=False, height_dp=30, radius_dp=15, size_hint=(None, None), size=(dp(75), dp(30)))
        self.btn_mode_video.lbl.font_size = "11sp"
        self.btn_mode_video.bind(on_release=lambda *_: self.switch_mode("video"))

        self.btn_mode_audio = GoldButton(text="Audio", is_outline=True, height_dp=30, radius_dp=15, size_hint=(None, None), size=(dp(75), dp(30)))
        self.btn_mode_audio.lbl.font_size = "11sp"
        self.btn_mode_audio.bind(on_release=lambda *_: self.switch_mode("audio"))

        box_switcher.add_widget(self.btn_mode_video)
        box_switcher.add_widget(self.btn_mode_audio)
        row_fmt_head.add_widget(box_switcher)
        card_format.add_widget(row_fmt_head)

        # Video Formats Grid (2 cols x 2 rows, height dp(94))
        self.grid_fmt_video = GridLayout(cols=2, spacing=dp(8), size_hint_y=None, height=dp(94))
        self.grid_fmt_audio = GridLayout(cols=2, spacing=dp(8), size_hint_y=None, height=dp(94))

        self.fmt_buttons = {}
        video_formats = [
            ("video_best", "MP4 Best", "Highest available MP4 video (up to 4K / 1080p)."),
            ("video_1080", "MP4 1080p", "Crisp 1080p Full HD video stream."),
            ("video_720", "MP4 720p", "720p HD MP4 video for fast download."),
            ("video_480", "MP4 480p", "480p SD MP4 video for data saving."),
        ]
        for key, name, tip in video_formats:
            btn = GoldButton(text=name, is_outline=(key != self.selected_format), height_dp=43, tooltip=tip)
            btn.lbl.font_size = "13sp"
            btn.bind(on_release=lambda instance, k=key: self.select_format(k))
            self.fmt_buttons[key] = btn
            self.grid_fmt_video.add_widget(btn)

        audio_formats = [
            ("mp3_320", "MP3 320k", "Maximum fidelity 320 kbps CBR MP3 audio stream."),
            ("mp3_192", "MP3 192k", "Standard high-quality 192 kbps MP3 audio."),
            ("mp3_128", "USB 128k", "128 kbps MP3 with clean metadata for car USB & players."),
            ("m4a", "AAC M4A", "Untouched original AAC audio stream without transcoding."),
        ]
        for key, name, tip in audio_formats:
            btn = GoldButton(text=name, is_outline=(key != self.selected_format), height_dp=43, tooltip=tip)
            btn.lbl.font_size = "13sp"
            btn.bind(on_release=lambda instance, k=key: self.select_format(k))
            self.fmt_buttons[key] = btn
            self.grid_fmt_audio.add_widget(btn)

        self.format_slots_box = BoxLayout(orientation="vertical", size_hint_y=None, height=dp(94))
        self.format_slots_box.add_widget(self.grid_fmt_video)
        card_format.add_widget(self.format_slots_box)

        content.add_widget(card_format)

        # Bento Tile 03: TRANSFER (Dot-Matrix LED Progress)
        self.card_progress = CardBox(orientation="vertical", padding=dp(14), spacing=dp(8), size_hint_y=None)
        self.card_progress.bind(minimum_height=self.card_progress.setter('height'))

        row_tr_head = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(24))
        lbl_tr_tag = Label(text="03  TRANSFER", font_name=FONT_FAMILY, font_size="10.5sp", color=COLOR_TEXT_MUTED, size_hint_x=0.6, halign="left", valign="middle")
        lbl_tr_tag.bind(size=lbl_tr_tag.setter('text_size'))
        self.lbl_pct = Label(text="0%", font_name=FONT_DOT, font_size="16sp", bold=True, color=COLOR_SIGNAL, size_hint_x=0.4, halign="right", valign="middle")
        self.lbl_pct.bind(size=self.lbl_pct.setter('text_size'))
        row_tr_head.add_widget(lbl_tr_tag)
        row_tr_head.add_widget(self.lbl_pct)

        self.lbl_progress_status = Label(
            text="Ready",
            font_name=FONT_FAMILY,
            font_size="11.5sp",
            color=COLOR_TEXT_WHITE,
            size_hint_y=None,
            height=dp(20),
            halign="left",
            valign="middle"
        )
        self.lbl_progress_status.bind(size=self.lbl_progress_status.setter('text_size'))

        self.bar_progress = StudioProgressBar(max=100, value=0, size_hint_y=None, height=dp(18))

        row_hud = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(20))
        self.lbl_speed = Label(text="SPEED: --", font_name=FONT_FAMILY, font_size="10sp", color=COLOR_TEXT_MUTED, size_hint_x=0.5, halign="left", valign="middle")
        self.lbl_speed.bind(size=self.lbl_speed.setter('text_size'))
        self.lbl_eta = Label(text="ETA: --", font_name=FONT_FAMILY, font_size="10sp", color=COLOR_TEXT_MUTED, size_hint_x=0.5, halign="right", valign="middle")
        self.lbl_eta.bind(size=self.lbl_eta.setter('text_size'))
        row_hud.add_widget(self.lbl_speed)
        row_hud.add_widget(self.lbl_eta)

        self.card_progress.add_widget(row_tr_head)
        self.card_progress.add_widget(self.lbl_progress_status)
        self.card_progress.add_widget(self.bar_progress)
        self.card_progress.add_widget(row_hud)
        content.add_widget(self.card_progress)

        # Hardware Transport Row: Signal Red-Orange DOWNLOAD Pill + Circular Pause / Stop
        self.row_download_actions = BoxLayout(orientation="horizontal", spacing=dp(8), size_hint_y=None, height=dp(50))

        self.btn_download = GoldButton(text="DOWNLOAD", is_outline=False, is_signal=True, height_dp=50, radius_dp=25)
        self.btn_download.lbl.font_size = "15sp"
        self.btn_download.bind(on_release=self.action_start_download)

        self.btn_pause = IconButton(icon_type="pause", is_outline=True, height_dp=50, width_dp=50)
        self.btn_pause.bind(on_release=self.action_toggle_pause)

        self.btn_terminate = IconButton(icon_type="terminate", is_outline=True, height_dp=50, width_dp=50)
        self.btn_terminate.bind(on_release=self.action_terminate_download)

        self.row_download_actions.add_widget(self.btn_download)
        self.row_download_actions.add_widget(self.btn_pause)
        self.row_download_actions.add_widget(self.btn_terminate)
        content.add_widget(self.row_download_actions)

        scroll.add_widget(content)
        root.add_widget(scroll)
        self.add_widget(root)

    def switch_mode(self, mode):
        self.current_mode = mode
        if mode == "video":
            self.btn_mode_video.set_outline(False)
            self.btn_mode_audio.set_outline(True)
            self.format_slots_box.clear_widgets()
            self.format_slots_box.add_widget(self.grid_fmt_video)
            if not self.selected_format.startswith("video_"):
                self.select_format("video_best")
            else:
                self.select_format(self.selected_format)
        else:
            self.btn_mode_video.set_outline(True)
            self.btn_mode_audio.set_outline(False)
            self.format_slots_box.clear_widgets()
            self.format_slots_box.add_widget(self.grid_fmt_audio)
            if self.selected_format.startswith("video_"):
                self.select_format("mp3_320")
            else:
                self.select_format(self.selected_format)

    def select_format(self, key):
        self.selected_format = key
        for k, btn in self.fmt_buttons.items():
            is_active = (k == key)
            btn.set_outline(not is_active)

    def on_url_text_change(self, instance, text):
        Clock.unschedule(self._debounced_url_check)
        Clock.schedule_once(lambda dt: self._debounced_url_check(text), 0.15)

    def _debounced_url_check(self, text):
        t = text.strip()
        if t.startswith(('http://', 'https://')):
            plat = engine.detect_platform(t)
            if plat == "MukaPlay":
                self.badge_platform.text = "MUKAPLAY LINK DETECTED"
            else:
                parsed = engine.parse_url_structure(t)
                if parsed.get("is_mix"):
                    self.badge_platform.text = f"{plat.upper()} MIX (DEFAULT: SINGLE VIDEO)"
                elif parsed.get("has_both"):
                    self.badge_platform.text = f"{plat.upper()} (VIDEO + PLAYLIST DETECTED)"
                else:
                    self.badge_platform.text = f"{plat.upper()} LINK DETECTED"

    def action_clean_url(self, *args):
        url = self.input_url.text.strip()
        if url:
            cleaned = engine.clean_url(url, remove_playlist=True)
            self.input_url.text = cleaned
            self.action_inspect()

    def action_clear_input(self, *args):
        self.input_url.text = ""
        self.active_analysis = None
        self.single_cache = None
        self.playlist_cache = None
        self.badge_platform.text = "WAITING FOR LINK"
        self.lbl_inspect_title.text = "No media inspected yet"
        self.chip_items.text = "-- items"
        self.chip_dur.text = "-- duration"
        self.chip_size.text = "-- size"
        Animation.stop_all(self.row_scope)
        self.row_scope.disabled = True
        Animation(height=0, opacity=0.0, duration=0.20, t='out_quad').start(self.row_scope)

    def action_paste(self, *args):
        try:
            from kivy.core.clipboard import Clipboard
            txt = Clipboard.paste()
            if txt:
                clean_txt = txt.strip()
                urls = re.findall(r'https?://[^\s<>"\'\)]+', clean_txt)
                if urls:
                    self.input_url.text = urls[0]
                    self.action_inspect()
                else:
                    self.input_url.text = clean_txt
        except Exception:
            pass

    def action_inspect(self, *args):
        url = self.input_url.text.strip()
        if not url:
            return
        self.btn_inspect.set_text("Checking")
        self.badge_platform.text = "Checking link..."

        def worker():
            try:
                # By default inspects the single video if it's a mix/combo link
                res = engine.inspect_url(url, scope="single")
                Clock.schedule_once(lambda dt: self.on_inspect_success(res), 0)
            except Exception as e:
                Clock.schedule_once(lambda dt: self.on_inspect_error(str(e)), 0)

        threading.Thread(target=worker, daemon=True).start()

    def on_inspect_success(self, res):
        try:
            self.active_analysis = res
            self.single_cache = res
            self.btn_inspect.set_text("Check")
            
            # Configure badge
            badge_txt = f"VERIFIED {res['platform'].upper()}"
            if res.get("is_mix"):
                badge_txt = "VERIFIED YOUTUBE (MIX DETECTED)"
            elif res.get("has_both"):
                badge_txt = "VERIFIED YOUTUBE (VIDEO + PLAYLIST)"
            self.badge_platform.text = badge_txt

            self.lbl_inspect_title.text = res['title']
            self.chip_items.text = f"{res['track_count']} item(s)"
            self.chip_dur.text = res['duration_str']
            self.chip_size.text = f"~{res['size_estimate']}"

            # Setup Scope Buttons with fluid expansion animation
            if res.get("has_both"):
                Animation.stop_all(self.row_scope)
                self.row_scope.disabled = False
                Animation(height=dp(36), opacity=1.0, duration=0.25, t='out_cubic').start(self.row_scope)
                self.btn_scope_single.set_outline(False) # Selected
                self.btn_scope_playlist.set_outline(True)
            else:
                Animation.stop_all(self.row_scope)
                self.row_scope.disabled = True
                Animation(height=0, opacity=0.0, duration=0.20, t='out_quad').start(self.row_scope)
        except Exception:
            pass

    def on_inspect_error(self, err):
        try:
            self.btn_inspect.set_text("Check")
            self.badge_platform.text = "INSPECTION FAILED"
            clean_err = str(err)
            if "CERTIFICATE_VERIFY_FAILED" in clean_err or "CertificateVerifyError" in clean_err:
                clean_err = "SSL certificate verification failed"
            elif "Unsupported URL" in clean_err:
                clean_err = "Unsupported URL or domain"
            elif "HTTP Error 403" in clean_err:
                clean_err = "Access forbidden by host (403)"
            self.lbl_inspect_title.text = clean_err[:80]
            Animation.stop_all(self.row_scope)
            self.row_scope.disabled = True
            Animation(height=0, opacity=0.0, duration=0.20, t='out_quad').start(self.row_scope)
        except Exception:
            pass

    def switch_scope(self, scope):
        try:
            if not self.active_analysis or not self.active_analysis.get("has_both"):
                return
            url = self.active_analysis.get("original_url") or self.input_url.text.strip()
            
            if scope == "single":
                self.active_analysis["active_scope"] = "single"
                self.btn_scope_single.set_outline(False)
                self.btn_scope_playlist.set_outline(True)
                if self.single_cache:
                    self.lbl_inspect_title.text = self.single_cache["title"]
                    self.chip_items.text = f"{self.single_cache['track_count']} item(s)"
                    self.chip_dur.text = self.single_cache["duration_str"]
                    self.chip_size.text = f"~{self.single_cache['size_estimate']}"
            else:
                self.active_analysis["active_scope"] = "playlist"
                self.btn_scope_single.set_outline(True)
                self.btn_scope_playlist.set_outline(False)
                if self.playlist_cache:
                    self.lbl_inspect_title.text = self.playlist_cache["title"]
                    self.chip_items.text = f"{self.playlist_cache['track_count']} item(s)"
                    self.chip_dur.text = self.playlist_cache["duration_str"]
                    self.chip_size.text = f"~{self.playlist_cache['size_estimate']}"
                else:
                    self.lbl_inspect_title.text = "Fetching full playlist details..."
                    def worker():
                        try:
                            p_res = engine.inspect_url(url, scope="playlist")
                            self.playlist_cache = p_res
                            Clock.schedule_once(lambda dt: self.on_playlist_loaded(p_res), 0)
                        except Exception:
                            pass
                    threading.Thread(target=worker, daemon=True).start()
        except Exception:
            pass

    def on_playlist_loaded(self, res):
        try:
            if self.active_analysis and self.active_analysis.get("active_scope") == "playlist":
                self.lbl_inspect_title.text = res['title']
                self.chip_items.text = f"{res['track_count']} item(s)"
                self.chip_dur.text = res['duration_str']
                self.chip_size.text = f"~{res['size_estimate']}"
        except Exception:
            pass


    def action_toggle_pause(self, *args):
        if not getattr(self, 'is_downloading', False):
            return
        if not self.is_paused:
            self.is_paused = True
            self.pause_event.clear()
            self.btn_pause.set_icon("resume")
            self.lbl_progress_status.text = "Download paused"
            self.lbl_speed.text = "PAUSED"
        else:
            self.is_paused = False
            self.pause_event.set()
            self.btn_pause.set_icon("pause")
            self.lbl_progress_status.text = "Resuming download..."
            self.lbl_speed.text = "RESUMING"

    def action_terminate_download(self, *args):
        if not getattr(self, 'is_downloading', False):
            return
        self.lbl_progress_status.text = "Cancelling download..."
        self.stop_event.set()
        self.pause_event.set()

    def action_start_download(self, *args):
        try:
            if getattr(self, 'is_downloading', False):
                return

            url = self.input_url.text.strip()
            if not url:
                self.lbl_progress_status.text = "Please paste a link first."
                return

            cfg = engine.load_settings()
            dest_target = engine.ensure_valid_download_dir(cfg.get("download_dir"))
            staging_dir = engine.get_staging_download_dir()

            # Smart target URL resolution: Single video vs Playlist vs External platforms (MukaPlay)
            target_download_url = url
            muka_title = None
            if engine.detect_platform(target_download_url) == "MukaPlay":
                resolved_url, muka_title = engine.resolve_mukaplay_url(target_download_url)
                if resolved_url:
                    target_download_url = resolved_url

            parsed = engine.parse_url_structure(target_download_url)
            if self.active_analysis and isinstance(self.active_analysis, dict):
                if self.active_analysis.get("target_url"):
                    target_download_url = self.active_analysis.get("target_url")
                elif self.active_analysis.get("has_both") and self.active_analysis.get("active_scope") == "single":
                    target_download_url = self.active_analysis.get("clean_video_url") or target_download_url
            elif parsed.get("is_mix") and parsed.get("clean_video_url"):
                target_download_url = parsed["clean_video_url"]

            self.is_downloading = True
            self.is_paused = False
            self.stop_event.clear()
            self.pause_event.set()
            self.btn_pause.set_icon("pause")
            self.btn_download.set_text("DOWNLOADING...")
            self.bar_progress.value = 0
            self.lbl_pct.text = "0%"
            self.lbl_progress_status.text = "Preparing media stream..."

            def worker():
                filename_base = "Media_Download"
                full_path = ""
                try:
                    platform = (self.active_analysis.get('platform') if (self.active_analysis and isinstance(self.active_analysis, dict)) else None) or engine.detect_platform(url)
                    is_video = self.selected_format.startswith("video_")
                    bitrate = "320" if self.selected_format == "mp3_320" else ("192" if self.selected_format == "mp3_192" else "128")

                    title = (self.active_analysis.get('title') if (self.active_analysis and isinstance(self.active_analysis, dict)) else None) or muka_title or f"{platform} Clip"
                    cleaned = engine.clean_filename(title, 1)
                    ext_target = "mp4" if is_video else ("m4a" if self.selected_format == "m4a" else "mp3")

                    if is_video:
                        if self.selected_format == "video_1080":
                            q_tag = "1080p"
                        elif self.selected_format == "video_720":
                            q_tag = "720p"
                        elif self.selected_format == "video_480":
                            q_tag = "480p"
                        else:
                            q_tag = "Best"
                        clean_title = re.sub(r'\s*\[(best|1080p?|720p?|480p?|320k|192k|128k|m4a)\]$', '', cleaned, flags=re.IGNORECASE)
                        filename_base = f"{clean_title} [{q_tag}]"
                    else:
                        q_tag = "320k" if self.selected_format == "mp3_320" else ("192k" if self.selected_format == "mp3_192" else ("m4a" if self.selected_format == "m4a" else "128k"))
                        plain_path = os.path.join(staging_dir, f"{cleaned}.{ext_target}")
                        if os.path.exists(plain_path):
                            clean_title = re.sub(r'\s*\[(320k|192k|128k|m4a)\]$', '', cleaned, flags=re.IGNORECASE)
                            filename_base = f"{clean_title} [{q_tag}]"
                        else:
                            filename_base = cleaned

                    full_path = os.path.join(staging_dir, f"{filename_base}.{ext_target}")

                    try:
                        Clock.schedule_once(lambda dt, n=filename_base, p=full_path, f=self.selected_format: self.app_ref.manager_screen.add_item(n, "Downloading", p, f), 0)
                    except Exception:
                        pass

                    def progress_hook(d):
                        if self.stop_event.is_set():
                            raise Exception("Stopped by user")
                        while not self.pause_event.is_set():
                            if self.stop_event.is_set():
                                raise Exception("Stopped by user")
                            time.sleep(0.20)
                        try:
                            if d.get('status') == 'downloading':
                                total = d.get('total_bytes') or d.get('total_bytes_estimate') or 0
                                downloaded = d.get('downloaded_bytes') or 0
                                speed = d.get('speed') or 0
                                speed_str = f"{speed / (1024*1024):.1f} MB/s" if speed else ""
                                eta = d.get('eta') or 0
                                eta_str = f"{eta}s" if eta else ""
                                if total > 0:
                                    pct = min(100.0, max(0.0, (downloaded / total) * 100))
                                    Clock.schedule_once(lambda dt, p=pct, s=speed_str, e=eta_str: self.update_progress_ui(p, s, e), 0)
                        except Exception:
                            pass

                    desktop_ffmpeg = None
                    if IS_ANDROID:
                        # Android: native pre-muxed single stream preferring H.264 + AAC with audio
                        if is_video:
                            fmt_opts = engine.build_video_format_options(self.selected_format, has_ffmpeg=False)
                            fmt_str = fmt_opts['format']
                            fmt_sort = fmt_opts['format_sort']
                        else:
                            fmt_str = 'bestaudio[ext=m4a]/bestaudio[ext=mp3]/bestaudio/best'
                            fmt_sort = None

                        opts = {
                            'quiet': True,
                            'no_warnings': True,
                            'extractor_args': {
                                'youtube': {
                                    'player_client': ['android', 'ios', 'web']
                                }
                            },
                            'format': fmt_str,
                            'outtmpl': os.path.join(staging_dir, f"{filename_base}.%(ext)s"),
                            'overwrites': True,
                            'progress_hooks': [progress_hook],
                            'http_headers': {
                                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36'
                            }
                        }
                        if fmt_sort:
                            opts['format_sort'] = fmt_sort
                    else:
                        # Desktop simulator: detect FFmpeg for universal H.264 + AAC-LC compatibility
                        import shutil
                        desktop_ffmpeg = shutil.which("ffmpeg")
                        if not desktop_ffmpeg:
                            try:
                                import imageio_ffmpeg
                                desktop_ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
                            except Exception:
                                desktop_ffmpeg = None

                        if is_video:
                            fmt_opts = engine.build_video_format_options(self.selected_format, has_ffmpeg=bool(desktop_ffmpeg))
                            opts = {
                                'quiet': True,
                                'no_warnings': True,
                                'extractor_args': {
                                    'youtube': {
                                        'player_client': ['android', 'ios', 'web']
                                    }
                                },
                                'format': fmt_opts['format'],
                                'format_sort': fmt_opts['format_sort'],
                                'merge_output_format': 'mp4',
                                'outtmpl': os.path.join(staging_dir, f"{filename_base}.%(ext)s"),
                                'overwrites': True,
                                'progress_hooks': [progress_hook],
                                'http_headers': {
                                    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36'
                                }
                            }
                            if desktop_ffmpeg:
                                opts['ffmpeg_location'] = desktop_ffmpeg
                        else:
                            postprocessors = [{'key': 'FFmpegExtractAudio', 'preferredcodec': 'mp3' if self.selected_format != 'm4a' else 'm4a', 'preferredquality': bitrate}]
                            opts = {
                                'quiet': True,
                                'no_warnings': True,
                                'extractor_args': {
                                    'youtube': {
                                        'player_client': ['android', 'ios', 'web']
                                    }
                                },
                                'format': 'bestaudio/best',
                                'outtmpl': os.path.join(staging_dir, f"{filename_base}.%(ext)s"),
                                'overwrites': True,
                                'progress_hooks': [progress_hook],
                                'postprocessors': postprocessors,
                                'http_headers': {
                                    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36'
                                }
                            }
                            if desktop_ffmpeg:
                                opts['ffmpeg_location'] = desktop_ffmpeg

                    import yt_dlp
                    with yt_dlp.YoutubeDL(opts) as ydl:
                        info = ydl.extract_info(target_download_url, download=True)
                        actual_path = ydl.prepare_filename(info) if info else ""
                        if not actual_path or not os.path.exists(actual_path):
                            for f in os.listdir(staging_dir):
                                if f.startswith(filename_base) and not f.endswith(('.part', '.ytdl')):
                                    actual_path = os.path.join(staging_dir, f)
                                    break
                        real_path = actual_path if (actual_path and os.path.exists(actual_path)) else full_path

                    if is_video and not IS_ANDROID and desktop_ffmpeg and real_path and os.path.exists(real_path):
                        engine.ensure_compatible_mp4(real_path, desktop_ffmpeg)

                    if real_path and os.path.exists(real_path):
                        mime_type = "video/mp4" if is_video else ("audio/mp4" if self.selected_format == "m4a" else "audio/mpeg")
                        final_dest = engine.save_file_to_destination(
                            real_path,
                            dest_target,
                            os.path.basename(real_path),
                            mime_type
                        )
                    else:
                        final_dest = real_path

                    Clock.schedule_once(lambda dt, n=filename_base, p=final_dest: self.on_download_complete(n, p), 0)
                except Exception as e:
                    err_msg = str(e)
                    if self.stop_event.is_set() or "Stopped by user" in err_msg:
                        try:
                            for f in os.listdir(staging_dir):
                                if f.startswith(filename_base) or f.endswith(".part") or f.endswith(".ytdl"):
                                    fp = os.path.join(staging_dir, f)
                                    if os.path.isfile(fp):
                                        os.remove(fp)
                        except Exception:
                            pass
                        Clock.schedule_once(lambda dt, n=filename_base: self.on_download_cancelled(n), 0)
                    else:
                        Clock.schedule_once(lambda dt, n=filename_base, err=err_msg: self.on_download_failed(n, err), 0)

            threading.Thread(target=worker, daemon=True).start()
        except Exception as e:
            self.is_downloading = False
            self.is_paused = False
            self.pause_event.set()
            self.btn_pause.set_icon("pause")
            self.btn_download.set_text("DOWNLOAD")
            self.lbl_progress_status.text = f"Init error: {str(e)[:45]}"

    def update_progress_ui(self, pct, speed, eta):
        try:
            self.bar_progress.value = pct
            self.lbl_pct.text = f"{int(pct)}%"
            if speed:
                self.lbl_speed.text = f"SPEED: {speed}"
            if eta:
                self.lbl_eta.text = f"ETA: {eta}"
        except Exception:
            pass

    def on_download_complete(self, name, full_path):
        try:
            self.is_downloading = False
            self.is_paused = False
            self.pause_event.set()
            self.btn_pause.set_icon("pause")
            self.btn_download.set_text("DOWNLOAD")
            self.bar_progress.value = 100
            self.lbl_pct.text = "100%"
            self.lbl_progress_status.text = f"Saved: {name[:35]}"
            self.lbl_speed.text = "SPEED: --"
            self.lbl_eta.text = "ETA: --"
            try:
                p_str = str(full_path).lower()
                n_str = str(name).lower()
                is_vid = any(p_str.endswith(ext) or n_str.endswith(ext) for ext in ('.mp4', '.mkv', '.webm', '.avi', '.mov')) or getattr(self, 'selected_format', '') == 'video'
                fmt_tag = "MP4" if is_vid else "MP3"
                engine.add_to_history(name, full_path, fmt_tag)
                self.app_ref.manager_screen.add_item(name, "Saved", full_path, fmt_tag)
                self.app_ref.manager_screen.mark_completed(name, full_path)
            except Exception:
                pass
            if IS_ANDROID and full_path and not engine.is_content_uri(full_path) and os.path.exists(full_path):
                try:
                    MediaScannerConnection = autoclass('android.media.MediaScannerConnection')
                    PythonActivity = autoclass('org.kivy.android.PythonActivity')
                    context = PythonActivity.mActivity
                    MediaScannerConnection.scanFile(context, [full_path], None, None)
                except Exception:
                    pass
        except Exception:
            pass

    def on_download_cancelled(self, name):
        try:
            self.is_downloading = False
            self.is_paused = False
            self.pause_event.set()
            self.btn_pause.set_icon("pause")
            self.btn_download.set_text("DOWNLOAD")
            self.bar_progress.value = 0
            self.lbl_pct.text = "0%"
            self.lbl_progress_status.text = "Download cancelled"
            self.lbl_speed.text = "SPEED: --"
            self.lbl_eta.text = "ETA: --"
            try:
                self.app_ref.manager_screen.mark_failed(name)
            except Exception:
                pass
        except Exception:
            pass

    def on_download_failed(self, name, err):
        try:
            self.is_downloading = False
            self.is_paused = False
            self.pause_event.set()
            self.btn_pause.set_icon("pause")
            self.btn_download.set_text("DOWNLOAD")
            clean_err = str(err)
            if "CERTIFICATE_VERIFY_FAILED" in clean_err or "CertificateVerifyError" in clean_err:
                clean_err = "SSL certificate verification failed"
            elif "Requested format is not available" in clean_err:
                clean_err = "Format unavailable on host"
            elif "HTTP Error 403" in clean_err:
                clean_err = "Access forbidden (403)"
            elif "Video unavailable" in clean_err:
                clean_err = "Media unavailable"
            elif "Private video" in clean_err:
                clean_err = "Media is private"
            elif "Failed to save to Android MediaStore Downloads" in clean_err:
                clean_err = "Storage save failed"
            self.lbl_progress_status.text = f"Error: {clean_err[:60]}"
            try:
                self.app_ref.manager_screen.mark_failed(name)
            except Exception:
                pass
        except Exception:
            pass
# Known Inbuilt OEM & Third-Party File Explorer Packages
FILE_EXPLORER_PACKAGES = [
    # Inbuilt OEM File Explorers
    "com.sec.android.app.myfiles",          # Samsung My Files
    "com.mi.android.globalFileexplorer",   # Xiaomi / POCO File Manager Global
    "com.android.fileexplorer",             # Xiaomi / MIUI File Manager
    "com.coloros.filemanager",              # OPPO / Realme File Manager
    "com.oneplus.filemanager",              # OnePlus File Manager
    "com.vivo.filemanager",                 # Vivo / iQOO File Manager
    "com.huawei.hidisk",                    # Huawei Files
    "com.lenovo.filebrowser",               # Lenovo File Manager
    "com.asus.filemanager",                 # Asus File Manager
    "com.transsion.filemanager",            # Tecno / Infinix / Itel File Manager
    # Popular Third-Party File Explorers
    "ru.zdevs.zarchiver",                   # ZArchiver
    "ru.zdevs.zarchiver.pro",               # ZArchiver Pro
    "com.estrongs.android.pop",             # ES File Explorer
    "com.cxinventor.file.explorer",         # Cx File Explorer
    "pl.solidexplorer2",                    # Solid Explorer
    "com.mixplorer",                        # MiXplorer
    "com.mixplorer.silver",                 # MiXplorer Silver
    "com.ghisler.android.TotalCommander",   # Total Commander
    "com.alphainventor.filemanager",        # File Manager+
    "me.zhanghai.android.files",            # Material Files
    "com.lonelycatgames.Xplore",            # X-plore File Manager
    "com.amaze.filemanager",                # Amaze File Manager
    # System / Google
    "com.google.android.apps.nbu.files",    # Google Files
    "com.android.documentsui",              # AOSP Files / DocumentsUI
]


# ==========================================================
# SCREEN 2: DOWNLOAD MANAGER
# ==========================================================
class ManagerScreen(Screen):
    def __init__(self, app_ref, **kwargs):
        super().__init__(**kwargs)
        self.app_ref = app_ref
        self.items_data = {}

        root = BoxLayout(orientation="vertical", padding=[dp(16), dp(44), dp(16), dp(78)], spacing=dp(12))

        # Header
        hdr = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(40))
        lbl_brand = Label(
            text="04  LIBRARY",
            font_name=FONT_DOT,
            font_size="19sp",
            bold=True,
            color=COLOR_TEXT_WHITE,
            halign="left"
        )
        lbl_brand.bind(size=lbl_brand.setter('text_size'))
        hdr.add_widget(lbl_brand)
        root.add_widget(hdr)

        scroll = ScrollView(
            size_hint=(1, 1),
            do_scroll_x=False,
            scroll_distance=dp(6),
            scroll_timeout=180,
            smooth_scroll_end=16,
            bar_width=0
        )
        self.list_layout = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(10))
        self.list_layout.bind(minimum_height=self.list_layout.setter('height'))

        # Actionable Empty State (with direct navigation back to Downloader)
        self.lbl_empty = BoxLayout(orientation="vertical", spacing=dp(12), size_hint_y=None, height=dp(150), padding=[dp(16), dp(24), dp(16), dp(8)])
        lbl_empty_text = Label(
            text="No downloads yet.\nPaste a link in Downloader to save video or audio.",
            font_name=FONT_FAMILY,
            font_size="13sp",
            color=COLOR_TEXT_MUTED,
            size_hint_y=None,
            height=dp(52),
            halign="center",
            valign="middle"
        )
        lbl_empty_text.bind(size=lbl_empty_text.setter('text_size'))
        btn_go_home = GoldButton(text="Go to Downloader", is_outline=False, height_dp=42)
        btn_go_home.bind(on_release=lambda *_: self.app_ref.switch_screen("home", direction="right") if self.app_ref else None)
        self.lbl_empty.add_widget(lbl_empty_text)
        self.lbl_empty.add_widget(btn_go_home)
        self.list_layout.add_widget(self.lbl_empty)

        scroll.add_widget(self.list_layout)
        root.add_widget(scroll)

        btn_clear = GoldButton(text="Clear list", is_outline=True, height_dp=42, tooltip="Clear download history from this list.")
        btn_clear.bind(on_release=self.clear_all)
        root.add_widget(btn_clear)

        self.add_widget(root)
        Clock.schedule_once(lambda dt: self.load_app_downloads(), 0.5)

    def on_pre_enter(self, *args):
        super().on_pre_enter(*args)
        self.load_app_downloads()

    def load_app_downloads(self):
        try:
            items = engine.load_history()
            if not items:
                if self.lbl_empty not in self.list_layout.children:
                    self.list_layout.clear_widgets()
                    self.items_data.clear()
                    self.list_layout.add_widget(self.lbl_empty)
                return

            if self.lbl_empty in self.list_layout.children:
                self.list_layout.remove_widget(self.lbl_empty)

            for it in items:
                name = it.get("name", "")
                path = it.get("path", "")
                fmt = it.get("format", "MP4")
                if name and name not in self.items_data:
                    self.add_item(name, "Saved", path, fmt, animate=False)
                    self.mark_completed(name, path)
        except Exception:
            pass

    def add_item(self, name, status, path, fmt, animate=True):
        try:
            if name in self.items_data:
                self.mark_completed(name, path)
                return

            if self.lbl_empty in self.list_layout.children:
                self.list_layout.remove_widget(self.lbl_empty)

            card = CardBox(orientation="vertical", padding=dp(10), spacing=dp(6), size_hint_y=None, height=dp(88))
            
            row_top = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(24))
            lbl_title = Label(
                text=name[:40],
                font_name=FONT_FAMILY,
                font_size="13sp",
                bold=True,
                color=COLOR_TEXT_WHITE,
                halign="left"
            )
            lbl_title.bind(size=lbl_title.setter('text_size'))
            
            lbl_status = Label(
                text=status,
                font_name=FONT_FAMILY,
                font_size="11sp",
                bold=True,
                color=COLOR_GOLD,
                size_hint_x=0.35,
                halign="right"
            )
            lbl_status.bind(size=lbl_status.setter('text_size'))
            row_top.add_widget(lbl_title)
            row_top.add_widget(lbl_status)
            card.add_widget(row_top)

            row_actions = BoxLayout(orientation="horizontal", spacing=dp(8), size_hint_y=None, height=dp(36))
            btn_open = GoldButton(text="Open", is_outline=True, height_dp=36, size_hint_x=0.5, tooltip="Open this media file in your default player.")
            btn_open.bind(on_release=lambda x, n=name: self.open_item_file(n))
            btn_folder = GoldButton(text="Folder", is_outline=True, height_dp=36, size_hint_x=0.5, tooltip="Open the folder containing this file.")
            btn_folder.bind(on_release=lambda x, n=name: self.open_item_folder(n))
            row_actions.add_widget(btn_open)
            row_actions.add_widget(btn_folder)
            card.add_widget(row_actions)

            self.items_data[name] = {"card": card, "status_lbl": lbl_status, "path": path, "format": fmt}
            if animate:
                card.opacity = 0
                self.list_layout.add_widget(card)
                Animation(opacity=1.0, duration=0.20, t='out_quad').start(card)
            else:
                card.opacity = 1.0
                self.list_layout.add_widget(card)
        except Exception:
            pass

    def mark_completed(self, name, full_path):
        try:
            if name in self.items_data:
                self.items_data[name]["status_lbl"].text = "Saved"
                self.items_data[name]["status_lbl"].color = COLOR_GREEN
                self.items_data[name]["path"] = full_path
        except Exception:
            pass

    def mark_failed(self, name):
        try:
            if name in self.items_data:
                self.items_data[name]["status_lbl"].text = "Failed"
                self.items_data[name]["status_lbl"].color = COLOR_DANGER
        except Exception:
            pass

    def open_item_file(self, name):
        item = self.items_data.get(name, {})
        path = item.get("path", "")
        fmt = item.get("format", "")
        self.open_file(path, fmt=fmt, name=name)

    def open_item_folder(self, name):
        item = self.items_data.get(name, {})
        path = item.get("path", "")
        self.open_folder(path)

    def _launch_view_intent(self, target_uri, mime="*/*"):
        try:
            if not IS_ANDROID:
                return
            PythonActivity = autoclass('org.kivy.android.PythonActivity')
            currentActivity = PythonActivity.mActivity
            Intent = autoclass('android.content.Intent')
            ClipData = autoclass('android.content.ClipData')
            String = autoclass('java.lang.String')

            try:
                resolved_mime = currentActivity.getContentResolver().getType(target_uri)
                if resolved_mime:
                    mime = resolved_mime
            except Exception:
                pass

            intent = Intent(Intent.ACTION_VIEW)
            intent.setDataAndType(target_uri, mime)
            intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
            try:
                clip = ClipData.newRawUri(String("media"), target_uri)
                intent.setClipData(clip)
            except Exception:
                pass

            # Try direct launch first if a default player is configured
            try:
                currentActivity.startActivity(intent)
                return
            except Exception:
                pass

            # Fallback to chooser with CharSequence title
            try:
                title = String("Open media with...")
                chooser = Intent.createChooser(intent, title)
                chooser.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                chooser.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                try:
                    chooser.setClipData(intent.getClipData())
                except Exception:
                    pass
                currentActivity.startActivity(chooser)
            except Exception:
                chooser = Intent.createChooser(intent, None)
                chooser.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                currentActivity.startActivity(chooser)
        except Exception as e:
            Logger.error(f"UniversalDownloader: Failed to start view intent for '{target_uri}': {e}")

    def open_file(self, path, fmt="", name=""):
        try:
            if not path:
                return
            if IS_ANDROID:
                try:
                    is_content = engine.is_content_uri(path)
                    if not is_content and not os.path.exists(path):
                        return

                    PythonActivity = autoclass('org.kivy.android.PythonActivity')
                    currentActivity = PythonActivity.mActivity
                    Uri = autoclass('android.net.Uri')

                    p_str = str(path).lower()
                    n_str = str(name).lower()
                    f_str = str(fmt).lower()

                    is_video = (
                        any(p_str.endswith(ext) or n_str.endswith(ext) for ext in ('.mp4', '.mkv', '.webm', '.avi', '.mov', '.3gp'))
                        or f_str in ("mp4", "video_best", "video_1080", "video_720", "video_480", "video")
                        or "video" in f_str
                        or any(tag in n_str for tag in ("[best]", "[1080p]", "[720p]", "[480p]"))
                    )
                    is_audio = (
                        any(p_str.endswith(ext) or n_str.endswith(ext) for ext in ('.mp3', '.m4a', '.wav', '.opus', '.aac', '.flac', '.ogg'))
                        or f_str in ("mp3", "m4a", "mp3_320", "mp3_192", "mp3_128", "audio")
                        or "audio" in f_str
                        or any(tag in n_str for tag in ("[320k]", "[192k]", "[128k]", "[m4a]"))
                    )

                    if not is_video and not is_audio:
                        is_video = True

                    mime = "video/*" if is_video else "audio/*"

                    # Case 1: Already an Android content URI (MediaStore item or SAF document URI)
                    if is_content:
                        target_uri = Uri.parse(str(path))
                        self._launch_view_intent(target_uri, mime)
                        return

                    # Case 2: Filesystem path - resolve content URI via MediaStore
                    resolver = currentActivity.getContentResolver()
                    ContentUris = autoclass('android.content.ContentUris')

                    filename = os.path.basename(path)
                    target_uri = None
                    tables = []
                    if is_video:
                        try:
                            MediaStoreVideo = autoclass('android.provider.MediaStore$Video$Media')
                            tables.append(MediaStoreVideo.EXTERNAL_CONTENT_URI)
                        except Exception:
                            tables.append(Uri.parse("content://media/external/video/media"))
                    elif is_audio:
                        try:
                            MediaStoreAudio = autoclass('android.provider.MediaStore$Audio$Media')
                            tables.append(MediaStoreAudio.EXTERNAL_CONTENT_URI)
                        except Exception:
                            tables.append(Uri.parse("content://media/external/audio/media"))
                    try:
                        MediaStoreDownloads = autoclass('android.provider.MediaStore$Downloads')
                        tables.append(MediaStoreDownloads.EXTERNAL_CONTENT_URI)
                    except Exception:
                        tables.append(Uri.parse("content://media/external/downloads"))
                    try:
                        MediaStoreFiles = autoclass('android.provider.MediaStore$Files')
                        String = autoclass('java.lang.String')
                        tables.append(MediaStoreFiles.getContentUri(String("external")))
                    except Exception:
                        tables.append(Uri.parse("content://media/external/file"))

                    # Query by DISPLAY_NAME using literal column constants
                    for table in tables:
                        try:
                            cursor = resolver.query(
                                table,
                                ["_id"],
                                "_display_name = ?",
                                [filename],
                                "date_added DESC"
                            )
                            if cursor and cursor.moveToFirst():
                                media_id = cursor.getLong(0)
                                target_uri = ContentUris.withAppendedId(table, media_id)
                                cursor.close()
                                break
                            if cursor:
                                cursor.close()
                        except Exception:
                            pass

                    # Fallback query using deprecated _data column for legacy indexed paths
                    if not target_uri:
                        for table in tables:
                            try:
                                cursor = resolver.query(
                                    table,
                                    ["_id"],
                                    "_data = ?",
                                    [path],
                                    None
                                )
                                if cursor and cursor.moveToFirst():
                                    media_id = cursor.getLong(0)
                                    target_uri = ContentUris.withAppendedId(table, media_id)
                                    cursor.close()
                                    break
                                if cursor:
                                    cursor.close()
                            except Exception:
                                pass

                    if target_uri:
                        self._launch_view_intent(target_uri, mime)
                        return

                    # Case 3: Filesystem path not yet indexed in MediaStore
                    try:
                        MediaScannerConnection = autoclass('android.media.MediaScannerConnection')

                        class ScanCompletedListener(PythonJavaClass):
                            __javacontext__ = 'app'
                            __javainterfaces__ = ['android/media/MediaScannerConnection$OnScanCompletedListener']

                            def __init__(self, app_ref, file_mime):
                                super().__init__()
                                self.app_ref = app_ref
                                self.file_mime = file_mime

                            @java_method('(Ljava/lang/String;Landroid/net/Uri;)V')
                            def onScanCompleted(self, scanned_path, scanned_uri):
                                if scanned_uri and self.app_ref:
                                    from kivy.clock import Clock
                                    Clock.schedule_once(
                                        lambda dt: self.app_ref._launch_view_intent(scanned_uri, self.file_mime),
                                        0
                                    )

                        listener = ScanCompletedListener(self, mime)
                        MediaScannerConnection.scanFile(currentActivity, [path], [mime], listener)
                    except Exception as scan_err:
                        Logger.error(f"UniversalDownloader: MediaScanner scanFile failed for '{path}': {scan_err}")
                except Exception as e:
                    Logger.error(f"UniversalDownloader: Failed to open file: {e}")
            else:
                if not os.path.exists(path):
                    return
                if sys.platform == "win32":
                    os.startfile(path)
                elif sys.platform == "darwin":
                    subprocess.run(["open", path])
                else:
                    subprocess.run(["xdg-open", path])
        except Exception:
            pass

    def _launch_folder_chooser(self, currentActivity, target_tree_uri=None):
        Intent = autoclass('android.content.Intent')
        Uri = autoclass('android.net.Uri')
        String = autoclass('java.lang.String')
        Array = autoclass('java.lang.reflect.Array')
        DownloadManager = autoclass('android.app.DownloadManager')
        pm = currentActivity.getPackageManager()

        if target_tree_uri:
            try:
                DocumentsContract = autoclass('android.provider.DocumentsContract')
                tree_uri = Uri.parse(str(target_tree_uri))
                doc_id = DocumentsContract.getTreeDocumentId(tree_uri)
                folder_uri = DocumentsContract.buildDocumentUriUsingTree(tree_uri, doc_id)
            except Exception:
                folder_uri = Uri.parse(str(target_tree_uri))
        else:
            folder_uri = Uri.parse("content://com.android.externalstorage.documents/document/primary%3ADownload")

        base_intent = Intent(Intent.ACTION_VIEW)
        base_intent.setDataAndType(folder_uri, "vnd.android.document/directory")
        base_intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_GRANT_READ_URI_PERMISSION)

        extra_intents = []
        added_pkgs = set()

        # 1. DownloadManager ACTION_VIEW_DOWNLOADS (Google Files & AOSP DocumentsUI)
        try:
            dm_intent = Intent(DownloadManager.ACTION_VIEW_DOWNLOADS)
            dm_intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            extra_intents.append(dm_intent)
        except Exception:
            pass

        # 2. Inbuilt OEM & Third-Party File Explorers
        for pkg in FILE_EXPLORER_PACKAGES:
            try:
                try:
                    pm.getPackageInfo(pkg, 0)
                    installed = True
                except Exception:
                    installed = False
                if not installed:
                    continue

                pkg_intent = None
                try:
                    it = Intent(Intent.ACTION_VIEW)
                    it.setPackage(pkg)
                    it.setDataAndType(folder_uri, "vnd.android.document/directory")
                    it.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_GRANT_READ_URI_PERMISSION)
                    if it.resolveActivity(pm) is not None:
                        pkg_intent = it
                except Exception:
                    pass

                if pkg_intent is None:
                    try:
                        pkg_intent = pm.getLaunchIntentForPackage(pkg)
                        if pkg_intent is not None:
                            pkg_intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                    except Exception:
                        pass

                if pkg_intent is not None and pkg not in added_pkgs:
                    extra_intents.append(pkg_intent)
                    added_pkgs.add(pkg)
            except Exception:
                pass

        # 3. Query system for any other directory/folder handlers
        for m_type in ("vnd.android.document/directory", "resource/folder"):
            try:
                q_intent = Intent(Intent.ACTION_VIEW)
                q_intent.setType(m_type)
                matches = pm.queryIntentActivities(q_intent, 0)
                if matches:
                    for i in range(matches.size()):
                        ri = matches.get(i)
                        if ri and ri.activityInfo:
                            p_name = str(ri.activityInfo.packageName)
                            if p_name and p_name not in added_pkgs and p_name != currentActivity.getPackageName():
                                app_it = Intent(Intent.ACTION_VIEW)
                                app_it.setPackage(p_name)
                                app_it.setDataAndType(folder_uri, m_type)
                                app_it.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_GRANT_READ_URI_PERMISSION)
                                extra_intents.append(app_it)
                                added_pkgs.add(p_name)
            except Exception:
                pass

        # Create system chooser with "Open folder with..." title
        try:
            title = String("Open folder with...")
            chooser = Intent.createChooser(base_intent, title)
            chooser.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_GRANT_READ_URI_PERMISSION)
            if extra_intents:
                try:
                    intents_array = Array.newInstance(Intent, len(extra_intents))
                    for idx, it in enumerate(extra_intents):
                        Array.set(intents_array, idx, it)
                    chooser.putExtra(Intent.EXTRA_INITIAL_INTENTS, intents_array)
                except Exception as arr_err:
                    Logger.warning(f"UniversalDownloader: EXTRA_INITIAL_INTENTS array error: {arr_err}")
            currentActivity.startActivity(chooser)
            return True
        except Exception as e:
            Logger.warning(f"UniversalDownloader: Chooser launch failed: {e}")
            try:
                dm_intent = Intent(DownloadManager.ACTION_VIEW_DOWNLOADS)
                dm_intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                currentActivity.startActivity(dm_intent)
                return True
            except Exception as e2:
                Logger.error(f"UniversalDownloader: Both chooser and DownloadManager failed: {e2}")
                return False

    def open_folder(self, path):
        try:
            cfg = engine.load_settings()
            default_dir = cfg.get("download_dir", engine.get_default_download_dir())

            # 1. Determine folder target and whether custom SAF tree is requested
            is_custom_tree = False
            target_tree_uri = None
            is_downloads = False

            if path:
                if engine.is_tree_uri(path):
                    is_custom_tree = True
                    target_tree_uri = str(path)
                elif engine.is_document_uri(path):
                    parent_tree = engine.extract_parent_tree_uri(path)
                    if parent_tree:
                        is_custom_tree = True
                        target_tree_uri = parent_tree
                    else:
                        Logger.warning(f"UniversalDownloader: Document URI '{path}' lacks a navigable parent tree URI.")
                        return False
                elif engine.is_mediastore_uri(path):
                    is_downloads = True
                elif not engine.is_content_uri(path):
                    if os.path.isfile(path):
                        folder = os.path.dirname(path)
                    elif os.path.isdir(path):
                        folder = path
                    else:
                        folder = default_dir
                    if engine.is_tree_uri(folder):
                        is_custom_tree = True
                        target_tree_uri = folder
                    else:
                        is_downloads = (folder == "downloads" or folder == engine.get_default_download_dir())
            else:
                if engine.is_tree_uri(default_dir):
                    is_custom_tree = True
                    target_tree_uri = default_dir
                else:
                    is_downloads = True

            if IS_ANDROID:
                try:
                    PythonActivity = autoclass('org.kivy.android.PythonActivity')
                    currentActivity = PythonActivity.mActivity

                    # Case 1: SAF Tree URI (user-selected custom folder or parent of SAF download)
                    if is_custom_tree and target_tree_uri:
                        # Verify permissions are still granted for this tree URI
                        try:
                            persisted_perms = currentActivity.getContentResolver().getPersistedUriPermissions()
                            has_perm = False
                            for perm in persisted_perms:
                                p_uri = str(perm.getUri().toString())
                                if p_uri in target_tree_uri or target_tree_uri.startswith(p_uri):
                                    if perm.isReadPermission():
                                        has_perm = True
                                        break
                            if persisted_perms is not None and not has_perm:
                                Logger.error(f"UniversalDownloader: Cannot open custom folder. Storage Access Framework permission has been revoked for '{target_tree_uri}'.")
                                return False
                        except Exception as e:
                            Logger.debug(f"UniversalDownloader: Permission check skipped or failed: {e}")

                        return self._launch_folder_chooser(currentActivity, target_tree_uri=target_tree_uri)

                    # Case 2: MediaStore or standard public downloads folder
                    if is_downloads:
                        return self._launch_folder_chooser(currentActivity)

                    # Case 3: Other local filesystem directory
                    if path and os.path.isdir(path):
                        Logger.info(f"UniversalDownloader: Target directory is filesystem path: {path}")
                        return True
                    else:
                        Logger.error(f"UniversalDownloader: Destination '{path}' is not a valid folder.")
                        return False
                except Exception as e:
                    Logger.error(f"UniversalDownloader: Failed to open folder: {e}")
                    return False
            else:
                target_folder = target_tree_uri if (is_custom_tree and target_tree_uri) else (path if path and os.path.isdir(path) else default_dir)
                if not os.path.exists(target_folder):
                    try:
                        os.makedirs(target_folder, exist_ok=True)
                    except Exception:
                        pass
                if sys.platform == "win32":
                    os.startfile(target_folder)
                elif sys.platform == "darwin":
                    subprocess.run(["open", target_folder])
                else:
                    subprocess.run(["xdg-open", target_folder])
                return True
        except Exception as e:
            Logger.error(f"UniversalDownloader: open_folder error: {e}")
            return False

    def clear_all(self, *args):
        engine.clear_history()
        self.list_layout.clear_widgets()
        self.items_data.clear()
        self.list_layout.add_widget(self.lbl_empty)


# ==========================================================
# SCREEN 3: SETTINGS
# ==========================================================
class SettingsScreen(Screen):
    def __init__(self, app_ref, **kwargs):
        super().__init__(**kwargs)
        self.app_ref = app_ref
        self.cfg = engine.load_settings()

        root = BoxLayout(orientation="vertical", padding=[dp(16), dp(44), dp(16), dp(78)], spacing=dp(12))

        # Header
        hdr = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(40))
        lbl_brand = Label(
            text="05  SETTINGS",
            font_name=FONT_DOT,
            font_size="19sp",
            bold=True,
            color=COLOR_TEXT_WHITE,
            halign="left"
        )
        lbl_brand.bind(size=lbl_brand.setter('text_size'))
        hdr.add_widget(lbl_brand)
        root.add_widget(hdr)

        scroll = ScrollView(
            size_hint=(1, 1),
            do_scroll_x=False,
            scroll_distance=dp(6),
            scroll_timeout=180,
            smooth_scroll_end=16,
            bar_width=0
        )
        content = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(12))
        content.bind(minimum_height=content.setter('height'))

        # Destination Storage Card
        card_dest = CardBox(orientation="vertical", padding=dp(14), spacing=dp(10), size_hint_y=None)
        card_dest.bind(minimum_height=card_dest.setter('height'))

        lbl_dest_head = Label(
            text="Download location",
            font_name=FONT_FAMILY,
            font_size="12.5sp",
            bold=True,
            color=COLOR_TEXT_WHITE,
            size_hint_y=None,
            height=dp(20),
            halign="left",
            valign="middle"
        )
        lbl_dest_head.bind(size=lbl_dest_head.setter('text_size'))
        card_dest.add_widget(lbl_dest_head)

        current_dest = self.cfg.get("download_dir", engine.get_default_download_dir())
        path_wrap = CardBox(bg_color=COLOR_SURFACE_ALT, border_color=COLOR_BORDER, radius=10, padding=[dp(4), dp(2)], size_hint_y=None, height=dp(44))
        self.lbl_active_path = TextInput(
            text=engine.uri_to_display_name(current_dest),
            font_name=FONT_FAMILY,
            font_size="12.5sp",
            readonly=True,
            multiline=False,
            size_hint_y=None,
            height=dp(40),
            background_normal="",
            background_active="",
            background_color=[0, 0, 0, 0],
            foreground_color=COLOR_TEXT_WHITE,
            cursor_color=COLOR_TEXT_WHITE,
            padding=[dp(10), dp(10)]
        )
        path_wrap.add_widget(self.lbl_active_path)
        card_dest.add_widget(path_wrap)

        row_path_acts = BoxLayout(orientation="horizontal", spacing=dp(8), size_hint_y=None, height=dp(44))
        btn_select_path = GoldButton(text="Choose folder", is_outline=False, height_dp=44, size_hint_x=0.5, tooltip="Select active download folder.")
        btn_select_path.bind(on_release=self.open_folder_picker)
        btn_restore_default = GoldButton(text="Reset default", is_outline=True, height_dp=44, size_hint_x=0.5, tooltip="Restore default Downloads folder.")
        btn_restore_default.bind(on_release=self.restore_default)
        row_path_acts.add_widget(btn_select_path)
        row_path_acts.add_widget(btn_restore_default)
        card_dest.add_widget(row_path_acts)

        content.add_widget(card_dest)

        # Transition Style Card
        card_trans = CardBox(orientation="vertical", padding=dp(14), spacing=dp(10), size_hint_y=None)
        card_trans.bind(minimum_height=card_trans.setter('height'))
        lbl_trans_head = Label(
            text="Screen transitions",
            font_name=FONT_FAMILY,
            font_size="12.5sp",
            bold=True,
            color=COLOR_TEXT_WHITE,
            size_hint_y=None,
            height=dp(20),
            halign="left",
            valign="middle"
        )
        lbl_trans_head.bind(size=lbl_trans_head.setter('text_size'))
        card_trans.add_widget(lbl_trans_head)

        row_trans = BoxLayout(orientation="horizontal", spacing=dp(8), size_hint_y=None, height=dp(40))
        cur_style = self.cfg.get("transition_style", "slide")
        self.btn_t_slide = GoldButton(text="Slide", is_outline=(cur_style != "slide"), height_dp=38, size_hint_x=0.5, tooltip="Directional slide between tabs.")
        self.btn_t_fade = GoldButton(text="Crossfade", is_outline=(cur_style != "fade"), height_dp=38, size_hint_x=0.5, tooltip="Subtle fade between tabs.")
        self.btn_t_slide.bind(on_release=lambda *_: self.set_transition_style("slide"))
        self.btn_t_fade.bind(on_release=lambda *_: self.set_transition_style("fade"))
        row_trans.add_widget(self.btn_t_slide)
        row_trans.add_widget(self.btn_t_fade)
        card_trans.add_widget(row_trans)
        content.add_widget(card_trans)

        # Version & Compatibility Info Card
        card_about = CardBox(orientation="vertical", padding=dp(14), spacing=dp(4), size_hint_y=None)
        card_about.bind(minimum_height=card_about.setter('height'))
        lbl_ver = Label(
            text="Universal Downloader v3.0.0",
            font_name=FONT_FAMILY,
            font_size="12.5sp",
            bold=True,
            color=COLOR_TEXT_WHITE,
            size_hint_y=None,
            height=dp(20),
            halign="left",
            valign="middle"
        )
        lbl_ver.bind(size=lbl_ver.setter('text_size'))
        lbl_compat = Label(
            text="Downloads H.264 MP4 streams so files play smoothly and open cleanly in video editors.",
            font_name=FONT_FAMILY,
            font_size="10.5sp",
            color=COLOR_TEXT_MUTED,
            size_hint_y=None,
            height=dp(36),
            halign="left",
            valign="middle"
        )
        lbl_compat.bind(size=lbl_compat.setter('text_size'))
        card_about.add_widget(lbl_ver)
        card_about.add_widget(lbl_compat)
        content.add_widget(card_about)

        scroll.add_widget(content)
        root.add_widget(scroll)
        self.add_widget(root)

    def set_active_path(self, new_path):
        if not new_path:
            return
        verified = engine.ensure_valid_download_dir(new_path)
        self.cfg["download_dir"] = verified
        engine.save_settings(self.cfg)
        self.lbl_active_path.text = engine.uri_to_display_name(verified)

    def restore_default(self, *args):
        pub = engine.get_default_download_dir()
        self.set_active_path(pub)

    def open_folder_picker(self, *args):
        if IS_ANDROID:
            try:
                PythonActivity = autoclass('org.kivy.android.PythonActivity')
                currentActivity = PythonActivity.mActivity
                Intent = autoclass('android.content.Intent')
                
                intent = Intent(Intent.ACTION_OPEN_DOCUMENT_TREE)
                intent.addFlags(
                    Intent.FLAG_GRANT_READ_URI_PERMISSION |
                    Intent.FLAG_GRANT_WRITE_URI_PERMISSION |
                    Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION
                )
                currentActivity.startActivityForResult(intent, 9921)
                return
            except Exception:
                pass
        else:
            try:
                import tkinter as tk
                from tkinter import filedialog
                root = tk.Tk()
                root.withdraw()
                folder = filedialog.askdirectory(initialdir=self.cfg.get("download_dir", engine.get_default_download_dir()))
                root.destroy()
                if folder:
                    self.set_active_path(folder)
            except Exception:
                pass

    def set_transition_style(self, style):
        self.cfg["transition_style"] = style
        engine.save_settings(self.cfg)
        self.btn_t_slide.set_outline(style != "slide")
        self.btn_t_fade.set_outline(style != "fade")


# ==========================================================
# MAIN APPLICATION CLASS
# ==========================================================
class UniversalDownloaderMobileApp(App):
    icon = ICON_APP_PATH

    def build(self):
        Window.clearcolor = COLOR_BG
        self.title = "Universal Downloader Mobile"
        self.icon = ICON_APP_PATH

        if IS_ANDROID:
            try:
                request_permissions([Permission.INTERNET])
            except Exception:
                pass

        self.master_layout = FloatLayout()

        self.sm = ScreenManager(transition=SlideTransition(duration=0.2), size_hint=(1, 1), pos_hint={'x': 0, 'y': 0})
        self.home_screen = HomeScreen(self, name="home")
        self.manager_screen = ManagerScreen(self, name="manager")
        self.settings_screen = SettingsScreen(self, name="settings")

        self.sm.add_widget(self.home_screen)
        self.sm.add_widget(self.manager_screen)
        self.sm.add_widget(self.settings_screen)

        # Fixed Bottom Navigation Bar
        self.nav_bar = CardBox(
            orientation="horizontal",
            size_hint=(1, None),
            height=dp(64),
            pos_hint={'x': 0, 'y': 0},
            padding=[dp(16), dp(4)],
            spacing=dp(10),
            bg_color=COLOR_NAV_BG,
            border_color=COLOR_BORDER,
            radius=0
        )

        self.nav_home = NavButton(title="Downloader", icon_type="download", target_screen="home", app_ref=self, tooltip="Go to primary media link downloader screen.")
        self.nav_mgr = NavButton(title="Downloads", icon_type="manager", target_screen="manager", app_ref=self, tooltip="View and manage downloaded media files on your device.")
        self.nav_set = NavButton(title="Settings", icon_type="settings", target_screen="settings", app_ref=self, tooltip="Configure download folder and app preferences.")

        self.nav_bar.add_widget(self.nav_home)
        self.nav_bar.add_widget(self.nav_mgr)
        self.nav_bar.add_widget(self.nav_set)
        self.nav_home.set_active(True)
        self.master_layout.add_widget(self.sm)
        self.master_layout.add_widget(self.nav_bar)

        # Global window touch handlers for seamless horizontal swipe tab switching
        Window.bind(on_touch_down=self._on_window_touch_down)
        Window.bind(on_touch_move=self._on_window_touch_move)
        Window.bind(on_touch_up=self._on_window_touch_up)
        # Native Android back button / gesture handler: return to Downloader before exiting
        Window.bind(on_keyboard=self._on_android_back)

        Clock.schedule_once(self.check_android_share_intent, 0.5)

        # Background migration: migrate any legacy downloads trapped in private storage
        def _migrate_legacy_downloads():
            try:
                if not IS_ANDROID:
                    return
                time.sleep(1.0)
                PythonActivity = autoclass('org.kivy.android.PythonActivity')
                activity = PythonActivity.mActivity
                Environment = autoclass('android.os.Environment')
                ext_dir = activity.getExternalFilesDir(Environment.DIRECTORY_DOWNLOADS)
                if not ext_dir:
                    return
                ext_path = ext_dir.getAbsolutePath()
                if not os.path.isdir(ext_path):
                    return
                pub_path = engine.get_public_download_dir()
                if not pub_path or not os.path.isdir(pub_path) or pub_path == ext_path:
                    return

                MediaScannerConnection = autoclass('android.media.MediaScannerConnection')
                migrated = []
                for fname in os.listdir(ext_path):
                    src_f = os.path.join(ext_path, fname)
                    if os.path.isfile(src_f) and not fname.startswith('.'):
                        dest_f = os.path.join(pub_path, fname)
                        try:
                            if not os.path.exists(dest_f):
                                shutil.copy2(src_f, dest_f)
                            if os.path.exists(dest_f):
                                migrated.append(dest_f)
                        except Exception:
                            pass
                if migrated:
                    MediaScannerConnection.scanFile(activity, migrated, None, None)
                    Clock.schedule_once(lambda dt: self.manager_screen.load_app_downloads(), 1.0)
            except Exception:
                pass

        threading.Thread(target=_migrate_legacy_downloads, daemon=True).start()

        if IS_ANDROID:
            try:
                from android import activity
                activity.bind(on_activity_result=self.on_android_activity_result)
            except Exception:
                pass

        return self.master_layout

    def on_android_activity_result(self, request_code, result_code, intent):
        if request_code == 9921 and result_code == -1 and intent is not None:
            try:
                uri = intent.getData()
                if uri:
                    try:
                        PythonActivity = autoclass('org.kivy.android.PythonActivity')
                        Intent = autoclass('android.content.Intent')
                        takeFlags = intent.getFlags() & (Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_WRITE_URI_PERMISSION)
                        PythonActivity.mActivity.getContentResolver().takePersistableUriPermission(uri, takeFlags)
                    except Exception:
                        pass
                    uri_str = str(uri.toString())
                    Clock.schedule_once(lambda dt: self.settings_screen.set_active_path(uri_str), 0)
            except Exception:
                pass

    def _on_window_touch_down(self, win, touch):
        # Ignore touches on or below the bottom navigation bar (height dp(64) + padding)
        if touch.y <= dp(68):
            return False

        # Only ignore touches inside the media URL input box when actively on the Home screen
        if getattr(self.sm, 'current', '') == "home" and hasattr(self, 'home_screen') and hasattr(self.home_screen, 'input_url'):
            try:
                if self.home_screen.input_url.collide_point(touch.x, touch.y):
                    return False
            except Exception:
                pass

        touch.ud['tab_swipe_origin'] = (touch.x, touch.y)
        touch.ud['tab_swipe_locked'] = False
        return False

    def _on_window_touch_move(self, win, touch):
        origin = touch.ud.get('tab_swipe_origin')
        if not origin or touch.ud.get('tab_swipe_locked', False):
            return False

        dx = touch.x - origin[0]
        dy = touch.y - origin[1]

        # If vertical scroll detected, lock tab swipe immediately so scrolling is 100% uninterrupted
        if abs(dy) > dp(8) and abs(dy) > 1.2 * abs(dx):
            touch.ud['tab_swipe_locked'] = True
            return False

        # When genuine horizontal swipe begins, ungrab buttons only (never touch the ScrollView!)
        if abs(dx) > dp(28) and abs(dx) > 1.6 * abs(dy):
            for item in list(touch.grab_list):
                try:
                    if isinstance(item, ButtonBehavior) or hasattr(item, 'on_press'):
                        touch.ungrab(item)
                        if hasattr(item, 'state'):
                            item.state = 'normal'
                except Exception:
                    pass
        return False

    def _on_window_touch_up(self, win, touch):
        origin = touch.ud.get('tab_swipe_origin')
        if not origin or touch.ud.get('tab_swipe_locked', False):
            return False

        # Avoid interrupting an ongoing transition
        if hasattr(self.sm, 'transition') and hasattr(self.sm.transition, 'is_active') and self.sm.transition.is_active:
            return False

        # Snappy cooldown between consecutive tab swipes
        now = time.time()
        if now - getattr(self, '_last_swipe_time', 0) < 0.28:
            return False

        dx = touch.x - origin[0]
        dy = touch.y - origin[1]
        threshold = dp(40)

        # Require deliberate horizontal swipe
        if abs(dx) >= threshold and abs(dx) > 1.5 * abs(dy):
            touch.ud['tab_swipe_locked'] = True
            self._last_swipe_time = now

            for item in list(touch.grab_list):
                try:
                    if isinstance(item, ButtonBehavior) or hasattr(item, 'on_press'):
                        touch.ungrab(item)
                        if hasattr(item, 'state'):
                            item.state = 'normal'
                except Exception:
                    pass

            order = ["home", "manager", "settings"]
            curr = self.sm.current
            if curr not in order:
                return False
            idx = order.index(curr)

            if dx < 0 and idx < len(order) - 1:
                # Swipe LEFT -> advance EXACTLY 1 screen (Downloader -> Manager -> Settings)
                next_screen = order[idx + 1]
                self.switch_screen(next_screen, direction="left")
            elif dx > 0 and idx > 0:
                # Swipe RIGHT -> go back EXACTLY 1 screen (Settings -> Manager -> Downloader)
                prev_screen = order[idx - 1]
                self.switch_screen(prev_screen, direction="right")
            return False

        return False

    def _on_android_back(self, window, key, *args):
        """Intercept Android Back / Esc key on secondary tabs and return to Downloader instead of killing the app."""
        if key == 27:
            curr = getattr(self.sm, 'current', 'home')
            if curr != "home":
                self.switch_screen("home", direction="right")
                return True
        return False

    def switch_screen(self, screen_name, direction=None):
        curr_screen = self.sm.current
        if curr_screen == screen_name:
            return

        order = {"home": 0, "manager": 1, "settings": 2}
        curr_idx = order.get(curr_screen, 0)
        new_idx = order.get(screen_name, 0)

        # Retrieve transition mode from settings
        cfg_style = "slide"
        if hasattr(self, 'settings_screen') and hasattr(self.settings_screen, 'cfg'):
            cfg_style = self.settings_screen.cfg.get("transition_style", "slide")

        if cfg_style == "fade" and direction is None:
            if not isinstance(self.sm.transition, FadeTransition):
                self.sm.transition = FadeTransition(duration=0.18)
            else:
                self.sm.transition.duration = 0.18
        else:
            # Default or gesture swipe: Smooth Direction-Aware Slide (left if going forward, right if going back)
            if not isinstance(self.sm.transition, SlideTransition):
                self.sm.transition = SlideTransition(duration=0.22)
            else:
                self.sm.transition.duration = 0.22
            if direction:
                self.sm.transition.direction = direction
            else:
                self.sm.transition.direction = "left" if new_idx > curr_idx else "right"

        self.sm.current = screen_name
        self.nav_home.set_active(screen_name == "home")
        self.nav_mgr.set_active(screen_name == "manager")
        self.nav_set.set_active(screen_name == "settings")

    def check_android_share_intent(self, dt):
        if not IS_ANDROID:
            return
        try:
            PythonActivity = autoclass('org.kivy.android.PythonActivity')
            currentActivity = PythonActivity.mActivity
            intent = currentActivity.getIntent()
            action = intent.getAction()
            type_str = intent.getType()
            if Intent.ACTION_SEND == action and type_str and "text/plain" in type_str:
                shared_text = intent.getStringExtra(Intent.EXTRA_TEXT)
                if shared_text:
                    urls = re.findall(r'https?://\S+', shared_text)
                    if urls:
                        extracted = urls[0]
                        self.home_screen.input_url.text = extracted
                        self.switch_screen("home")
                        self.home_screen.action_inspect()
        except Exception:
            pass


if __name__ == "__main__":
    UniversalDownloaderMobileApp().run()
