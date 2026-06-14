#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
相册踩拍 POC:多 chunk + 节拍落定 + chunk 间转场(flash/whip/zoom)
- 每个 chunk = 3 主图空间场景;每张主图"落定居中"对齐拍点
- 镜头:停得久,最后快速一甩落定在下一拍(hold-then-snap),无缩放 punch
- 主歌 4 拍/张,副歌 3 拍/张(更快的甩动)
"""
import math, os, glob, random, json, sys
import numpy as np
from PIL import Image, ImageFilter, ImageDraw

H = 360
W = int(round(H * 16 / 9)); SC = H / 720.0
FPS = 30; BG = (240, 240, 238); D = 1100.0 * SC
random.seed(20)

BEATS = json.load(open("../毕业典礼/video_project/beats.json"))["beats"]

IMGS = (["src/photo2.jpg", "src/photo1.jpg", "src/photo3.jpg"]
        + sorted(glob.glob("pool/bg_*.jpg")))

def polaroid(path, pw_):
    im = Image.open(path).convert("RGB"); r = pw_ / im.width
    im = im.resize((max(1, int(pw_)), max(1, int(im.height * r))), Image.LANCZOS)
    pw, ph = im.size; b = max(2, int(pw * 0.045)); bb = max(4, int(pw * 0.14))
    card = Image.new("RGBA", (pw + 2 * b, ph + b + bb), (255, 255, 255, 255))
    card.paste(im, (b, b))
    ImageDraw.Draw(card).rectangle([b - 1, b - 1, b + pw, b + ph], outline=(218, 218, 216, 255), width=1)
    return card

def tint(img, amount):
    if amount <= 0: return img
    r, g, b, a = img.split()
    rgb = Image.composite(Image.new("RGB", img.size, BG), Image.merge("RGB", (r, g, b)),
                          Image.new("L", img.size, int(255 * amount)))
    return Image.merge("RGBA", (*rgb.split(), a))

def sprite(path, pw_, rot, depth):
    card = polaroid(path, pw_); pad = int(80 * SC)
    cv = Image.new("RGBA", (card.width + 2 * pad, card.height + 2 * pad), (0, 0, 0, 0))
    sh = Image.new("RGBA", card.size, (0, 0, 0, 0))
    sh.paste(Image.new("RGBA", card.size, (0, 0, 0, 95)), (0, 0), card)
    si = Image.new("RGBA", cv.size, (0, 0, 0, 0)); off = int(10 * SC + depth * 0.012)
    si.paste(sh, (pad + off, pad + off + int(4 * SC)), sh); si = si.filter(ImageFilter.GaussianBlur(22 * SC))
    cv = Image.alpha_composite(cv, si); cv.paste(card, (pad, pad), card)
    bl = min(16 * SC, depth / 130.0)
    if bl > 0.4: cv = cv.filter(ImageFilter.GaussianBlur(bl))
    cv = tint(cv, min(0.42, max(0, (depth - 300 * SC) / (1800.0 * SC))))
    return cv.rotate(rot, expand=True, resample=Image.BICUBIC)

class Card:
    __slots__ = ("spr", "wx", "wy", "p")
    def __init__(s, spr, wx, wy, depth):
        s.spr = spr; s.wx = wx; s.wy = wy; s.p = D / (D + depth)

class Scene:
    """一个 chunk 的小场景:3 主图 + 背景散落。"""
    def __init__(s, hero_paths, rng):
        s.hpos = [(0.0, 0.0)]
        for i in range(1, 3):
            ang = rng.uniform(0, 2 * math.pi); dist = rng.uniform(1500, 2100) * 0.62 * SC
            px, py = s.hpos[-1]; s.hpos.append((px + math.cos(ang) * dist, py + math.sin(ang) * dist))
        s.heroes = [Card(sprite(hp, 0.56 * W / 1.09, rng.uniform(-1.6, 1.6), 0), x, y, 0)
                    for hp, (x, y) in zip(hero_paths, s.hpos)]
        xs = [p[0] for p in s.hpos]; ys = [p[1] for p in s.hpos]
        xlo, xhi = min(xs) - 560 * SC, max(xs) + 560 * SC
        ylo, yhi = min(ys) - 560 * SC, max(ys) + 560 * SC
        s.bg = []
        for _ in range(22):
            dep = rng.uniform(420, 1750) * SC; p = D / (D + dep)
            s.bg.append(Card(sprite(rng.choice(IMGS), 520 * SC * p * rng.uniform(0.85, 1.15),
                                    rng.uniform(-11, 11), dep),
                             rng.uniform(xlo, xhi), rng.uniform(ylo, yhi), dep))
        s.bg.sort(key=lambda c: -1.0 / c.p)
        s.all = s.bg + s.heroes

def smoother(u):
    u = max(0.0, min(1.0, u)); return u * u * u * (u * (u * 6 - 15) + 10)

def render(scene, cam):
    cx, cy = cam; canvas = Image.new("RGB", (W, H), BG)
    for c in scene.all:
        sx = W / 2 + (c.wx - cx) * c.p; sy = H / 2 + (c.wy - cy) * c.p
        sw, sh = c.spr.size; left, top = int(round(sx - sw / 2)), int(round(sy - sh / 2))
        if left > W or top > H or left + sw < 0 or top + sh < 0: continue
        canvas.paste(c.spr, (left, top), c.spr)
    return canvas

# ---- 镜头:在 chunk 内 hold-then-snap 落定到每个拍点 ----
def cam_in_chunk(scene, lands, t, move_frac):
    hp = scene.hpos
    if t <= lands[0]: return hp[0]
    if t >= lands[-1]: return hp[-1]
    for i in range(len(lands) - 1):
        if lands[i] <= t < lands[i + 1]:
            u = (t - lands[i]) / (lands[i + 1] - lands[i])
            hold = 1 - move_frac
            if u < hold: return hp[i]
            e = smoother((u - hold) / move_frac)
            return (hp[i][0] + (hp[i + 1][0] - hp[i][0]) * e,
                    hp[i][1] + (hp[i + 1][1] - hp[i][1]) * e)
    return hp[-1]

# ---- 转场 ----
def hblur_np(im, px):
    if px < 1: return im
    a = np.asarray(im).astype(np.float32); acc = np.zeros_like(a); n = 9
    for k in range(n):
        sh = int(round((k - n // 2) / (n // 2) * px))
        acc += np.roll(a, sh, axis=1)
    return Image.fromarray((acc / n).astype("uint8"))

def slide(im, dx):
    cv = Image.new("RGB", (W, H), BG); cv.paste(im, (int(dx), 0)); return cv

def scale_blur(im, sc, bl):
    if sc != 1.0:
        nw, nh = int(W * sc), int(H * sc)
        im = im.resize((nw, nh), Image.BILINEAR).crop(((nw - W) // 2, (nh - H) // 2,
                                                       (nw - W) // 2 + W, (nh - H) // 2 + H))
    if bl > 0.5: im = im.filter(ImageFilter.GaussianBlur(bl))
    return im

def transition(kind, fa, fb, t, tc, half):
    """fa,fb: 渲染好的 A/B 帧; 在 tc 附近做转场。"""
    k = abs(t - tc) / half                      # 0=最中心
    w = max(0.0, 1 - k)                          # 强度
    if kind == "flash":
        base = fa if t < tc else fb
        a = int(255 * w)
        return Image.composite(Image.new("RGB", (W, H), (255, 255, 255)), base,
                               Image.new("L", (W, H), a))
    if kind == "zoom":
        if t < tc: return scale_blur(fa, 1 + 0.18 * w, 9 * w)
        return scale_blur(fb, 1 + 0.18 * w, 9 * w)
    if kind == "whip":
        if t < tc: return slide(hblur_np(fa, 70 * w), -W * 0.45 * w)
        return slide(hblur_np(fb, 70 * w), W * 0.45 * w)
    return fa if t < tc else fb

# ================= 排期 =================
def bph_at(tt): return 4 if tt < 60.0 else 3        # 主歌4 / 副歌3
MOVE = {4: 0.42, 3: 0.34}                            # 副歌切换更快

# 三个 chunk:起拍 72;每 chunk 3 张,落定 [b, b+bph, b+2bph],下个 chunk 起拍 = b+3bph
imgcycle = IMGS[:]; random.shuffle(imgcycle); ic = 0
def next3():
    global ic
    out = [imgcycle[(ic + k) % len(imgcycle)] for k in range(3)]; ic += 3; return out

chunks = []; bi = 72
trans_seq = ["flash", "whip", "zoom"]
while bi + 9 < 105:                                   # 到 ~beat 96
    bph = bph_at(BEATS[bi]); lands = [BEATS[bi], BEATS[bi + bph], BEATS[bi + 2 * bph]]
    end_beat = bi + 3 * bph
    chunks.append(dict(scene=Scene(next3(), random.Random(bi)),
                       lands=lands, move=MOVE[bph],
                       start=BEATS[bi], end=BEATS[end_beat],
                       trans=trans_seq[len(chunks) % len(trans_seq)]))
    bi = end_beat

T0 = chunks[0]["start"]; T1 = chunks[-1]["end"]
DUR = T1 - T0
HALF = 0.16                                          # 转场半窗(s)
print("chunks", len(chunks), "song %.2f-%.2f (%.1fs)" % (T0, T1, DUR))
for c in chunks: print("  %.2f-%.2f bph_lands=%s %s" % (c["start"], c["end"],
                        [round(x, 2) for x in c["lands"]], c["trans"]))

def frame_at(tt_song):
    # 找当前 chunk
    cur = chunks[-1]
    for c in chunks:
        if c["start"] <= tt_song < c["end"]: cur = c; break
    fa = render(cur["scene"], cam_in_chunk(cur["scene"], cur["lands"], tt_song, cur["move"]))
    # 转场:落在每个 chunk 边界(= 下一 chunk start)
    for j in range(1, len(chunks)):
        tc = chunks[j]["start"]
        if abs(tt_song - tc) <= HALF:
            A = chunks[j - 1]; B = chunks[j]
            fa2 = render(A["scene"], cam_in_chunk(A["scene"], A["lands"], tc, A["move"]))
            fb2 = render(B["scene"], cam_in_chunk(B["scene"], B["lands"], tc, B["move"]))
            return transition(B["trans"], fa2, fb2, tt_song, tc, HALF)
    return fa

if __name__ == "__main__":
    OUT = "poc_frames"; os.makedirs(OUT, exist_ok=True)
    N = int(DUR * FPS)
    s = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    e = int(sys.argv[2]) if len(sys.argv) > 2 else N
    for f in range(s, min(e, N)):
        frame_at(T0 + f / FPS).save(OUT + "/f%04d.jpg" % f, quality=90)
    print("rendered %d-%d / %d ; T0=%.3f DUR=%.3f" % (s, min(e, N), N, T0, DUR))
