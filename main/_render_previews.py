import sys, os
sys.path.insert(0, os.path.dirname(__file__))
exec(open(os.path.join(os.path.dirname(__file__), 'album_full.py')).read().split('if __name__')[0])

segments = [
    (0, 34, "flash"),
    (233, 293, "zoom"),
    (492, 552, "dissolve"),
    (752, 812, "rotate_in"),
    (1011, 1071, "diagonal_wipe"),
    (1270, 1330, "blur_dissolve"),
    (1788, 1848, "whip"),
]

for s, e, name in segments:
    outdir = os.path.join(os.path.dirname(__file__), "preview_seg", name)
    os.makedirs(outdir, exist_ok=True)
    total = e - s
    for i, f in enumerate(range(s, e)):
        frame_at(f / FPS).save(os.path.join(outdir, "f%05d.jpg" % i), quality=88)
    print("done %s: %d frames" % (name, total))
