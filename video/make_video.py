"""Render the Vastu Checker demo video.

Everything on screen is the real app (src/vastu_analyzer/app.py), driven automatically with
the same mouse and keyboard events a person would make. The narration is read from
video/script.md and spoken by the open-source Kokoro-82M voice model (Apache-2.0).

Run from the project folder with the video tools environment:

    video\\.venv\\Scripts\\python video\\make_video.py                      full video
    video\\.venv\\Scripts\\python video\\make_video.py --scenes 2-3 --snapshots 1 --no-encode

While it records, a full-screen window appears for a few minutes: please don't click on it.
"""

from __future__ import annotations

import argparse
import ctypes
import hashlib
import re
import subprocess
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import soundfile as sf
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageGrab

ROOT = Path(__file__).resolve().parents[1]
VIDEO = ROOT / "video"
BUILD = VIDEO / "build"
MODELS = VIDEO / "models"
W, H = 1920, 1080
SR = 24000  # Kokoro sample rate
ACCENT = (91, 63, 209)
ORANGE = (255, 166, 0)
FONTS = Path("C:/Windows/Fonts")
PROMPT = r"C:\Users\hp\vastu-floorplan-analyzer>"

# Words respelled only for the voice (captions keep the normal spelling).
SPOKEN = [(r"\b[Vv]astu\b", "Vaastu"), (r"\bShastra\b", "Shaastra"), (r"\bPurusha\b", "Pooroosha"),
          (r"\bAgni\b", "Ugnee"), (r"\b1BHK\b", "one B H K")]  # fmt: skip
DISPLAY = [(r"\bone B H K\b", "1BHK")]


def font(name: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONTS / name), size)


def ease(p: float) -> float:
    """Smooth start and stop (ease-in-out cubic)."""
    p = max(0.0, min(1.0, p))
    return 4 * p**3 if p < 0.5 else 1 - (-2 * p + 2) ** 3 / 2


def lerp(a: float, b: float, p: float) -> float:
    return a + (b - a) * p


# =============================================================================== script & voice


@dataclass
class Sentence:
    display: str
    spoken: str
    audio: np.ndarray | None = None
    dur: float = 0.0
    start: float = 0.0  # seconds from the start of its scene


@dataclass
class Scene:
    num: int
    title: str
    sentences: list[Sentence]
    start: float = 0.0  # seconds from the start of the video
    length: float = 0.0
    events: list = field(default_factory=list)  # (time from scene start, action)


def parse_script(path: Path) -> list[Scene]:
    text = path.read_text(encoding="utf-8")
    scenes = []
    for m in re.finditer(r"^## Scene (\d+): (.+?)\s+·.*?$(.*?)(?=^## |\Z)", text, re.M | re.S):
        body = m.group(3)
        narration = " ".join(line.lstrip(">").strip() for line in body.splitlines() if line.startswith(">"))
        parts = [p for p in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"'])", narration.strip()) if p]
        sentences = []
        for p in parts:
            spoken, display = p, p
            for pattern, repl in SPOKEN:
                spoken = re.sub(pattern, repl, spoken)
            for pattern, repl in DISPLAY:
                display = re.sub(pattern, repl, display)
            sentences.append(Sentence(display, spoken))
        scenes.append(Scene(int(m.group(1)), m.group(2).strip(), sentences))
    return scenes


class Voice:
    """Kokoro text-to-speech with a cache, so unchanged sentences are not spoken again."""

    def __init__(self, voice: str, speed: float) -> None:
        self.voice, self.speed, self.model = voice, speed, None
        self.cache = BUILD / "tts"
        self.cache.mkdir(parents=True, exist_ok=True)

    def say(self, text: str) -> np.ndarray:
        key = hashlib.sha1(f"{self.voice}|{self.speed}|{text}".encode()).hexdigest()[:16]
        path = self.cache / f"{key}.npy"
        if path.exists():
            return np.load(path)
        if self.model is None:
            from kokoro_onnx import Kokoro

            self.model = Kokoro(str(MODELS / "kokoro-v1.0.onnx"), str(MODELS / "voices-v1.0.bin"))
        lang = "en-gb" if self.voice.startswith("b") else "en-us"
        audio, sr = self.model.create(text, voice=self.voice, speed=self.speed, lang=lang)
        assert sr == SR
        np.save(path, audio.astype(np.float32))
        return audio.astype(np.float32)


# =============================================================================== the director


class Director:
    """Owns the real app window, the overlay state (cursor, highlights, badges...) and the
    frame composer. Scene plans call its methods at the right moments."""

    def __init__(self, captions: bool) -> None:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # real pixel coordinates
        import tkinter as tk

        from vastu_analyzer.app import VastuApp

        self.tk = tk
        self.root = tk.Tk()
        self.root.geometry("1240x860+340+110")
        self.app = VastuApp(self.root)
        self.root.attributes("-topmost", True)
        self.root.update()
        self.captions_on = captions

        self.base = "title"  # title | terminal | window | app | end
        self.shot: Image.Image | None = None
        self.dirty = True
        self.settle = 0.0
        self.cursor = [960.0, 560.0]
        self.cursor_on = False
        self.ripples: list[tuple[float, float, float]] = []
        self.highlights: list[dict] = []
        self.badges: list[tuple[list[str], float, float]] = []
        self.extras: list[tuple[Callable, float, float]] = []
        self.zoom = (0.0, 0.0, float(W), float(H))
        self.window_alpha = 0.0
        self.fade_from: Image.Image | None = None
        self.fade = (0.0, 0.0)  # (start, duration)
        self.now = 0.0
        self.term = Terminal()
        self.title_img = card_title()
        self.end_img = card_end()
        self.last_frame: Image.Image | None = None

    # ---------------------------------------------------------------- finding things on screen
    def walk(self, w=None):
        w = w or self.root
        yield w
        for c in w.winfo_children():
            yield from self.walk(c)

    def widget(self, cls: str, text: str | None = None, var=None):
        for w in self.walk():
            if w.winfo_class() != cls:
                continue
            try:
                if var is not None and str(w.cget("textvariable")) != str(var):
                    continue
                if text is not None and not str(w.cget("text")).strip().startswith(text):
                    continue
            except self.tk.TclError:
                continue
            return w
        raise LookupError(f"no {cls} widget {text or var}")

    @staticmethod
    def rect(w) -> tuple[float, float, float, float]:
        x, y = w.winfo_rootx(), w.winfo_rooty()
        return (x, y, x + w.winfo_width(), y + w.winfo_height())

    def center(self, w) -> tuple[float, float]:
        x0, y0, x1, y1 = self.rect(w)
        return ((x0 + x1) / 2, (y0 + y1) / 2)

    def plan(self, xm: float, ym: float) -> tuple[float, float]:
        cx, cy = self.app.to_px(xm, ym)
        return (self.app.canvas.winfo_rootx() + cx, self.app.canvas.winfo_rooty() + cy)

    def room(self, name: str):
        return next(r for r in self.app.house.rooms if r.name == name)

    def room_rect(self, name: str):
        r = self.room(name)
        (x0, y0), (x1, y1) = self.plan(r.x, r.y), self.plan(r.x + r.w, r.y + r.h)
        return (x0 + 3, y0 + 3, x1 - 3, y1 - 3)

    def room_center(self, name: str):
        r = self.room(name)
        return self.plan(r.x + r.w / 2, r.y + r.h / 2)

    def zone_rect(self, zone: str):
        from vastu_analyzer.compass import grid_boxes

        x, y, w, h = grid_boxes(self.app.house)[zone]
        (x0, y0), (x1, y1) = self.plan(x, y), self.plan(x + w, y + h)
        return (x0 + 4, y0 + 4, x1 - 4, y1 - 4)

    def text_rect(self, needle: str, lines: int = 1):
        """Screen rectangle of report-card lines starting at the first line containing needle."""
        t = self.app.text
        idx = t.search(needle, "1.0", stopindex="end")
        if not idx:
            return None
        line = int(str(idx).split(".")[0])
        first = t.bbox(f"{line}.0")
        last = t.bbox(f"{line + lines - 1}.end - 1c") or first
        if not first:
            return None
        x0, y0 = t.winfo_rootx(), t.winfo_rooty()
        return (x0 + 4, y0 + first[1] - 2, x0 + t.winfo_width() - 6, y0 + last[1] + last[3] + 2)

    def text_line_frac(self, needle: str, above: int = 3) -> float:
        t = self.app.text
        idx = t.search(needle, "1.0", stopindex="end")
        line = max(1, int(str(idx).split(".")[0]) - above) if idx else 1
        total = t.count("1.0", "end", "ypixels")
        upto = t.count("1.0", f"{line}.0", "ypixels")
        total = total[0] if isinstance(total, tuple) else total
        upto = (upto[0] if isinstance(upto, tuple) else upto) or 0
        return max(0.0, min(1.0, upto / max(1, total)))

    # ---------------------------------------------------------------- actions on the real app
    def mark(self, settle: float = 0.0) -> None:
        self.dirty = True
        self.settle = max(self.settle, settle)

    def canvas_event(self, kind: str, pos) -> None:
        c = self.app.canvas
        c.event_generate(kind, x=int(pos[0] - c.winfo_rootx()), y=int(pos[1] - c.winfo_rooty()))
        self.mark()

    def key(self, sequence: str) -> None:
        self.app.canvas.focus_force()
        self.app.canvas.event_generate(sequence)
        self.mark(0.6 if sequence == "<F11>" else 0.0)

    def click(self) -> None:
        self.ripples.append((self.cursor[0], self.cursor[1], self.now))

    def choose_sample(self, prefix: str) -> None:
        label = next(k for k in self.app.samples if k.startswith(prefix))
        self.app.sample_var.set(label)
        self.app.load_sample()
        self.mark()

    def post_combo(self, combo) -> None:
        self.root.tk.call("ttk::combobox::Post", combo)
        self.mark(0.2)

    def unpost_combo(self, combo) -> None:
        self.root.tk.call("ttk::combobox::Unpost", combo)
        self.mark()

    def combo_item(self, combo, index: int):
        """Screen centre of a line in a posted drop-down list (and highlight it)."""
        self.root.update()  # make sure the list is laid out before asking where its lines are
        pd = self.root.tk.call("ttk::combobox::PopdownWindow", combo)
        lb = f"{pd}.f.l"
        self.root.tk.call(lb, "selection", "clear", 0, "end")
        self.root.tk.call(lb, "selection", "set", index)
        self.root.tk.call(lb, "activate", index)
        x, y, _w, h = (int(v) for v in self.root.tk.call(lb, "bbox", index))
        rx, ry = int(self.root.tk.call("winfo", "rootx", lb)), int(self.root.tk.call("winfo", "rooty", lb))
        self.mark()
        return (rx + x + 140, ry + y + h / 2)

    # ---------------------------------------------------------------- grabbing the real screen
    def refresh(self) -> None:
        if self.base not in ("app", "window") or not self.dirty:
            return
        self.root.update_idletasks()
        self.root.update()
        if self.settle:
            time.sleep(self.settle)
            self.settle = 0.0
            self.root.update()
        time.sleep(0.03)
        self.root.update()
        if self.base == "app":
            self.shot = ImageGrab.grab(bbox=(0, 0, W, H)).convert("RGB")
        else:
            x0, y0, x1, y1 = self.rect(self.root)
            self.win_pos = (x0, y0)
            self.shot = ImageGrab.grab(bbox=(x0, y0, x1, y1)).convert("RGB")
        self.dirty = False

    # ---------------------------------------------------------------- composing a frame
    def compose(self, t: float, caption: str | None) -> Image.Image:
        self.now = t
        self.refresh()
        if self.base == "title":
            img = self.title_img.copy()
        elif self.base == "end":
            img = self.end_img.copy()
        elif self.base == "terminal":
            img = self.term.render(t)
        elif self.base == "window":
            img = self.term.render(t)
            if self.shot is not None:
                img = paste_window(img, self.shot, self.win_pos, self.window_alpha)
        else:
            img = self.shot.copy() if self.shot is not None else Image.new("RGB", (W, H), "white")

        # overlays drawn in screen space (they zoom together with the app)
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        for h in self.highlights:
            if h["t0"] <= t <= h["t1"]:
                a = min(1.0, (t - h["t0"]) / 0.18, (h["t1"] - t) / 0.18)
                rect = h["rect"]() if callable(h["rect"]) else h["rect"]
                if rect:
                    draw_highlight(d, rect, h["style"], a)
        for fn, t0, t1 in self.extras:
            if t0 <= t <= t1:
                fn(d, min(1.0, (t - t0) / 0.25, (t1 - t) / 0.25))
        for x, y, t0 in self.ripples:
            p = (t - t0) / 0.45
            if 0 <= p <= 1:
                r = 10 + 30 * p
                d.ellipse((x - r, y - r, x + r, y + r), outline=(*ACCENT, int(230 * (1 - p))), width=5)
        if self.cursor_on:
            draw_cursor(d, self.cursor[0], self.cursor[1])
        img = Image.alpha_composite(img.convert("RGBA"), layer)

        # camera zoom
        if self.zoom != (0.0, 0.0, float(W), float(H)):
            img = img.resize((W, H), Image.Resampling.BICUBIC, box=self.zoom)

        # cross-fade between scenes / modes
        f0, fd = self.fade
        if self.fade_from is not None and f0 <= t < f0 + fd:
            img = Image.blend(self.fade_from.convert("RGBA"), img, ease((t - f0) / fd))

        self.last_frame = img  # (before captions, so cross-fades don't ghost them)

        # overlays drawn in video space: key badges and captions
        top = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d2 = ImageDraw.Draw(top)
        for keys, t0, t1 in self.badges:
            if t0 <= t <= t1:
                draw_badge(d2, keys, min(1.0, (t - t0) / 0.15, (t1 - t) / 0.2))
        if caption and self.captions_on:
            draw_caption(d2, caption)
        return Image.alpha_composite(img, top).convert("RGB")

    def start_fade(self, duration: float) -> None:
        if self.last_frame is not None:
            self.fade_from = self.last_frame.copy()
            self.fade = (self.now, duration)


# =============================================================================== drawing helpers


def draw_cursor(d: ImageDraw.ImageDraw, x: float, y: float) -> None:
    s = 1.5
    pts = [(0, 0), (0, 17), (4, 13), (7, 20), (10, 19), (7, 12), (12, 12)]
    shadow = [(x + 2 + px * s, y + 3 + py * s) for px, py in pts]
    d.polygon(shadow, fill=(0, 0, 0, 70))
    d.polygon([(x + px * s, y + py * s) for px, py in pts], fill=(255, 255, 255, 255), outline=(0, 0, 0, 255))
    d.line([(x + px * s, y + py * s) for px, py in [*pts, pts[0]]], fill=(0, 0, 0, 255), width=2)


def draw_highlight(d: ImageDraw.ImageDraw, rect, style: str, a: float) -> None:
    x0, y0, x1, y1 = rect
    if style == "spot":
        d.rounded_rectangle((x0, y0, x1, y1), radius=10, fill=(*ORANGE, int(45 * a)),
                            outline=(*ORANGE, int(255 * a)), width=7)  # fmt: skip
    elif style == "line":
        d.rounded_rectangle((x0, y0, x1, y1), radius=4, fill=(255, 214, 10, int(110 * a)))
    elif style == "ring":
        d.ellipse((x0, y0, x1, y1), outline=(*ORANGE, int(255 * a)), width=6)
    else:  # "box"
        d.rounded_rectangle((x0 - 6, y0 - 6, x1 + 6, y1 + 6), radius=12, fill=(*ACCENT, int(30 * a)),
                            outline=(*ACCENT, int(255 * a)), width=6)  # fmt: skip


BADGE_FONT = font("seguisb.ttf", 40)
CAPTION_FONT = font("seguisb.ttf", 36)


def draw_badge(d: ImageDraw.ImageDraw, keys: list[str], a: float) -> None:
    widths = [d.textlength(k, font=BADGE_FONT) + 44 for k in keys]
    plus = 34
    total = sum(widths) + plus * (len(keys) - 1)
    x = (W - total) / 2
    y0, y1 = 850, 922
    for i, k in enumerate(keys):
        w = widths[i]
        d.rounded_rectangle((x + 3, y0 + 5, x + w + 3, y1 + 5), radius=12, fill=(0, 0, 0, int(90 * a)))
        d.rounded_rectangle((x, y0, x + w, y1), radius=12, fill=(250, 250, 252, int(250 * a)),
                            outline=(40, 40, 52, int(255 * a)), width=3)  # fmt: skip
        d.text((x + w / 2, (y0 + y1) / 2), k, font=BADGE_FONT, fill=(25, 25, 35, int(255 * a)), anchor="mm")
        x += w
        if i < len(keys) - 1:
            d.text((x + plus / 2, (y0 + y1) / 2), "+", font=BADGE_FONT, fill=(255, 255, 255, int(255 * a)),
                   anchor="mm", stroke_width=3, stroke_fill=(0, 0, 0, int(200 * a)))  # fmt: skip
            x += plus


def wrap(text: str, fnt, max_w: float, d: ImageDraw.ImageDraw) -> list[str]:
    lines, cur = [], ""
    for word in text.split():
        trial = f"{cur} {word}".strip()
        if d.textlength(trial, font=fnt) <= max_w:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def draw_caption(d: ImageDraw.ImageDraw, text: str) -> None:
    lines = wrap(text, CAPTION_FONT, 1500, d)
    lh = 48
    box_w = max(d.textlength(line, font=CAPTION_FONT) for line in lines) + 56
    box_h = lh * len(lines) + 26
    x0, y1 = (W - box_w) / 2, H - 34
    y0 = y1 - box_h
    d.rounded_rectangle((x0, y0, x0 + box_w, y1), radius=16, fill=(12, 12, 20, 185))
    for i, line in enumerate(lines):
        d.text(
            (W / 2, y0 + 13 + lh * i + lh / 2),
            line,
            font=CAPTION_FONT,
            fill=(255, 255, 255, 255),
            anchor="mm",
        )


def paste_window(bg: Image.Image, shot: Image.Image, pos, alpha: float) -> Image.Image:
    """Draw the app window (with a simple title bar and shadow) on top of the terminal."""
    bg = bg.convert("RGBA")
    x, y = pos
    w, h = shot.size
    win = Image.new("RGBA", (w + 2, h + 33), (243, 243, 243, 255))
    dw = ImageDraw.Draw(win)
    dw.rectangle((0, 0, w + 1, h + 32), outline=(150, 150, 160, 255))
    dw.text((14, 16), "Vastu Checker", font=font("segoeui.ttf", 16), fill=(30, 30, 30, 255), anchor="lm")
    for i, sym in enumerate(("\u2014", "\u2610", "\u2715")):
        dw.text(
            (w - 30 - i * 46, 16), sym, font=font("seguisym.ttf", 15), fill=(60, 60, 60, 255), anchor="mm"
        )
    win.paste(shot, (1, 32))
    shadow = Image.new("RGBA", bg.size, (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle((x - 8, y - 24, x + w + 10, y + h + 18), radius=12,
                                             fill=(0, 0, 0, int(120 * alpha)))  # fmt: skip
    bg = Image.alpha_composite(bg, shadow.filter(ImageFilter.GaussianBlur(16)))
    if alpha < 1:
        win.putalpha(int(255 * alpha))
    bg.alpha_composite(win, (int(x - 1), int(y - 32)))
    return bg


def purple_card() -> tuple[Image.Image, ImageDraw.ImageDraw]:
    img = Image.new("RGBA", (W, H), (72, 47, 180, 255))
    d = ImageDraw.Draw(img)
    # the 3 x 3 Vastu grid as a quiet motif on the right
    gx, gy, gs = 1240, 300, 510
    for i in range(4):
        d.line((gx + i * gs / 3, gy, gx + i * gs / 3, gy + gs), fill=(255, 255, 255, 70), width=3)
        d.line((gx, gy + i * gs / 3, gx + gs, gy + i * gs / 3), fill=(255, 255, 255, 70), width=3)
    zones = ["NW", "N", "NE", "W", "C", "E", "SW", "S", "SE"]
    for i, z in enumerate(zones):
        r, c = divmod(i, 3)
        d.text((gx + (c + 0.5) * gs / 3, gy + (r + 0.5) * gs / 3), z, font=font("segoeuib.ttf", 44),
               fill=(255, 255, 255, 120), anchor="mm")  # fmt: skip
    return img, d


def card_title() -> Image.Image:
    img, d = purple_card()
    d.text((150, 360), "Vastu Checker", font=font("segoeuib.ttf", 128), fill="white", anchor="lm")
    d.text((154, 470), "A simple Python app that scores a house map out of 100", font=font("segoeui.ttf", 42),
           fill=(235, 230, 255), anchor="lm")  # fmt: skip
    d.text((154, 525), "and suggests easy improvements", font=font("segoeui.ttf", 42), fill=(235, 230, 255),
           anchor="lm")  # fmt: skip
    x = 154
    for chip in ("Pure Python", "No AI", "Open source"):
        w = d.textlength(chip, font=font("seguisb.ttf", 34)) + 48
        d.rounded_rectangle((x, 600, x + w, 664), radius=32, outline="white", width=3)
        d.text((x + w / 2, 632), chip, font=font("seguisb.ttf", 34), fill="white", anchor="mm")
        x += w + 22
    return img


def card_end() -> Image.Image:
    img, d = purple_card()
    d.text((150, 250), "Vastu Checker", font=font("segoeuib.ttf", 110), fill="white", anchor="lm")
    rows = ["Pure Python, no extra libraries", "No AI: clear rules you can read", "23 automated tests",
            "7 sample houses, from 17.6 to 91.4"]  # fmt: skip
    for i, row in enumerate(rows):
        y = 380 + i * 74
        d.ellipse((156, y - 9, 174, y + 9), fill="white")
        d.text((196, y), row, font=font("segoeui.ttf", 44), fill="white", anchor="lm")
    d.text((154, 720), "github.com/madhukarverma/vastu-floorplan-analyzer", font=font("segoeui.ttf", 34),
           fill=(225, 218, 255), anchor="lm")  # fmt: skip
    d.text((154, 820), "Thank you for watching!", font=font("seguisb.ttf", 54), fill="white", anchor="lm")
    return img


class Terminal:
    """A simple Windows-Terminal-like screen that shows typed commands and their output."""

    FONT = font("consola.ttf", 27)

    def __init__(self) -> None:
        self.lines: list[str] = []
        self.typed = ""
        self.highlight: str | None = None
        self._cache: tuple | None = None

    def render(self, t: float) -> Image.Image:
        blink = int(t * 2) % 2 == 0
        key = (tuple(self.lines), self.typed, self.highlight, blink)
        if self._cache and self._cache[0] == key:
            return self._cache[1].copy()
        img = Image.new("RGBA", (W, H), (12, 12, 12, 255))
        d = ImageDraw.Draw(img)
        d.rectangle((0, 0, W, 46), fill=(32, 32, 32, 255))
        d.rectangle((10, 6, 330, 46), fill=(12, 12, 12, 255))
        d.text((30, 26), "Command Prompt", font=font("segoeui.ttf", 18), fill=(230, 230, 230), anchor="lm")
        cw = d.textlength("M", font=self.FONT)
        max_chars = int((W - 70) // cw)
        rows: list[str] = []
        for line in [*self.lines, PROMPT + self.typed]:
            while len(line) > max_chars:
                rows.append(line[:max_chars])
                line = line[max_chars:]
            rows.append(line)
        lh, top = 34, 70
        visible = rows[-((H - top - 20) // lh) :]
        for i, row in enumerate(visible):
            y = top + i * lh
            lit = bool(self.highlight and self.highlight in row)
            if lit:
                d.rectangle((24, y - 3, W - 24, y + lh - 5), fill=(92, 72, 0, 255))
            d.text((34, y), row, font=self.FONT, fill=(255, 226, 110) if lit else (204, 204, 204))
        if blink:
            last = visible[-1]
            x = 34 + d.textlength(last, font=self.FONT)
            y = top + (len(visible) - 1) * lh
            d.rectangle((x + 2, y + 2, x + cw, y + lh - 6), fill=(204, 204, 204))
        self._cache = (key, img)
        return img.copy()


# =============================================================================== scene plans


class Plan:
    """Collects the timed actions of one scene. Times are seconds from the scene start."""

    def __init__(self, scene: Scene, d: Director) -> None:
        self.s, self.d = scene, d

    def t(self, phrase: str, default: float = 0.0) -> float:
        """When the narrator says `phrase` (estimated from its position in the sentence)."""
        for s in self.s.sentences:
            i = s.display.lower().find(phrase.lower())
            if i >= 0:
                return s.start + s.dur * i / max(1, len(s.display))
        print(f"  ! scene {self.s.num}: phrase not found, using {default:.1f}s: {phrase!r}")
        return default

    @property
    def end(self) -> float:
        last = self.s.sentences[-1]
        return last.start + last.dur

    def at(self, t: float, fn: Callable[[], None]) -> None:
        self.s.events.append((t, fn))

    def tween(
        self, t: float, dur: float, update: Callable[[float], None], start: Callable[[], None] | None = None
    ):
        self.s.events.append((t, Tween(dur, update, start)))

    # -------- building blocks
    def move(self, t: float, target: Callable[[], tuple[float, float]], dur: float = 0.6) -> None:
        d, box = self.d, {}

        def start() -> None:
            d.cursor_on = True
            box["a"], box["b"] = tuple(d.cursor), target()

        def update(p: float) -> None:
            e = ease(p)
            d.cursor[0] = lerp(box["a"][0], box["b"][0], e)
            d.cursor[1] = lerp(box["a"][1], box["b"][1], e)

        self.tween(t, dur, update, start)

    def click(self, t: float, fn: Callable[[], None] | None = None) -> None:
        def run() -> None:
            self.d.click()
            if fn:
                fn()

        self.at(t, run)

    def key(self, t: float, sequence: str, label: list[str] | None = None, run: bool = True) -> None:
        if label:
            self.badge(t, label)
        if run:
            self.at(t + 0.12, lambda: self.d.key(sequence))

    # (absolute start times are taken when the event runs: d.now)
    def badge(self, t: float, keys: list[str], dur: float = 1.3) -> None:
        self.at(t, lambda: self.d.badges.append((keys, self.d.now, self.d.now + dur)))

    def spot(self, t: float, rect, dur: float = 1.6, style: str = "spot") -> None:
        self.at(t, lambda: self.d.highlights.append(
            {"rect": rect, "t0": self.d.now, "t1": self.d.now + dur, "style": style}))  # fmt: skip

    def extra(self, t: float, fn, dur: float) -> None:
        self.at(t, lambda: self.d.extras.append((fn, self.d.now, self.d.now + dur)))

    def drag(self, t: float, frm: Callable, to: Callable, dur: float = 1.3) -> None:
        """Press at `frm`, move to `to` sending real motion events, release there."""
        d, box = self.d, {}

        def start() -> None:
            box["a"], box["b"] = frm(), to()
            d.cursor[0], d.cursor[1] = box["a"]
            d.canvas_event("<ButtonPress-1>", box["a"])
            d.click()

        def update(p: float) -> None:
            e = ease(p)
            pos = (lerp(box["a"][0], box["b"][0], e), lerp(box["a"][1], box["b"][1], e))
            d.cursor[0], d.cursor[1] = pos
            d.canvas_event("<B1-Motion>", pos)
            if p >= 1:
                d.canvas_event("<ButtonRelease-1>", pos)

        self.tween(t, dur, update, start)

    def tap(self, t: float, pos: Callable) -> None:
        """Click on the drawing (press and release in place)."""

        def run() -> None:
            p = pos()
            self.d.click()
            self.d.canvas_event("<ButtonPress-1>", p)
            self.d.canvas_event("<ButtonRelease-1>", p)

        self.at(t, run)

    def type_text(self, t: float, entry, var, text: str, per_char: float = 0.09) -> None:
        def start() -> None:
            entry.focus_force()
            var.set("")
            self.d.mark()

        def update(p: float) -> None:
            n = round(len(text) * p)
            if var.get() != text[:n]:
                var.set(text[:n])
                entry.icursor("end")
                self.d.mark()

        self.tween(t, max(0.15, per_char * len(text)), update, start)

    def scroll(self, t: float, view, target: Callable[[], float], dur: float = 0.8) -> None:
        box = {}

        def start() -> None:
            box["a"], box["b"] = view()[0], target()

        def update(p: float) -> None:
            view("moveto", lerp(box["a"], box["b"], ease(p)))
            self.d.mark()

        self.tween(t, dur, update, start)

    def zoom(self, t: float, box_fn: Callable[[], tuple], dur: float = 0.8) -> None:
        d, box = self.d, {}

        def start() -> None:
            box["a"], box["b"] = d.zoom, box_fn()

        def update(p: float) -> None:
            e = ease(p)
            d.zoom = tuple(lerp(a, b, e) for a, b in zip(box["a"], box["b"], strict=True))

        self.tween(t, dur, update, start)

    def fade_to(self, t: float, base: str, dur: float = 0.5) -> None:
        def run() -> None:
            self.d.start_fade(dur)
            self.d.base = base
            self.d.mark()

        self.at(t, run)


@dataclass
class Tween:
    dur: float
    update: Callable[[float], None]
    start: Callable[[], None] | None = None


def zoom_box(rect, width: float = 860.0) -> tuple[float, float, float, float]:
    """A 16:9 camera box `width` pixels wide, centred on rect, kept inside the screen."""
    x0, y0, x1, y1 = rect
    h = width * 9 / 16
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    bx = min(max(cx - width / 2, 0), W - width)
    by = min(max(cy - h / 2, 0), H - h)
    return (bx, by, bx + width, by + h)


FULL = (0.0, 0.0, float(W), float(H))


def build_plans(scenes: list[Scene], d: Director) -> None:  # one long, readable storyboard
    app = d.app
    plans = {s.num: Plan(s, d) for s in scenes}
    samples = d.widget("TCombobox", var=app.sample_var)
    analyse_btn = d.widget("Button", text="ANALYSE")
    width_e = d.widget("TEntry", var=app.add_w)
    depth_e = d.widget("TEntry", var=app.add_h)
    name_e = d.widget("TEntry", var=app.name_var)
    type_box = d.widget("TCombobox", var=app.type_var)
    north_box = d.widget("TCombobox", var=app.north_var)
    add_btn = d.widget("TButton", text="Add room")
    new_btn = d.widget("TButton", text="New house")
    save_btn = d.widget("TButton", text="Save")
    open_btn = d.widget("TButton", text="Open")
    door_radio = d.widget("TRadiobutton", text="Place main door")
    legend = {k: d.widget("Label", text=k) for k in ("Good", "Okay", "Bad")}

    def c(w):
        return lambda: d.center(w)

    def r(w):
        return lambda: d.rect(w)

    room_c = lambda name: lambda: d.room_center(name)  # noqa: E731
    room_r = lambda name: lambda: d.room_rect(name)  # noqa: E731
    report_zoom = lambda needle: lambda: zoom_box(d.text_rect(needle) or d.rect(app.text), 900)  # noqa: E731

    # ---------------------------------------------------------------- 1 title and launch
    p = plans[1]
    t_cmd = p.t("We start it")
    p.fade_to(t_cmd - 0.2, "terminal", 0.5)

    def type_cmd(text: str, t0: float, per: float = 0.07) -> None:
        p.tween(t0, per * len(text), lambda q: setattr(d.term, "typed", text[: round(len(text) * q)]))

    type_cmd("vastu app", t_cmd + 0.6, 0.09)

    def enter_and_open() -> None:
        d.term.lines.append(PROMPT + "vastu app")
        d.term.typed = ""
        d.base = "window"
        d.window_alpha = 0.0
        d.mark()

    p.at(p.t("vastu app") + 0.1, enter_and_open)
    p.tween(p.t("vastu app") + 0.15, 0.45, lambda q: setattr(d, "window_alpha", ease(q)))

    def go_full() -> None:
        d.start_fade(0.45)
        d.key("<F11>")
        d.base = "app"

    p.badge(p.end + 0.2, ["F11"])  # let the window be seen first, then go full screen
    p.at(p.end + 0.45, go_full)

    # ---------------------------------------------------------------- 2 the studio
    p = plans[2]
    p.move(0.2, c(samples), 0.8)
    p.click(p.t("one of the seven"), lambda: d.post_combo(samples))
    p.move(p.t("one of the seven") + 0.5, lambda: d.combo_item(samples, 4), 0.6)

    def pick_studio() -> None:
        d.unpost_combo(samples)
        d.choose_sample("5.")

    p.click(p.t("the Compact") + 0.3, pick_studio)
    p.move(p.t("It's a small flat"), lambda: d.plan(4.5, 4.5), 0.7)

    def dimensions(dr: ImageDraw.ImageDraw, a: float) -> None:
        (x0, y0), (x1, y1) = d.plan(0, 0), d.plan(9, 9)
        col = (*ACCENT, int(255 * a))
        yt, xl = y0 - 22, x0 - 34
        dr.line((x0, yt, x1, yt), fill=col, width=4)
        dr.line((xl, y0, xl, y1), fill=col, width=4)
        for (ax, ay), (bx, by) in (((x0, yt), (x0 + 18, yt - 10)), ((x0, yt), (x0 + 18, yt + 10)),
                                   ((x1, yt), (x1 - 18, yt - 10)), ((x1, yt), (x1 - 18, yt + 10)),
                                   ((xl, y0), (xl - 10, y0 + 18)), ((xl, y0), (xl + 10, y0 + 18)),
                                   ((xl, y1), (xl - 10, y1 - 18)), ((xl, y1), (xl + 10, y1 - 18))):  # fmt: skip
            dr.line((ax, ay, bx, by), fill=col, width=4)
        f = font("segoeuib.ttf", 30)
        for cx, cy in ((x0 + (x1 - x0) * 0.25, yt), (xl, y0 + (y1 - y0) * 0.25)):
            dr.rounded_rectangle(
                (cx - 50, cy - 22, cx + 50, cy + 22), radius=20, fill=(*ACCENT, int(255 * a))
            )
            dr.text((cx, cy), "9 m", font=f, fill=(255, 255, 255, int(255 * a)), anchor="mm")

    p.extra(p.t("nine metres"), dimensions, 2.6)

    def n_ring():
        x, y = d.plan(4.5, 0)
        return (x - 30, y - 50, x + 30, y + 10)

    p.move(p.t("The letters"), lambda: (d.plan(4.5, 0)[0] + 40, d.plan(4.5, 0)[1] - 14), 0.6)
    p.spot(p.t("The letters") + 0.3, n_ring, 2.2, "ring")
    for phrase, name in (("Across the top", "Living Room"), ("with a balcony", "Balcony"),
                         ("The bedroom runs", "Bedroom"), ("and a small passage", "Passage"),
                         ("On the east side", "Toilet"), ("the dining area", "Dining"),
                         ("and the kitchen", "Kitchen")):  # fmt: skip
        tt = p.t(phrase)
        p.move(tt, room_c(name), 0.5)
        p.spot(tt + 0.2, room_r(name), 1.6)

    def door_ring():
        x, y = d.plan(4.5, 0)
        return (x - 28, y - 28, x + 28, y + 28)

    p.move(p.t("The brown square"), lambda: (d.plan(4.5, 0)[0] + 26, d.plan(4.5, 0)[1] + 20), 0.6)
    p.spot(p.t("The brown square") + 0.3, door_ring, 2.0, "ring")

    # ---------------------------------------------------------------- 3 analyse
    p = plans[3]
    p.move(0.1, c(analyse_btn), 0.8)
    p.click(p.t("click Analyse") + 0.3, lambda: (analyse_btn.invoke(), d.mark()))
    p.badge(p.t("press F5"), ["F5"])
    zones = ["NW", "N", "NE", "E", "SE", "S", "SW", "W"]
    t8 = p.t("eight boxes")
    for i, z in enumerate(zones):
        p.spot(t8 + i * 0.3, (lambda zz: lambda: d.zone_rect(zz))(z), 0.55, "box")
    p.spot(p.t("and the centre"), lambda: d.zone_rect("C"), 1.8, "box")
    p.move(p.t("Each room earns"), room_c("Kitchen"), 0.7)
    p.spot(p.t("Each room earns") + 0.3, room_r("Kitchen"), 1.8)
    p.move(
        p.t("and the house gets"), lambda: (d.center(app.banner)[0] + 150, d.center(app.banner)[1] + 20), 0.7
    )
    p.spot(p.t("This studio scores"), r(app.banner), 2.6, "box")

    # ---------------------------------------------------------------- 4 reading the results
    p = plans[4]
    for phrase, k in (("Green means", "Good"), ("yellow is okay", "Okay"), ("and red is", "Bad")):
        p.move(p.t(phrase), c(legend[k]), 0.45)
        p.spot(p.t(phrase) + 0.2, r(legend[k]), 1.0, "box")
    for phrase, name, dur in (("The kitchen is", "Kitchen", 2.2), ("and the balcony", "Balcony", 2.0),
                              ("The weak spot", "Toilet", 3.0)):  # fmt: skip
        p.move(p.t(phrase), room_c(name), 0.6)
        p.spot(p.t(phrase) + 0.25, room_r(name), dur)
    t_scroll = p.t("The whole panel scrolls")
    p.move(t_scroll, lambda: (d.center(app.text)[0], d.rect(app.text)[1] + 40), 0.6)
    p.scroll(t_scroll + 0.3, app.panel_canvas.yview, lambda: 1.0, 1.1)
    p.at(t_scroll + 1.5, lambda: setattr(d, "cursor_on", False))
    p.zoom(p.t("and the report card"), report_zoom("STEP 6a"), 0.9)
    t_sun = p.t("There's even a sun check")
    p.scroll(t_sun, app.text.yview, lambda: d.text_line_frac("STEP 6b", 1), 0.7)
    p.zoom(t_sun + 0.75, report_zoom("STEP 6b"), 0.6)
    p.spot(t_sun + 0.8, lambda: d.text_rect("STEP 6b", 7), 3.4, "line")
    t_tip = p.t("so the living room")
    p.scroll(t_tip - 1.4, app.text.yview, lambda: d.text_line_frac("STEP 9", 0), 0.7)
    p.zoom(t_tip - 0.65, report_zoom("3. 'Living Room'"), 0.6)
    p.spot(t_tip, lambda: d.text_rect("3. 'Living Room'", 2), 3.4, "line")
    p.spot(t_tip + 0.5, lambda: d.text_rect("4. 'Bedroom'", 2), 3.0, "line")

    # ---------------------------------------------------------------- 5 the swap game
    p = plans[5]
    p.scroll(0.0, app.text.yview, lambda: d.text_line_frac("STEP 8", 2), 0.7)
    p.zoom(0.75, report_zoom("STEP 8"), 0.6)
    p.spot(p.t("plays a swap game"), lambda: d.text_rect("STEP 8", 2), p.t("so let's do it") - p.t("plays a swap game") + 0.4, "line")  # fmt: skip
    t_out = p.t("so let's do it")
    p.zoom(t_out, lambda: FULL, 0.7)
    p.scroll(t_out + 0.1, app.panel_canvas.yview, lambda: 0.0, 0.7)
    p.scroll(t_out + 0.1, app.text.yview, lambda: 0.0, 0.7)
    p.key(p.t("Tab switches"), "<Tab>", ["Tab"])
    p.spot(p.t("Tab switches") + 0.4, r(app.mode_bar), 2.0, "box")
    t_pick = p.t("I pick up the toilet")
    p.move(t_pick - 0.3, room_c("Toilet"), 0.6)
    p.drag(p.t("and drop it") - 0.2, room_c("Toilet"), room_c("Dining"), 1.4)
    p.spot(p.t("and the two rooms swap") + 0.3, r(app.message), 1.8, "box")
    p.key(p.t("Analyse again"), "<F5>", ["F5"])
    p.spot(p.t("Analyse again") + 0.5, r(app.banner), 2.2, "box")
    p.key(p.t("Control Z"), "<Control-z>", ["Ctrl", "Z"])

    # ---------------------------------------------------------------- 6 collision detection
    p = plans[6]
    p.move(0.2, room_c("Kitchen"), 0.7)
    t_drag = p.t("If I drag the kitchen")
    p.drag(t_drag + 0.3, room_c("Kitchen"), lambda: d.plan(1.5, 6.0), 1.6)
    p.spot(p.t("a red message"), r(app.message), 2.4, "box")
    p.badge(p.t("R rotates"), ["R"], 0.9)
    p.badge(p.t("the arrow keys"), ["\u2190", "\u2191", "\u2192", "\u2193"], 1.0)
    p.badge(p.t("and Delete"), ["Delete"], 0.9)
    t_rot = p.t("Rotating the living room")
    p.move(t_rot - 0.5, room_c("Living Room"), 0.5)
    p.tap(t_rot, room_c("Living Room"))
    p.key(t_rot + 0.6, "<r>", ["R"])
    p.spot(p.t("so that's refused"), r(app.message), 2.0, "box")
    t_del = p.t("Deleting the balcony")
    p.move(t_del - 0.4, room_c("Balcony"), 0.45)
    p.tap(t_del + 0.1, room_c("Balcony"))
    p.key(t_del + 0.6, "<Delete>", ["Delete"])
    p.spot(t_del + 0.9, r(app.message), 1.6, "box")

    # ---------------------------------------------------------------- 7 add a room by size
    p = plans[7]
    p.move(0.1, c(width_e), 0.7)
    p.click(0.85)
    p.type_text(0.95, width_e, app.add_w, "4")
    p.move(1.3, c(depth_e), 0.4)
    p.click(1.75)
    p.type_text(1.8, depth_e, app.add_h, "4")
    t_fit = p.t("doesn't fit anywhere")
    p.move(t_fit - 0.7, c(add_btn), 0.5)
    p.click(t_fit - 0.1, lambda: (add_btn.invoke(), d.mark()))
    p.spot(p.t("a red message appears"), r(app.add_error), p.t("change the numbers") - p.t("a red message appears") + 1.4, "box")  # fmt: skip
    t_two = p.t("Two by two")
    p.move(t_two - 0.4, c(width_e), 0.35)
    p.type_text(t_two, width_e, app.add_w, "2")
    p.move(t_two + 0.25, c(depth_e), 0.3)
    p.type_text(t_two + 0.6, depth_e, app.add_h, "2")
    t_type = p.t("room type pooja")
    p.move(t_type - 0.3, c(type_box), 0.5)
    p.click(t_type + 0.25, lambda: (app.type_var.set("pooja"), d.mark()))
    p.move(t_type + 0.5, c(name_e), 0.4)
    p.type_text(t_type + 0.95, name_e, app.name_var, "Pooja", 0.07)
    t_add = p.t("and Add room")
    p.move(t_add - 0.2, c(add_btn), 0.45)
    p.click(t_add + 0.35, lambda: (add_btn.invoke(), d.mark()))
    p.spot(p.t("finds the free space"), room_r("Pooja"), 3.0)
    p.move(p.t("finds the free space"), room_c("Pooja"), 0.7)
    p.key(p.t("Analyse, and"), "<F5>", ["F5"])
    p.spot(p.t("scores a perfect ten") - 0.3, room_r("Pooja"), 2.0)

    # ---------------------------------------------------------------- 8 direction matters
    p = plans[8]
    p.badge(0.1, ["Ctrl", "Z"], 1.4)
    p.at(0.25, lambda: d.key("<Control-z>"))
    p.at(0.75, lambda: d.key("<Control-z>"))
    t_right = p.t("with north to the right")
    p.move(t_right - 0.9, c(north_box), 0.6)

    def north(value: str) -> None:
        app.north_var.set(value)
        app.set_north()
        d.mark()

    p.click(t_right, lambda: north("right"))
    p.spot(p.t("the kitchen would land") + 0.2, room_r("Kitchen"), 2.4)
    p.move(p.t("the kitchen would land"), room_c("Kitchen"), 0.6)
    p.key(p.t("One turn of the compass"), "<F5>", ["F5"])
    p.spot(p.t("44.5") - 0.4, r(app.banner), 2.4, "box")
    p.move(p.end + 0.2, c(north_box), 0.5)
    p.click(p.end + 0.8, lambda: north("up"))

    # ---------------------------------------------------------------- 9 draw your own house
    p = plans[9]
    p.move(0.1, c(new_btn), 0.7)
    p.click(p.t("draw your own house") + 0.2, lambda: (new_btn.invoke(), d.mark()))
    p.key(p.t("In edit mode"), "<Tab>", ["Tab"])
    p.spot(p.t("In edit mode") + 0.3, r(app.mode_bar), 1.4, "box")
    p.move(p.t("choose a room type"), c(type_box), 0.5)
    p.click(p.t("choose a room type") + 0.5, lambda: (app.type_var.set("kitchen"), d.mark()))
    t_drag = p.t("and drag on the plan")
    p.move(t_drag, lambda: d.plan(6.0, 6.0), 0.6)
    p.drag(t_drag + 0.7, lambda: d.plan(6.0, 6.0), lambda: d.plan(9.0, 9.0), 1.3)
    t_door = p.t("Place the main door")
    p.move(t_door - 0.2, c(door_radio), 0.5)
    p.click(t_door + 0.35, lambda: (app.mode.set("door"), d.mark()))
    p.move(t_door + 0.6, lambda: d.plan(9.0, 4.5), 0.6)
    p.tap(t_door + 1.3, lambda: d.plan(9.0, 4.5))
    p.key(p.t("analyse, and the kitchen"), "<F5>", ["F5"])
    p.spot(p.t("kitchen scores ten"), room_r("Kitchen 1"), 2.2)
    p.move(p.t("kitchen scores ten"), room_c("Kitchen 1"), 0.6)
    t_files = p.t("Houses can be saved")
    p.move(t_files, c(save_btn), 0.6)
    p.spot(t_files + 0.3, r(save_btn), 1.6, "box")
    p.spot(t_files + 1.0, r(open_btn), 1.6, "box")

    # ---------------------------------------------------------------- 10 the full range, and the terminal
    p = plans[10]
    p.move(0.1, c(samples), 0.6)
    p.click(p.t("The seven samples") + 0.6, lambda: d.choose_sample("1."))
    p.key(p.t("The worst-case house") - 0.8, "<F5>", ["F5"])
    p.spot(p.t("17.6") - 0.3, r(app.banner), 1.9, "box")
    t_best = p.t("The well-planned one")
    p.click(t_best - 0.4, lambda: d.choose_sample("7."))
    p.key(t_best + 0.3, "<F5>", ["F5"])
    p.spot(p.t("91.4") - 0.2, r(app.banner), 1.9, "box")
    t_term = p.t("The same report card")
    p.fade_to(t_term, "terminal", 0.5)
    p.at(t_term, lambda: setattr(d, "cursor_on", False))
    cmd = "vastu analyze examples/5_studio_1bhk.json"
    type_cmd_10 = lambda q: setattr(d.term, "typed", cmd[: round(len(cmd) * q)])  # noqa: E731
    p.tween(t_term + 0.6, 1.5, type_cmd_10)

    def run_cli() -> None:
        from vastu_analyzer import analyse, load_house, report

        house = load_house(ROOT / "examples" / "5_studio_1bhk.json")
        d.term.lines.append(PROMPT + cmd)
        d.term.typed = ""
        d.cli_output = [*report(house, analyse(house)).splitlines(), ""]

    p.at(t_term + 2.2, run_cli)

    def show_output(q: float) -> None:
        out = getattr(d, "cli_output", [])
        base = [line for line in d.term.lines if not line.startswith(" ") and line.startswith(PROMPT)]
        d.term.lines = base + out[: round(len(out) * q)]

    p.tween(t_term + 2.25, 0.9, show_output)
    p.at(t_term + 3.3, lambda: setattr(d.term, "highlight", "VASTU SCORE"))

    # ---------------------------------------------------------------- 11 closing
    p = plans[11]
    p.fade_to(0.0, "end", 0.7)


# =============================================================================== timeline and render


LEAD, GAP, TAIL = 0.5, 0.5, 1.1


def layout(scenes: list[Scene], voice: Voice) -> None:
    """Speak every sentence and work out when it starts."""
    for sc in scenes:
        t = LEAD
        for s in sc.sentences:
            s.audio = voice.say(s.spoken)
            s.dur = len(s.audio) / SR
            s.start = t
            t += s.dur + GAP


def finish_layout(scenes: list[Scene]) -> float:
    t = 0.0
    for sc in scenes:
        narr_end = sc.sentences[-1].start + sc.sentences[-1].dur
        ends = [narr_end + TAIL]
        for when, ev in sc.events:
            ends.append(when + (ev.dur if isinstance(ev, Tween) else 0) + 0.5)
        sc.start = t
        sc.length = max(ends) + (1.0 if sc.num in (1, 10) else 0.0)
        t += sc.length
    return t + 0.6  # final fade to black


def captions(scenes: list[Scene]) -> list[tuple[float, float, str]]:
    """Caption chunks (start, end, text): at most two lines each."""
    out = []
    tmp = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    for sc in scenes:
        for i, s in enumerate(sc.sentences):
            lines = wrap(s.display, CAPTION_FONT, 1500, tmp)
            chunks = [" ".join(lines[j : j + 2]) for j in range(0, len(lines), 2)]
            total = sum(len(c) for c in chunks)
            t0 = sc.start + s.start
            nxt = sc.start + (
                sc.sentences[i + 1].start if i + 1 < len(sc.sentences) else s.start + s.dur + 0.5
            )
            done = 0
            for k, chunk in enumerate(chunks):
                a = t0 + s.dur * done / total
                done += len(chunk)
                b = t0 + s.dur * done / total if k + 1 < len(chunks) else nxt
                out.append((a, b, chunk))
    return out


def srt_time(t: float) -> str:
    ms = round(t * 1000)
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--voice", default="am_michael")
    ap.add_argument("--speed", type=float, default=1.0)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument(
        "--scenes", default="", help="only render these scenes, e.g. 2-3 (earlier scenes are fast-forwarded)"
    )
    ap.add_argument("--snapshots", type=float, default=0.0, help="save a PNG every N seconds of video")
    ap.add_argument("--no-encode", action="store_true")
    ap.add_argument("--no-captions", action="store_true")
    ap.add_argument("--out", default=str(VIDEO / "vastu-checker-demo.mp4"))
    args = ap.parse_args()

    scenes = parse_script(VIDEO / "script.md")
    print(f"{len(scenes)} scenes, {sum(len(s.sentences) for s in scenes)} sentences")
    voice = Voice(args.voice, args.speed)
    layout(scenes, voice)
    d = Director(captions=not args.no_captions)
    build_plans(scenes, d)
    total = finish_layout(scenes)
    print(f"video length {total:.1f}s ({int(total // 60)}:{total % 60:04.1f})")
    for sc in scenes:
        print(f"  scene {sc.num:2d} {sc.start:6.1f}s  +{sc.length:5.1f}s  {sc.title}")

    # the voice-over track, captions and subtitles
    audio = np.zeros(int(total * SR) + SR, dtype=np.float32)
    for sc in scenes:
        for s in sc.sentences:
            i = int((sc.start + s.start) * SR)
            audio[i : i + len(s.audio)] += s.audio
    BUILD.mkdir(parents=True, exist_ok=True)
    wav = VIDEO / "voiceover.wav"
    sf.write(wav, audio / max(1e-6, float(np.abs(audio).max())) * 0.89, SR, subtype="PCM_16")
    caps = captions(scenes)
    srt = Path(args.out).with_suffix(".srt")
    srt.write_text("\n".join(f"{i}\n{srt_time(a)} --> {srt_time(b)}\n{text}\n" for i, (a, b, text) in enumerate(caps, 1)),
                   encoding="utf-8")  # fmt: skip

    # which part to render
    lo, hi = 0.0, total
    if args.scenes:
        a, _, b = args.scenes.partition("-")
        pick = [s for s in scenes if int(a) <= s.num <= int(b or a)]
        lo, hi = pick[0].start, pick[-1].start + pick[-1].length

    events = sorted(((sc.start + when, n, ev) for sc in scenes for n, (when, ev) in enumerate(sc.events)),
                    key=lambda e: (e[0], e[1]))  # fmt: skip
    active: list[tuple[float, Tween]] = []
    ffmpeg = None
    if not args.no_encode and not args.scenes:
        import imageio_ffmpeg

        ffmpeg = subprocess.Popen(
            [imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
             "-s", f"{W}x{H}", "-r", str(args.fps), "-i", "-", "-i", str(wav), "-map", "0:v", "-map", "1:a",
             "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p",
             "-c:a", "aac", "-b:a", "160k", "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-ar", "48000", "-ac", "2",
             "-movflags", "+faststart", "-shortest", args.out],
            stdin=subprocess.PIPE)  # fmt: skip
    snaps = BUILD / "snapshots"
    if args.snapshots:
        snaps.mkdir(parents=True, exist_ok=True)
        for old in snaps.glob("*.png"):
            old.unlink()

    nframes = int(total * args.fps)
    next_snap, cap_i, clock = lo, 0, time.time()
    for i in range(nframes):
        t = i / args.fps
        d.now = t
        while events and events[0][0] <= t:
            when, _, ev = events.pop(0)
            if isinstance(ev, Tween):
                if ev.start:
                    ev.start()
                active.append((when, ev))
            else:
                ev()
        for item in list(active):
            when, tw = item
            q = 1.0 if tw.dur <= 0 else min(1.0, (t - when) / tw.dur)
            tw.update(q)
            if q >= 1.0:
                active.remove(item)
        if not lo <= t < hi:
            if d.dirty:  # fast-forwarding: let Tk apply the changes (the screen is grabbed later)
                d.root.update()
            continue
        while cap_i < len(caps) and caps[cap_i][1] <= t:
            cap_i += 1
        caption = caps[cap_i][2] if cap_i < len(caps) and caps[cap_i][0] <= t else None
        frame = d.compose(t, caption)
        if t > total - 0.6:  # fade to black at the very end
            frame = Image.blend(frame, Image.new("RGB", (W, H), "black"), (t - (total - 0.6)) / 0.6)
        if ffmpeg:
            ffmpeg.stdin.write(frame.tobytes())
        if args.snapshots and t >= next_snap:
            frame.save(snaps / f"t{t:06.1f}.png")
            next_snap += args.snapshots
        if i % (args.fps * 10) == 0:
            print(f"  {t:6.1f}s rendered ({time.time() - clock:5.0f}s elapsed)")
    if ffmpeg:
        ffmpeg.stdin.close()
        ffmpeg.wait()
        print("wrote", args.out)
    d.root.destroy()
    print("wrote", wav, "and", srt)


if __name__ == "__main__":
    main()
