# sim-cinema-kit

[![Pipeline checks](https://github.com/Krist21a/sim-cinema-kit/actions/workflows/checks.yml/badge.svg)](https://github.com/Krist21a/sim-cinema-kit/actions/workflows/checks.yml)
![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-blue?style=flat-square)
[![License: MIT](https://img.shields.io/badge/License-MIT-green?style=flat-square)](LICENSE)

[English](README.md) · [真实仿真实验](examples/real_contact/) · [自动校验](https://github.com/Krist21a/sim-cinema-kit/actions/workflows/checks.yml) · [制作案例](https://krist21a.github.io/reel.html)

**把仿真记录做成可以逐帧核对的影片。** 从 MuJoCo 记录指定刚体的位姿和接触力，建立积分步与画面的映射，调用 Blender Cycles 渲染，再输出带碰撞拟音和事件时间表的交互式放映页。也可以直接用核心包处理已有渲染图。

![两个摆球分别撞击固定挡块，底部记录两路独立接触力。](assets/twin-impact.gif)

*Twin impact* 双摆碰撞实验只用一个小型 MJCF 文件和脚本生成的摄影棚。上图是无声预览，实际 MP4 有四次带左右声像的合成撞击声。无需账号、外部数据集或独立显卡。

## 核验保证（Fail-closed）

每次运行完整管线都会对实际产出做端到端复核，而不盲信渲染脚本：

| 环节 | [`verify.py`](sim_cinema/verify.py) 强制校验项 |
|---|---|
| **帧映射表** | 每一输出帧及图层均绑定到精确的整数物理步，时钟误差 `< 1e-9 s` |
| **Blender Cycles 位姿** | 重新打开保存后的 `.blend` 回读评估变换，与 MuJoCo 误差 **`≤ 1 µm`**（位置）、**`≤ 10 µrad`**（姿态，四元数双覆盖安全弦角） |
| **MP4 解码与 AAC 对时** | 逐帧解码校验总帧数与缩略图一致性，立体声 AAC 拟音偏移 **`≤ 48 samples`**（48 kHz 下 `1 ms`） |
| **无头 CI 全链路** | Ubuntu 与 Windows 核心包测试，以及 Ubuntu 上完整的 **MuJoCo → CPU Cycles → 解码 → `--verify-only`** |

> 检查范围为帧中心和导出时序，不能据此推断物理模型精度、接触安全或子帧运动。不同平台渲染像素可能有差异。

## 快速开始

在仓库根目录、Python 3.10 以上的虚拟环境中运行。核心依赖为 NumPy、SciPy、Pillow 和 `imageio-ffmpeg`（如需指定支持 libx264 和 AAC 的 FFmpeg，请设置 `IMAGEIO_FFMPEG_EXE`）。

### A. 完整管线：MuJoCo → Cycles → 自动审计

另行安装带 Cycles 和 NumPy 的独立 Blender（本机实测 Blender 4.5 LTS）。将 `blender` 加入 `PATH`，设置 `BLENDER` 环境变量，或传入 `--blender "/path/to/blender"`。

```sh
python -m pip install -e ".[sim]"
python examples/real_contact/run.py
python examples/real_contact/run.py --verify-only
python examples/real_contact/run.py --post-only --style paper --credit "示例实验室"
```

- `--post-only` 复用已有 PNG，仅替换后期文件。需要保留多次独立实验时请指定不同 `--out DIR`（使用自选字体时，单独校验也请传入相同 `--font`）。
- `--quick` 用于自动测试，保持 84 帧，降为 480×270 / 单采样；默认 960×540 开启降噪，CPU 渲染可能需要几分钟。

[`impact.xml`](examples/real_contact/impact.xml) 中两个摆球分别撞击固定挡块的两侧，MuJoCo 以 0.5 ms 步长积分 2,200 步。1.1 秒仿真按 1 N 阈值穿越锚定慢动作映射为 3.5 秒、24 fps 影片：第一对碰撞在仿真中相隔 **37 ms**，放映时相隔 **125 ms**，两个通道各自保留独立事件。

| `examples/real_contact/out/` 内的文件 | 核对内容 |
|---|---|
| `storyboard.html`、`impact.mp4`、`storyboard.json` | 播放影片、跳到各次碰撞（同目录保留 CSV 即可查看来源） |
| `trace.npz`、`frames.csv` | 每个积分步的位姿、法向力和逐帧映射 |
| `scene.blend`、`frames/`、`evaluated.npz` | 可编辑场景、Cycles 图像及重开场景读回的世界位姿 |
| `impact.wav`、`cues.csv` | 48 kHz 立体声拟音和事件时刻 |
| `verification.json` | 重算结果、帧中心位姿误差、视频解码检查和 AAC 对时偏差 |

### B. 仅试核心包（5 秒烟雾测试，无需 Blender 或 MuJoCo）

```sh
python -m pip install -e .
python examples/minimal_demo.py
```

打开 `examples/out/storyboard.html`（同目录保留 `demo.mp4`），同时输出 WAV 和拟音 CSV。这个 4 秒、96 帧的示例使用**合成数据**：四次上升沿触发四声点击，另加一次手动释放声，不运行物理引擎。

## 接入自己的工程

整体编排可参照 [`examples/real_contact/run.py`](examples/real_contact/run.py)：

### 1. 记录 MuJoCo 或封装已有日志

```python
from sim_cinema import record, Trace

trace = record(model, data, steps=2200, bodies=["left", "right"], contacts=pairs)
# 已有日志可直接构造 Trace：等间隔时间步、米制世界坐标、wxyz 单位四元数、非负牛顿法向力
```

每路接触对应两个具名 geom，可用回调在每一步更新控制量并推进传入的 `data`。详见 [`mujoco_io.py`](sim_cinema/mujoco_io.py) 与 [`timeline.py`](sim_cinema/timeline.py)。

### 2. 建立积分步与成片帧映射

```python
from sim_cinema import Timeline, write_frames

timeline = Timeline.from_keys(fps=24, keys=[(0, 0), (23, 500), (47, 2000)])
write_frames("frames.csv", trace, timeline)
```

成片帧从 0 开始，每帧取整数积分步。`movie_time(step)` 在相邻帧之间换算子帧事件时间，保持帧只触发一次，`write_frames` 可为分屏与叠化分别记录各层来源；纯字卡没有物理采样。

### 3. 在 Blender Cycles 中渲染并回读位姿

```python
from sim_cinema import render_cycles

render_cycles(trace, timeline, "out", stage="stage.py", size=(960, 540), samples=8, units_per_metre=1.0)
```

传入可信的布景脚本或独立 `.blend` 文件。每个跟踪刚体需对应一个同名根对象，无父级、约束、已有动画和刚体动力学，可视模型挂在其下。保持 Z 轴向上，按需设置 `units_per_metre`。Blender 第 1 帧对应影片第 0 帧；脚本保存并重开场景后导出评估位姿，仅核对转录可用 `render=False`。详见 [`blender_bridge.py`](sim_cinema/blender_bridge.py)。

### 4. 提取接触事件并混音

```python
from sim_cinema import detect_contact_events, AudioMixer

cues = detect_contact_events(trace.forces, timeline.movie_time, min_gap_s=0.14)  # 默认逐通道冷却
```

`contact_edges` 保留所有阈值上升沿；`detect_contact_events` 默认**逐通道**应用 140 ms 间隔（`cooldown="global"` 共享间隔，`min_gap_s=0` 保留全部穿越），传入 Hz 采样率即可按时间窗计算峰值。`hush()` 只压低已加入音乐总线的内容（仓库示例无配乐）。

### 5. 合成、发布与核验

使用 `VideoEncoder` 与 `build_storyboard_html`（支持相对媒体路径与 HTTP(S) 链接）生成成片与放映页，再用 `check_frames`、`check_poses`、`check_media` 完成核验。只运行可信的 Blender 脚本；生成的场景和媒体不会打入 Python 包。

## 风格、署名与 Agent CLI

两个示例默认**不署名**，不从电脑或 Git 账号推断任何名字；默认不弹出交互提示（仅 `--interactive` 时询问）。

| 预设 | 底色 | 强调色 |
|---|---|---|
| `graphite`（默认） | 石墨灰 | 琥珀 |
| `paper` | 暖白 | 赭黄 |
| `marine` | 深海蓝 | 薄荷绿 |

```sh
python examples/minimal_demo.py --interactive
python examples/real_contact/run.py --config examples/style.json --credit "示例实验室"
sim-cinema styles
sim-cinema resolve --config examples/style.json --style marine --credit "示例实验室"
```

<details>
<summary><b>JSON 配置字段与 Python 作用域调用</b></summary>

[配置文件](examples/style.json)支持 `preset`、`credit`、`font`，以及六个 `#RRGGBB` 字段 `background`、`panel`、`text`、`muted`、`accent`、`line`。命令行参数覆盖同名字段，单色字段覆盖预设，`--no-credit` 可清空已配置的署名。中文字体可用 `--font` 或 `SIM_CINEMA_FONT` 指定（JSON 中相对路径从配置文件目录解析）。风格仅作用于图文叠加层和网页，不改动原场景材质。

```python
from sim_cinema import build_storyboard_html, draw_watermark, load_style, optical_title_card

with load_style({"preset": "marine", "credit": "示例实验室"}).use():
    frame = optical_title_card("碰撞", "试验台 01", 1.0)
    draw_watermark(frame)
    build_storyboard_html({"title": "碰撞", "video_src": "impact.mp4"}, "index.html")
```

</details>

## 测试与来源

```sh
python -m unittest discover -s tests -v
```

项目源于 Krist21a 的[《接触之后》](https://krist21a.github.io/reel.html)。[THREADLOCK G 场景报告](https://github.com/Krist21a/THREADLOCK/blob/088bee485a157f5232fd97b00e68e9e28ca5ca1b/threadlock/cinema/checks/scene.json)记录了 49,152 次刚体帧中心比对，最大位置偏差约 `0.00003584 mm`（该结果仅适用于[原镜头](https://github.com/Krist21a/THREADLOCK/tree/088bee485a157f5232fd97b00e68e9e28ca5ca1b/threadlock/cinema)，每次新实验独立生成 `verification.json`）。

代码和仓库内的原创示例采用 [MIT 协议](LICENSE)。外链影片、第三方素材、字体和工具各自遵循原有条款。使用工具包无需个人品牌素材、原片或配乐。
