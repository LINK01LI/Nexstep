"""Rebrand title/template/outro cards without inventing a new product-version recording."""
from __future__ import annotations
import argparse
import subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageFilter

W, H = 1920, 1080
FONT = Path(r'C:\Windows\Fonts\msyh.ttc')
BOLD = Path(r'C:\Windows\Fonts\msyhbd.ttc')

def font(size: int, bold: bool = False):
    return ImageFont.truetype(str(BOLD if bold else FONT), size)

def center(draw, text, y, size, color='#F8FAFC', bold=False):
    box = draw.textbbox((0, 0), text, font=font(size, bold))
    draw.text(((W - box[2]) / 2, y), text, font=font(size, bold), fill=color)

def background():
    image = Image.new('RGB', (W, H), '#050B14')
    glow = Image.new('RGBA', (W, H))
    draw = ImageDraw.Draw(glow)
    draw.ellipse((220, 100, 1170, 1050), fill=(37, 99, 235, 65))
    draw.ellipse((1250, 500, 1900, 1120), fill=(15, 185, 129, 35))
    return Image.alpha_composite(image.convert('RGBA'), glow.filter(ImageFilter.GaussianBlur(180)))

def card_base(kicker, title):
    image = background()
    draw = ImageDraw.Draw(image)
    center(draw, kicker, 75, 27, '#93C5FD')
    center(draw, title, 128, 64, bold=True)
    return image, draw

def intro(icon):
    image = background()
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((600, 282, 1320, 342), radius=30, fill='#101F38', outline='#294D80', width=2)
    center(draw, '本地优先 · 开源 Windows 桌面工作台', 296, 25, '#93C5FD')
    logo = icon.resize((118, 118), Image.Resampling.LANCZOS)
    image.paste(logo, (606, 410), logo)
    draw.text((755, 409), 'Nexstep', font=font(88, True), fill='#F8FAFC')
    center(draw, '下一站 · 把简历留在本地，把时间留给面试本身', 594, 39, '#CBD5E1', True)
    center(draw, '真实功能界面演示 · 脱敏示例数据', 754, 25, '#64748B')
    return image

def resume(draw, x, y, name, accent, mode):
    draw.rounded_rectangle((x, y, x + 276, y + 440), radius=14, fill='#F8FAFC', outline=accent, width=3)
    if mode == 0:
        draw.rectangle((x, y, x + 83, y + 440), fill='#18181B')
    elif mode == 1:
        draw.rectangle((x, y, x + 276, y + 72), fill='#1D4ED8')
    elif mode == 4:
        draw.rectangle((x, y, x + 276, y + 7), fill='#17324D')
    for i in range(8):
        yy = y + 98 + i * 32
        xx = x + (104 if mode == 0 else 24)
        draw.rounded_rectangle((xx, yy, x + 244, yy + 8), radius=3, fill='#94A3B8' if i % 3 else accent)
    center_x = x + 138
    text_width = draw.textbbox((0, 0), name, font=font(24, True))[2]
    draw.text((center_x - text_width / 2, y + 466), name, font=font(24, True), fill='#E2E8F0')

def templates():
    image, draw = card_base('5 STUDIO TEMPLATES · 严格单页 A4', '5 套单页 A4 模板，所见即所得')
    for index, (name, accent) in enumerate([
        ('曜石双栏', '#3B82F6'), ('经典商务', '#1E3A8A'), ('通栏名片', '#2563EB'),
        ('学术极简', '#94A3B8'), ('底稿蓝 · 财会 ATS', '#17324D'),
    ]):
        resume(draw, 112 + index * 342, 275, name, accent, index)
    center(draw, '实习、项目、证书与技能按岗位重排，不虚构经历', 855, 28, '#94A3B8')
    return image

def outro(icon):
    image = background()
    draw = ImageDraw.Draw(image)
    logo = icon.resize((118, 118), Image.Resampling.LANCZOS)
    image.paste(logo, (901, 238), logo)
    center(draw, 'Nexstep（下一站）', 409, 78, bold=True)
    center(draw, '本地优先的开源 AI 求职工作台', 544, 36, '#94A3B8')
    draw.rounded_rectangle((477, 688, 1443, 776), radius=18, fill='#2563EB')
    center(draw, 'link01li.github.io/Nexstep', 708, 35, bold=True)
    center(draw, 'GitHub · LINK01LI/Nexstep', 857, 26, '#FBBF24')
    return image

def render_segment(image, duration, output, fade=True):
    filters = 'fade=t=in:st=0:d=0.25,fade=t=out:st=' + f'{duration - 0.25:.2f}' + ':d=0.25' if fade else 'null'
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-loop', '1', '-i', str(image),
        '-f', 'lavfi', '-i', 'anullsrc=channel_layout=stereo:sample_rate=48000',
        '-t', str(duration), '-vf', filters, '-r', '30', '-c:v', 'libx264', '-preset', 'fast',
        '-crf', '19', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '192k', str(output)], check=True)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--icon', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    icon = Image.open(args.icon).convert('RGBA')
    intro_image = intro(icon)
    intro_image.convert('RGB').save(args.output / 'poster.png')
    for name, image, duration in [('intro', intro_image, 4.2), ('templates', templates(), 5.5), ('outro', outro(icon), 7.0)]:
        image.convert('RGB').save(args.output / f'{name}.png')
        render_segment(args.output / f'{name}.png', duration, args.output / f'{name}.mp4')
    print(args.output)

if __name__ == '__main__':
    main()
