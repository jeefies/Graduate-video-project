# -*- coding: utf-8 -*-
"""渲染前两个 chunk(frame 0~522)的预览，可断点续跑(带时间预算)。
帧写入本地临时目录，便于多次调用累积；齐了再用 ffmpeg 编码。"""
import time, os, tempfile, random as _r

NEED = 522
ns = {"__file__": "album_full.py"}
exec(open("album_full.py", encoding="utf-8").read().split("if __name__")[0], ns)

BEATS = ns["BEATS"]; bph_at = ns["bph_at"]; Scene = ns["Scene"]
next3 = ns["next3"]; MOVE = ns["MOVE"]; FPS = ns["FPS"]
v_tr = ns["v_tr"]; c_tr = ns["c_tr"]

# 按 build_song 的顺序只构建覆盖 [0, NEED] 所需的前几个 chunk
vi = ci = 0; chunks = []; bi = 0
while bi + 3 * bph_at(BEATS[min(bi, len(BEATS) - 1)]) < len(BEATS):
    bph = bph_at(BEATS[bi]); lands = [BEATS[bi], BEATS[bi + bph], BEATS[bi + 2 * bph]]
    endb = bi + 3 * bph
    if bph == 4: tr = v_tr[vi % len(v_tr)]; vi += 1
    else: tr = c_tr[ci % len(c_tr)]; ci += 1
    chunks.append(dict(scene=Scene(next3(), _r.Random(1000 + bi)), lands=lands,
                       move=MOVE[bph], start=BEATS[bi], end=BEATS[endb], trans=tr))
    bi = endb
    if BEATS[endb] * FPS > NEED + 30:   # 多建一个 chunk 以覆盖结尾转场
        break

ns["chunks"] = chunks
ns["_generate_flares"]()
frame_at = ns["frame_at"]

OUT = os.path.join(tempfile.gettempdir(), "chunk01_frames")
os.makedirs(OUT, exist_ok=True)
budget = float(os.environ.get("BUDGET", "33"))
t0 = time.time(); done = 0; made = 0
for f in range(NEED):
    p = os.path.join(OUT, "f%05d.jpg" % f)
    if os.path.exists(p):
        done += 1; continue
    frame_at(f / FPS).save(p, quality=90)
    done += 1; made += 1
    if time.time() - t0 > budget:
        break
print("chunks=%d  done=%d/%d  made_this_pass=%d  dir=%s" % (len(chunks), done, NEED, made, OUT))
