"""Data-driven foley & beat-anchored audio mixer for simulation showreels."""
from __future__ import annotations

import csv
from pathlib import Path
from typing import Callable, Sequence

import numpy as np
from scipy.io.wavfile import write as wav_write
from scipy.ndimage import maximum_filter1d
from scipy.signal import butter, sosfilt, sosfiltfilt


def db_to_lin(db: float) -> float:
    return 10.0 ** (db / 20.0)


def fade_stereo(x: np.ndarray, sr: int, fade_in: float = 0.01, fade_out: float = 0.05) -> np.ndarray:
    out = x.copy()
    for arr, k in ((out, round(fade_in * sr)), (out[::-1], round(fade_out * sr))):
        if k > 0:
            k = min(k, len(arr))
            env = np.sin(np.linspace(0.0, np.pi / 2.0, k, dtype=np.float32)) ** 2
            arr[:k] *= env[:, None]
    return out


def detect_contact_events(
    forces: np.ndarray,
    time_map: Callable[[int], float],
    threshold: float = 12.0,
    min_gap_s: float = 0.14,
) -> list[tuple[float, float, int]]:
    """Detect rising-edge contact events from a (T, N_contacts) normal-force array.

    Returns sorted tuples of (movie_time_s, peak_force, contact_index).
    """
    if forces.ndim == 1:
        forces = forces[:, None]
    raw: list[tuple[float, float, int]] = []
    for ch in range(forces.shape[1]):
        data = forces[:, ch]
        edges = np.where((data[1:] > threshold) & (data[:-1] <= threshold))[0] + 1
        for idx in edges:
            prev_max = float(np.max(data[max(0, idx - 6) : idx])) if idx > 0 else 0.0
            if prev_max < threshold * 3.0:
                peak = float(np.max(data[idx : idx + 9]))
                raw.append((float(time_map(int(idx))), peak, ch))
    events: list[tuple[float, float, int]] = []
    last_t = -1e9
    for item in sorted(raw, key=lambda r: r[0]):
        if item[0] - last_t >= min_gap_s:
            events.append(item)
            last_t = item[0]
    return events


def synthesize_click(sr: int = 48000, freq: float = 1650.0, decay_ms: float = 18.0) -> np.ndarray:
    """Create a subtle clean mechanical latch click sample (used when no foley bank is supplied)."""
    n = round(sr * 0.09)
    t = np.arange(n, dtype=np.float32) / sr
    env = np.exp(-t / (decay_ms / 1000.0))
    tone = 0.65 * np.sin(2 * np.pi * freq * t) + 0.35 * np.sin(2 * np.pi * freq * 2.13 * t)
    noise = np.random.default_rng(7).normal(0, 0.25, n).astype(np.float32) * np.exp(-t / 0.004)
    mono = (tone * env + noise) * 0.55
    return np.stack([mono, mono], axis=1)


class AudioMixer:
    """Two-bus (music + room/foley) stereo mixer with hush ducking and soft limiting."""

    def __init__(self, duration_s: float, sr: int = 48000):
        self.duration_s = float(duration_s)
        self.sr = int(sr)
        self.n_samples = round(self.duration_s * self.sr)
        self.music = np.zeros((self.n_samples, 2), dtype=np.float32)
        self.room = np.zeros((self.n_samples, 2), dtype=np.float32)
        self.cues: list[tuple[float, str, float]] = []

    def _idx(self, t_s: float) -> int:
        return round(t_s * self.sr)

    def place(self, bus: np.ndarray, t_s: float, clip: np.ndarray, gain_db: float = 0.0, pan: float = 0.0) -> None:
        a = self._idx(t_s)
        b = min(a + len(clip), len(bus))
        i = max(0, a)
        if b <= i:
            return
        pan_vec = np.array([1.0 - max(0.0, pan), 1.0 + min(0.0, pan)], dtype=np.float32)
        bus[i:b] += clip[i - a : b - a] * db_to_lin(gain_db) * pan_vec

    def place_contact(self, t_s: float, clip: np.ndarray, gain_db: float = -4.0, pan: float = 0.0, tag: str = "contact") -> None:
        """Layer a mechanical contact click with subtle stereo early reflections."""
        for dt, loss, pos in ((0.0, 0.0, pan), (0.043, 16.0, -0.2 * pan), (0.118, 23.0, -0.5 * pan)):
            self.place(self.room, t_s + dt, clip, gain_db - loss, pos)
        self.cues.append((round(t_s, 6), tag, round(gain_db, 2)))

    def automate_music(self, knots: Sequence[tuple[float, float]]) -> None:
        """Smoothly shape the music bus gain via (time_s, gain_db) control knots."""
        z = np.array(knots, dtype=np.float64)
        env = np.interp(np.arange(self.n_samples) / self.sr, z[:, 0], z[:, 1])
        self.music *= (10.0 ** (env / 20.0)).astype(np.float32)[:, None]

    def hush(self, t_s: float, duck_db: float = -12.0, before: float = 0.16, hold: float = 0.04, release: float = 0.20) -> None:
        """Create a dramatic momentary 'breath' in the score right before a critical physical contact."""
        start = max(0, self._idx(t_s - before))
        end = min(self.n_samples, self._idx(t_s + hold + release))
        if end <= start:
            return
        t = np.arange(start, end) / self.sr
        env = np.interp(
            t,
            [t_s - before, t_s - 0.01, t_s + hold, t_s + hold + release],
            [1.0, db_to_lin(duck_db), db_to_lin(duck_db), 1.0],
        ).astype(np.float32)
        self.music[start:end] *= env[:, None]

    def render_wav(self, out_wav: str | Path, master_gain: float = 1.0, ceiling: float = 0.78, cue_csv: str | Path | None = None) -> Path:
        out_path = Path(out_wav)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        y = fade_stereo((self.music + self.room) * master_gain, self.sr, 0.012, 0.30)
        peak = maximum_filter1d(np.abs(y).max(axis=1), size=max(1, self._idx(0.016)))
        reduction = np.minimum(1.0, ceiling / np.maximum(0.008, peak))
        lim = sosfiltfilt(butter(1, 82, fs=self.sr, output="sos"), reduction)
        y = np.clip(y * lim[:, None], -0.98, 0.98)
        wav_write(out_path, self.sr, np.rint(y * 32767.0).astype(np.int16))
        if cue_csv is not None:
            with Path(cue_csv).open("w", newline="", encoding="utf8") as f:
                w = csv.writer(f)
                w.writerow(["time_s", "tag", "gain_db"])
                w.writerows(sorted(self.cues))
        return out_path
