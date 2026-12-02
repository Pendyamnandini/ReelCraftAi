import textwrap

import numpy as np
from PIL import Image, ImageColor, ImageDraw, ImageFont


def palette_for(style):
    return style.get("palette", ["#24164b", "#aa86ff", "#57e4d1"])


def font(size):
    for path in ("DejaVuSans-Bold.ttf", "C:/Windows/Fonts/arialbd.ttf",
                 "/System/Library/Fonts/Supplemental/Arial Bold.ttf"):
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            pass
    return ImageFont.load_default(size=size)


def card(path, size, title, palette, index, total):
    width, height = size
    accent = ImageColor.getrgb(palette[1])
    base = np.array(ImageColor.getrgb(palette[0])) * .48
    y, x = np.mgrid[0:height, 0:width]
    fx, fy = x / width, y / height
    glow = np.exp(-((fx - (.22 if index % 2 else .78))**2 + (fy-.32)**2) * 6)
    rgb = np.clip(base + glow[..., None] * np.array(accent) * .36, 0, 255)
    img = Image.fromarray(rgb.astype(np.uint8))
    draw = ImageDraw.Draw(img, "RGBA")
    unit = min(width, height)
    margin = int(unit * .105)
    center = (width * (.70 if index % 2 == 0 else .30), height * .30)
    for step in range(7):
        radius = unit * (.15 + step * .042)
        cx, cy = center
        draw.ellipse((cx-radius, cy-radius, cx+radius, cy+radius),
                     outline=(*accent, 95-step*9), width=max(1, unit//550))
    for gx in range(margin, width-margin, max(10, unit//22)):
        for gy in range(margin, height-margin, max(10, unit//22)):
            draw.ellipse((gx, gy, gx+2, gy+2), fill=(*accent, 65))
    bar_y = height * .11
    draw.rounded_rectangle((margin, bar_y, width-margin, bar_y+unit*.006), radius=4, fill=(255,255,255,40))
    draw.rounded_rectangle((margin, bar_y, margin+(width-2*margin)*(index+1)/total, bar_y+unit*.006),
                           radius=4, fill=(*accent,255))
    caption = " ".join(title.split()[:18])
    base_size = int(unit * .078)
    lines = textwrap.wrap(caption, max(13, int((width-2*margin)/(base_size*.60))))[:5]
    face = font(base_size)
    while lines and max(face.getlength(line) for line in lines) > width-2*margin:
        base_size -= 2
        face = font(base_size)
    draw.multiline_text((margin, height*.40), "\n".join(lines), font=face, fill="#fffaff", spacing=int(unit*.013))
    img.save(path)
