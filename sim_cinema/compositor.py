"""Reusable PIL + FFmpeg compositor primitives for scientific & robotics showreels.

Design principles:
- Deterministic frame indexing (no hidden optical-flow warping or fake motion interpolation).
- Minimalist typography with feathered gradient scrims so captions stay legible on bright renders.
- Hardware-agnostic encoding to H.264 High / yuv420p / bt709 / +faststart for instant web playback.
"""
from __future__ import annotations

import functools
import math
import subprocess as sp
from pathlib import Path
from typing import Callable, Iterable, Sequence

import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont


def ease_smoothstep(x: float) -> float:
    v = max(0.0, min(1.0, x))
    return v * v * (3.0 - 2.0 * v)


def ramp(a: float, b: float, t: float) -> float:
    if b <= a:
        return 1.0 if t >= b else 0.0
    return ease_smoothstep((t - a) / (b - a))


def load_font(size: int, bold: bool = True, serif: bool = False) -> ImageFont.FreeTypeFont:
    """Resolve a clean cross-platform sans/serif font with graceful PIL fallback."""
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
        for base in ("", "C:/Windows/Fonts/", "/usr/share/fonts/truetype/dejavu/", "/usr/share/fonts/truetype/liberation/"):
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
    arr[:, :, 0], arr[:, :, 1], arr[:, :, 2], arr[:, :, 3] = 8, 7, 14, alpha
    return Image.fromarray(arr, mode="RGBA")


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
    accent: str = "#b596ff",
    scrim: bool = True,
) -> None:
    """Fade a clean left-accented caption onto the frame."""
    fade = min(1.0, (t - delay + 0.04) / 0.17, (duration + delay - t) / 0.26)
    if fade <= 0.0:
        return
    x, y = xy
    if scrim and not dark_text and y > im.height * 0.72:
        draw_scrim(im, fade)

    f = load_font(size, bold=True)
    tw = math.ceil(f.getlength(text))
    layer = Image.new("RGBA", (tw + 64, size * 2 + 24), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    fg = "#17151e" if dark_text else "#fcfcff"
    bar_col = "#7540e8" if dark_text else accent
    d.rectangle((12, size + 2 - 12, 17, size + 2 + 12), fill=bar_col)
    d.text((32, size + 2), text, font=f, anchor="lm", fill=fg)

    if not dark_text:
        shadow = Image.new("RGBA", layer.size, (8, 6, 16, 0))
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
    label: str = "Krist21a",
    dark_text: bool = False,
    accent: str = "#c2a3ff",
    opacity: float = 0.92,
) -> None:
    """Stamp a minimal three-slash corner watermark."""
    f = load_font(28, bold=True)
    tw = math.ceil(f.getlength(label))
    layer = Image.new("RGBA", (tw + 68, 72), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    fg = "#17151e" if dark_text else "#fcfcff"
    slash = "#7745ea" if dark_text else accent
    for x0 in (8, 16, 24):
        d.polygon([(x0, 48), (x0 + 6, 48), (x0 + 13, 28), (x0 + 7, 28)], fill=slash)
    d.text((46, 38), label, font=f, anchor="lm", fill=fg)
    if not dark_text:
        shadow = Image.new("RGBA", layer.size, (8, 6, 16, 0))
        shadow.putalpha(
            layer.getchannel("A")
            .filter(ImageFilter.MaxFilter(3))
            .filter(ImageFilter.GaussianBlur(5))
            .point(lambda a: int(a * 0.88))
        )
        shadow.alpha_composite(layer)
        layer = shadow
    alpha = layer.getchannel("A").point(lambda a: round(a * opacity))
    im.paste(layer, (im.width - layer.width - 28, 14), alpha)


def split_quad(
    frames: Sequence[Image.Image],
    stopped_flags: Sequence[bool] = (False, False, False, False),
    dim_amount: float = 0.8,
    stopped_label: str = "Stopped",
    gutter: int = 4,
    bg_color: str = "#fcfbff",
) -> Image.Image:
    """Arrange 4 synchronized counterfactual rollouts in a 2x2 grid with optional dimming on stopped branches."""
    assert len(frames) == 4
    w, h = frames[0].size
    cell_w = (w - gutter) // 2
    cell_h = (h - gutter) // 2
    canvas = Image.new("RGB", (w, h), bg_color)
    f_badge = load_font(18, bold=True)
    for k, src in enumerate(frames):
        cell = src.resize((cell_w, cell_h), Image.Resampling.LANCZOS)
        if stopped_flags[k] and dim_amount > 0.01:
            arr = np.asarray(cell, dtype=np.float32)
            gray = arr[:, :, 0:1] * 0.299 + arr[:, :, 1:2] * 0.587 + arr[:, :, 2:3] * 0.114
            desat = arr * (1.0 - 0.52 * dim_amount) + gray * (0.52 * dim_amount)
            cell = Image.fromarray(np.clip(desat * (1.0 - 0.22 * dim_amount), 0, 255).astype(np.uint8))
            tw = math.ceil(f_badge.getlength(stopped_label))
            pw, ph = tw + 24, 30
            pill = Image.new("RGBA", (pw, ph), (26, 24, 36, round(170 * dim_amount)))
            pd = ImageDraw.Draw(pill)
            pd.rounded_rectangle((0, 0, pw - 1, ph - 1), radius=6, fill=(26, 24, 36, round(175 * dim_amount)), outline=(255, 255, 255, 65))
            pd.text((pw // 2, ph // 2), stopped_label, font=f_badge, fill=(238, 236, 248, 240), anchor="mm")
            cell.paste(pill, (cell_w - pw - 16, cell_h - ph - 14), pill)
        x = 0 if k % 2 == 0 else cell_w + gutter
        y = 0 if k < 2 else cell_h + gutter
        canvas.paste(cell, (x, y))
    return canvas


def draw_impulse_arrow(
    im: Image.Image,
    origin: tuple[int, int],
    target: tuple[int, int],
    label: str = "125 N",
    fade: float = 1.0,
    color_rgb: tuple[int, int, int] = (117, 64, 232),
) -> None:
    """Draw a clean haloed force-impulse arrow with a crisp value badge."""
    if fade <= 0.01:
        return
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

    f = load_font(22, bold=True)
    tw = math.ceil(f.getlength(label))
    bx, by = int(x0 + 22), int(y0 - 20)
    d.rounded_rectangle(
        (bx, by, bx + tw + 22, by + 34),
        radius=7,
        fill=(252, 251, 255, round(225 * fade)),
        outline=(*color_rgb, round(160 * fade)),
        width=2,
    )
    d.text((bx + 11, by + 17), label, font=f, fill=(38, 22, 74, round(250 * fade)), anchor="lm")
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
    card = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    d = ImageDraw.Draw(card)
    d.rounded_rectangle(
        (0, 0, cw - 1, ch - 1),
        radius=11,
        fill=(12, 11, 20, round(182 * fade)),
        outline=(255, 255, 255, round(44 * fade)),
        width=1,
    )
    t_min, t_max = t_range
    f_val = load_font(16, bold=True)
    cursor_x = 14
    for name, vals, rgb in series:
        v_now = float(np.interp(t_now, times, vals))
        d.ellipse((cursor_x, 14, cursor_x + 8, 22), fill=(*rgb, round(245 * fade)))
        txt = f"{name} {v_now:.2f} {unit}"
        d.text((cursor_x + 14, 18), txt, font=f_val, fill=(*rgb, round(248 * fade)), anchor="lm")
        cursor_x += int(f_val.getlength(txt)) + 30

    px0, py0, px1, py1 = 16, 38, cw - 16, ch - 18
    pw, ph = px1 - px0, py1 - py0
    d.line((px0, py1, px1, py1), fill=(255, 255, 255, round(45 * fade)), width=1)
    if event_t is not None and t_min <= event_t <= t_max:
        ex = px0 + (event_t - t_min) / (t_max - t_min) * pw
        for yy in range(py0, py1, 7):
            d.line((ex, yy, ex, min(py1, yy + 3)), fill=(255, 255, 255, round(85 * fade)), width=1)
        d.text((ex, ch - 9), event_label, font=load_font(12, bold=False), fill=(195, 192, 210, round(190 * fade)), anchor="mm")

    mask = (times >= t_min) & (times <= min(t_now, t_max))
    ts = times[mask]
    for _, vals, rgb in series:
        vs = vals[mask]
        if len(ts) >= 2:
            pts = [
                (px0 + (float(tt) - t_min) / (t_max - t_min) * pw, py1 - min(y_max, max(0.0, float(vv))) / y_max * ph)
                for tt, vv in zip(ts, vs)
            ]
            d.line(pts, fill=(*rgb, round(242 * fade)), width=3)
            hx, hy = pts[-1]
            d.ellipse((hx - 4, hy - 4, hx + 4, hy + 4), fill=(255, 255, 255, round(250 * fade)))

    im.paste(card, (x0, y0), card)


def optical_title_card(
    title: str,
    subtitle: str,
    t: float,
    size: tuple[int, int] = (1920, 1080),
    src: Image.Image | None = None,
) -> Image.Image:
    """Render an atmospheric dark-purple optical end title card with blur-to-sharp reveal."""
    w, h = size
    y, x = np.mgrid[-h // 2 : h - h // 2, -w // 2 : w - w // 2].astype(np.float32)
    wash = np.exp(-((x + w * 0.09 + 0.35 * y) / (w * 0.30)) ** 2 - ((y - h * 0.04) / (h * 0.30)) ** 2)
    rim = np.exp(-((x - w * 0.11 + 0.35 * y) / (w * 0.36)) ** 2 - ((y + h * 0.12) / (h * 0.36)) ** 2)
    bg_arr = np.stack([5 + 9 * wash + 4 * rim, 5 + 4 * wash + 3 * rim, 10 + 18 * wash + 12 * rim], axis=-1)
    bg = Image.fromarray(np.clip(bg_arr, 0, 255).astype(np.uint8), mode="RGB")

    if src is not None:
        base = Image.blend(src.resize(size), bg, ramp(0.0, 0.55, t))
    else:
        base = bg

    f_title = load_font(int(h * 0.11), bold=False, serif=True)
    f_sub = load_font(int(h * 0.032), bold=False)

    # Smooth optical reveal + slight vertical settle
    vis_t = ramp(0.10, 0.85, t)
    if vis_t > 0.01:
        tw = math.ceil(f_title.getlength(title)) + 80
        th = int(h * 0.22)
        tm = Image.new("L", (tw, th), 0)
        ImageDraw.Draw(tm).text((tw // 2, th // 2), title, font=f_title, fill=255, anchor="mm")
        blur = 7.0 * (1.0 - vis_t)
        if blur > 0.2:
            tm = tm.filter(ImageFilter.GaussianBlur(blur))
        tm = tm.point(lambda p: round(p * vis_t))
        base.paste((248, 247, 255), (w // 2 - tw // 2, int(h * 0.44 - th // 2 + (1.0 - vis_t) * 12)), tm)

    vis_s = ramp(0.55, 1.15, t)
    if vis_s > 0.01 and subtitle:
        sw = math.ceil(f_sub.getlength(subtitle)) + 60
        sh = int(h * 0.08)
        sm = Image.new("L", (sw, sh), 0)
        ImageDraw.Draw(sm).text((sw // 2, sh // 2), subtitle, font=f_sub, fill=255, anchor="mm")
        sm = sm.point(lambda p: round(p * vis_s))
        base.paste((192, 165, 255), (w // 2 - sw // 2, int(h * 0.60 - sh // 2 + (1.0 - vis_s) * 8)), sm)

    return base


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
        self.output_path = Path(output_path)
        self.output_path.parent.mkdir(parents=True, exist_ok=True)
        self.size = size
        ff = imageio_ffmpeg.get_ffmpeg_exe()
        cmd = [
            ff, "-v", "error", "-nostdin", "-y",
            "-f", "rawvideo", "-framerate", str(fps),
            "-s", f"{size[0]}x{size[1]}", "-pix_fmt", "rgb24", "-i", "pipe:0",
        ]
        if audio_path is not None:
            cmd += ["-i", str(audio_path), "-map", "0:v:0", "-map", "1:a:0", "-c:a", "aac", "-b:a", "192k", "-ar", "48000"]
        else:
            cmd += ["-an"]
        cmd += [
            "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709",
            "-c:v", "libx264", "-profile:v", "high", "-level:v", "4.2",
            "-crf", str(crf), "-preset", preset,
            "-x264-params", "colorprim=bt709:transfer=bt709:colormatrix=bt709",
            "-movflags", "+faststart",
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
