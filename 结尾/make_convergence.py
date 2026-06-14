import cv2
import numpy as np
import random
import math
import os
from pathlib import Path

# Config
SRC_DIR = "src"
LAST_PATH = "last.png"
MASK_PATH = "mask.png"
OUTPUT_PATH = "convergence.mp4"
TARGET_W = int(os.environ.get("CONV_W", "1920"))   # 输出分辨率(默认 1080p)
TARGET_H = int(os.environ.get("CONV_H", "1080"))

FPS = 30
MOVE_DURATION = 5.0
FADE_START = 4.0
FADE_DURATION = 2.0
TOTAL_DURATION = 7.0

TARGET_IMG_SIZE = 80
START_SCALE_MIN = 4.0
START_SCALE_MAX = 6.0
ARRIVAL_MASK_DURATION = 1.0

random.seed(42)
np.random.seed(42)

print("[1/3] Loading assets...")
last_img = cv2.imread(LAST_PATH, cv2.IMREAD_UNCHANGED)
if last_img is None:
    raise FileNotFoundError(f"Cannot load {LAST_PATH}")

if (last_img.shape[1], last_img.shape[0]) != (TARGET_W, TARGET_H):
    last_img = cv2.resize(last_img, (TARGET_W, TARGET_H),
                          interpolation=cv2.INTER_AREA if last_img.shape[1] > TARGET_W else cv2.INTER_LINEAR)
H, W = last_img.shape[:2]
print(f"  Resolution: {W}x{H}")

print("Loading mask.png...")
raw_mask = cv2.imread(MASK_PATH, cv2.IMREAD_GRAYSCALE)
if raw_mask is None:
    raise FileNotFoundError(f"Cannot load {MASK_PATH}")
if (raw_mask.shape[1], raw_mask.shape[0]) != (TARGET_W, TARGET_H):
    raw_mask = cv2.resize(raw_mask, (TARGET_W, TARGET_H), interpolation=cv2.INTER_NEAREST)

# Use raw stroke mask directly, without fill/dilate expansion
_, text_mask = cv2.threshold(raw_mask, 128, 255, cv2.THRESH_BINARY)

# Target points from mask
mask_coords = np.column_stack(np.where(text_mask > 128))
print(f"  Mask has {len(mask_coords)} pixels")

print(f"[2/3] Loading source images from {SRC_DIR}/ ...")
src_files = sorted(list(Path(SRC_DIR).glob("*")))
src_images = []
for fp in src_files:
    if fp.suffix.lower() not in ('.jpg','.jpeg','.png','.bmp','.webp'):
        continue
    img = cv2.imread(str(fp), cv2.IMREAD_UNCHANGED)
    if img is not None:
        src_images.append(img)

if not src_images:
    raise RuntimeError("No source images loaded")
print(f"  Loaded {len(src_images)} images")

# Determine how many positions we need (~100, loop images)
NUM_POSITIONS = 100
positions = []
for i in range(NUM_POSITIONS):
    img_idx = i % len(src_images)
    pt_idx = random.randint(0, len(mask_coords) - 1)
    ty, tx = mask_coords[pt_idx]
    positions.append((img_idx, tx, ty))

random.shuffle(positions)

# Build start positions
start_info = []
for (img_idx, tx, ty) in positions:
    angle = random.uniform(0, 2 * math.pi)
    diag = math.hypot(W, H)
    dist = random.uniform(diag * 1.5, diag * 3.0)
    sx = tx + math.cos(angle) * dist
    sy = ty + math.sin(angle) * dist
    scale = random.uniform(START_SCALE_MIN, START_SCALE_MAX)
    start_info.append({
        'img_idx': img_idx,
        'sx': sx, 'sy': sy,
        'tx': tx, 'ty': ty,
        'start_scale': scale
    })


def ease_out_cubic(t):
    return 1 - (1 - t) ** 3


def draw_image(canvas, img, cx, cy, scale, text_mask=None, mask_strength=0.0):
    """Resize and draw image around center (cx, cy) with given scale.
    Applies per-image text mask after arrival if mask_strength > 0."""
    if img.ndim == 3 and img.shape[2] == 4:
        h_img, w_img = img.shape[:2]
    else:
        h_img, w_img = img.shape[:2]
    
    target_w = max(8, int(TARGET_IMG_SIZE * scale))
    target_h = max(8, int(h_img * (target_w / w_img)))
    target_h = max(8, target_h)
    
    img_rs = cv2.resize(img, (target_w, target_h), interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR)
    
    half_w = target_w // 2
    half_h = target_h // 2
    
    x1 = int(cx - half_w)
    y1 = int(cy - half_h)
    x2 = x1 + target_w
    y2 = y1 + target_h
    
    if x2 <= 0 or y2 <= 0 or x1 >= W or y1 >= H:
        return canvas
    
    src_x1, src_y1 = 0, 0
    src_x2, src_y2 = target_w, target_h
    
    if x1 < 0:
        src_x1 -= x1
        x1 = 0
    if y1 < 0:
        src_y1 -= y1
        y1 = 0
    if x2 > W:
        src_x2 -= (x2 - W)
        x2 = W
    if y2 > H:
        src_y2 -= (y2 - H)
        y2 = H
    
    roi_w = x2 - x1
    roi_h = y2 - y1
    if roi_w <= 0 or roi_h <= 0:
        return canvas
    
    roi = canvas[y1:y2, x1:x1 + roi_w]
    tile = img_rs[src_y1:src_y1 + roi_h, src_x1:src_x1 + roi_w]
    
    if tile.shape[2] == 4:
        alpha = tile[:, :, 3:4] / 255.0
        rgb = tile[:, :, :3].astype(np.float32)
        blended = roi.astype(np.float32) * (1 - alpha) + rgb * alpha
    else:
        blended = tile.astype(np.float32)

    # Hard clip to mask boundary (no soft expansion)
    if mask_strength > 0 and text_mask is not None:
        m = text_mask[y1:y2, x1:x1 + roi_w].astype(np.float32) / 255.0
        m = np.clip(m, 0, 1)[:, :, np.newaxis]
        masked = blended * m + 255.0 * (1.0 - m)
        result = masked * mask_strength + blended * (1.0 - mask_strength)
        canvas[y1:y2, x1:x2] = np.clip(result, 0, 255).astype(np.uint8)
        return canvas
    
    canvas[y1:y2, x1:x2] = np.clip(blended, 0, 255).astype(np.uint8)
    return canvas


def apply_last_fade_radial(canvas, alpha, last_img, W, H):
    if alpha <= 0:
        return canvas
    if alpha >= 1.0:
        scale = max(W / last_img.shape[1], H / last_img.shape[0])
        nw = int(last_img.shape[1] * scale)
        nh = int(last_img.shape[0] * scale)
        resized = cv2.resize(last_img, (nw, nh))
        y_off, x_off = (nh - H) // 2, (nw - W) // 2
        cropped = resized[y_off:y_off + H, x_off:x_off + W]
        if cropped.shape[2] == 4:
            a = cropped[:, :, 3:4] / 255.0 * alpha
            rgb = cropped[:, :, :3]
            return np.clip(canvas.astype(np.float32) * (1 - a) + rgb.astype(np.float32) * a, 0, 255).astype(np.uint8)
        return np.clip(canvas.astype(np.float32) * (1 - alpha) + cropped.astype(np.float32) * alpha, 0, 255).astype(np.uint8)
    
    resized = cv2.resize(last_img, (W, H)) if last_img.shape[1] != W or last_img.shape[0] != H else last_img
    diag = math.hypot(W, H)
    radius = diag * 0.5 * alpha
    
    cy, cx = H // 2, W // 2
    Y, X = np.ogrid[:H, :W]
    dist = np.sqrt((X - cx) ** 2 + (Y - cy) ** 2)
    
    ring = 40
    fade_mask = np.clip((radius + ring - dist) / ring, 0, 1)
    fade_mask = cv2.GaussianBlur(fade_mask, (21, 21), 0)
    
    if resized.shape[2] == 4:
        img_alpha = resized[:, :, 3:4] / 255.0
        rgb = resized[:, :, :3].astype(np.float32)
    else:
        img_alpha = np.ones((H, W, 1), dtype=np.float32)
        rgb = resized.astype(np.float32)
    
    fade_3 = fade_mask[:, :, np.newaxis]
    combined_alpha = fade_3 * img_alpha * alpha
    
    canvas_f = canvas.astype(np.float32)
    result = canvas_f * (1 - combined_alpha) + rgb * combined_alpha
    return np.clip(result, 0, 255).astype(np.uint8)


# Video writer
fourcc = cv2.VideoWriter_fourcc(*'mp4v')
out = cv2.VideoWriter(OUTPUT_PATH, fourcc, FPS, (W, H))
if not out.isOpened():
    out = cv2.VideoWriter(OUTPUT_PATH, cv2.VideoWriter_fourcc(*'avc1'), FPS, (W, H))

total_frames = int(TOTAL_DURATION * FPS)
print(f"[3/3] Rendering {total_frames} frames ...")

for frame_idx in range(total_frames):
    t = frame_idx / FPS
    
    canvas = np.ones((H, W, 3), dtype=np.uint8) * 255
    
    for info in start_info:
        if t >= MOVE_DURATION:
            progress = 1.0
        else:
            raw = t / MOVE_DURATION
            progress = ease_out_cubic(raw)
        
        cx = info['sx'] + (info['tx'] - info['sx']) * progress
        cy = info['sy'] + (info['ty'] - info['sy']) * progress
        scale = info['start_scale'] + (1.0 - info['start_scale']) * progress
        
        # Mask only starts as this tile nears its target; no masking in mid-flight
        if progress < 0.75:
            mask_strength = 0.0
        else:
            mask_strength = max(0.0, min(1.0, (progress - 0.75) / 0.25))

        canvas = draw_image(canvas, src_images[info['img_idx']], cx, cy, scale, text_mask, mask_strength)
    
    if t >= FADE_START:
        alpha = min(1.0, (t - FADE_START) / FADE_DURATION)
    else:
        alpha = 0.0
    canvas = apply_last_fade_radial(canvas, alpha, last_img, W, H)
    
    out.write(canvas)
    
    if (frame_idx + 1) % 30 == 0:
        pct = (frame_idx + 1) / total_frames * 100
        print(f"  {frame_idx+1}/{total_frames} ({pct:.0f}%)")

out.release()
print("Done.")
print(f"Output: {OUTPUT_PATH}")
