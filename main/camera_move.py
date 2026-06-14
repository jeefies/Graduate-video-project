#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
空间感相册 · 镜头移动版 (分辨率可调)
  python3 camera_move.py SEED preview            # 360p 快速预览(整段)
  python3 camera_move.py SEED render [S E]       # 1080p 正式渲染(可分块 [S,E))
  python3 camera_move.py SEED still              # 关键静帧(当前分辨率)
  附加参数 h=NNN 可临时覆盖分辨率, 如:  camera_move.py 7 render h=720
分辨率只改清晰度, 画面构图/运动完全一致(所有像素常量按 SC=H/720 缩放)。
"""
import math, os, glob, random, sys
from PIL import Image, ImageFilter, ImageDraw

# ---------------- 分辨率 ----------------
PREVIEW_H, RENDER_H = 360, 1080
argv = sys.argv
SEED = int(argv[1]) if len(argv) > 1 and argv[1].isdigit() else 7
MODE = argv[2] if len(argv) > 2 else "render"
BASE_H = PREVIEW_H if MODE == "preview" else RENDER_H
for a in argv:                                   # h=NNN 覆盖
    if a.startswith("h="):
        BASE_H = int(a[2:])
H = BASE_H
W = int(round(H * 16 / 9))
SC = H / 720.0                                   # 缩放因子(720p 为基准)
FPS = 30
BG = (240, 240, 238)
D = 1100.0 * SC
HOLD, TRANS = 5.0, 5.0
OUTDIR = "frames_%d" % H

random.seed(SEED)

HEROES = ["src/photo2.jpg", "src/photo1.jpg", "src/photo3.jpg"]
POOL = sorted(glob.glob("pool/bg_*.jpg")) + ["src/photo1.jpg", "src/photo2.jpg", "src/photo3.jpg"]

# ===== 呼吸参数 =====
BR_POS_PERIOD = 11.0
HERO_ROT_DEG = 5.0
HERO_ROT_PERIOD = 9.0
# ====================

def polaroid(path, photo_w):
    im = Image.open(path).convert("RGB")
    r = photo_w / im.width
    im = im.resize((max(1, int(photo_w)), max(1, int(im.height * r))), Image.LANCZOS)
    pw, ph = im.size
    b = max(2, int(pw * 0.045)); bb = max(4, int(pw * 0.14))
    card = Image.new("RGBA", (pw + 2 * b, ph + b + bb), (255, 255, 255, 255))
    card.paste(im, (b, b))
    ImageDraw.Draw(card).rectangle([b - 1, b - 1, b + pw, b + ph], outline=(218, 218, 216, 255), width=1)
    return card

def tint_toward(img, color, amount):
    if amount <= 0: return img
    r, g, b, a = img.split()
    rgb = Image.composite(Image.new("RGB", img.size, color),
                          Image.merge("RGB", (r, g, b)),
                          Image.new("L", img.size, int(255 * amount)))
    rr, gg, bb = rgb.split()
    return Image.merge("RGBA", (rr, gg, bb, a))

def make_sprite(path, photo_w, rot, depth):
    card = polaroid(path, photo_w)
    pad = int(80 * SC)
    canvas = Image.new("RGBA", (card.width + 2 * pad, card.height + 2 * pad), (0, 0, 0, 0))
    sh = Image.new("RGBA", card.size, (0, 0, 0, 0))
    sh.paste(Image.new("RGBA", card.size, (0, 0, 0, 95)), (0, 0), card)
    shimg = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    off = int(10 * SC + depth * 0.012)
    shimg.paste(sh, (pad + off, pad + off + int(4 * SC)), sh)
    shimg = shimg.filter(ImageFilter.GaussianBlur(22 * SC))
    canvas = Image.alpha_composite(canvas, shimg)
    canvas.paste(card, (pad, pad), card)
    blur = min(16 * SC, depth / 130.0)
    if blur > 0.4:
        canvas = canvas.filter(ImageFilter.GaussianBlur(blur))
    canvas = tint_toward(canvas, BG, min(0.42, max(0, (depth - 300 * SC) / (1800.0 * SC))))
    return canvas.rotate(rot, expand=True, resample=Image.BICUBIC)

class Card:
    __slots__ = ("sprite", "wx", "wy", "p", "depth", "hero", "bamp", "bfreq", "bph", "rbph")
    def __init__(s, sprite, wx, wy, depth, hero=False):
        s.sprite = sprite; s.wx = wx; s.wy = wy; s.depth = depth
        s.p = D / (D + depth); s.hero = hero
        s.bamp = random.uniform(0.008, 0.014); s.bfreq = random.uniform(0.022, 0.040)
        s.bph = random.uniform(0, 6.28)
        s.rbph = random.uniform(0, 6.28)

# ---- 主图位置:随机方向 + 随机距离 ----
hero_pos = [(0.0, 0.0)]
for i in range(1, len(HEROES)):
    ang = random.uniform(0, 2 * math.pi)
    dist = random.uniform(1500, 2100) * 0.7 * SC   # 间距减少 30%
    px, py = hero_pos[-1]
    hero_pos.append((px + math.cos(ang) * dist, py + math.sin(ang) * dist))

heroes = []
for hp, (hx, hy) in zip(HEROES, hero_pos):
    spr = make_sprite(hp, 0.56 * W / 1.09, random.uniform(-1.6, 1.6), 0)
    heroes.append(Card(spr, hx, hy, 0, hero=True))

# ---- 背景:包围盒内随机散落 ----
xs = [p[0] for p in hero_pos]; ys = [p[1] for p in hero_pos]
x_lo, x_hi = min(xs) - 560 * SC, max(xs) + 560 * SC
y_lo, y_hi = min(ys) - 560 * SC, max(ys) + 560 * SC
cards = []
for _ in range(24):
    depth = random.uniform(420, 1750) * SC
    p = D / (D + depth)
    spr = make_sprite(random.choice(POOL), (520 * SC * p) * random.uniform(0.85, 1.15),
                      random.uniform(-11, 11), depth)
    cards.append(Card(spr, random.uniform(x_lo, x_hi), random.uniform(y_lo, y_hi), depth))

cards.sort(key=lambda c: -c.depth)
allcards = cards + heroes

# ---- 镜头位移呼吸:椭圆轨迹, 振幅 x=vh / y=vw 随机 [-3,3] ----
BR_X_VH = random.uniform(-3, 3)
BR_Y_VW = random.uniform(-3, 3)
BR_POS_PH = random.uniform(0, 2 * math.pi)
AX = BR_X_VH / 100.0 * H
AY = BR_Y_VW / 100.0 * W

segs = []
t = 0.0
for i in range(len(hero_pos)):
    segs.append((t, t + HOLD, "hold", i, i)); t += HOLD
    if i < len(hero_pos) - 1:
        segs.append((t, t + TRANS, "trans", i, i + 1)); t += TRANS
TOTAL = t
NFRAMES = int(round(TOTAL * FPS))

def smoother(u):
    u = max(0.0, min(1.0, u))
    return u * u * u * (u * (u * 6 - 15) + 10)

def base_camera(tt):
    for (t0, t1, kind, a, b) in segs:
        if t0 <= tt <= t1 + 1e-6:
            ax, ay = hero_pos[a]; bx, by = hero_pos[b]
            if kind == "hold":
                return ax, ay
            u = smoother((tt - t0) / (t1 - t0))
            dx, dy = bx - ax, by - ay
            L = math.hypot(dx, dy) or 1.0
            pxu, pyu = -dy / L, dx / L
            arc = 55.0 * SC * math.sin(math.pi * u)
            return ax + dx * u + pxu * arc, ay + dy * u + pyu * arc
    return hero_pos[-1]

def camera(tt):
    cx, cy = base_camera(tt)
    w = 2 * math.pi / BR_POS_PERIOD
    cx += AX * math.cos(w * tt + BR_POS_PH)
    cy += AY * math.sin(w * tt + BR_POS_PH)
    return cx, cy

def compose(tt):
    cx, cy = camera(tt)
    canvas = Image.new("RGB", (W, H), BG)
    rw = 2 * math.pi / HERO_ROT_PERIOD
    for c in allcards:
        spr = c.sprite
        if c.hero:
            s = 1.0 + c.bamp * math.sin(2 * math.pi * c.bfreq * tt + c.bph)
            spr = c.sprite.resize((max(1, int(c.sprite.width * s)),
                                   max(1, int(c.sprite.height * s))), Image.BILINEAR)
            rot = HERO_ROT_DEG * math.sin(rw * tt + c.rbph)
            spr = spr.rotate(rot, expand=True, resample=Image.BICUBIC)
        sx = W / 2 + (c.wx - cx) * c.p
        sy = H / 2 + (c.wy - cy) * c.p
        sw, sh = spr.size
        left, top = int(round(sx - sw / 2)), int(round(sy - sh / 2))
        if left > W or top > H or left + sw < 0 or top + sh < 0:
            continue
        canvas.paste(spr, (left, top), spr)
    return canvas

if __name__ == "__main__":
    os.makedirs(OUTDIR, exist_ok=True)
    if MODE == "still":
        for name, tt in [("h0", HOLD * 0.5), ("mid", HOLD + TRANS * 0.5), ("h2", TOTAL - HOLD * 0.5)]:
            compose(tt).save("still_%d_%s.png" % (H, name))
        print("still %dp done; NFRAMES %d" % (H, NFRAMES))
    else:
        nums = [a for a in argv[3:] if a.isdigit()]
        start = int(nums[0]) if len(nums) >= 1 else 0
        end = int(nums[1]) if len(nums) >= 2 else NFRAMES
        for f in range(start, min(end, NFRAMES)):
            compose(f / FPS).save(OUTDIR + "/f%03d.jpg" % f, quality=92)
        print("%dp rendered %d-%d of %d" % (H, start, min(end, NFRAMES), NFRAMES))
