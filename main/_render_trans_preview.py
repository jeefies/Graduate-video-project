# -*- coding: utf-8 -*-
"""强制指定转场，渲染干净的转场预览（每种转场用同一对前后画面 A/B）。
取前两个 chunk 作为 A/B，在它们的边界处对每种转场扫过 [tc-HALF, tc+HALF]。"""
import os, tempfile, random as _r
from PIL import Image

ns = {"__file__": "album_full.py"}
exec(open("album_full.py", encoding="utf-8").read().split("if __name__")[0], ns)
BEATS = ns["BEATS"]; bph_at = ns["bph_at"]; Scene = ns["Scene"]; next3 = ns["next3"]
MOVE = ns["MOVE"]; FPS = ns["FPS"]; render = ns["render"]; cam_in_chunk = ns["cam_in_chunk"]
breath = ns["breath"]; _bs = ns["_breath_shift"]; _cf = ns["_composite_flares"]
transition = ns["transition"]; HALF = ns["HALF"]
ns["chunks"] = []          # 供 _composite_flares/transition 用不到 chunks，这里仅占位
ns["_generate_flares"]()   # 生成光斑(全程一致)

def mkchunk(bi):
    bph = bph_at(BEATS[bi]); lands = [BEATS[bi], BEATS[bi + bph], BEATS[bi + 2 * bph]]
    endb = bi + 3 * bph
    return dict(scene=Scene(next3(), _r.Random(1000 + bi)), lands=lands,
                move=MOVE[bph], start=BEATS[bi], end=BEATS[endb]), endb

A, endb0 = mkchunk(0)
B, _ = mkchunk(endb0)
tc = B["start"]

# 边界处的前后画面 A/B（与 frame_at 一致：含 breath + flares）
bx, by, bz = breath(tc)
cam_a = list(cam_in_chunk(A["scene"], A["lands"], tc, A["move"])); cam_a[2] -= bz
cam_b = list(cam_in_chunk(B["scene"], B["lands"], tc, B["move"])); cam_b[2] -= bz
fa = _cf(_bs(render(A["scene"], cam_a, tc), bx, by), tc)
fb = _cf(_bs(render(B["scene"], cam_b, tc), bx, by), tc)

KINDS = ["flash", "zoom", "whip", "dissolve", "rotate_in", "diagonal_wipe", "blur_dissolve"]
root = os.path.join(tempfile.gettempdir(), "trans_preview")
nframes = int(round(2 * HALF * FPS))   # 整个转场窗口的帧数
for kind in KINDS:
    d = os.path.join(root, kind); os.makedirs(d, exist_ok=True)
    for i in range(nframes):
        t = tc - HALF + i / FPS
        transition(kind, fa, fb, t, tc, HALF).save(os.path.join(d, "f%03d.jpg" % i), quality=92)
    print("rendered", kind, nframes, "frames")
print("ROOT", root)
