import os
from PIL import Image
import numpy as np

frame_dir = "./output/frames"
frames = sorted([f for f in os.listdir(frame_dir) if f.endswith(".png")])

for i, frame_name in enumerate(frames[:10]):
    img_path = os.path.join(frame_dir, frame_name)
    img = Image.open(img_path).convert("RGB")
    arr = np.array(img)
    
    # 计算每一行接近白色的比例 (R>240, G>240, B>240)
    white_mask = (arr[:, :, 0] > 240) & (arr[:, :, 1] > 240) & (arr[:, :, 2] > 240)
    white_ratio_per_row = np.mean(white_mask, axis=1)
    
    # 找到第一个非纯白行和最后一个非纯白行
    non_white_rows = np.where(white_ratio_per_row < 0.9)[0]
    if len(non_white_rows) > 0:
        top_content = non_white_rows[0]
        bottom_content = non_white_rows[-1]
    else:
        top_content = 0
        bottom_content = 720
        
    print(f"Frame {i+1} ({frame_name}): Top content at row {top_content}, Bottom content at row {bottom_content}")
