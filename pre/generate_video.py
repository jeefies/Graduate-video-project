# -*- coding: utf-8 -*-
"""
毕业季照片墙视频生成器
适用于：大量 4:3 或 16:9 横图，分段（每段 3 张）自动生成视差滚动相册
"""

import os
import glob
import random
import inspect
from pathlib import Path

import yaml
import numpy as np
from PIL import Image, ImageFilter, ImageDraw
from moviepy import (
    ImageClip,
    ColorClip,
    TextClip,
    AudioFileClip,
    CompositeVideoClip,
    concatenate_videoclips,
    vfx,
)


# =============================================================================
# 工具函数
# =============================================================================

def load_images(input_dir):
    """读取并排序输入文件夹中的所有图片。"""
    exts = ("*.jpg", "*.jpeg", "*.png", "*.bmp", "*.webp")
    files = []
    for ext in exts:
        files.extend(glob.glob(os.path.join(input_dir, ext)))
        files.extend(glob.glob(os.path.join(input_dir, ext.upper())))
    files = sorted(set(files), key=lambda x: os.path.basename(x))
    if len(files) < 6:
        raise ValueError(f"照片数量不足，至少需要 6 张，当前只有 {len(files)} 张")
    return files


def add_photo_frame(img_array, frame_width=20, shadow=True):
    """给照片加白色相框和轻微阴影。"""
    img = Image.fromarray(img_array)
    w, h = img.size

    # 白色边框
    framed = Image.new("RGB", (w + 2 * frame_width, h + 2 * frame_width), (255, 255, 255))
    framed.paste(img, (frame_width, frame_width))

    # 细灰线
    draw = ImageDraw.Draw(framed)
    draw.rectangle(
        [0, 0, framed.width - 1, framed.height - 1],
        outline=(220, 220, 220),
        width=2,
    )

    if shadow:
        # 用高斯模糊模拟柔和阴影
        shadow_img = Image.new(
            "RGBA", (framed.width + 30, framed.height + 30), (0, 0, 0, 0)
        )
        shadow_mask = Image.new("L", shadow_img.size, 0)
        shadow_draw = ImageDraw.Draw(shadow_mask)
        shadow_draw.rectangle(
            [15, 15, 15 + framed.width, 15 + framed.height], fill=80
        )
        shadow_mask = shadow_mask.filter(ImageFilter.GaussianBlur(8))

        shadow_img.paste((0, 0, 0), (0, 0), shadow_mask)
        shadow_img.paste(framed, (10, 10))
        return np.array(shadow_img.convert("RGB"))

    return np.array(framed)


def prepare_image(img_path, target_w, target_h, add_frame=True):
    """
    将单张图片缩放到目标框内，保持比例，不足部分留白。
    4:3 图片放在 16:9 框里会自然出现左右白边，符合相册效果。
    """
    with Image.open(img_path) as img:
        img = img.convert("RGB")
        ratio = img.width / img.height
        box_ratio = target_w / target_h

        if ratio > box_ratio:
            disp_w = target_w
            disp_h = int(target_w / ratio)
        else:
            disp_h = target_h
            disp_w = int(target_h * ratio)

        img = img.resize((disp_w, disp_h), Image.LANCZOS)
        canvas = Image.new("RGB", (target_w, target_h), (255, 255, 255))
        x = (target_w - disp_w) // 2
        y = (target_h - disp_h) // 2
        canvas.paste(img, (x, y))

    arr = np.array(canvas)
    if add_frame:
        arr = add_photo_frame(arr, frame_width=18)
    return arr


def get_photo_size(img_path):
    """读取图片尺寸。"""
    with Image.open(img_path) as img:
        return img.size


# =============================================================================
# 背景层：虚化的照片墙，带视差移动
# =============================================================================

def create_background_layer(photo_paths, duration, w, h, blur, opacity):
    """生成一层缓慢移动、虚化的背景照片。"""
    clips = []
    for i, path in enumerate(photo_paths):
        with Image.open(path) as img:
            img = img.convert("RGB")
            # 随机缩小到 1/4 ~ 1/3
            scale = random.uniform(0.25, 0.35)
            small = img.resize((int(w * scale), int(h * scale)), Image.LANCZOS)
            small = small.filter(ImageFilter.GaussianBlur(blur))
            arr = np.array(small)

        clip = ImageClip(arr).with_duration(duration).with_opacity(opacity)

        # 随机起始位置和运动方向
        start_x = random.randint(-int(w * 0.15), int(w * 0.7))
        start_y = random.randint(-int(h * 0.1), int(h * 0.6))
        dx = random.choice([-1, 1]) * random.uniform(50, 250)
        dy = random.choice([-1, 1]) * random.uniform(20, 80)

        def make_pos(sx, sy, ex, ey, dur):
            return lambda t: (sx + (ex - sx) * (t / dur), sy + (ey - sy) * (t / dur))

        clip = clip.with_position(make_pos(start_x, start_y, start_x + dx, start_y + dy, duration))
        clips.append(clip)

    bg = CompositeVideoClip(clips, size=(w, h)).with_duration(duration)
    return bg


# =============================================================================
# 模板：每段 3 张图的布局
# =============================================================================

def template_center_focus(photos, duration, w, h, bg_clip):
    """中间一张大图 + 上下角两张小图。"""
    main_w, main_h = int(w * 0.50), int(h * 0.50)
    main = ImageClip(prepare_image(photos[0], main_w, main_h)).with_duration(duration)
    main = main.with_position(("center", "center"))

    c1 = ImageClip(prepare_image(photos[1], int(w * 0.22), int(h * 0.22))).with_duration(duration)
    c1 = c1.with_effects([vfx.Rotate(random.uniform(-10, -4), expand=False)])
    c1 = c1.with_position((w * 0.04, h * 0.06))

    c2 = ImageClip(prepare_image(photos[2], int(w * 0.22), int(h * 0.22))).with_duration(duration)
    c2 = c2.with_effects([vfx.Rotate(random.uniform(4, 10), expand=False)])
    c2 = c2.with_position((w * 0.72, h * 0.62))

    return CompositeVideoClip([bg_clip, main, c1, c2], size=(w, h)).with_duration(duration)


def template_film_strip(photos, duration, w, h, bg_clip):
    """三张图排成一条水平胶片，整体从右向左滑过。
    先把三张图拼成一张宽图，再用单个 Clip 滑动，避免多张 Clip 出界导致 mask 错误。
    """
    photo_h = int(h * 0.50)
    gap = 60

    prepared = []
    total_width = 0
    for p in photos:
        pw, ph = get_photo_size(p)
        disp_w = int(photo_h * pw / ph)
        arr = prepare_image(p, disp_w, photo_h)
        prepared.append(arr)
        total_width += arr.shape[1] + gap
    total_width -= gap  # 去掉最后一个 gap

    # 垂直居中拼接
    strip_h = max(arr.shape[0] for arr in prepared)
    strip = Image.new("RGB", (total_width, strip_h), (255, 255, 255))
    x_offset = 0
    for arr in prepared:
        img = Image.fromarray(arr)
        y_offset = (strip_h - img.height) // 2
        strip.paste(img, (x_offset, y_offset))
        x_offset += img.width + gap

    strip_arr = np.array(strip)
    strip_clip = ImageClip(strip_arr).with_duration(duration)

    # 起始：宽图右侧露出 100px；结束：宽图左侧露出 100px
    start_x = w - 100
    end_x = -(total_width - 100)

    def pos(t):
        progress = t / duration
        x = start_x + (end_x - start_x) * progress
        y = (h - strip_h) // 2
        return (x, y)

    strip_clip = strip_clip.with_position(pos)

    return CompositeVideoClip([bg_clip, strip_clip], size=(w, h)).with_duration(duration)


def template_polaroid_scatter(photos, duration, w, h, bg_clip):
    """三张拍立得风格照片散落分布，带轻微旋转。"""
    positions = [
        (w * 0.08, h * 0.10, random.uniform(-12, -5)),
        (w * 0.52, h * 0.06, random.uniform(5, 12)),
        (w * 0.28, h * 0.48, random.uniform(-8, 8)),
    ]

    clips = []
    for p, (x, y, rot) in zip(photos, positions):
        clip = ImageClip(prepare_image(p, int(w * 0.34), int(h * 0.34))).with_duration(duration)
        clip = clip.with_effects([vfx.Rotate(rot, expand=False)])
        clip = clip.with_position((x, y))
        clips.append(clip)

    return CompositeVideoClip([bg_clip] + clips, size=(w, h)).with_duration(duration)


def template_two_plus_one(photos, duration, w, h, bg_clip):
    """左侧一张大图，右侧上下两张小图。"""
    left = ImageClip(prepare_image(photos[0], int(w * 0.52), int(h * 0.70))).with_duration(duration)
    left = left.with_position((w * 0.03, "center"))

    tr = ImageClip(prepare_image(photos[1], int(w * 0.38), int(h * 0.32))).with_duration(duration)
    tr = tr.with_position((w * 0.58, h * 0.08))

    br = ImageClip(prepare_image(photos[2], int(w * 0.38), int(h * 0.32))).with_duration(duration)
    br = br.with_position((w * 0.58, h * 0.56))

    return CompositeVideoClip([bg_clip, left, tr, br], size=(w, h)).with_duration(duration)


TEMPLATES = {
    "center_focus": template_center_focus,
    "film_strip": template_film_strip,
    "polaroid_scatter": template_polaroid_scatter,
    "two_plus_one": template_two_plus_one,
}


def pick_template(template_name):
    """根据配置选择模板。"""
    if template_name == "random":
        return random.choice(list(TEMPLATES.values()))
    if template_name in TEMPLATES:
        return TEMPLATES[template_name]
    raise ValueError(f"未知模板: {template_name}，可用: {list(TEMPLATES.keys())} 或 random")


# =============================================================================
# 开头
# =============================================================================

def create_opening(photo_path, title, subtitle, duration, w, h, font_path):
    """开头：模糊背景 + 主图 + 标题文字。"""
    # 模糊背景
    with Image.open(photo_path) as img:
        img = img.convert("RGB").resize((w, h), Image.LANCZOS)
        blurred = np.array(img.filter(ImageFilter.GaussianBlur(20)))
    bg = ImageClip(blurred).with_duration(duration)

    # 主图
    main = ImageClip(prepare_image(photo_path, int(w * 0.55), int(h * 0.55))).with_duration(duration)
    main = main.with_position(("center", "center"))

    # 标题
    title_clip = TextClip(
        text=title,
        font=font_path,
        font_size=130,
        color="white",
        stroke_color="black",
        stroke_width=3,
        duration=duration,
    )
    title_clip = title_clip.with_position(("center", h * 0.20))
    title_clip = title_clip.with_effects([vfx.FadeIn(0.8)])

    # 副标题
    sub_clip = TextClip(
        text=subtitle,
        font=font_path,
        font_size=50,
        color="white",
        stroke_color="black",
        stroke_width=2,
        duration=duration,
    )
    sub_clip = sub_clip.with_position(("center", h * 0.74))
    sub_clip = sub_clip.with_effects([vfx.FadeIn(1.2)])

    return CompositeVideoClip([bg, main, title_clip, sub_clip], size=(w, h)).with_duration(duration)


# =============================================================================
# 主流程
# =============================================================================

def main():
    with open("config.yaml", "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)

    w, h = cfg["width"], cfg["height"]
    fps = cfg["fps"]
    input_dir = cfg["input_dir"]
    output_path = cfg["output"]
    audio_path = cfg.get("audio")
    font_path = cfg["font"]

    Path(output_path).parent.mkdir(parents=True, exist_ok=True)

    images = load_images(input_dir)
    print(f"共读取 {len(images)} 张照片")

    segments = []

    # 1. 开头
    opening = create_opening(
        images[0],
        cfg["title_text"],
        cfg["subtitle_text"],
        cfg["opening_duration"],
        w,
        h,
        font_path,
    )
    segments.append(opening)

    # 2. 中间段：每 3 张一组
    remaining = images[1:]
    group_count = len(remaining) // 3
    print(f"将生成 {group_count} 个中段")

    for idx in range(group_count):
        group = remaining[idx * 3 : (idx + 1) * 3]

        # 背景照片从非当前组的照片里随机选
        others = [p for p in images if p not in group]
        bg_paths = random.sample(others, min(cfg["bg_photo_count"], len(others)))

        bg_clip = create_background_layer(
            bg_paths,
            cfg["segment_duration"],
            w,
            h,
            cfg["bg_blur"],
            cfg["bg_opacity"],
        )

        template_fn = pick_template(cfg.get("template", "random"))
        seg = template_fn(group, cfg["segment_duration"], w, h, bg_clip)
        segments.append(seg)

    # 3. 拼接：从第二段开始加淡入，形成段间转场
    clips = [segments[0]]
    for seg in segments[1:]:
        clips.append(seg.with_effects([vfx.CrossFadeIn(cfg["transition_duration"])]))

    final = concatenate_videoclips(
        clips,
        method="compose",
        padding=-cfg["transition_duration"],
    )

    # 4. 加音频
    if audio_path and os.path.exists(audio_path):
        audio = AudioFileClip(audio_path)
        if audio.duration < final.duration:
            n_loops = int(final.duration / audio.duration) + 1
            audio = audio.loop(n=n_loops)
        audio = audio.with_duration(final.duration)
        final = final.with_audio(audio)
        print(f"已添加音频: {audio_path}")

    # 5. 输出
    print("开始渲染，请稍候...")
    final.write_videofile(
        output_path,
        fps=fps,
        codec="libx264",
        audio_codec="aac",
        threads=4,
        preset="medium",
    )
    print(f"完成: {output_path}")


if __name__ == "__main__":
    random.seed(42)  # 便于复现，想要随机可注释掉
    main()
