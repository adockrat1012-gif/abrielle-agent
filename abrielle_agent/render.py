"""Draws the feed post and story.

The owner's look since 30 December 2026: one big photo that fills the picture, natural colour, two
short Fraunces lines above the cat and the logo. No boxes, no tip lists: the tips are in the caption.
Text never sits on top of the cat's face.
"""
import os
import re
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
FEED, TALL = (1080, 1350), (1080, 1920)

CREAM, WHITE = (255, 251, 248), (255, 255, 255)
BLACK, INK, GREY = (0, 0, 0), (46, 48, 49), (96, 99, 102)
BLUE = (61, 111, 153)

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


def _light(a):
    return (a * np.array([.299, .587, .114])).sum(2, keepdims=True)


def grade(im, face_box=None):
    """Natural, clean colour: soft fur detail, a deeper background, clear eyes. Coats must stay true to life."""
    a = np.asarray(im).astype(float) / 255
    if face_box:
        x0, y0, x1, y1 = (max(0, int(v)) for v in face_box)
        part = _light(a[y0:y1, x0:x1])
        if part.size and np.median(part) < .62:                  # a dark phone photo
            a = a ** max(.76, np.log(.66) / np.log(max(np.median(part), .05)))
    l = _light(a)
    hi = np.clip((l - .68) / .32, 0, 1)
    a = a * (1 - .10 * hi ** 1.2)                                # keep detail in white fur
    l = _light(a)
    soft = Image.fromarray((np.clip(l[..., 0], 0, 1) * 255).astype("uint8")).filter(ImageFilter.GaussianBlur(22))
    a = a + np.clip(l - np.asarray(soft).astype(float)[..., None] / 255, -.12, .12) * (.28 + .5 * hi)
    l = _light(a)
    a = np.clip(a - .22 * l * (1 - l) ** 2 * (1 - hi), 0, 1)
    l = _light(a)
    blue = np.clip((a[..., 2:] - a[..., :1] - .07) * 7, 0, 1)
    warm = np.clip((a[..., :1] - a[..., 2:] - .14) * 6, 0, 1)
    a = l + (a - l) * (1 + .10 * warm + .25 * blue)
    return Image.fromarray((np.clip(a, 0, 1) * 255).astype("uint8")).filter(ImageFilter.UnsharpMask(1.2, 40, 2))


def _white_logo(width):
    """The logo in white, with its pink paw."""
    lg = logo(width)
    p = np.asarray(lg).astype(int)
    out = np.full(p.shape, 255, "uint8")
    out[..., 3] = p[..., 3]
    out[(p[..., 0] - p[..., 2]) > 50, :3] = (255, 170, 168)
    return Image.fromarray(out, "RGBA")


def full_photo(photo, size, clear):
    """The cat fills the picture and the head starts below `clear`, so text above it never covers the cat.

    Photos without enough room above the head get more background on top. Returns (picture, plain
    light background?, how strong the shade behind the text must be)."""
    im = photo["image"]
    w, h = im.size
    W, H = size
    cx, cy, fw = photo["face"] or (.5, .42, .3)
    head = fw * w
    cw = min(w, max(head * 2.7, W / 1.9))
    s = max(W / cw, .70 * H / h)
    cw = W / s
    x = min(max(cx * w - cw / 2, 0), w - cw)
    top = clear - (cy * h - .80 * head) * s                       # canvas y of the photo's top edge
    if top + h * s < H:
        top = H - h * s
    y0 = max(0, -top / s)
    y1 = min(h, y0 + (H - max(top, 0)) / s)
    top = max(0, round(top))
    fx, fy, r = (cx * w - x) * s, (cy * h - y0) * s, head * s / 3
    pic = grade(im.resize((W, H - top), Image.LANCZOS, box=(x, y0, x + cw, y1)), (fx - r, fy - r, fx + r, fy + r))
    band = np.asarray(pic.crop((0, 0, W, max(40, min(clear - top, H - top) if top < clear else 40)))).astype(float)
    lum = _light(band)
    plain = np.abs(band - band.mean(0, keepdims=True).mean(1, keepdims=True)).mean() < 14
    light = bool(plain and lum.mean() > 165)
    if top:
        if plain:                                                 # carry the studio background upwards
            row = np.asarray(pic.crop((0, 0, W, 10)).resize((W, 1), Image.BOX)).astype(float)[0]
            k = 121
            row = np.stack([np.convolve(np.pad(row[:, c], k // 2, mode="edge"), np.ones(k) / k, "valid") for c in range(3)], 1)
            back, fade = np.repeat(row[None], H, 0), 60
        else:
            back, fade = np.tile(band.reshape(-1, 3).mean(0) * .36, (H, W, 1)), 240
        img = Image.fromarray(np.clip(back, 0, 255).astype("uint8"))
        m = (np.clip(np.arange(H - top) / fade, 0, 1) ** 1.2 * 255).astype("uint8")
        img.paste(pic, (0, top), Image.fromarray(np.repeat(m[:, None], W, 1)))
    else:
        img = pic
    if light:
        return img, True, 0
    if plain:
        return img, False, int(20 + lum.mean() * .45)
    return img, False, 60 if top else int(min(240, 70 + lum.mean() * .55 + lum.std() * 1.1))


def _poster(post, photo, size, y, start, clear, logo_w, logo_y, margin):
    img, light, dark = full_photo(photo, size, clear)
    W, H = size
    if dark:
        v = np.clip((clear + 70 - np.arange(H)) / 165, 0, 1) * dark
        img.paste(Image.new("RGB", size, (18, 18, 24)), (0, 0), Image.fromarray(np.repeat(v[:, None], W, 1).astype("uint8")))
    d = ImageDraw.Draw(img)
    lg = logo(logo_w) if light else _white_logo(logo_w)
    img.paste(lg, (W - margin - lg.width, logo_y), lg)
    same_row = logo_y + lg.height > y
    l1, l2 = post["headline"]
    f = min(_fit(l1, "head", W - 2 * margin - (lg.width + 60 if same_row else 0), start, 48).size,
            _fit(l2, "italic", W - 2 * margin, start, 48).size)
    d.text((margin, y), l1, font=font("head", f), fill=INK if light else WHITE)
    d.text((margin, y + int(f * 1.08)), l2, font=font("italic", f), fill=BLUE if light else WHITE)
    return img


def feed(post, photo):
    return _poster(post, photo, FEED, 40, 92, 305, 190, 60, 60)


def story(post, photo):
    """Text stays clear of Instagram's bars at the top and bottom."""
    return _poster(post, photo, TALL, 270, 116, 625, 230, 185, 80)


def ffmpeg():
    if os.getenv("FFMPEG"):
        return os.environ["FFMPEG"]
    return "ffmpeg"


def render_post(post, photos, out: Path):
    """photos: feed, story. Reels are made by video.py, from real video only."""
    feed(post, photos[0]).save(out / "feed.jpg", quality=93)
    story(post, photos[1]).save(out / "story.jpg", quality=93)
