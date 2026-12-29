"""Picks the pictures: Abrielle's own Siberians first, free Pixabay photos and clips as an extra.

photos/library.json lists every approved photo with its group and where the cat's face is, so
crops never cut the face off. Pixabay is only used when PIXABAY_API_KEY is set, only for general
tips and facts (never for our kittens or named cats), and only when it is tagged Siberian.
"""
import io
import json
import os
import random
import re
from pathlib import Path

import requests
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parent.parent
PHOTOS = ROOT / "photos"
UA = {"User-Agent": "social-image-agent/1.0"}

# The main tags must say Siberian cat, and nothing may hint at another animal, breed or a drawing.
BLOCKED = {
    "husky", "dog", "dogs", "puppy", "tiger", "tigers", "lion", "leopard", "lynx", "wolf", "fox", "bird", "birds",
    "horse", "rabbit", "hamster", "chipmunk", "squirrel", "crane", "ibex", "deer", "mouse", "iris", "flower",
    "persian", "ragdoll", "maine", "coon", "bengal", "siamese", "british", "sphynx", "birman", "norwegian", "tabby cat",
    "toy", "statue", "figurine", "sculpture", "drawing", "illustration", "vector", "cartoon", "painting", "clipart",
    "3d", "render", "icon", "logo", "ai", "generated", "fantasy", "digital", "art", "artwork", "composing", "collage",
    "sick", "cage", "stray", "blood", "cemetery", "grave", "hunting", "prey", "cigarette", "alcohol", "wine",
}


def is_siberian(tags: str) -> bool:
    words = set(re.findall(r"[a-z0-9]+", tags.lower()))
    main = " ".join(x.strip() for x in tags.lower().split(",")[:6])
    return ("siberian" in main or "neva masquerade" in main) and bool(re.search(r"\b(cat|cats|kitten|kittens)\b", main)) \
        and not words & BLOCKED


def _load(path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def _pixabay(kind, key):
    out = []
    for q in ("siberian cat", "siberian kitten", "neva masquerade"):
        url = "https://pixabay.com/api/" + ("videos/" if kind == "video" else "")
        params = {"key": key, "q": q, "per_page": 100, "safesearch": "true"}
        if kind == "photo":
            params.update(image_type="photo", category="animals", min_width=1000)
        try:
            r = requests.get(url, params=params, headers=UA, timeout=30)
            r.raise_for_status()
        except requests.RequestException as e:
            # Never print the exception itself: its URL contains the API key.
            print(f"  [pixabay {kind}] search {q!r} failed: {type(e).__name__}")
            continue
        for h in r.json().get("hits", []):
            if not is_siberian(h.get("tags", "")):
                continue
            if kind == "photo":
                src = h["largeImageURL"]
            else:
                v = h["videos"].get("large") or {}
                v = v if v.get("url") and v.get("size", 0) < 80_000_000 else h["videos"].get("medium") or {}
                if not v.get("url") or min(v.get("height", 0), v.get("width", 0)) < 720 or h.get("duration", 0) < 5:
                    continue
                src = v["url"]
            out.append({"id": f"pixabay-{kind}-{h['id']}", "url": src, "tags": h.get("tags", ""),
                        "credit": f"{kind.title()} by {h['user']} on Pixabay"})
    return list({x["id"]: x for x in out}.values())


def _download(url):
    r = requests.get(url, headers=UA, timeout=120)
    r.raise_for_status()
    return r.content


def pick_photos(post, count, used_path: Path, blocked_path: Path, extra=0):
    """`count` photos as dicts {image, face, id, credit}. Least recently used first.

    `extra` of them come from Pixabay when a key is set and the topic allows it.
    """
    used, blocked = _load(used_path, {}), set(_load(blocked_path, []))
    r = random.Random(post["date"] + str(len(used)))
    library = {k: v for k, v in _load(PHOTOS / "library.json", {}).items() if k not in blocked}
    chosen = []

    key = os.getenv("PIXABAY_API_KEY")
    if key and extra and not post["cat"] and "adult" in post["photo_groups"]:
        found = [c for c in _pixabay("photo", key) if c["id"] not in used and c["id"] not in blocked]
        r.shuffle(found)
        for c in found[:4]:
            if len(chosen) >= extra:
                break
            try:
                im = Image.open(io.BytesIO(_download(c["url"]))).convert("RGB")
            except (requests.RequestException, OSError):
                continue
            chosen.append({"image": im, "face": None, "id": c["id"], "credit": c["credit"]})

    own = [(k, v) for k, v in library.items()
           if (v.get("cat") == post["cat"] if post["cat"] else v["group"] in post["photo_groups"])]
    r.shuffle(own)
    own.sort(key=lambda kv: (used.get(kv[0], ""), not kv[1].get("new")))
    need = count - len(chosen)
    own = (own * need)[:need]  # a named cat with few photos: repeat his own, never show another cat
    ours = []
    for k, v in own:
        ours.append({"image": Image.open(PHOTOS / k).convert("RGB"), "face": v["face"], "id": k, "credit": ""})
    chosen = ours + chosen  # our own cat always leads the feed post
    for c in chosen:
        used[c["id"]] = post["date"]
    used_path.write_text(json.dumps(used, indent=1, sort_keys=True), encoding="utf-8")
    return chosen


def pick_clips(post, count, used_path: Path, blocked_path: Path, folder: Path):
    """`count` free Siberian video clips for a reel, or [] when there are not enough."""
    key = os.getenv("PIXABAY_API_KEY")
    if not key or post["cat"] or "adult" not in post["photo_groups"]:
        return []
    used, blocked = _load(used_path, {}), set(_load(blocked_path, []))
    found = [c for c in _pixabay("video", key) if c["id"] not in used and c["id"] not in blocked]
    random.Random(post["date"]).shuffle(found)
    got = []
    for c in found[:count * 2]:
        path = folder / f"_clip{len(got)}.mp4"
        try:
            path.write_bytes(_download(c["url"]))
        except requests.RequestException:
            continue
        got.append({"path": path, "id": c["id"], "credit": c["credit"]})
        if len(got) == count:
            used.update({g["id"]: post["date"] for g in got})
            used_path.write_text(json.dumps(used, indent=1, sort_keys=True), encoding="utf-8")
            return got
    for g in got:
        g["path"].unlink(missing_ok=True)
    return []


def add_photo(src: Path, group, face=None, cat=None):
    """Adds a photo the owner sent to the library. New photos are used before the older ones."""
    path = PHOTOS / "library.json"
    library = _load(path, {})
    if group not in {v["group"] for v in library.values()}:
        raise ValueError(f"unknown group {group!r}")
    if face and not all(0 <= x <= 1 for x in face):
        raise ValueError("face is x y width, each from 0 to 1")
    im = ImageOps.exif_transpose(Image.open(src)).convert("RGB")
    if min(im.size) < 900:
        raise ValueError(f"{im.width}x{im.height} is too small: at least 900 pixels on the short side")
    im.thumbnail((2000, 2000), Image.LANCZOS)
    n = 1
    while (PHOTOS / group / f"sent-{n:03}.jpg").exists():
        n += 1
    name = f"{group}/sent-{n:03}.jpg"
    im.save(PHOTOS / name, quality=90)  # saved without the phone's location data
    library[name] = {"group": group, "face": list(face) if face else [0.5, 0.42, 0.3], "new": True}
    if cat:
        library[name]["cat"] = cat
    path.write_text(json.dumps(library, indent=1), encoding="utf-8")
    return name
