# sim-cinema-kit

**把物理仿真变成有电影感的展示片：确定性帧表合成 + 数据驱动拟音 + 响应式分镜放映页。**

[English README](./README.md) · [实战成片：《接触之后 / After Contact》90s](https://krist21a.github.io/reel.html)

<p align="center">
  <a href="https://krist21a.github.io/reel.html">
    <img src="./assets/after_contact_preview.gif" alt="接触之后 机器人仿真短片预览" width="760" />
  </a>
</p>

本工具包抽离自机器人仿真短片[《接触之后》](https://krist21a.github.io/reel.html)的幕后管线，用于串联 `argos-quadruped`、`scrub-hands` 与 `THREADLOCK` 三个开源 MuJoCo 研究项目。

## 四段式管线

1. **`sim_cinema.compositor`**：基于 Pillow + FFmpeg 的 H.264 Web 级合成器（软渐变遮罩、极简标签、四路反事实分屏自动降饱和、外力脉冲箭头、实时遥测微曲线、光学淡入片尾字卡）。
2. **`sim_cinema.foley`**：基于 NumPy / SciPy 的接触力触发拟音引擎（力信号上升沿检测、早期立体声反射、关键动作前 `hush()` 短暂留白气口、软限幅导出 48 kHz WAV）。
3. **`sim_cinema.storyboard`**：从 JSON 清单自动生成响应式暗色 HTML5 分镜放映厅（章节跳转、逐镜说明、源码/原片外链）。
4. **`examples/minimal_demo.py`**：零外部数据的可运行最小示例，几秒内产出成片、拟音轨道与交互放映页。

## 快速开始

```bash
pip install -e .
python examples/minimal_demo.py
```

运行后在 `examples/out/` 生成 `demo.mp4`、`demo_mix.wav`、`demo_cues.csv` 与 `storyboard.html`。

## 协议

MIT © 2026 [Krist21a](https://github.com/Krist21a)
