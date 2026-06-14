import json, math, random

BEATS = json.load(open(r"C:\Users\jeefy\Videos\Work\毕业典礼\video_project\beats.json"))["beats"]
FPS = 30

def bph_at(t):
    if t < 60: return 4
    if t < 119: return 3
    if t < 128: return 4
    if t < 190: return 3
    if t < 198: return 4
    if t < 255: return 3
    return 4

v_tr = ["flash", "zoom", "dissolve", "rotate_in", "diagonal_wipe", "blur_dissolve"]
c_tr = ["whip", "dissolve", "rotate_in", "blur_dissolve"]
vi = ci = 0
bi = 0
chunks = []
while bi + 3 * bph_at(BEATS[min(bi, len(BEATS) - 1)]) < len(BEATS):
    bph = bph_at(BEATS[bi])
    if bph == 4:
        tr = v_tr[vi % len(v_tr)]; vi += 1
    else:
        tr = c_tr[ci % len(c_tr)]; ci += 1
    cf = int(BEATS[bi] * FPS)
    chunks.append((bi, tr, cf))
    endb = bi + 3 * bph
    bi = endb

seen = {}
for bi_idx, tr, cf in chunks:
    if tr not in seen:
        seen[tr] = cf
        print('%s %d' % (tr, cf))

print('---')
print('All transitions:', len(seen), 'types')
for tr, cf in sorted(seen.items()):
    s = max(0, cf - 30)
    e = cf + 30
    print('render %d %d  -> preview_%s.mp4' % (s, e, tr))
