# 毕业季相册视频 (video_project_v3)

一个由 Python 脚本逐帧渲染、用 ffmpeg 合成的毕业季相册视频，分三段：

| 段 | 目录 | 内容 | 时长 | 输出 |
|----|------|------|------|------|
| 开头 | `pre/` | 照片绕顶边「透视翻页」依次落下，最后定格封面 `main.png` 并加速放大、分块模糊淡出 | ~10s | `pre/opening_main.mp4` |
| 主体 | `main/` | 踩拍相册：拍立得卡片在伪 3D 空间中散布，相机踩节拍在主图间运镜，段间多种转场 | 全曲(~260s) | `main/output_1080p.mp4` |
| 结尾 | `结尾/` | 大量小图向 `last.png` 的文字笔画汇聚收束 | ~7s | `结尾/convergence.mp4` |

全部 1920×1080 / 30fps。

## 环境依赖

- Python 3.10+，包：`numpy scipy pillow pyyaml opencv-python`
  ```bash
  pip install numpy scipy pillow pyyaml opencv-python
  ```
- `ffmpeg` / `ffprobe` 在 PATH 中。

## 仓库自带 / 需自备的输入

仓库内已包含：
- 节拍文件：`beats.json`（主体用，含 `beats` 时间戳与 `duration`）
- 背景音乐：`傲娇的少年.m4a`（主体配乐）

需自备（已在 .gitignore 中排除）：
- 照片素材：各段的 `src/`、`main/pool/`（隐私原因不入库，clone 后放入自己的照片，命名 `1.jpg, 2.jpg, ...`）
- 开头音轨来源：`pre/pre.mp4`（仅取其音轨；体积/版权原因不入库）

## 各段用法

### 开头 (`pre/`)
照片放入 `pre/src/`，命名为 `1.jpg, 2.jpg, ...`（按数字顺序翻页）；封面为 `pre/main.png`。
```bash
cd pre
python opening_main.py        # 渲染(自动清缓存) + 合入 pre.mp4 音轨 → opening_main.mp4
```
参数见 `pre/config.yaml`（分辨率、`flip_count` 张数、`flip_phase/zoom_phase/exit_phase` 三段时长等）。

### 主体 (`main/`)
主图（hero）放 `main/src/`，背景图放 `main/pool/`。节拍来自 `beats.json`。
```bash
cd main
# 多进程并行渲染(推荐, 按 chunk 区块分配, 每个场景只构建一次)
python album_full.py mp           # 用全部 CPU 核心
python album_full.py mp 8         # 或指定进程数

# 也可单进程 / 渲指定帧区间(预览)
python album_full.py 0 782        # 只渲前几个 chunk

# 编码 + 配乐
ffmpeg -y -framerate 30 -i full1080/f%05d.jpg -i ../傲娇的少年.m4a \
  -map 0:v -map 1:a -c:v libx264 -pix_fmt yuv420p -crf 18 -c:a aac -shortest output_1080p.mp4
```
常用环境变量：
- `ALBUM_H=720`：输出分辨率高度（默认 1080；720→1280×720，更快）
- `OUT_DIR=full1080`：帧输出目录（默认 `full360`）
- `ALBUM_RESUME=1`：跳过已存在的帧（断点续跑）
- `HERO_DIR` / `POOL_DIR`：覆盖 hero / 背景源目录

渲染速度可调项（`album_full.py` 顶部）：`BG_COUNT`（每段背景数）、`BG_SPREAD`（背景散布范围）等。

### 结尾 (`结尾/`)
封面 `last.png`、文字笔画蒙版 `mask.png`，汇聚的小图放 `结尾/src/`。
```bash
cd 结尾
python make_convergence.py        # → convergence.mp4 (1920×1080, 静音)
```
分辨率可用 `CONV_W` / `CONV_H` 覆盖（默认 1920×1080）。

## 拼接成完整成片

三段都渲好后（结尾无音轨，需补静音）：
```bash
# 结尾时长(秒), 按 convergence.mp4 实际填
ffmpeg -y -i pre/opening_main.mp4 -i main/output_1080p.mp4 -i 结尾/convergence.mp4 \
  -f lavfi -t 7 -i anullsrc=channel_layout=stereo:sample_rate=44100 \
  -filter_complex "[0:v]scale=1920:1080,setsar=1,fps=30[v0];[1:v]scale=1920:1080,setsar=1,fps=30[v1];[2:v]scale=1920:1080,setsar=1,fps=30[v2];[0:a]aresample=44100[a0];[1:a]aresample=44100[a1];[3:a]aresample=44100[a2];[v0][a0][v1][a1][v2][a2]concat=n=3:v=1:a=1[v][a]" \
  -map "[v]" -map "[a]" -c:v libx264 -pix_fmt yuv420p -crf 18 -c:a aac final.mp4
```
> 如需整片统一一首背景乐，可去掉各段音轨、最后单独 `-i 音乐 -shortest` 合一条。

## 目录说明

- `pre/opening_main.py`、`main/album_full.py`、`结尾/make_convergence.py`：三段核心脚本。
- `main/_render_*.py`：渲染/预览辅助脚本。
- 其余 `*.py`（如 `main/album_poc.py`、`camera_move.py`、`flip_demo.py` 等）为早期实验，可忽略。
- `full*/`、`output*/`、`*.mp4`、`src/`、`pool/`、缓存等均已在 `.gitignore` 中排除。
