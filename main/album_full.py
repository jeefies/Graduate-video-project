#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""整首踩拍相册 360p preview(含主图旋转呼吸 + 镜头平移呼吸)"""
import math, os, glob, random, json, sys
import numpy as np
from PIL import Image, ImageFilter, ImageDraw, ImageFile
ImageFile.LOAD_TRUNCATED_IMAGES = True   # 容忍被截断/未拷完整的图片

H = int(os.environ.get("ALBUM_H", "1080")); W = int(round(H * 16 / 9)); SC = H / 720.0
FPS = 30; BG = (240, 240, 238); D = 1100.0 * SC
random.seed(20)
BG_SPREAD = float(os.environ.get("BG_SPREAD", "1500"))  # 背景拍立得摆放范围(越大越松散)
BG_COUNT = int(os.environ.get("BG_COUNT", "30"))        # 每段背景拍立得数量
_BEATS_PATH = os.environ.get("BEATS_JSON") or os.path.join(
    os.path.dirname(os.path.abspath(globals().get("__file__", "album_full.py"))),
    "..", "beats.json")
_BEATS_DATA = json.load(open(_BEATS_PATH, encoding="utf-8"))
BEATS = _BEATS_DATA["beats"]
SONG_DUR = _BEATS_DATA["duration"]
HERO_DIR = os.environ.get("HERO_DIR", "src")
HERO_IMGS = sorted(glob.glob(HERO_DIR + "/*.jpg") + glob.glob(HERO_DIR + "/*.jpeg") + glob.glob(HERO_DIR + "/*.png"), key=lambda p: int("".join(filter(str.isdigit, os.path.basename(p))) or "0"))
HERO_BOX_H = int(0.86 * H)        # hero 高度上限(竖图按此封顶，避免溢出画面)
POOL_DIR = os.environ.get("POOL_DIR", "pool")
# 读取 pool 目录下所有图片(不再限定 bg_* 前缀，兼容任意命名的背景图)
IMGS = sorted(glob.glob(POOL_DIR + "/*.jpg") + glob.glob(POOL_DIR + "/*.jpeg") + glob.glob(POOL_DIR + "/*.png"))
if not IMGS:                                                       # 回退兼容旧命名
    IMGS = sorted(glob.glob(POOL_DIR + "/bg_*.jpg"))

# ===== 呼吸参数 =====
HERO_ROT_DEG = 5.0; HERO_ROT_PERIOD = 9.0       # 主图旋转呼吸
BR_POS_PERIOD = 20.0                            # 镜头平移呼吸(椭圆)

def polaroid(path, pw_, box_h=None):
    """path 为单个路径(横/竖/任意比例, contain 进包围盒)，或含 2 个竖图的列表(并排进一个框)。"""
    if box_h is None: box_h = pw_
    paths = list(path) if isinstance(path, (list, tuple)) else [path]
    if len(paths) >= 2:                                # 两竖图并排
        gap = max(2, int(pw_ * 0.025))
        half = (pw_ - gap) / 2.0
        sub = []
        for pth in paths[:2]:
            im0 = Image.open(pth).convert("RGB")
            r = min(half / im0.width, box_h / im0.height)
            sub.append(im0.resize((max(1, int(round(im0.width * r))), max(1, int(round(im0.height * r)))), Image.LANCZOS))
        cw = sub[0].width + gap + sub[1].width
        ch = max(x.height for x in sub)
        inner = Image.new("RGB", (cw, ch), (255, 255, 255))
        dr = ImageDraw.Draw(inner); x = 0
        for s2 in sub:                                 # 每张竖图各描一条细边
            y = (ch - s2.height) // 2
            inner.paste(s2, (x, y))
            dr.rectangle([x, y, x + s2.width - 1, y + s2.height - 1], outline=(218, 218, 216, 255), width=1)
            x += s2.width + gap
        im = inner
    else:                                              # 单图 contain
        im = Image.open(paths[0]).convert("RGB")
        r = min(pw_ / im.width, box_h / im.height)
        im = im.resize((max(1, int(round(im.width * r))), max(1, int(round(im.height * r)))), Image.LANCZOS)
    pw, ph = im.size; b = max(2, int(pw * 0.045)); bb = max(4, int(pw * 0.14))
    card = Image.new("RGBA", (pw + 2 * b, ph + b + bb), (255, 255, 255, 255)); card.paste(im, (b, b))
    if len(paths) < 2:
        ImageDraw.Draw(card).rectangle([b - 1, b - 1, b + pw, b + ph], outline=(218, 218, 216, 255), width=1)
    return card

def tint(img, amount):
    if amount <= 0: return img
    r, g, b, a = img.split()
    rgb = Image.composite(Image.new("RGB", img.size, BG), Image.merge("RGB", (r, g, b)),
                          Image.new("L", img.size, int(255 * amount)))
    return Image.merge("RGBA", (*rgb.split(), a))

def _filter_gray(img):
    r, g, b, a = img.split()
    rgb = Image.merge("RGB", (r, g, b))
    L = rgb.convert("L")
    return Image.merge("RGBA", (L, L, L, a))

def _filter_sepia(img):
    r, g, b, a = img.split()
    rgb = Image.merge("RGB", (r, g, b))
    L = rgb.convert("L")
    r = L.point(lambda x: min(255, int(x * 1.15 + 25)))
    g = L.point(lambda x: min(255, int(x * 1.0 + 12)))
    b = L.point(lambda x: min(255, int(x * 0.85)))
    return Image.merge("RGBA", (r, g, b, a))

def _filter_desat(img):
    r, g, b, a = img.split()
    rgb = Image.merge("RGB", (r, g, b))
    L = rgb.convert("L")
    r = Image.blend(r, L, 0.65)
    g = Image.blend(g, L, 0.65)
    b = Image.blend(b, L, 0.65)
    return Image.merge("RGBA", (r, g, b, a))

def _filter_desat(img):
    r, g, b, a = img.split()
    rgb = Image.merge("RGB", (r, g, b))
    L = rgb.convert("L")
    r = Image.blend(r, L, 0.65)
    g = Image.blend(g, L, 0.65)
    b = Image.blend(b, L, 0.65)
    return Image.merge("RGBA", (r, g, b, a))

def _filter_desat(img):
    r, g, b, a = img.split()
    rgb = Image.merge("RGB", (r, g, b))
    L = rgb.convert("L")
    r = Image.blend(r, L, 0.65)
    g = Image.blend(g, L, 0.65)
    b = Image.blend(b, L, 0.65)
    return Image.merge("RGBA", (r, g, b, a))

_FILTERS = [None, _filter_gray, _filter_sepia, _filter_desat]

def sprite(path, pw_, rot, depth, box_h=None):
    card = polaroid(path, pw_, box_h); pad = int(80 * SC)
    cv = Image.new("RGBA", (card.width + 2 * pad, card.height + 2 * pad), (0, 0, 0, 0))
    sh = Image.new("RGBA", card.size, (0, 0, 0, 0)); sh.paste(Image.new("RGBA", card.size, (0, 0, 0, 95)), (0, 0), card)
    si = Image.new("RGBA", cv.size, (0, 0, 0, 0)); off = int(10 * SC + depth * 0.012)
    si.paste(sh, (pad + off, pad + off + int(4 * SC)), sh); si = si.filter(ImageFilter.GaussianBlur(22 * SC))
    cv = Image.alpha_composite(cv, si); cv.paste(card, (pad, pad), card)
    bl = min(16 * SC, depth / 130.0)
    if bl > 0.4: cv = cv.filter(ImageFilter.GaussianBlur(bl))
    cv = tint(cv, min(0.42, max(0, (depth - 300 * SC) / (1800.0 * SC))))
    return cv.rotate(rot, expand=True, resample=Image.BICUBIC)

class Card:
    __slots__ = ("spr", "wx", "wy", "p", "hero", "rbph", "ref_size", "depth")
    def __init__(s, spr, wx, wy, depth, hero=False, rbph=0.0):
        s.spr = spr; s.wx = wx; s.wy = wy; s.p = D / (D + depth); s.hero = hero; s.rbph = rbph; s.depth = depth
        if hero:
            _cr = math.radians(HERO_ROT_DEG); _sw, _sh = spr.size
            s.ref_size = (int(math.ceil(_sw * math.cos(_cr) + _sh * math.sin(_cr))),
                          int(math.ceil(_sw * math.sin(_cr) + _sh * math.cos(_cr))))

class Scene:
    def __init__(s, hero_paths, rng):
        min_gap = 900 * SC
        s.hpos = [(0.0, 0.0, 0.0)]
        for i in range(1, 3):
            while True:
                ang = rng.uniform(0, 2 * math.pi)
                dist = rng.uniform(1500, 2100) * 0.62 * SC
                px, py, _ = s.hpos[-1]
                nx, ny = px + math.cos(ang) * dist, py + math.sin(ang) * dist
                nz = rng.uniform(-dist / 2, dist / 2)
                prev = s.hpos[i - 1]
                dx, dy = nx - prev[0], ny - prev[1]
                if dx * dx + dy * dy > 0:
                    ok = True
                    for j in range(i):
                        if j == i - 1: continue
                        hx, hy, _ = s.hpos[j]
                        ox, oy = prev[0] - hx, prev[1] - hy
                        if ox * dx + oy * dy > 0:
                            ok = False; break
                    if ok:
                        gap_ok = True
                        for j in range(i):
                            if j == i - 1: continue
                            hx, hy, _ = s.hpos[j]
                            gx, gy = nx - hx, ny - hy
                            if math.sqrt(gx * gx + gy * gy) < min_gap:
                                gap_ok = False; break
                        if gap_ok: break
            s.hpos.append((nx, ny, nz))
        s.heroes = [Card(sprite(hp, 0.56 * 1.15 * W / 1.09, rng.uniform(-1.6, 1.6), 0, box_h=HERO_BOX_H), x, y, z_val, True, rng.uniform(0, 6.28))
                    for hp, (x, y, z_val) in zip(hero_paths, s.hpos)]
        xs = [p[0] for p in s.hpos]; ys = [p[1] for p in s.hpos]
        xlo, xhi = min(xs) - BG_SPREAD * SC, max(xs) + BG_SPREAD * SC; ylo, yhi = min(ys) - BG_SPREAD * SC, max(ys) + BG_SPREAD * SC
        s.bg = []
        for _ in range(BG_COUNT):
            dep = rng.uniform(420, 1750) * SC * rng.uniform(0.8, 1.2); p = D / (D + dep)
            spr = sprite(rng.choice(IMGS), 520 * SC * p * rng.uniform(0.85, 1.15),
                         rng.uniform(-11, 11), dep)
            flt = rng.choice(_FILTERS)
            if flt: spr = flt(spr)
            s.bg.append(Card(spr, rng.uniform(xlo, xhi), rng.uniform(ylo, yhi), dep))
        s.bg.sort(key=lambda c: -1.0 / c.p); s.all = s.bg + s.heroes

def smoother(u):
    u = max(0.0, min(1.0, u)); return u * u * u * (u * (u * 6 - 15) + 10)

RW = 2 * math.pi / HERO_ROT_PERIOD
_HERO_REF = {}
def _hero_ref_canvas(spr, ref_size):
    k = id(spr); r = _HERO_REF.get(k)
    if r is None: r = Image.new("RGBA", ref_size, (0, 0, 0, 0)); _HERO_REF[k] = r
    else: r.paste((0, 0, 0, 0), (0, 0, r.width, r.height))
    return r
def _paste_subpixel(canvas, spr, ctr_x, ctr_y):
    """以浮点中心 (ctr_x,ctr_y) 亚像素贴图: 小数偏移用 affine 平移到 sprite, 整数部分定位, 消除像素级跳动。"""
    left_f = ctr_x - spr.width / 2.0
    top_f = ctr_y - spr.height / 2.0
    li = math.floor(left_f); ti = math.floor(top_f)
    fx = left_f - li; fy = top_f - ti
    if fx > 1e-3 or fy > 1e-3:
        spr = spr.transform((spr.width + 1, spr.height + 1), Image.AFFINE,
                            (1, 0, -fx, 0, 1, -fy), resample=Image.BILINEAR)
    if li > W or ti > H or li + spr.width < 0 or ti + spr.height < 0:
        return
    canvas.paste(spr, (li, ti), spr)


def render(scene, cam, t):
    cx, cy, cz = cam; canvas = Image.new("RGB", (W, H), BG)
    for c in scene.all:
        spr = c.spr
        if c.hero:
            eff_d = max(0.0, c.depth - cz)
            p_h = D / (D + eff_d)
            sc_h = p_h  # sprite baked at depth=0 -> p=1.0
            rotated = spr.rotate(HERO_ROT_DEG * math.sin(RW * t + c.rbph), expand=True, resample=Image.BILINEAR)
            rw, rh = c.ref_size; ref = _hero_ref_canvas(spr, (rw, rh))
            ref.paste(rotated, ((rw - rotated.width) // 2, (rh - rotated.height) // 2)); spr = ref
            if abs(sc_h - 1.0) > 0.001:
                nw = max(1, int(round(spr.width * sc_h))); nh = max(1, int(round(spr.height * sc_h)))
                spr = spr.resize((nw, nh), Image.LANCZOS)
            sx = W / 2 + (c.wx - cx) * p_h; sy = H / 2 + (c.wy - cy) * p_h
        else:
            sx = W / 2 + (c.wx - cx) * c.p; sy = H / 2 + (c.wy - cy) * c.p
        _paste_subpixel(canvas, spr, sx, sy)
    return canvas

def cam_in_chunk(scene, lands, t, move_frac):
    hp = scene.hpos
    if t <= lands[0]: return hp[0]
    if t >= lands[-1]: return hp[-1]
    for i in range(len(lands) - 1):
        if lands[i] <= t < lands[i + 1]:
            u = (t - lands[i]) / (lands[i + 1] - lands[i]); hold = 1 - move_frac
            if u < hold: return hp[i]
            e = smoother((u - hold) / move_frac)
            z_osc = 150 * SC * math.sin(math.pi * e)
            return (hp[i][0] + (hp[i + 1][0] - hp[i][0]) * e,
                    hp[i][1] + (hp[i + 1][1] - hp[i][1]) * e,
                    hp[i][2] + (hp[i + 1][2] - hp[i][2]) * e + z_osc)
    return hp[-1]

# 镜头平移呼吸(椭圆,全程连续)
_g = random.Random(99); GBX = 6; GBY = 4; GPH = _g.uniform(0, 6.28)
AX = GBX / 100.0 * H; AY = GBY / 100.0 * W; GW = 2 * math.pi / BR_POS_PERIOD
def breath(t): return (AX * math.cos(GW * t + GPH), AY * math.sin(GW * t + GPH), 80 * SC * math.sin(GW * 0.7 * t + GPH + 1.5))

def _breath_shift(img, bx, by):
    return img.transform(img.size, Image.AFFINE, (1, 0, -bx, 0, 1, -by),
                          resample=Image.BICUBIC, fillcolor=BG)

def hblur_np(im, px):
    if px < 1: return im
    a = np.asarray(im).astype(np.float32); acc = np.zeros_like(a); n = 9
    for k in range(n): acc += np.roll(a, int(round((k - n // 2) / (n // 2) * px)), axis=1)
    return Image.fromarray((acc / n).astype("uint8"))
def slide(im, dx):
    cv = Image.new("RGB", (W, H), BG); cv.paste(im, (int(dx), 0)); return cv
def scale_blur(im, sc, bl):
    if sc != 1.0:
        nw, nh = int(W * sc), int(H * sc)
        im = im.resize((nw, nh), Image.BILINEAR).crop(((nw - W) // 2, (nh - H) // 2, (nw - W) // 2 + W, (nh - H) // 2 + H))
    if bl > 0.5: im = im.filter(ImageFilter.GaussianBlur(bl))
    return im
def transition(kind, fa, fb, t, tc, half):
    w = max(0.0, 1 - abs(t - tc) / half)
    we = w * w * (3 - 2 * w)
    progress = max(0.0, min(1.0, (t - tc + half) / (2 * half)))
    pe = progress * progress * (3 - 2 * progress)
    if kind == "flash":
        base = fa if t < tc else fb
        return Image.composite(Image.new("RGB", (W, H), (255, 255, 255)), base, Image.new("L", (W, H), int(255 * w)))
    if kind == "zoom":
        return scale_blur(fa if t < tc else fb, 1 + 0.22 * w, 11 * w)
    if kind == "whip":
        return slide(hblur_np(fa if t < tc else fb, 85 * w), (-1 if t < tc else 1) * W * 0.5 * w)
    if kind == "dissolve":
        return Image.blend(fa, fb, pe)
    if kind == "rotate_in":
        if progress < 0.5:
            sx = math.cos(progress * math.pi)
            nw = max(1, int(W * sx))
            scaled = fa.resize((nw, H), Image.BILINEAR)
            canvas = Image.new("RGB", (W, H), BG)
            canvas.paste(scaled, ((W - nw) // 2, 0))
            return canvas
        else:
            sx = -math.cos(progress * math.pi)
            nw = max(1, int(W * sx))
            scaled = fb.resize((nw, H), Image.BILINEAR)
            canvas = Image.new("RGB", (W, H), BG)
            canvas.paste(scaled, ((W - nw) // 2, 0))
            return canvas
    if kind == "diagonal_wipe":
        fa_np = np.asarray(fa).astype(np.float32)
        fb_np = np.asarray(fb).astype(np.float32)
        yy, xx = np.mgrid[0:H, 0:W]
        threshold = pe * (1.0 + W / float(H))
        mask = ((W - 1 - xx) / float(W) + yy / float(H) < threshold).astype(np.float32)
        mask3 = mask[:, :, np.newaxis]
        result = fa_np * (1 - mask3) + fb_np * mask3
        return Image.fromarray(np.clip(result, 0, 255).astype(np.uint8))
    if kind == "blur_dissolve":
        bl = int(30 * math.sin(math.pi * pe))
        fa_b = fa.filter(ImageFilter.GaussianBlur(max(0.5, bl))) if bl > 0.5 else fa
        fb_b = fb.filter(ImageFilter.GaussianBlur(max(0.5, bl))) if bl > 0.5 else fb
        return Image.blend(fa_b, fb_b, pe)
    return fa if t < tc else fb

_flares = []
def _generate_flares():
    _rng = random.Random(42)
    t_cursor = _rng.uniform(0, 2)
    while t_cursor < SONG_DUR:
        lifetime = _rng.uniform(4, 8)
        active = [f for f in _flares if f["t0"] <= t_cursor <= f["t1"]]
        cx, cy = W * 0.5, H * 0.5
        for _ in range(20):
            cx = _rng.uniform(W * 0.15, W * 0.85)
            cy = _rng.uniform(H * 0.15, H * 0.85)
            ok = True
            for f in active:
                if math.hypot(cx - f["cx"], cy - f["cy"]) < W * 0.25:
                    ok = False
                    break
            if ok: break
        n_spots = _rng.randint(1, 4)
        spots = []
        for _ in range(n_spots):
            spots.append({
                "off_x": _rng.uniform(-200, 200),
                "off_y": _rng.uniform(-200, 200),
                "radius": _rng.uniform(400, 1200),
            })
        flare = {
            "cx": cx, "cy": cy,
            "color": _rng.choice([(255, 180, 200), (255, 220, 150), (220, 200, 255), (180, 210, 255), (255, 200, 230), (230, 210, 180)]),
            "alpha": _rng.uniform(0.03, 0.07),
            "t0": t_cursor,
            "t1": t_cursor + lifetime,
            "fade_in": _rng.uniform(0.3, 0.8),
            "fade_out": _rng.uniform(0.3, 0.8),
            "drift_rx": _rng.uniform(80, 250),
            "drift_ry": _rng.uniform(80, 250),
            "drift_wx": _rng.uniform(0.3, 0.8),
            "drift_wy": _rng.uniform(0.3, 0.8),
            "drift_ph": _rng.uniform(0, 6.28),
            "spots": spots,
        }
        _flares.append(flare)
        t_cursor += _rng.uniform(2, 5)

_FLARE_TEMPLATE = None
def _get_flare_template(size=512):
    global _FLARE_TEMPLATE
    if _FLARE_TEMPLATE is not None and _FLARE_TEMPLATE.width == size:
        return _FLARE_TEMPLATE
    x = np.linspace(-1, 1, size)
    y = np.linspace(-1, 1, size)
    xx, yy = np.meshgrid(x, y)
    r = np.sqrt(xx**2 + yy**2)
    alpha = np.exp(-(r**2) / 0.5)
    alpha = (alpha * 255).astype(np.uint8)
    _FLARE_TEMPLATE = Image.fromarray(alpha)
    return _FLARE_TEMPLATE

def _composite_flares(canvas, t):
    canvas = canvas.convert("RGBA")
    for f in _flares:
        if t < f["t0"] or t > f["t1"]: continue
        if t < f["t0"] + f["fade_in"]:
            a = f["alpha"] * (t - f["t0"]) / f["fade_in"]
        elif t > f["t1"] - f["fade_out"]:
            a = f["alpha"] * (f["t1"] - t) / f["fade_out"]
        else:
            a = f["alpha"]
        
        dt = t - f["t0"]
        fx = f["cx"] + f["drift_rx"] * math.sin(f["drift_wx"] * dt + f["drift_ph"])
        fy = f["cy"] + f["drift_ry"] * math.cos(f["drift_wy"] * dt + f["drift_ph"])
        
        cr, cg, cb = f["color"]
        for si, sp in enumerate(f["spots"]):
            ph = f["drift_ph"] + si * 2.1
            sx = fx + sp["off_x"] * math.sin(0.5 * dt + ph)
            sy = fy + sp["off_y"] * math.cos(0.7 * dt + ph)
            r = sp["radius"] * (1 + 0.15 * math.sin(2 * math.pi / 7 * dt + si * 1.7))
            sz = int(r * 2)
            if sz < 64: sz = 64
            tpl = _get_flare_template(512).resize((sz, sz), Image.BILINEAR)
            alpha_scaled = tpl.point(lambda x: int(x * a))
            tinted = Image.new("RGBA", tpl.size, (cr, cg, cb, 0))
            tinted.putalpha(alpha_scaled)
            left = int(sx - r)
            top = int(sy - r)
            canvas.paste(tinted, (left, top), tinted)
    
    return canvas.convert("RGB")

# ===== 全曲排期(能量分段)=====
def bph_at(t):
    if t < 60: return 4
    if t < 119: return 3
    if t < 128: return 4
    if t < 190: return 3
    if t < 198: return 4
    if t < 255: return 3
    return 4
MOVE = {4: 0.42, 3: 0.34}
def _is_portrait(p):
    try:
        w, h = Image.open(p).size; return h > w * 1.02
    except Exception:
        return False

# 竖图两两并成一个单元(框内并排), 横图各自单独; 单元打乱(固定种子, 分段渲染一致)
_ports = [p for p in HERO_IMGS if _is_portrait(p)]
_lands = [p for p in HERO_IMGS if not _is_portrait(p)]
imgcycle = [_ports[i:i + 2] for i in range(0, len(_ports), 2)] + [[p] for p in _lands]
random.shuffle(imgcycle); ic = 0
def next3():
    global ic
    out = [imgcycle[(ic + k) % len(imgcycle)] for k in range(3)]; ic += 3; return out
v_tr = ["flash", "zoom", "dissolve", "rotate_in", "diagonal_wipe", "blur_dissolve"]; c_tr = ["whip", "dissolve", "rotate_in", "blur_dissolve"]
HALF = 0.5
chunks = []
DUR = SONG_DUR; NFRAMES = int(DUR * FPS)

def build_song():
    """构建全曲分段(含每段场景与转场)并生成光斑。导入时不执行，渲染前调用。带加载进度输出。"""
    global chunks, DUR, NFRAMES
    import time as _t
    # 先排期(不建场景)得到总段数, 便于显示进度
    plan = []
    vi = ci = 0
    bi = 0
    while bi + 3 * bph_at(BEATS[min(bi, len(BEATS) - 1)]) < len(BEATS):
        bph = bph_at(BEATS[bi]); lands = [BEATS[bi], BEATS[bi + bph], BEATS[bi + 2 * bph]]
        endb = bi + 3 * bph
        if bph == 4: tr = v_tr[vi % len(v_tr)]; vi += 1
        else: tr = c_tr[ci % len(c_tr)]; ci += 1
        plan.append((bph, lands, bi, endb, tr))
        bi = endb
    total = len(plan)
    chunks = []
    t0 = _t.time()
    print("加载场景中(共 %d 段)..." % total, flush=True)
    for idx, (bph, lands, b0, endb, tr) in enumerate(plan):
        chunks.append(dict(scene=Scene(next3(), random.Random(1000 + b0)), lands=lands,
                           move=MOVE[bph], start=BEATS[b0], end=BEATS[endb], trans=tr))
        el = _t.time() - t0
        rate = (idx + 1) / el if el > 0 else 0
        eta = (total - idx - 1) / rate if rate > 0 else 0
        sys.stdout.write("\r  加载场景 [%d/%d] %.0f%%  %.1fs  ETA %.0fs   " % (
            idx + 1, total, (idx + 1) / total * 100, el, eta))
        sys.stdout.flush()
    print(flush=True)
    _generate_flares()
    print("光斑生成完成。", flush=True)
    DUR = SONG_DUR; NFRAMES = int(DUR * FPS)
    return chunks
def frame_at(t):
    cur = chunks[-1]
    for c in chunks:
        if c["start"] <= t < c["end"]: cur = c; break
    for j in range(1, len(chunks)):
        tc = chunks[j]["start"]
        if abs(t - tc) <= HALF:
            A, B = chunks[j - 1], chunks[j]
            # 关键: fa/fb 按当前时间 t 渲染(而非冻结在 tc), 否则转场窗口内场景静止 -> 进/出转场时卡顿
            bx, by, bz = breath(t)
            cam_a = list(cam_in_chunk(A["scene"], A["lands"], t, A["move"]))
            cam_a[0] -= bx; cam_a[1] -= by; cam_a[2] -= bz
            cam_b = list(cam_in_chunk(B["scene"], B["lands"], t, B["move"]))
            cam_b[0] -= bx; cam_b[1] -= by; cam_b[2] -= bz
            fa = render(A["scene"], cam_a, t)
            fb = render(B["scene"], cam_b, t)
            fa = _composite_flares(fa, t)
            fb = _composite_flares(fb, t)
            return transition(B["trans"], fa, fb, t, tc, HALF)
    bx, by, bz = breath(t)
    cam = cam_in_chunk(cur["scene"], cur["lands"], t, cur["move"])
    cam = list(cam); cam[0] -= bx; cam[1] -= by; cam[2] -= bz
    return _composite_flares(render(cur["scene"], cam, t), t)

# ----------------------------------------------------------------------------
# 多进程并行渲染(按 chunk 独立加载 + 渲染)
# ----------------------------------------------------------------------------
def _plan_chunks():
    """只排期(不建场景), 返回 [(bph, lands, b0, endb, tr), ...]，与 build_song 顺序一致。"""
    plan = []
    vi = ci = 0; bi = 0
    while bi + 3 * bph_at(BEATS[min(bi, len(BEATS) - 1)]) < len(BEATS):
        bph = bph_at(BEATS[bi]); lands = [BEATS[bi], BEATS[bi + bph], BEATS[bi + 2 * bph]]
        endb = bi + 3 * bph
        if bph == 4: tr = v_tr[vi % len(v_tr)]; vi += 1
        else: tr = c_tr[ci % len(c_tr)]; ci += 1
        plan.append((bph, lands, bi, endb, tr))
        bi = endb
    return plan


def _build_chunk(j, plan):
    """独立构建第 j 段场景(不依赖 next3 的全局游标; 与顺序构建等价)。"""
    bph, lands, b0, endb, tr = plan[j]
    L = len(imgcycle)
    units = [imgcycle[(3 * j + k) % L] for k in range(3)]
    return dict(scene=Scene(units, random.Random(1000 + b0)), lands=lands,
                move=MOVE[bph], start=BEATS[b0], end=BEATS[endb], trans=tr)


def _chunk_frame_range(j, plan, nframes):
    """第 j 段 worker 负责的帧区间 [lo, hi): 入场转场窗口 + 段主体。"""
    half_f = int(round(HALF * FPS)); N = len(plan)
    def bf(k): return int(round(BEATS[plan[k][2]] * FPS))
    lo = 0 if j == 0 else bf(j) - half_f
    hi = nframes if j == N - 1 else bf(j + 1) - half_f
    return lo, hi


def _block_ranges(N, k):
    """把 [0,N) 段切成 k 个连续区块, 尽量均匀。返回 [(c_lo, c_hi), ...]。"""
    k = max(1, min(k, N))
    base, rem = divmod(N, k)
    ranges = []; lo = 0
    for w in range(k):
        sz = base + (1 if w < rem else 0)
        ranges.append((lo, lo + sz)); lo += sz
    return ranges


def _render_block_worker(args):
    """worker: 顺序构建本区块的段(段内复用前一段做转场, 每个场景只建一次), 渲染区块帧区间。"""
    global chunks, _flares
    c_lo, c_hi, plan, out_dir, nframes, resume = args
    N = len(plan)
    _HERO_REF.clear(); _flares = []; _generate_flares()        # 光斑(seed 42, 各进程一致)
    first = max(0, c_lo - 1)                                    # 含前一段(入场转场需要)
    chunks = [_build_chunk(j, plan) for j in range(first, c_hi)]
    half_f = int(round(HALF * FPS))
    def bf(k): return int(round(BEATS[plan[k][2]] * FPS))
    lo = 0 if c_lo == 0 else bf(c_lo) - half_f
    hi = nframes if c_hi == N else bf(c_hi) - half_f
    made = 0
    for f in range(lo, hi):
        outp = out_dir + "/f%05d.jpg" % f
        if resume and os.path.exists(outp):
            continue
        frame_at(f / FPS).save(outp, quality=88)
        made += 1
        if made % 50 == 0:
            print("    [段%d~%d] 已渲 %d/%d" % (c_lo, c_hi - 1, made, hi - lo), flush=True)
    return (c_lo, c_hi, lo, hi, made)


def render_parallel(out_dir, nproc=None, resume=False):
    import multiprocessing as mp, time as _t
    plan = _plan_chunks(); N = len(plan)
    nframes = int(SONG_DUR * FPS)
    nproc = min(nproc or os.cpu_count() or 4, N)
    os.makedirs(out_dir, exist_ok=True)
    blocks = _block_ranges(N, nproc)
    print("并行渲染: %d 段 / %d 进程(每进程一个连续区块, 场景仅构建一次, 边界段重叠 %d 次) / 共 %d 帧 -> %s"
          % (N, nproc, max(0, len(blocks) - 1), nframes, out_dir), flush=True)
    args = [(c_lo, c_hi, plan, out_dir, nframes, resume) for (c_lo, c_hi) in blocks]
    t0 = _t.time(); done = 0
    with mp.Pool(nproc) as pool:
        for (c_lo, c_hi, lo, hi, made) in pool.imap_unordered(_render_block_worker, args):
            done += 1; el = _t.time() - t0
            eta = (len(blocks) - done) / (done / el) if done and el > 0 else 0
            print("  区块[段%d~%d] 完成 (f%d..f%d, 渲染 %d 帧)  [%d/%d 区块]  已用 %.0fs  ETA %.0fs"
                  % (c_lo, c_hi - 1, lo, hi, made, done, len(blocks), el, eta), flush=True)
    print("并行渲染完成: %s (%d 帧)" % (out_dir, nframes), flush=True)


if __name__ == "__main__":
    import time as _time
    OUT = os.environ.get("OUT_DIR", "full360")
    resume = os.environ.get("ALBUM_RESUME") == "1"
    if len(sys.argv) > 1 and sys.argv[1] == "mp":
        # 并行: python album_full.py mp [进程数]
        nproc = int(sys.argv[2]) if len(sys.argv) > 2 else None
        render_parallel(OUT, nproc=nproc, resume=resume)
    else:
        # 顺序: python album_full.py [起始帧] [结束帧]
        build_song()
        os.makedirs(OUT, exist_ok=True)
        s = int(sys.argv[1]) if len(sys.argv) > 1 else 0
        e = int(sys.argv[2]) if len(sys.argv) > 2 else NFRAMES
        total = min(e, NFRAMES) - s
        if s == 0: print("chunks", len(chunks), "NFRAMES", NFRAMES, "DUR %.1f" % DUR)
        t0 = _time.time(); done = 0; made = 0
        for f in range(s, min(e, NFRAMES)):
            outp = OUT + "/f%05d.jpg" % f
            if resume and os.path.exists(outp):
                done += 1
                sys.stdout.write("\r  渲染 [%d/%d] %.1f%%  (跳过 f%05d)        " % (done, total, done / total * 100, f)); sys.stdout.flush()
                continue
            frame_at(f / FPS).save(outp, quality=88)
            done += 1; made += 1
            elapsed = _time.time() - t0
            rate = made / elapsed if elapsed > 0 else 0
            eta = (total - done) / rate if rate > 0 else 0
            sys.stdout.write("\r  渲染 f%05d  [%d/%d] %.1f%%  %.1f fps  ETA %.0fs   " % (
                f, done, total, done / total * 100, rate, eta)); sys.stdout.flush()
        print(flush=True)
        print("rendered", s, min(e, NFRAMES))
