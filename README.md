# sim-cinema-kit

**Turn physics simulations into crisp showreels — with deterministic frame mapping, data-driven foley, and interactive HTML storyboards.**

[中文说明](./README.zh-CN.md) · [Live Example: *After Contact* (90s)](https://krist21a.github.io/reel.html)

<p align="center">
  <a href="https://krist21a.github.io/reel.html">
    <img src="./assets/after_contact_preview.gif" alt="After Contact robotics simulation showreel preview" width="760" />
  </a>
</p>

Built to power [*After Contact*](https://krist21a.github.io/reel.html), a 90-second robotics showreel uniting three open-source MuJoCo studies (`argos-quadruped`, `scrub-hands`, and `THREADLOCK`) with Blender Cycles rendering and force-triggered stereo audio.

## 4-Stage Pipeline

```
MuJoCo / Sim Logs (.npz / .csv)
   └──► Rendered Frames (Cycles / OpenGL, exact frame index)
           └──► Python Compositor (sim_cinema.compositor)
                   • Bottom-left scrims & minimalist typography
                   • 4-way counterfactual split with stopped-branch dimming
                   • Impulse arrows & real-data telemetry sparklines
                   • Optical end title cards
           └──► Data-Driven Foley (sim_cinema.foley)
                   • Rising-edge contact detector (force -> clicks/footsteps)
                   • Beat-anchored ducking (hush()) before key contacts
                   • Soft peak limiter & 48 kHz stereo WAV export
                   └──► Interactive HTML Storyboard (sim_cinema.storyboard)
                           • Chapter jumps, shot breakdown, source links
```

## Quickstart

```bash
pip install -e .
python examples/minimal_demo.py
```

Outputs a self-contained 4-second video, cue sheet CSV, stereo WAV, and interactive `storyboard.html` inside `examples/out/` with **zero external datasets required**.

## Design Principles

1. **No fake interpolation** — Every displayed frame maps to a recorded simulation state; speed changes are explicitly labeled.
2. **Audio follows physics** — Contact clicks and footsteps trigger directly from logged normal forces, keeping reels grounded and tactile.
3. **Honest scope** — Minimal captions keep room for clear simulation disclaimers and links to full reproducible experiments and failure logs.

## License

MIT © 2026 [Krist21a](https://github.com/Krist21a)
