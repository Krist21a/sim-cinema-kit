"""One validated, opt-in identity for the CLI, Python and storyboard."""

from __future__ import annotations

import argparse
import json
import re
import sys
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import asdict, dataclass
from pathlib import Path

PRESETS = {
    "graphite": ("#202526", "#2c3233", "#f9f7ef", "#c3c6c2", "#ffb653", "#495151"),
    "paper": ("#f6f4ec", "#fffef8", "#202924", "#46554e", "#996008", "#d5d6ca"),
    "marine": ("#082a35", "#103945", "#eefbf8", "#b2d3d7", "#59e1c5", "#2a5862"),
}
COLORS = ("background", "panel", "text", "muted", "accent", "line")


@dataclass(frozen=True)
class Style:
    preset: str
    background: str
    panel: str
    text: str
    muted: str
    accent: str
    line: str
    credit: str = ""
    font: str | None = None

    def __post_init__(self):
        if self.preset not in PRESETS:
            raise ValueError("Unknown preset. Choose " + ", ".join(PRESETS))
        for key in COLORS:
            value = getattr(self, key)
            if not isinstance(value, str) or not re.fullmatch("#[0-9a-fA-F]{6}", value):
                raise ValueError(f"{key} must be a #RRGGBB color")
        if (
            not isinstance(self.credit, str)
            or len(self.credit) > 80
            or any(ord(c) < 32 for c in self.credit)
        ):
            raise ValueError("Credit must be one line of at most 80 characters")
        if self.font is not None and not Path(self.font).is_file():
            raise ValueError("Font file not found")

    @property
    def light(self):
        rgb = [int(self.background[k : k + 2], 16) for k in (1, 3, 5)]
        return sum(c * w for c, w in zip(rgb, (0.299, 0.587, 0.114))) > 150

    @contextmanager
    def use(self):
        """Apply settings to this context only. Restore even on exceptions."""
        token = _current.set(self)
        try:
            yield self
        finally:
            _current.reset(token)


def load_style(config=None, *, preset=None, credit=None, font=None):
    """Read a JSON path or dict. CLI overrides > config > unsigned defaults."""
    if config is None:
        data = {}
    elif isinstance(config, dict):
        data = config.copy()
    else:
        path = Path(config)
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        if isinstance(data, dict) and data.get("font"):
            data["font"] = str((path.parent / data["font"]).resolve())
    if not isinstance(data, dict):
        raise ValueError("Expected a JSON object")
    extras = set(data) - set(COLORS) - {"preset", "credit", "font"}
    if extras:
        raise ValueError(f"Unknown style fields: {sorted(extras)}")
    configured = data.pop("preset", "graphite")
    name = configured if preset is None else preset
    if not isinstance(name, str) or name not in PRESETS:
        raise ValueError("Unknown preset. Choose " + ", ".join(PRESETS))
    if credit is not None:
        data["credit"] = credit
    if font is not None:
        data["font"] = str(font)
    return Style(name, **{**dict(zip(COLORS, PRESETS[name])), **data})


_current = ContextVar("sim_cinema_style", default=load_style())


def current_style():
    return _current.get()


def style_args(parser):
    parser.add_argument(
        "--interactive", action="store_true", help="Ask for palette and optional credit"
    )
    parser.add_argument("--style", choices=sorted(PRESETS), help="Palette for graphics and web")
    parser.add_argument("--config", type=Path, help="JSON style settings")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--credit", help="Optional plain-text display name")
    group.add_argument("--no-credit", action="store_true", help="Ignore any configured name")
    parser.add_argument("--font", type=Path, help="Local TrueType/OpenType face for video graphics")


def resolve_args(args):
    preset = args.style
    credit = "" if args.no_credit else args.credit
    if args.interactive:
        default = load_style(args.config, preset=preset, credit=credit, font=args.font)
        if preset is None:
            print("1 graphite  /  2 paper  /  3 marine", file=sys.stderr)
            print(f"Style [{default.preset}]: ", end="", file=sys.stderr, flush=True)
            choice = input().strip().lower()
            preset = {"1": "graphite", "2": "paper", "3": "marine"}.get(
                choice, choice or default.preset
            )
        if credit is None:
            print("Credit (leave blank for none): ", end="", file=sys.stderr, flush=True)
            credit = input().strip()
    return load_style(args.config, preset=preset, credit=credit, font=args.font)


def main():
    parser = argparse.ArgumentParser(
        description="Inspect presets or validate a configuration without rendering."
    )
    parser.add_argument("command", choices=("styles", "resolve"))
    style_args(parser)
    args = parser.parse_args()
    try:
        result = (
            [asdict(load_style(preset=n)) for n in PRESETS]
            if args.command == "styles"
            else asdict(resolve_args(args))
        )
    except (ValueError, OSError, TypeError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, ensure_ascii=True))


if __name__ == "__main__":
    main()
