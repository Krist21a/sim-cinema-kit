"""sim-cinema-kit: Deterministic simulation showreels, data-driven foley, and interactive storyboards."""

from .compositor import (
    VideoEncoder,
    draw_impulse_arrow,
    draw_label,
    draw_scrim,
    draw_sparkline,
    draw_watermark,
    ease_smoothstep,
    optical_title_card,
    ramp,
    split_quad,
)
from .foley import AudioMixer, detect_contact_events
from .storyboard import build_storyboard_html

__all__ = [
    "AudioMixer",
    "VideoEncoder",
    "build_storyboard_html",
    "detect_contact_events",
    "draw_impulse_arrow",
    "draw_label",
    "draw_scrim",
    "draw_sparkline",
    "draw_watermark",
    "ease_smoothstep",
    "optical_title_card",
    "ramp",
    "split_quad",
]
__version__ = "0.1.0"
