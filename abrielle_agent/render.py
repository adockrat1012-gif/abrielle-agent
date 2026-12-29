"""Draws the feed post and story in the look of www.abrielle.co.za.

Cream page, Fraunces headline with a blue italic second line, Readex Pro text, coral accents and
the cat inside a big arch. Text never sits on top of the cat.
"""
import os
import re
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
FEED, TALL = (1080, 1350), (1080, 1920)

CREAM, WHITE = (255, 251, 248), (255, 255, 255)
BLACK, INK, GREY = (0, 0, 0), (46, 48, 49), (96, 99, 102)
BLUE, CORAL = (61, 111, 153), (243, 158, 156)
PINK, SKY, LINE = (251, 239, 239), (236, 244, 251), (236, 230, 226)

_EMOJI = re.compile("[\U0001F000-\U0001FFFF\u2600-\u27BF\uFE0F\u200D]+")


@lru_cache(None)
def font(kind, size):
    if kind in ("head", "italic"):
        f = ImageFont.truetype(str(ROOT / "fonts" / ("Fraunces.ttf" if kind == "head" else "Fraunces-Italic.ttf")), size)
        f.set_variation_by_axes([144, 400, 0, 0] if size > 56 else [30, 500, 0, 0])  # sturdier when small
    else:
        f = ImageFont.truetype(str(ROOT / "fonts/ReadexPro.ttf"), size)
        f.set_variation_by_axes([{"light": 300, "body": 400, "bold": 500}[kind], 0])
    return f


@lru_cache(None)
def logo(width):
    im = Image.open(ROOT / "assets/logo.png").convert("RGBA")
    return im.resize((width, round(im.height * width / im.width)), Image.LANCZOS)


def _fit(text, kind, max_w, start, minimum):
    size = start
    while size > minimum and font(kind, size).getlength(text) > max_w:
        size -= 2
    return font(kind, size)


def _wrap(text, f, max_w):
    lines = [""]
    for w in text.split():
        t = f"{lines[-1]} {w}".strip()
        if f.getlength(t) <= max_w or not lines[-1]:
            lines[-1] = t
        else:
            lines.append(w)
    return lines


def _mask(size, radii, scale=3):
    """Anti-aliased rounded rectangle; radii = (top, bottom)."""
    w, h = size[0] * scale, size[1] * scale
    m = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(m)
    top, bottom = radii[0] * scale, radii[1] * scale
    d.rounded_rectangle([0, 0, w - 1, h - 1 + bottom], top, fill=255, corners=(True, True, False, False))
    low = Image.new("L", (w, h), 0)
    ImageDraw.Draw(low).rounded_rectangle([0, -bottom, w - 1, h - 1], bottom, fill=255, corners=(False, False, True, True))
    return ImageChops.darker(m, low).resize(size, Image.LANCZOS)


def _panel_shape(size):
    return _mask(size, (min(size[0] // 2, int(size[1] * 0.46), 330), 48))


def crop_to(photo, size):
    """Crop around the cat's face, without enlarging small photos more than needed."""
    im, face = photo["image"], photo["face"]
    w, h = im.size
    ratio = size[0] / size[1]
    full_w = min(w, h * ratio)
    cx, cy, fw = face or (0.5, 0.42, 0.3)
    cw = min(full_w, max(fw * w * (4.6 if ratio > 1.2 else 3.6), size[0] / 1.7))
    ch = cw / ratio
    x = min(max(cx * w - cw / 2, 0), w - cw)
    y = min(max(cy * h - ch * 0.42, 0), h - ch)
    return im.resize(size, Image.LANCZOS, box=(x, y, x + cw, y + ch))


def _shadow(img, box, radius, strength=26, blur=22, dy=12):
    lay = Image.new("L", img.size, 0)
    ImageDraw.Draw(lay).rounded_rectangle([box[0], box[1] + dy, box[2], box[3] + dy], radius, fill=strength)
    img.paste(Image.new("RGB", img.size, (120, 80, 70)), (0, 0), lay.filter(ImageFilter.GaussianBlur(blur)))


def _paw(d, x, y, s, col):
    """The small paw from the logo, s = overall size."""
    for ox, oy, rx, ry in ((.14, .40, .12, .16), (.37, .18, .12, .17), (.63, .18, .12, .17), (.86, .40, .12, .16)):
        d.ellipse([x + (ox - rx) * s, y + (oy - ry) * s, x + (ox + rx) * s, y + (oy + ry) * s], fill=col)
    d.ellipse([x + .24 * s, y + .44 * s, x + .76 * s, y + .94 * s], fill=col)


def _eyebrow(d, x, y, text, size=26):
    f = font("bold", size)
    d.rectangle([x, y + size * 0.55, x + 54, y + size * 0.55 + 3], fill=CORAL)
    x += 74
    for ch in text.upper():
        d.text((x, y), ch, font=f, fill=BLUE)
        x += f.getlength(ch) + 3.2


def _headline(d, x, y, lines, max_w, start):
    f1, f2 = _fit(lines[0], "head", max_w, start, 48), _fit(lines[1], "italic", max_w, start, 48)
    size = min(f1.size, f2.size) if abs(f1.size - f2.size) < 14 else None
    if size:
        f1, f2 = font("head", size), font("italic", size)
    d.text((x, y), lines[0], font=f1, fill=BLACK, anchor="ls")
    y2 = y + int(max(f1.size, f2.size) * 1.08)
    d.text((x, y2), lines[1], font=f2, fill=BLUE, anchor="ls")
    return y2


def _place_photo(img, photo, box):
    """Photo in the arch."""
    size = (box[2] - box[0], box[3] - box[1])
    shape = _panel_shape(size)
    img.paste(crop_to(photo, size), box[:2], shape)
    # A hairline so white studio backgrounds still show the arch.
    edge = ImageChops.subtract(shape, shape.filter(ImageFilter.MinFilter(5)))
    img.paste(Image.new("RGB", size, LINE), box[:2], edge)


def _pill(img, d, cx, y, text, size=36, fill=CORAL, col=INK):
    f = font("bold", size)
    w = f.getlength(text) + size * 2.2
    h = int(size * 2.1)
    _shadow(img, (cx - w / 2, y, cx + w / 2, y + h), h // 2, 40, 16, 8)
    d.rounded_rectangle([cx - w / 2, y, cx + w / 2, y + h], h // 2, fill=fill)
    d.text((cx, y + h / 2), text, font=f, fill=col, anchor="mm")
    return y + h


def feed(post, photo):
    img = Image.new("RGB", FEED, CREAM)
    d = ImageDraw.Draw(img)
    m = 64
    lg = logo(230)
    img.paste(lg, (FEED[0] - m - lg.width, 46), lg)
    _eyebrow(d, m, 78, post["tag"])
    y = _headline(d, m, 238, post["headline"], FEED[0] - 2 * m, 104)

    tip_h, gap, n = 104, 14, len(post["tips"])
    tips_top = FEED[1] - 54 - n * tip_h - (n - 1) * gap
    box = (m, y + 52, FEED[0] - m, tips_top - 30)
    _place_photo(img, photo, box)
    for i, (title, text) in enumerate(post["tips"]):
        ty = tips_top + i * (tip_h + gap)
        b = (m, ty, FEED[0] - m, ty + tip_h)
        _shadow(img, b, 28, 18, 14, 6)
        d.rounded_rectangle(b, 28, fill=WHITE, outline=LINE, width=2)
        d.ellipse([m + 20, ty + 20, m + 84, ty + 84], fill=PINK if i % 2 == 0 else SKY)
        _paw(d, m + 35, ty + 35, 34, CORAL if i % 2 == 0 else BLUE)
        room = FEED[0] - 2 * m - 130
        d.text((m + 106, ty + 45), title, font=_fit(title, "head", room, 38, 28), fill=BLACK, anchor="ls")
        d.text((m + 106, ty + 82), text, font=_fit(text, "body", room, 29, 22), fill=GREY, anchor="ls")
    return img


def story(post, photo):
    """Text stays clear of Instagram's bars at the top and bottom."""
    img = Image.new("RGB", TALL, CREAM)
    d = ImageDraw.Draw(img)
    m = 72
    lg = logo(300)
    img.paste(lg, ((TALL[0] - lg.width) // 2, 210), lg)
    _eyebrow(d, m, 364, post["tag"], 28)
    y = _headline(d, m, 536, post["headline"], TALL[0] - 2 * m, 116)
    box = (m, y + 56, TALL[0] - m, 1370)
    _place_photo(img, photo, box)
    title, text = post["tips"][0]
    b = (m + 40, 1290, TALL[0] - m - 40, 1450)
    _shadow(img, b, 40, 34, 22, 10)
    d.rounded_rectangle(b, 40, fill=WHITE)
    room = b[2] - b[0] - 80
    d.text((540, b[1] + 68), title, font=_fit(title, "head", room, 50, 34), fill=BLACK, anchor="ms")
    d.text((540, b[1] + 120), text, font=_fit(text, "body", room, 34, 24), fill=GREY, anchor="ms")
    _pill(img, d, 540, 1500, "More tips on our page" if post["cat"] is None else "Meet our family")
    return img


def ffmpeg():
    if os.getenv("FFMPEG"):
        return os.environ["FFMPEG"]
    return "ffmpeg"


def render_post(post, photos, out: Path):
    """photos: feed, story. Reels are made by video.py, from real video only."""
    feed(post, photos[0]).save(out / "feed.jpg", quality=93)
    story(post, photos[1]).save(out / "story.jpg", quality=93)
