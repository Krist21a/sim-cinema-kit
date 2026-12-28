"""Reusable PIL + FFmpeg compositor primitives for scientific & robotics showreels.

Design principles:
- Deterministic frame indexing (no hidden optical-flow warping or fake motion interpolation).
- Minimalist typography with feathered gradient scrims so captions stay legible on bright renders.
- Hardware-agnostic encoding to H.264 High / yuv420p / bt709 / +faststart for instant web playback.
"""

from __future__ import annotations

import functools
import math
import os
import subprocess as sp
from pathlib import Path
from typing import Sequence

import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageColor, ImageDraw, ImageFilter, ImageFont

from .style import current_style


def ease_smoothstep(x: float) -> float:
    v = max(0.0, min(1.0, x))
    return v * v * (3.0 - 2.0 * v)


def ramp(a: float, b: float, t: float) -> float:
    if b <= a:
        return 1.0 if t >= b else 0.0
    return ease_smoothstep((t - a) / (b - a))


def load_font(
    size: int, bold: bool = True, serif: bool = False, *, text: str = "", path=None
) -> ImageFont.FreeTypeFont:
    """Resolve a clean cross-platform sans/serif font with graceful PIL fallback."""
    override = path or current_style().font or os.environ.get("SIM_CINEMA_FONT")
    if override:
        return ImageFont.truetype(str(override), size)
    if any(
        "\u2e80" <= c <= "\u9fff" or "\uf900" <= c <= "\ufaff" or "\uff01" <= c <= "\uff60"
        for c in text
    ):
        for font in (
            "msyhbd.ttc" if bold else "msyh.ttc",
            "simsun.ttc",
            "/System/Library/Fonts/PingFang.ttc",
            "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
            "/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc",
            "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
        ):
            try:
                return ImageFont.truetype(font, size)
            except OSError:
                continue
        raise ValueError(
            "No CJK font found. Set SIM_CINEMA_FONT to a local CJK .ttf/.otf/.ttc file."
        )
    candidates: list[str]
    if serif:
        candidates = (
            ["georgiab.ttf", "DejaVuSerif-Bold.ttf", "LiberationSerif-Bold.ttf"]
            if bold
            else ["georgia.ttf", "DejaVuSerif.ttf", "LiberationSerif-Regular.ttf"]
        )
    else:
        candidates = (
            ["segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf"]
            if bold
            else ["segoeui.ttf", "arial.ttf", "DejaVuSans.ttf", "LiberationSans-Regular.ttf"]
        )
    for name in candidates:
        for base in (
            "",
            "C:/Windows/Fonts/",
            "/usr/share/fonts/truetype/dejavu/",
            "/usr/share/fonts/truetype/liberation/",
        ):
            try:
                return ImageFont.truetype(base + name, size)
            except OSError:
                continue
    return ImageFont.load_default()


@functools.lru_cache(maxsize=8)
def _scrim_mask(width: int, height: int, max_alpha: int = 104) -> Image.Image:
    y, x = np.mgrid[0:height, 0:width].astype(np.float32)
    vy = np.clip((y - height * 0.80) / (height * 0.20), 0.0, 1.0)
    vy = vy * vy * (3.0 - 2.0 * vy)
    vx = 1.0 - np.clip((x - width * 0.28) / (width * 0.34), 0.0, 1.0)
    vx = vx * vx * (3.0 - 2.0 * vx)
    alpha = np.clip(vy * vx * max_alpha, 0, 255).astype(np.uint8)
    arr = np.zeros((height, width, 4), dtype=np.uint8)
    arr[:, :, 0], arr[:, :, 1], arr[:, :, 2], arr[:, :, 3] = 12, 15, 15, alpha
    return Image.fromarray(arr)


def draw_scrim(im: Image.Image, strength: float = 1.0, max_alpha: int = 104) -> None:
    """Apply a feather-soft bottom-left dark scrim behind light captions."""
    if strength <= 0.01:
        return
    scrim = _scrim_mask(im.width, im.height, max_alpha)
    alpha = scrim.getchannel("A")
    if strength < 0.999:
        alpha = alpha.point(lambda p: round(p * strength))
    im.paste(scrim, (0, 0), alpha)


def draw_label(
    im: Image.Image,
    text: str,
    xy: tuple[int, int],
    t: float,
    duration: float,
    delay: float = 0.0,
    size: int = 34,
    dark_text: bool = False,
    accent: str | None = None,
    scrim: bool = True,
) -> None:
    """Fade a clean left-accented caption onto the frame."""
    fade = min(1.0, (t - delay + 0.04) / 0.17, (duration + delay - t) / 0.26)
    if fade <= 0.0:
        return
    x, y = xy
    if scrim and not dark_text and y > im.height * 0.72:
        draw_scrim(im, fade)

    f = load_font(size, bold=True, text=text)
    tw = math.ceil(f.getlength(text))
    layer = Image.new("RGBA", (tw + 64, size * 2 + 24), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    fg = "#202526" if dark_text else "#faf7ef"
    bar_col = accent or current_style().accent
    d.rectangle((12, size + 2 - 12, 17, size + 2 + 12), fill=bar_col)
    d.text((32, size + 2), text, font=f, anchor="lm", fill=fg)

    if not dark_text:
        shadow = Image.new("RGBA", layer.size, (12, 15, 15, 0))
        shadow.putalpha(
            layer.getchannel("A")
            .filter(ImageFilter.MaxFilter(3))
            .filter(ImageFilter.GaussianBlur(4))
            .point(lambda a: int(a * 0.85))
        )
        shadow.alpha_composite(layer)
        layer = shadow

    alpha = layer.getchannel("A")
    if fade < 0.999:
        alpha = alpha.point(lambda a: round(a * fade))
    im.paste(layer, (x - 12, y - size - 2), alpha)


def draw_watermark(
    im: Image.Image,
    label: str | None = None,
    dark_text: bool = False,
    accent: str = "#f9f6ed",
    opacity: float = 0.92,
) -> None:
    """Draw an optional plain-text credit. Empty by default."""
    if label is None:
        label = current_style().credit
    if not label:
        return
    f = load_font(max(14, round(im.height * 0.024)), text=label)
    if f.getlength(label) > 0.45 * im.width:
        f = load_font(max(1, int(f.size * 0.45 * im.width / f.getlength(label))), text=label)
    color = "#262b2c" if dark_text else accent
    layer = Image.new("RGBA", im.size)
    ImageDraw.Draw(layer).text(
        (im.width - 28, 26),
        label,
        font=f,
        anchor="rt",
        fill=color,
        stroke_width=1,
        stroke_fill="#faf8ef" if dark_text else "#202526",
    )
    im.paste(layer, (0, 0), layer.getchannel("A").point(lambda a: round(a * opacity)))


def split_quad(
    frames: Sequence[Image.Image],
    stopped_flags: Sequence[bool] = (False, False, False, False),
    dim_amount: float = 0.8,
    stopped_label: str = "Stopped",
    gutter: int = 4,
    bg_color: str | None = None,
    size: tuple[int, int] | None = None,
) -> Image.Image:
    """Arrange 4 synchronized counterfactual rollouts in a 2x2 grid with optional dimming on stopped branches."""
    if len(frames) != 4 or len(stopped_flags) != 4:
        raise ValueError("Four images and four stop flags required")
    w, h = size or frames[0].size
    if not 0 <= gutter < min(w, h) - 1:
        raise ValueError("Invalid gutter")
    cell_w = (w - gutter) // 2
    cell_h = (h - gutter) // 2
    canvas = Image.new("RGB", (w, h), bg_color or current_style().line)
    f_badge = load_font(18, bold=True, text=stopped_label)
    for k, src in enumerate(frames):
        x = 0 if k % 2 == 0 else cell_w + gutter
        y = 0 if k < 2 else cell_h + gutter
        cell = src.convert("RGB").resize(
            (cell_w if not x else w - x, cell_h if not y else h - y), Image.Resampling.LANCZOS
        )
        if stopped_flags[k] and dim_amount > 0.01:
            arr = np.asarray(cell, dtype=np.float32)
            gray = arr[:, :, 0:1] * 0.299 + arr[:, :, 1:2] * 0.587 + arr[:, :, 2:3] * 0.114
            desat = arr * (1.0 - 0.52 * dim_amount) + gray * (0.52 * dim_amount)
            cell = Image.fromarray(
                np.clip(desat * (1.0 - 0.22 * dim_amount), 0, 255).astype(np.uint8)
            )
            tw = math.ceil(f_badge.getlength(stopped_label))
            pw, ph = tw + 24, 30
            pill = Image.new("RGBA", (pw, ph), (32, 37, 38, round(170 * dim_amount)))
            pd = ImageDraw.Draw(pill)
            pd.rounded_rectangle(
                (0, 0, pw - 1, ph - 1),
                radius=6,
                fill=(32, 37, 38, round(175 * dim_amount)),
                outline=(255, 255, 255, 65),
            )
            pd.text(
                (pw // 2, ph // 2),
                stopped_label,
                font=f_badge,
                fill=(249, 247, 239, 240),
                anchor="mm",
            )
            cell.paste(pill, (cell_w - pw - 16, cell_h - ph - 14), pill)
        canvas.paste(cell, (x, y))
    return canvas


def draw_impulse_arrow(
    im: Image.Image,
    origin: tuple[int, int],
    target: tuple[int, int],
    label: str = "125 N",
    fade: float = 1.0,
    color_rgb: tuple[int, int, int] | None = None,
) -> None:
    """Draw a clean haloed force-impulse arrow with a crisp value badge."""
    if fade <= 0.01:
        return
    color_rgb = color_rgb or ImageColor.getrgb(current_style().accent)
    ov = Image.new("RGBA", im.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    x0, y0 = origin
    x1, y1 = target
    dx, dy = x1 - x0, y1 - y0
    dist = math.hypot(dx, dy) or 1.0
    ux, uy = dx / dist, dy / dist
    px, py = -uy, ux

    d.line((x0, y0, x1 - ux * 16, y1 - uy * 16), fill=(255, 255, 255, round(185 * fade)), width=13)
    d.line((x0, y0, x1 - ux * 16, y1 - uy * 16), fill=(*color_rgb, round(235 * fade)), width=7)
    tip = (x1, y1)
    base_l = (x1 - ux * 26 + px * 15, y1 - uy * 26 + py * 15)
    base_r = (x1 - ux * 26 - px * 15, y1 - uy * 26 - py * 15)
    d.polygon([tip, base_l, base_r], fill=(*color_rgb, round(240 * fade)))

    f = load_font(22, bold=True, text=label)
    tw = math.ceil(f.getlength(label))
    bx = max(0, min(im.width - tw - 22, round((x0 + x1 - tw - 22) / 2)))
    by = max(0, min(im.height - 34, round(y0 - 60 if y0 > 60 else y0 + 20)))
    d.rounded_rectangle(
        (bx, by, bx + tw + 22, by + 34),
        radius=7,
        fill=(253, 248, 235, round(225 * fade)),
        outline=(*color_rgb, round(160 * fade)),
        width=2,
    )
    d.text((bx + 11, by + 17), label, font=f, fill=(51, 42, 24, round(250 * fade)), anchor="lm")
    im.paste(Image.alpha_composite(im.convert("RGBA"), ov).convert("RGB"))


def draw_sparkline(
    im: Image.Image,
    times: np.ndarray,
    series: Sequence[tuple[str, np.ndarray, tuple[int, int, int]]],
    t_now: float,
    t_range: tuple[float, float],
    y_max: float = 1.0,
    event_t: float | None = None,
    event_label: str = "release",
    unit: str = "N",
    box: tuple[int, int, int, int] = (1508, 916, 1864, 1030),
    fade: float = 1.0,
) -> None:
    """Overlay a translucent dark-glass live telemetry card driven by real simulation logs."""
    if fade <= 0.01:
        return
    x0, y0, x1, y1 = box
    cw, ch = x1 - x0, y1 - y0
    theme = current_style()
    card = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    d = ImageDraw.Draw(card)
    d.rounded_rectangle(
        (0, 0, cw - 1, ch - 1),
        radius=11,
        fill=(*ImageColor.getrgb(theme.panel), round(228 * fade)),
        outline=(255, 255, 255, round(44 * fade)),
        width=1,
    )
    t_min, t_max = t_range
    f_val = load_font(16, bold=True, text=unit + "".join(k for k, _, _ in series))
    cursor_x = 14
    for name, vals, rgb in series:
        v_now = float(np.interp(t_now, times, vals))
        d.ellipse((cursor_x, 14, cursor_x + 8, 22), fill=(*rgb, round(245 * fade)))
        txt = f"{name} {v_now:.2f} {unit}"
        d.text((cursor_x + 14, 18), txt, font=f_val, fill=(*rgb, round(248 * fade)), anchor="lm")
        cursor_x += int(f_val.getlength(txt)) + 30

    px0, py0, px1, py1 = 16, 38, cw - 16, ch - 18
    pw, ph = px1 - px0, py1 - py0
    d.line((px0, py1, px1, py1), fill=(*ImageColor.getrgb(theme.text), round(60 * fade)), width=1)
    if event_t is not None and t_min <= event_t <= t_max:
        ex = px0 + (event_t - t_min) / (t_max - t_min) * pw
        for yy in range(py0, py1, 7):
            d.line(
                (ex, yy, ex, min(py1, yy + 3)),
                fill=(*ImageColor.getrgb(theme.text), round(85 * fade)),
                width=1,
            )
        d.text(
            (ex, ch - 9),
            event_label,
            font=load_font(12, bold=False, text=event_label),
            fill=(*ImageColor.getrgb(theme.muted), round(224 * fade)),
            anchor="mm",
        )

    mask = (times >= t_min) & (times <= min(t_now, t_max))
    ts = times[mask]
    for _, vals, rgb in series:
        vs = vals[mask]
        if len(ts) >= 2:
            pts = [
                (
                    px0 + (float(tt) - t_min) / (t_max - t_min) * pw,
                    py1 - min(y_max, max(0.0, float(vv))) / y_max * ph,
                )
                for tt, vv in zip(ts, vs)
            ]
            d.line(pts, fill=(*rgb, round(242 * fade)), width=3)
            hx, hy = pts[-1]
            d.ellipse(
                (hx - 4, hy - 4, hx + 4, hy + 4),
                fill=(*ImageColor.getrgb(theme.text), round(250 * fade)),
            )

    im.paste(card, (x0, y0), card)


def optical_title_card(
    title: str,
    subtitle: str,
    t: float,
    size: tuple[int, int] = (1920, 1080),
    src: Image.Image | None = None,
) -> Image.Image:
    """Fade in a left-aligned, unbranded technical slate."""
    w, h = size
    theme = current_style()
    bg = Image.new("RGB", size, theme.background)
    if src is not None:
        bg = Image.blend(src.convert("RGB").resize(size), bg, ramp(0, 0.38, t))
    overlay = Image.new("RGBA", size)
    draw = ImageDraw.Draw(overlay)
    for text, ratio, cy, start, col, bold in [
        (title, 0.086, 0.46, 0.06, ImageColor.getrgb(theme.text), True),
        (subtitle, 0.035, 0.565, 0.26, ImageColor.getrgb(theme.accent), False),
    ]:
        if not text:
            continue
        px = max(1, int(h * ratio))
        font = load_font(px, bold, text=text)
        if font.getlength(text) > 0.83 * w:
            font = load_font(max(1, int(px * 0.83 * w / font.getlength(text))), bold, text=text)
        draw.text(
            (round(0.083 * w), round(cy * h)),
            text,
            font=font,
            anchor="lm",
            fill=(*col, round(255 * ramp(start, start + 0.45, t))),
        )
    return Image.alpha_composite(bg.convert("RGBA"), overlay).convert("RGB")


class VideoEncoder:
    """Stream RGB24 Pillow frames directly into an H.264 Web-ready MP4."""

    def __init__(
        self,
        output_path: str | Path,
        size: tuple[int, int] = (1920, 1080),
        fps: int = 24,
        audio_path: str | Path | None = None,
        crf: int = 21,
        preset: str = "medium",
        title: str = "",
        artist: str = "",
    ):
        artist = artist or current_style().credit
        self.output_path = Path(output_path)
        self.output_path.parent.mkdir(parents=True, exist_ok=True)
        self.size = size
        ff = imageio_ffmpeg.get_ffmpeg_exe()
        cmd = [
            ff,
            "-v",
            "error",
            "-nostdin",
            "-y",
            "-f",
            "rawvideo",
            "-framerate",
            str(fps),
            "-s",
            f"{size[0]}x{size[1]}",
            "-pix_fmt",
            "rgb24",
            "-i",
            "pipe:0",
        ]
        if audio_path is not None:
            cmd += [
                "-i",
                str(audio_path),
                "-map",
                "0:v:0",
                "-map",
                "1:a:0",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-ar",
                "48000",
            ]
        else:
            cmd += ["-an"]
        cmd += [
            "-vf",
            "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709",
            "-c:v",
            "libx264",
            "-profile:v",
            "high",
            "-level:v",
            "4.2",
            "-crf",
            str(crf),
            "-preset",
            preset,
            "-x264-params",
            "colorprim=bt709:transfer=bt709:colormatrix=bt709",
            "-movflags",
            "+faststart",
        ]
        if title:
            cmd += ["-metadata", f"title={title}"]
        if artist:
            cmd += ["-metadata", f"artist={artist}"]
        cmd.append(str(self.output_path))
        self._proc = sp.Popen(cmd, stdin=sp.PIPE)

    def write(self, frame: Image.Image) -> None:
        if frame.size != self.size:
            frame = frame.resize(self.size, Image.Resampling.LANCZOS)
        assert self._proc.stdin is not None
        self._proc.stdin.write(frame.convert("RGB").tobytes())

    def close(self) -> None:
        if self._proc.stdin is not None:
            self._proc.stdin.close()
        rc = self._proc.wait()
        if rc != 0:
            raise RuntimeError(f"FFmpeg exited with code {rc} while encoding {self.output_path}")

    def __enter__(self) -> "VideoEncoder":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()
