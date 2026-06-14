import os
from PIL import Image
import numpy as np

frame_dir = "./output/frames"
frames = sorted([f for f in os.listdir(frame_dir) if f.endswith(".png")])

for i, frame_name in enumerate(frames[:15]):
    img_path = os.path.join(frame_dir, frame_name)
    img = Image.open(img_path).convert("L") # Grayscale
    arr = np.array(img)
    
    # 计算每 72 行（1/10 屏幕）的平均亮度
    print(f"--- Frame {i+1} ({frame_name}) ---")
    for block in range(10):
        start_row = block * 72
        end_row = start_row + 72
        avg_brightness = np.mean(arr[start_row:end_row, :])
        bar_len = int((avg_brightness / 255) * 40)
        bar = "█" * bar_len + "░" * (40 - bar_len)
        print(f"Block {block:2d} (rows {start_row:3d}-{end_row:3d}): [{bar}] {avg_brightness:5.1f}")
