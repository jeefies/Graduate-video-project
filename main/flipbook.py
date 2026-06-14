#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
翻书式开场(占位图)
- 从下往上翻:轴在顶边,页面底边掀起向上翻过去
- 越翻越快:累计翻页数 P(t)=N*(t/T)^POW(POW=3 => 速度∝t^2)
- 全程 T=10s,最后定格到封面(cover)
"""
import math, os, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 1280, 720
FPS = 30
OUT = "fb_frames"
F = 1.25 * H              # 透视焦距(按高,翻动方向是竖直)
T = 10.0                  # 全程秒数
EXP_B = 0.30              # 指数增长率 b:P(t)=a*(e^{b t}-1), a 由 N,T 自动定
#   起步即有非零速度(修正 t^k 的发死起步);b 越大越后段加速
N = 12                    # 翻过的页数(之后是封面)
COVER_HOLD = 0.7          # 末尾封面定格(秒,额外)
import math as _m
EXP_A = N / (_m.exp(EXP_B * T) - 1.0)   # 由 P(T)=N 解出 a

def font(sz, bold=True):
    for p in ["/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]:
        try: return ImageFont.truetype(p, sz)
        except: pass
    return ImageFont.load_default()

def grad(c1, c2):
    """对角线性渐变底。"""
    a = np.array(c1, float); b = np.array(c2, float)
    yy, xx = np.mgrid[0:H, 0:W]
    u = ((xx / W) + (yy / H)) / 2.0
    arr = (a[None, None, :] * (1 - u)[..., None] + b[None, None, :] * u[..., None])
    return Image.fromarray(arr.astype("uint8"), "RGB")

def page(n, c1, c2, label):
    im = grad(c1, c2)
    d = ImageDraw.Draw(im)
    d.text((W // 2, H // 2 - 30), str(n), font=font(220), fill=(255, 255, 255), anchor="mm")
    d.text((W // 2, H // 2 + 130), label, font=font(46), fill=(255, 255, 255), anchor="mm")
    d.rectangle([5, 5, W - 6, H - 6], outline=(255, 255, 255), width=5)
    return im

def cover():
    im = grad((40, 46, 70), (90, 70, 110))
    d = ImageDraw.Draw(im)
    d.rectangle([26, 26, W - 27, H - 27], outline=(220, 205, 170), width=4)
    d.text((W // 2, H // 2 - 50), "毕业纪念册", font=font(110), fill=(235, 222, 190), anchor="mm")
    d.text((W // 2, H // 2 + 70), "GRADUATION  ALBUM", font=font(40), fill=(200, 188, 160), anchor="mm")
    d.text((W // 2, H // 2 + 140), "—  2026  —", font=font(34), fill=(200, 188, 160), anchor="mm")
    return im

def find_coeffs(dst, src):
    A = []
    for (X, Y), (x, y) in zip(dst, src):
        A.append([X, Y, 1, 0, 0, 0, -x * X, -x * Y])
        A.append([0, 0, 0, X, Y, 1, -y * X, -y * Y])
    A = np.array(A, float); b = np.array(src, float).reshape(8)
    return np.linalg.solve(A, b)

def project(x, y, th):
    """轴在顶边(y=0),页面绕水平顶轴向上翻 th。"""
    Y3 = y * math.cos(th); Z3 = y * math.sin(th)
    s = F / (F + Z3)
    return ((x - W / 2) * s + W / 2, Y3 * s)

def shade(img, th):
    """随角度整体压暗 + 底缘(前缘)高光。"""
    f = 0.33 + 0.55 * max(0.0, math.cos(th))
    col = np.linspace(0, 1, H)                 # 0=顶轴, 1=底缘
    b = f * (0.86 + 0.14 * col)                # 远离轴略亮
    hi = 0.34 * math.sin(th) * np.exp(-((col - 0.95) ** 2) / 0.003)  # 底缘高光
    g = np.clip((b + hi) * 255, 0, 255).astype("uint8")
    gimg = Image.fromarray(np.repeat(g[:, None], W, axis=1), "L")
    return Image.composite(img.convert("RGB"), Image.new("RGB", (W, H), (0, 0, 0)), gimg)

def paper(img):
    m = 12
    card = Image.new("RGB", (W, H), (255, 255, 255))
    card.paste(img.resize((W - 2 * m, H - 2 * m)), (m, m))
    return card

def flip_over(top, under, th):
    """under 在下,top 绕顶轴向上翻 th(0..pi)。"""
    canvas = under.convert("RGB").copy()
    # 掀起页在底图上的投影(底缘附近)
    by = max(project(0, H, th)[1], project(W, H, th)[1])
    if 0.05 < th < math.pi:
        sh = Image.new("L", (W, H), 0)
        ImageDraw.Draw(sh).rectangle([0, 0, W, max(2, int(by))],
                                     fill=int(110 * math.sin(min(th, math.pi / 2))))
        sh = sh.filter(ImageFilter.GaussianBlur(36))
        canvas = Image.composite(Image.new("RGB", (W, H), (0, 0, 0)), canvas, sh)
    pg = shade(paper(top), th)
    dst = [project(0, 0, th), project(W, 0, th), project(W, H, th), project(0, H, th)]
    src = [(0, 0), (W, 0), (W, H), (0, H)]
    warped = pg.convert("RGBA").transform((W, H), Image.PERSPECTIVE, find_coeffs(dst, src),
                                          Image.BICUBIC, fillcolor=(0, 0, 0, 0))
    canvas.paste(warped, (0, 0), warped)
    return canvas

# ---- 占位页 + 封面 ----
PAL = [(210,120,90),(90,150,170),(150,160,90),(170,110,150),(110,160,140),(190,140,80),
       (120,130,180),(160,120,110),(100,170,160),(180,160,90),(140,110,170),(120,160,100)]
pages = [page(i + 1, PAL[i % len(PAL)], tuple(min(255, c + 55) for c in PAL[i % len(PAL)]),
              "PLACEHOLDER %02d" % (i + 1)) for i in range(N)]
COVER = cover()
stack = pages + [COVER]            # 索引 N = 封面

def smoother(u):
    u = max(0.0, min(1.0, u)); return u * u * u * (u * (u * 6 - 15) + 10)

if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    nflip = int(T * FPS)
    nhold = int(COVER_HOLD * FPS)
    idx = 0
    for k in range(nflip + 1):
        t = k / FPS
        P = EXP_A * (math.exp(EXP_B * t) - 1.0)  # 累计翻页:指数加速
        P = min(P, N)
        if P >= N:
            frame = COVER.copy()
        else:
            i = int(P); fr = P - i               # 当前翻动页 i, 进度 fr
            th = math.pi * fr                    # 一页翻 0..180°
            frame = flip_over(stack[i], stack[i + 1], th)
        frame.save(OUT + "/f%04d.jpg" % idx, quality=92); idx += 1
    for _ in range(nhold):
        COVER.save(OUT + "/f%04d.jpg" % idx, quality=92); idx += 1
    print("frames", idx, "N", N, "EXP_B", EXP_B)
