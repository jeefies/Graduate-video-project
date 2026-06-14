# -*- coding: utf-8 -*-
"""
复刻 pre.mp4 的开幕动效（v2：绕顶部 x 轴的透视旋转翻页）。

结构（总 10s，音频对齐 pre.mp4）：
  - 0.0 ~ 5.0s  翻页阶段：照片依次绕「顶部 x 轴」做透视旋转，从垂直于屏幕
                （仅顶部一条被压扁、带纵向运动模糊的边）旋转落下铺满画面，
                再被下一张盖住。起始间隔递减、翻页速度递增（节奏加速）。
                最后一张换成 main.png（直接翻入并定格）。
  - 5.0 ~ 8.5s  main.png 加速放大（速度递增）。
  - 8.5 ~ 10.0s 主图分块模糊并淡化为纯白背景。
不添加任何文字 / 标题。

用法：
  python opening_main.py            # 渲染（可断点续跑）+ 编码，一步到位
  python opening_main.py render     # 仅渲染缺失帧（带时间预算，可多次调用）
  python opening_main.py encode     # 帧齐后编码并合入音频
"""

import os
import sys
import glob
import math
import time
import random
import shutil
import tempfile
import subprocess
from pathlib import Path

import yaml
import numpy as np
from PIL import Image, ImageFilter, ImageFile
ImageFile.LOAD_TRUNCATED_IMAGES = True   # 容忍被截断/未拷完整的图片
from scipy.ndimage import gaussian_filter1d


# ----------------------------------------------------------------------------
# 基础工具
# ----------------------------------------------------------------------------
def load_config(path="config.yaml"):
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_photos(input_dir, exclude=None):
    """读取照片，按文件名去重（避免同名 .jpg/.png 同时出现），优先 jpg。"""
    exts = ("*.jpg", "*.jpeg", "*.png", "*.bmp", "*.webp")
    files = []
    for ext in exts:
        files.extend(glob.glob(os.path.join(input_dir, ext)))
        files.extend(glob.glob(os.path.join(input_dir, ext.upper())))

    seen = {}
    for p in sorted(files, key=lambda x: (int(os.path.splitext(os.path.basename(x))[0]),
                                          x.lower().endswith(".jpg"))):
        stem = os.path.splitext(os.path.basename(p))[0]
        if stem not in seen:
            seen[stem] = p
    files = list(seen.values())
    print(files)

    if exclude:
        ex = os.path.abspath(exclude)
        files = [p for p in files if os.path.abspath(p) != ex]
    if len(files) < 1:
        raise ValueError(f"在 {input_dir} 中未找到可用照片")
    return files


def resize_cover(img, w, h):
    """等比缩放后居中裁切，填满目标尺寸，返回 RGB ndarray。"""
    img = img.convert("RGB")
    src_w, src_h = img.size
    src_ratio = src_w / src_h
    dst_ratio = w / h
    if src_ratio > dst_ratio:
        new_h = h
        new_w = int(round(new_h * src_ratio))
    else:
        new_w = w
        new_h = int(round(new_w / src_ratio))
    img = img.resize((new_w, new_h), Image.LANCZOS)
    left = (new_w - w) // 2
    top = (new_h - h) // 2
    img = img.crop((left, top, left + w, top + h))
    return np.array(img)


def ease_out_cubic(p):
    return 1.0 - (1.0 - p) ** 3


def ease_in_cubic(p):
    return p ** 3


def ease_in_pow(p, k=1.6):
    return max(0.0, min(1.0, p)) ** k


# ----------------------------------------------------------------------------
# 透视旋转：把一张「填满画面」的照片绕顶部 x 轴旋转后投影到画布
# ----------------------------------------------------------------------------
def _find_perspective_coeffs(dst_pts, src_pts):
    """求 PIL PERSPECTIVE 系数：输出(dst)采样自输入(src)。"""
    matrix = []
    for (dx, dy), (sx, sy) in zip(dst_pts, src_pts):
        matrix.append([dx, dy, 1, 0, 0, 0, -sx * dx, -sx * dy])
        matrix.append([0, 0, 0, dx, dy, 1, -sy * dx, -sy * dy])
    A = np.array(matrix, dtype=np.float64)
    B = np.array(src_pts, dtype=np.float64).reshape(8)
    res = np.linalg.solve(A, B)
    return res.tolist()


def perspective_flip_rgba(photo_rgb, w, h, theta, depth=1.35, persp=0.55):
    """
    把 photo_rgb（已是 w x h）绕顶部 x 轴旋转角度 theta 后投影到 w x h RGBA 画布。
      theta = 90 度 -> 垂直于屏幕（边缘朝向相机，仅顶部一线）
      theta = 0  度 -> 完全平铺，铺满画面
    顶部边固定在画面顶端；底边随 theta 增大被推远、向上收缩并因透视而变窄。
    返回 RGBA ndarray（画面外 alpha=0）。
    """
    rad = math.radians(theta)
    cos_t, sin_t = math.cos(rad), math.sin(rad)

    d = depth * h
    f = d

    corners_local = [(-w / 2, 0.0), (w / 2, 0.0), (w / 2, h), (-w / 2, h)]
    dst = []
    for x, yp in corners_local:
        Yr = yp * cos_t
        Zr = -yp * sin_t * persp   # 负号：页面从前向后倒（底边由近及远）
        denom = d + Zr
        sx = w / 2 + f * x / denom
        sy = f * Yr / denom
        dst.append((sx, sy))

    src_corners = [(0, 0), (w, 0), (w, h), (0, h)]

    photo = Image.fromarray(photo_rgb).convert("RGBA")
    try:
        coeffs = _find_perspective_coeffs(dst, src_corners)
    except np.linalg.LinAlgError:
        return np.array(photo)

    out = photo.transform((w, h), Image.PERSPECTIVE, coeffs,
                          resample=Image.BILINEAR, fillcolor=(0, 0, 0, 0))
    return np.array(out)


def render_flip_photo(photo_rgb, bg_rgb, w, h, theta, ang_speed):
    """渲染单张照片在角度 theta 的一帧（叠在 bg_rgb 之上）。返回 RGB ndarray。"""
    fg = perspective_flip_rgba(photo_rgb, w, h, theta)

    rgb = fg[:, :, :3].astype(np.float32)
    alpha = fg[:, :, 3].astype(np.float32) / 255.0

    motion = (ang_speed / 6.0) + (theta / 90.0) * 2.2
    sigma_v = float(np.clip(motion, 0.0, 9.0))
    if sigma_v > 0.4:
        for c in range(3):
            rgb[:, :, c] = gaussian_filter1d(rgb[:, :, c], sigma=sigma_v, axis=0, mode="nearest")
        alpha = gaussian_filter1d(alpha, sigma=sigma_v, axis=0, mode="nearest")

    a_img = Image.fromarray((np.clip(alpha, 0, 1) * 255).astype(np.uint8))
    a_img = a_img.filter(ImageFilter.GaussianBlur(2.0))
    alpha = np.array(a_img).astype(np.float32) / 255.0
    alpha = alpha[:, :, None]

    rgb = np.clip(rgb, 0, 255)
    out = rgb * alpha + bg_rgb.astype(np.float32) * (1.0 - alpha)
    return np.clip(out, 0, 255).astype(np.uint8)


# ----------------------------------------------------------------------------
# 翻页节奏调度
# ----------------------------------------------------------------------------
def build_flip_schedule(n, flip_phase, fps, last_dur=0.55, overlap=0.55,
                        min_df=6, gap_curve=2.0, gap_min=2):
    """
    生成 n 张照片翻页时间表（最后一张为 main）。
    - 起始间隔「线性递减」：从较大间隔平滑减到 gap_min（节奏越来越密），且设下限避免多张同帧堆叠。
    - 每页翻页时长 ≈ 到下一页的间隔 ×(1+overlap)，使翻页首尾相接、连续不停顿。
    - main 紧接最后一张占位落定后平滑翻入，并在 flip_phase 末帧落定。
    返回 [(start_frame, dur_frames), ...]，长度 = n。
    """
    total = int(round(flip_phase * fps))
    if n <= 1:
        return [(0, total)]

    n_ph = n - 1                                   # 占位照片张数（不含 main）
    span = max(1, total - int(round(last_dur * fps)))   # 占位起始时刻分布区间 [0, span]

    if n_ph >= 3:
        m = n_ph - 1                               # 间隔个数
        # 前重曲线 + 间隔下限：早间隔大、后段收紧但不低于 gap_min；缩放后填满 span
        ws = [(1.0 - i / m) ** gap_curve for i in range(m)]
        tot = sum(ws) or 1.0
        free = max(0.0, span - gap_min * m)
        gaps = [gap_min + free * w / tot for w in ws]
        starts = [0.0]
        for g in gaps:
            starts.append(starts[-1] + g)
        starts = [int(round(v)) for v in starts]
    elif n_ph == 2:
        starts = [0, span]
    else:
        starts = [0]

    for i in range(1, len(starts)):                # 保证严格递增（最小间隔 1）
        if starts[i] <= starts[i - 1]:
            starts[i] = starts[i - 1] + 1

    sched = []
    for i in range(n_ph):
        g = (starts[i + 1] - starts[i]) if i < n_ph - 1 else max(1, span - starts[i])
        sched.append([starts[i], max(min_df, int(round(g * (1.0 + overlap))))])

    prev_end = sched[-1][0] + sched[-1][1]
    start_main = min(max(prev_end - 2, sched[-1][0] + 1), total - 1)
    sched.append([start_main, max(1, total - start_main)])
    return [(s, d) for s, d in sched]


def settled_index_at(sched, f):
    """返回到第 f 帧为止「最后一张翻完并铺底」的照片下标，无则 -1。"""
    res = -1
    for idx, (sf, df) in enumerate(sched):
        if sf + df <= f:
            res = idx
    return res


# ----------------------------------------------------------------------------
# 结尾：分块模糊淡出到纯色
# ----------------------------------------------------------------------------
def precompute_block_blur(main_rgb, w, h, grid=(6, 4), seed=2024):
    rows, cols = grid
    blur_levels = [0, 3, 6, 10, 15, 22, 30]
    stack = []
    for sigma in blur_levels:
        if sigma <= 0:
            stack.append(main_rgb.copy())
        else:
            b = np.zeros_like(main_rgb, dtype=np.float32)
            for c in range(3):
                b[:, :, c] = gaussian_filter1d(main_rgb[:, :, c].astype(np.float32),
                                               sigma=sigma, axis=1, mode="nearest")
                b[:, :, c] = gaussian_filter1d(b[:, :, c],
                                               sigma=sigma * 0.6, axis=0, mode="nearest")
            stack.append(np.clip(b, 0, 255).astype(np.uint8))

    random.seed(seed)
    cell_h, cell_w = h // rows, w // cols
    center_r, center_c = (rows - 1) / 2, (cols - 1) / 2
    blocks = []
    for r in range(rows):
        for c in range(cols):
            blocks.append({
                "r": r, "c": c,
                "delay": random.uniform(0.0, 0.35),
                "span": random.uniform(0.55, 0.90),
                "dx": (c - center_c) * cell_w * random.uniform(0.04, 0.10),
                "dy": (r - center_r) * cell_h * random.uniform(0.04, 0.10),
            })
    return stack, blocks, blur_levels, (cell_h, cell_w)


def block_blur_frame(p, stack, blocks, blur_levels, cell, w, h, grid, bg_color):
    rows, cols = grid
    cell_h, cell_w = cell
    canvas = np.full((h, w, 3), bg_color, dtype=np.uint8)
    for b in blocks:
        lp = max(0.0, min(1.0, (p - b["delay"]) / b["span"]))
        if lp <= 0:
            level, alpha = 0, 0.0
        else:
            level = int(lp * (len(blur_levels) - 1))
            alpha = lp
        src_x = int(b["c"] * cell_w + b["dx"] * lp)
        src_y = int(b["r"] * cell_h + b["dy"] * lp)
        src_x = max(0, min(w - cell_w, src_x))
        src_y = max(0, min(h - cell_h, src_y))
        block = stack[level][src_y:src_y + cell_h, src_x:src_x + cell_w]
        y0, x0 = b["r"] * cell_h, b["c"] * cell_w
        canvas[y0:y0 + cell_h, x0:x0 + cell_w] = (
            canvas[y0:y0 + cell_h, x0:x0 + cell_w] * alpha + block * (1 - alpha)
        ).astype(np.uint8)
    return canvas


# ----------------------------------------------------------------------------
# 场景准备 / 单帧渲染（无状态，支持断点续跑）
# ----------------------------------------------------------------------------
class Scene:
    def __init__(self, cfg):
        self.w, self.h, self.fps = cfg["width"], cfg["height"], cfg["fps"]
        self.bg_color = tuple(cfg.get("opening_bg_color", [255, 255, 255]))
        self.flip_phase = cfg.get("flip_phase", 5.0)
        self.zoom_phase = cfg.get("zoom_phase", 3.5)
        self.exit_phase = cfg.get("exit_phase", 1.5)
        self.max_zoom = cfg.get("zoom_scale", 1.18)

        w, h, fps = self.w, self.h, self.fps
        self.flip_frames = int(round(self.flip_phase * fps))
        self.zoom_frames = int(round(self.zoom_phase * fps))
        self.total_frames = int(round((self.flip_phase + self.zoom_phase + self.exit_phase) * fps))
        self.exit_frames = self.total_frames - self.flip_frames - self.zoom_frames

        main_path = cfg.get("main_image", "./main.png")
        photo_dir = cfg.get("opening_main_photo_dir", "./src")
        photos = load_photos(photo_dir, exclude=main_path)
        import re as _re
        def _numkey(p):
            mt = _re.match(r"\D*(\d+)", os.path.basename(p))
            return (int(mt.group(1)) if mt else 0, os.path.basename(p))
        photos = sorted(photos, key=_numkey)   # 翻页按文件名数字前缀升序: 1,2,3,...
        n_flip = cfg.get("flip_count", 8)
        seq, i = [], 0
        while len(seq) < n_flip - 1:
            seq.append(photos[i % len(photos)])
            i += 1
        seq.append(main_path)

        _cache = {}
        def _load(p):
            if p not in _cache:
                _cache[p] = resize_cover(Image.open(p), w, h)
            return _cache[p]
        self.flip_imgs = [_load(p) for p in seq]
        self.main_rgb = self.flip_imgs[-1]
        self.main_img = Image.fromarray(self.main_rgb)
        self.white = np.full((h, w, 3), self.bg_color, dtype=np.uint8)
        self.sched = build_flip_schedule(len(seq), self.flip_phase, fps)

        # 放大末帧（分块模糊底图）
        s = self.max_zoom
        sw, sh = int(round(w * s)), int(round(h * s))
        big = self.main_img.resize((sw, sh), Image.LANCZOS)
        l, t = (sw - w) // 2, (sh - h) // 2
        self.zoom_end_rgb = np.array(big.crop((l, t, l + w, t + h)))
        self._blur = None

    def blur_data(self):
        if self._blur is None:
            self._blur = precompute_block_blur(self.zoom_end_rgb, self.w, self.h)
        return self._blur

    def render(self, f):
        w, h = self.w, self.h
        if f < self.flip_frames:
            si = settled_index_at(self.sched, f)
            canvas = (self.flip_imgs[si] if si >= 0 else self.white).copy()
            actives = [idx for idx, (sf, df) in enumerate(self.sched)
                       if sf <= f < sf + df and idx > si]
            if not actives:
                return canvas
            for idx in actives:  # 由旧到新依次叠加，保证连续层叠
                sf, df = self.sched[idx]
                local = min(1.0, max(0.0, (f - sf) / max(1, df - 1)))
                eased = ease_in_pow(local, 1.6)        # 先慢后快（柔和）
                theta = 90.0 * (1.0 - eased)
                prev_eased = ease_in_pow((f - 1 - sf) / max(1, df - 1), 1.6)
                ang_speed = abs(90.0 * (prev_eased - eased))
                canvas = render_flip_photo(self.flip_imgs[idx], canvas, w, h, theta, ang_speed)
            return canvas

        elif f < self.flip_frames + self.zoom_frames:
            k = f - self.flip_frames
            p = k / max(1, self.zoom_frames - 1)
            s = 1.0 + (self.max_zoom - 1.0) * ease_in_cubic(p)
            sw, sh = int(round(w * s)), int(round(h * s))
            big = self.main_img.resize((sw, sh), Image.LANCZOS)
            l, t = (sw - w) // 2, (sh - h) // 2
            return np.array(big.crop((l, t, l + w, t + h)))

        else:
            k = f - self.flip_frames - self.zoom_frames
            p = k / max(1, self.exit_frames - 1)
            stack, blocks, levels, cell = self.blur_data()
            return block_blur_frame(p, stack, blocks, levels, cell, w, h, (6, 4), self.bg_color)


def frames_dir_for(cfg):
    d = Path(tempfile.gettempdir()) / "opening_main_frames"
    d.mkdir(parents=True, exist_ok=True)
    return d


def render_frames(cfg, budget_sec=36.0):
    """渲染所有缺失帧到固定目录，带时间预算（到点退出，便于多次续跑）。
    返回 (done_count, total)。"""
    scene = Scene(cfg)
    fd = frames_dir_for(cfg)
    start = time.time()
    done = 0
    for f in range(scene.total_frames):
        path = fd / f"f{f:05d}.png"
        if path.exists():
            done += 1
            continue
        canvas = scene.render(f)
        Image.fromarray(canvas).save(path)
        done += 1
        if time.time() - start > budget_sec:
            print(f"[render] 时间预算到，已完成 {done}/{scene.total_frames}", flush=True)
            return done, scene.total_frames
    print(f"[render] 全部完成 {done}/{scene.total_frames}", flush=True)
    return done, scene.total_frames


def encode(cfg, output_path):
    scene = Scene(cfg)
    fd = frames_dir_for(cfg)
    n_exist = len(list(fd.glob("f*.png")))
    if n_exist < scene.total_frames:
        raise RuntimeError(f"帧不齐：{n_exist}/{scene.total_frames}，请先继续 render")

    fps = scene.fps
    audio_src = cfg.get("opening_audio", "./pre.mp4")
    try:
        os.makedirs(Path(output_path).parent, exist_ok=True)
    except OSError:
        pass
    tmp_silent = str(fd.parent / "openmain_silent.mp4")
    tmp_final = str(fd.parent / "openmain_final.mp4")
    subprocess.run([
        "ffmpeg", "-y", "-framerate", str(fps),
        "-i", str(fd / "f%05d.png"),
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", tmp_silent
    ], check=True, capture_output=True)

    if audio_src and os.path.exists(audio_src):
        subprocess.run([
            "ffmpeg", "-y", "-i", tmp_silent, "-i", audio_src,
            "-map", "0:v", "-map", "1:a", "-c:v", "copy",
            "-c:a", "aac", "-shortest", tmp_final
        ], check=True, capture_output=True)
        os.remove(tmp_silent)
    else:
        tmp_final = tmp_silent

    shutil.copyfile(tmp_final, output_path)
    os.remove(tmp_final)
    print(f"完成: {output_path}", flush=True)
    return output_path


def create_opening_main(cfg, output_path):
    shutil.rmtree(frames_dir_for(cfg), ignore_errors=True)   # 整段渲染前清缓存, 避免复用上次(可能乱序)的旧帧
    while True:
        done, total = render_frames(cfg)
        if done >= total:
            break
    return encode(cfg, output_path)


def main():
    cfg = load_config()
    output_path = cfg.get("opening_main_output", "./opening_main.mp4")
    mode = sys.argv[1] if len(sys.argv) > 1 else "all"
    if mode == "render":
        render_frames(cfg)
    elif mode == "encode":
        encode(cfg, output_path)
    elif mode == "clean":
        shutil.rmtree(frames_dir_for(cfg), ignore_errors=True)
        print("已清理帧缓存")
    else:
        create_opening_main(cfg, output_path)


if __name__ == "__main__":
    main()
