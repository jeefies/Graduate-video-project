import sys, os
sys.argv = ['camera_move.py', '7', 'preview']   # 360p, 复用更近间距的布局
import camera_move as cm
os.makedirs('prev360', exist_ok=True)
for f in range(cm.NFRAMES):
    cm.compose(f / cm.FPS).save('prev360/f%03d.jpg' % f, quality=90)
print('done', cm.NFRAMES, cm.W, cm.H, 'hero_pos', [(round(x),round(y)) for x,y in cm.hero_pos])
