#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
翻页转场模拟(占位图)
一页照片以左边为轴做 3D 透视翻转, 露出下一张; 翻动的页带:
  - 透视前缩(右缘内收、上下向中线收拢)
  - 背光明暗(越翻越暗)+ 前缘高光
  - 折痕处在底图上的投影
"""
import math, os, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 1280, 720
FPS = 30
OUT = "flip_frames"
F = 1.2 * W                       # 透视焦距
THETA_MAX = math.radians(108)     # 翻过竖直一点, 让页明显甩走
FLIP_DUR = 1.0                    # 单次翻页时长(s)
HOLD = 0.7                        # 停留(s)

def font(sz):
    for p in ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]:
        try: return ImageFont.truetype(p, sz)
        except: pass
    return ImageFont.load_default()

def placeholder(n, c1, c2, label):
    """占位图:对角渐变 + 大号数字 + 标签。"""
    im = Image.new("RGB", (W, H), c1)
    top = Image.new("RGB", (W, H), c2)
    mask = Image.new("L", (W, H))
    md = mask.load()
    for y in range(H):
        for x in range(0, W, 4):
            v = int(255 * ((x / W + y / H) / 2))
            for dx in range(4):
                if x + dx < W: md[x + dx, y] = v
    im = Image.composite(top, im, mask)
    d = ImageDraw.Draw(im)
    d.text((W // 2, H // 2 - 40), str(n), font=font(260), fill=(255, 255, 255), anchor="mm")
    d.text((W // 2, H // 2 + 150), label, font=font(54), fill=(255, 255, 255), anchor="mm")
    d.rectangle([6, 6, W - 7, H - 7], outline=(255, 255, 255), width=6)
    return im

def find_coeffs(dst, src):
    A = []
    for (X, Y), (x, y) in zip(dst, src):
        A.append([X, Y, 1, 0, 0, 0, -x * X, -x * Y])
        A.append([0, 0, 0, X, Y, 1, -y * X, -y * Y])
    A = np.array(A, dtype=float)
    b = np.array(src, dtype=float).reshape(8)
    return np.linalg.solve(A, b)

def project(x, y, th):
    """页面点(x∈[0,W] 距左轴, y)绕竖直左轴旋转 th 后的屏幕坐标。"""
    X3 = x * math.cos(th); Z3 = x * math.sin(th)
    s = F / (F + Z3)
    return (X3 * s, (y - H / 2) * s + H / 2)

def shade_page(img, th):
    """背光明暗 + 前缘(右侧)高光,做成纸张翻起的体积感。"""
    f = 0.5 + 0.5 * max(0.0, math.cos(th))       # 越翻越暗
    g = Image.new("L", (W, 1))
    gl = g.load()
    for x in range(W):
        u = x / (W - 1)
        b = f * (0.82 + 0.18 * (1 - u))          # 近轴略亮
        hi = 0.30 * math.sin(th) * math.exp(-((u - 0.93) ** 2) / 0.004)  # 前缘高光
        gl[x, 0] = max(0, min(255, int(255 * (b + hi))))
    grad = g.resize((W, H))
    out = img.convert("RGB")
    return Image.composite(out, Image.new("RGB", (W, H), (0, 0, 0)), grad)

def paper(img):
    """给页面套一点白边,像照片/纸张。"""
    m = 14
    card = Image.new("RGB", (W, H), (255, 255, 255))
    card.paste(img.resize((W - 2 * m, H - 2 * m)), (m, m))
    return card

def flip_frame(front, back, p):
    """p∈[0,1] 翻页进度。返回合成帧。"""
    th = p * THETA_MAX
    canvas = back.convert("RGB").copy()
    # 折痕投影:底图上从左轴到当前右缘,随翻起加深
    redge = max(project(W, 0, th)[0], project(W, H, th)[0], 0)
    if th > 0.02:
        sh = Image.new("L", (W, H), 0)
        sd = ImageDraw.Draw(sh)
        x1 = max(8, int(redge))
        sd.rectangle([0, 0, x1, H], fill=int(120 * math.sin(min(th, math.pi / 2))))
        sh = sh.filter(ImageFilter.GaussianBlur(40))
        canvas = Image.composite(Image.new("RGB", (W, H), (0, 0, 0)), canvas, sh)
    # 翻动的页(前缩 + 明暗)
    pg = shade_page(paper(front), th)
    dst = [project(0, 0, th), project(W, 0, th), project(W, H, th), project(0, H, th)]
    src = [(0, 0), (W, 0), (W, H), (0, H)]
    coeffs = find_coeffs(dst, src)
    warped = pg.convert("RGBA").transform((W, H), Image.PERSPECTIVE, coeffs,
                                          Image.BICUBIC, fillcolor=(0, 0, 0, 0))
    canvas.paste(warped, (0, 0), warped)
    return canvas

def smoother(u):
    u = max(0.0, min(1.0, u)); return u * u * u * (u * (u * 6 - 15) + 10)

if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    imgs = [placeholder(1, (210, 120, 90), (235, 180, 120), "PLACEHOLDER 01"),
            placeholder(2, (90, 140, 170), (140, 200, 210), "PLACEHOLDER 02"),
            placeholder(3, (120, 150, 100), (180, 205, 150), "PLACEHOLDER 03")]
    seq = []
    # 时间线: 停留1 - 翻到2 - 停留2 - 翻到3 - 停留3
    def hold(i, dur):
        for _ in range(int(dur * FPS)): seq.append(("hold", i, 0))
    def flip(i, dur):
        n = int(dur * FPS)
        for k in range(n): seq.append(("flip", i, smoother(k / (n - 1))))
    hold(0, HOLD); flip(0, FLIP_DUR); hold(1, HOLD); flip(1, FLIP_DUR); hold(2, HOLD)

    for idx, (kind, i, p) in enumerate(seq):
        if kind == "hold":
            frame = imgs[i].copy()
        else:
            frame = flip_frame(imgs[i], imgs[i + 1], p)
        frame.save(OUT + "/f%03d.jpg" % idx, quality=92)
    print("frames", len(seq))
