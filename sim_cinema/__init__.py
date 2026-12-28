"""sim-cinema-kit: Deterministic simulation showreels, data-driven foley, and interactive storyboards."""

from .blender_bridge import render_cycles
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
from .foley import AudioMixer, contact_edges, detect_contact_events
from .mujoco_io import record
from .storyboard import build_storyboard_html
from .style import Style, current_style, load_style
from .timeline import Timeline, Trace, write_frames

__all__ = [
    "Style",
    "current_style",
    "load_style",
    "AudioMixer",
    "Timeline",
    "Trace",
    "record",
    "render_cycles",
    "write_frames",
    "contact_edges",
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
__version__ = "0.2.0"
