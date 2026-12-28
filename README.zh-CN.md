# sim-cinema-kit

[English](README.md) · [真实仿真实验](examples/real_contact/) · [自动校验](https://github.com/Krist21a/sim-cinema-kit/actions/workflows/checks.yml) · [制作案例](https://krist21a.github.io/reel.html)

**把仿真记录做成可以逐帧核对的影片。** 从 MuJoCo 记录指定刚体的位姿和接触力，建立积分步与画面的映射，调用 Blender Cycles 渲染，再输出带碰撞拟音和事件时间表的交互式放映页。也可以直接用核心包处理已有渲染图。

![两个摆球分别撞击固定挡块，底部记录两路独立接触力。](assets/twin-impact.gif)

*Twin impact* 双摆碰撞实验只用一个小型 MJCF 文件和脚本生成的摄影棚。上图是无声预览，实际 MP4 有四次带左右声像的合成撞击声。无需账号、外部数据集或独立显卡。

## 先试核心包

在仓库根目录、Python 3.10 以上的虚拟环境中运行。核心依赖为 NumPy、SciPy、Pillow 和 imageio-ffmpeg。常见平台的 imageio-ffmpeg 包含 FFmpeg，也可用 `IMAGEIO_FFMPEG_EXE` 指向支持 libx264 和 AAC 的 FFmpeg。

```sh
python -m pip install -e .
python examples/minimal_demo.py
```

打开 `examples/out/storyboard.html`，并让同目录的 `demo.mp4` 保持原位。脚本还输出 WAV 和拟音 CSV。这个 4 秒、96 帧的快速测试使用**合成数据**。四次上升沿触发四声点击，另有一次手动安排的释放声。此处不运行物理引擎。

## 选择风格和署名

两个示例默认**不署名**。在终端跟随提示选择，或直接填写参数。

```sh
python examples/minimal_demo.py --interactive
python examples/minimal_demo.py --style paper --credit "示例实验室"
python examples/minimal_demo.py --config examples/style.json --no-credit
```

| 预设 | 底色 | 强调色 |
|---|---|---|
| `graphite`（默认） | 石墨灰 | 琥珀 |
| `paper` | 暖白 | 赭黄 |
| `marine` | 深海蓝 | 薄荷绿 |

**AI 和自动化脚本**可以先读取预设，再以 JSON 检查最终参数。只使用用户提供的署名，不从电脑或 Git 账号推断。默认不弹出交互提示。

```sh
sim-cinema styles
sim-cinema resolve --config examples/style.json --style marine --credit "示例实验室"
python examples/real_contact/run.py --config examples/style.json --credit "示例实验室"
```

[配置文件](examples/style.json)可填写 `preset`、`credit`、`font`，以及六个 `#RRGGBB` 颜色字段 `background`、`panel`、`text`、`muted`、`accent`、`line`。命令行参数覆盖同名字段。预设提供底色方案，单独指定的色值优先。`--no-credit` 可以清空配置中的名字。中文字体可用 `--font` 或 `SIM_CINEMA_FONT` 指定。JSON 中的字体相对路径从配置文件所在目录计算。

风格作用于视频图文和放映页，保留原场景材质。示例中的署名同步写入角标、MP4 作者字段和网页。Python 调用可将设置限制在一次导出中。

```python
from sim_cinema import build_storyboard_html, draw_watermark, load_style, optical_title_card

with load_style({"preset": "marine", "credit": "示例实验室"}).use():
    frame = optical_title_card("碰撞", "试验台 01", 1.0)
    draw_watermark(frame)
    build_storyboard_html({"title": "碰撞", "video_src": "impact.mp4"}, "index.html")
```

## 跑通真实仿真

另行安装带 Cycles 和 NumPy 的 Blender。本机实测 Blender 4.5 LTS。将 `blender` 加入 PATH，设置 `BLENDER` 环境变量，或传入 `--blender "/path/to/blender"`。MuJoCo 为可选 Python 依赖。前两条命令即可运行完整实验。

```sh
python -m pip install -e ".[sim]"
python examples/real_contact/run.py
python examples/real_contact/run.py --verify-only
python examples/real_contact/run.py --post-only --style paper --credit "示例实验室"
```

最后一条命令复用已有 PNG，替换后期文件。需要保留不同实验时，为每次运行指定独立的 `--out DIR`。若使用了自选字体，单独校验时也请传入相同字体。`--quick` 用于自动测试，保持 84 帧，降低到 480×270 和单采样。默认画面为 960×540，开启降噪，CPU 渲染可能需要几分钟。

[两个摆球](examples/real_contact/impact.xml)分别撞击固定挡块的两侧。MuJoCo 以 0.5 ms 步长积分 2,200 步。1.1 秒仿真以慢动作映射为 3.5 秒、24 fps 的影片。以接触力越过 1 N 的时刻确定关键帧。第一对碰撞在仿真中相隔 37 ms，放映时相隔 125 ms。两个通道各自保留事件。画面下方显示瞬时法向力，分镜说明给出局部峰值。

| `examples/real_contact/out/` 内的文件 | 核对内容 |
|---|---|
| `storyboard.html`、`impact.mp4`、`storyboard.json` | 播放影片、跳到各次碰撞。同目录保留 CSV 即可查看来源。 |
| `trace.npz`、`frames.csv` | 每个积分步的位姿、法向力和逐帧映射 |
| `scene.blend`、`frames/`、`evaluated.npz` | 可编辑场景、Cycles 图像、从重开场景读回的世界位姿 |
| `impact.wav`、`cues.csv` | 48 kHz 立体声拟音和事件时刻 |
| `verification.json` | 重算结果、帧中心位姿误差、视频解码检查和拟音偏差 |

## 接入自己的工程

1. 用 [record](sim_cinema/mujoco_io.py) 调用 `record(model, data, steps, bodies, contacts)`。每路接触对应两个具名 geom，可用回调在每一步更新控制量。记录器会推进传入的 data。已有日志可直接构造 [Trace](sim_cinema/timeline.py)，使用等间隔时间步、米制世界坐标、**wxyz** 单位四元数和以牛顿为单位的非负法向力。
2. 用 `Timeline.from_keys(fps, [(0, 0), (23, 500), (47, 2000)])` 编排变速镜头。成片帧从 0 开始，每帧取整数积分步。`movie_time(step)` 在相邻帧之间换算事件时间，保持帧只触发一次。`write_frames` 可为分屏与叠化分别记录各层来源。纯字卡没有物理采样。
3. 给 [render_cycles](sim_cinema/blender_bridge.py) 传入可信的布景脚本或独立 .blend 文件。每个跟踪刚体需要一个同名根对象，无父级、约束、已有动画和刚体动力学。可视模型挂在根对象下。使用 Z 轴向上，按需设置 `units_per_metre`。Blender 第 1 帧对应影片第 0 帧。脚本保存并重新打开场景后读取实际位姿。只查转录可用 `render=False`。
4. `contact_edges` 保留所有阈值上升沿。`detect_contact_events` 转换到放映时间，默认**逐通道**应用 140 ms 间隔。`cooldown="global"` 共享间隔，`min_gap_s=0` 保留每次触发。传入 Hz 采样率即可按时间窗计算峰值。`hush()` 只压低已经加入音乐总线的内容。两个示例均无配乐。
5. 参照[完整示例](examples/real_contact/run.py)合成并校验成片。网页接受相对媒体路径和 HTTP(S) 链接。只运行可信的 Blender 脚本。生成的场景和媒体不会打入 Python 包。

## 校验依据与范围

```sh
python -m unittest discover -s tests -v
```

真实示例会重跑仿真，核对帧表、已保存场景的位姿、事件通道、WAV、逐帧解码缩略图、总帧数以及 AAC 对时。位置容差 1 µm，方向容差 10 µrad，48 kHz 音频容差 48 个采样。检查范围为帧中心和导出时序，不能据此推断物理模型精度、接触安全或子帧运动。不同平台渲染像素可能有差异。

项目源于 Krist21a 的[《接触之后》](https://krist21a.github.io/reel.html)。[THREADLOCK G 场景报告](https://github.com/Krist21a/THREADLOCK/blob/088bee485a157f5232fd97b00e68e9e28ca5ca1b/threadlock/cinema/checks/scene.json)记录了 49,152 次刚体帧中心比对，最大位置偏差约 0.00003584 mm。该结果仅适用于[原镜头](https://github.com/Krist21a/THREADLOCK/tree/088bee485a157f5232fd97b00e68e9e28ca5ca1b/threadlock/cinema)。新实验独立生成报告。

代码和仓库内的原创示例采用 [MIT 协议](LICENSE)。预览来自双摆实验。外链影片、第三方素材、字体和工具各自遵循原有条款。使用工具包无需个人品牌素材、原片或配乐。
