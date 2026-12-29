"""Edits reels from real video only: no photos, no frozen frames.

The clip fills the screen (sideways clips sit on a moving blurred copy of themselves), with quick
transitions between the best moments, a short hook, the logo, and a closing card over the moving video.
"""
import re
import subprocess
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw

from . import music, render

W, H = render.TALL
FPS, FADE, TARGET = 30, 0.4, 10.0
TRANSITIONS = ["smoothleft", "fade", "smoothup", "circleopen", "slideleft"]


def probe(path):
    """Length, size as shown on screen, whether it is an HDR phone clip and whether it has sound."""
    p = subprocess.run([render.ffmpeg(), "-hide_banner", "-i", str(path)], capture_output=True)
    text = p.stderr.decode("utf-8", "replace")
    t = re.search(r"Duration: (\d+):(\d+):([\d.]+)", text)
    v = re.search(r"Stream .*Video: .*?(\d{2,5})x(\d{2,5})", text)
    if not t or not v:
        raise ValueError(f"{Path(path).name} is not a video that can be read")
    w, h = int(v[1]), int(v[2])
    if re.search(r"rotation of -?(90|270)", text):
        w, h = h, w
    return {"seconds": int(t[1]) * 3600 + int(t[2]) * 60 + float(t[3]), "w": w, "h": h,
            "hdr": bool(re.search(r"arib-std-b67|smpte2084", text)), "sound": "Audio:" in text}


def picture_area(path, info, start=0.0, length=None):
    """(x, y, w, h) of this part of the clip without the black borders that edited videos often have."""
    w, h, seen = info["w"], info["h"], None
    length = length or info["seconds"]
    for k in (0.1, 0.35, 0.6, 0.85):
        p = subprocess.run([render.ffmpeg(), "-loglevel", "error", "-ss", f"{start + length * k:.2f}", "-i", str(path),
                            "-frames:v", "1", "-vf", f"scale={w}:{h},format=gray", "-f", "rawvideo", "-"], capture_output=True)
        if len(p.stdout) == w * h:
            im = Image.frombytes("L", (w, h), p.stdout)
            seen = ImageChops.lighter(seen, im) if seen else im
    box = seen.point(lambda v: 255 if v > 28 else 0).getbbox() if seen else None
    if not box or (box[2] - box[0]) * (box[3] - box[1]) < 0.3 * w * h or box == (0, 0, w, h):
        return 0, 0, w, h
    x0, y0 = [(v + 3) // 2 * 2 if v else 0 for v in box[:2]]
    x1, y1 = [v if v == full else v - 2 for v, full in ((box[2], w), (box[3], h))]
    return x0, y0, (x1 - x0) // 2 * 2, (y1 - y0) // 2 * 2


def choose_parts(infos, starts=None, target=TARGET):
    """[(clip number, start, length)]: which moments to show. Never longer than the clip itself."""
    if starts:
        if len(infos) not in (1, len(starts)):
            raise ValueError("give one start time per clip, or several start times for one clip")
        places = [(i if len(infos) > 1 else 0, float(s)) for i, s in enumerate(starts)]
    elif len(infos) > 1:
        places = [(i, None) for i in range(len(infos))]
    elif infos[0]["seconds"] >= target * 1.5:
        places = [(0, infos[0]["seconds"] * k) for k in (0.03, 0.36, 0.68)]
    else:
        places = [(0, 0.0)]
    n = len(places)
    each = (target + (n - 1) * FADE) / n
    parts = []
    for i, start in places:
        total = infos[i]["seconds"] - 0.1
        if start is None:
            start = max(0.0, (total - each) / 2)
        length = min(each, total - start)
        if length < 1.2:
            raise ValueError(f"clip {i + 1} is too short from {start:.1f} s")
        parts.append((i, round(start, 2), round(length, 2)))
    return parts


def _card(lines, y, center=True, small=None):
    """See-through layer with a cream card: headline line, blue italic line, optional small line."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    lines = [render._EMOJI.sub("", x).strip() for x in lines if x]
    fonts = [render._fit(x, "head" if i == 0 else "italic", 800, 84, 46) for i, x in enumerate(lines)]
    if small:
        lines.append(render._EMOJI.sub("", small).strip())
        fonts.append(render._fit(lines[-1], "body", 800, 38, 26))
    steps = [int(f.size * 1.16) for f in fonts]
    width = max(f.getlength(x) for f, x in zip(fonts, lines)) + 110
    box = [540 - width / 2, y, 540 + width / 2, y + sum(steps) + 60]
    d.rounded_rectangle(box, 44, fill=(*render.CREAM, 242))
    ty = y + 30
    for i, (x, f, s) in enumerate(zip(lines, fonts, steps)):
        col = render.GREY if small and i == len(lines) - 1 else render.BLACK if i == 0 else render.BLUE
        d.text((540, ty + s / 2), x, font=f, fill=col, anchor="mm")
        ty += s
    return img, box


def _logo_badge(width, y):
    lg = render.logo(width)
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    x = (W - lg.width) // 2
    ImageDraw.Draw(img).rounded_rectangle([x - 34, y, x + lg.width + 34, y + lg.height + 40], 36,
                                          fill=(*render.CREAM, 242))
    img.alpha_composite(lg, (x, y + 20))
    return img, y + lg.height + 40


def layers(hook, line, total, text_at="top"):
    """(picture, from, to) for every text layer. Clear of Instagram's own bars and buttons."""
    badge, below = _logo_badge(230, 200)
    end_from = total - 2.6
    hook_card = _card(hook, below + 26 if text_at == "top" else 1180)[0]
    out = [(badge, 0, end_from), (hook_card, 0, min(3.4, end_from))]
    if line:
        title, small = (line + [None])[:2] if isinstance(line, list) else (line, None)
        out.append((_card([title], below + 26 if text_at == "top" else 1220, small=small)[0], 3.7, end_from))
    end, box = _card(["Where love takes", "furry form."], 1240)
    lg = render.logo(400)
    ImageDraw.Draw(end).rounded_rectangle([540 - 270, box[1] - lg.height - 76, 540 + 270, box[1] - 16], 44,
                                          fill=(*render.CREAM, 242))
    end.alpha_composite(lg, (540 - lg.width // 2, int(box[1] - lg.height - 46)))
    return out + [(end, end_from + 0.2, total + 1)]


def make_reel(clips, hook, out: Path, seed=1, line=None, starts=None, sound="both", text_at="top"):
    """sound: both = the cat's own sound with soft music, music, original, or none (to add a song in the app)."""
    infos = [probe(c) for c in clips]
    parts = choose_parts(infos, starts)
    areas = [picture_area(clips[i], infos[i], start, length) for i, start, length in parts]
    total = round(sum(p[2] for p in parts) - FADE * (len(parts) - 1), 2)
    if total < 4:
        raise ValueError(f"only {total} s of video: a reel needs at least 4 s")
    cmd, f, tmp = [render.ffmpeg(), "-y", "-loglevel", "error"], [], []
    for k, (i, start, length) in enumerate(parts):
        c = infos[i]
        cmd += ["-ss", str(start), "-t", str(length + 0.1), "-i", str(clips[i])]
        fix = ("zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,tonemap=hable:desat=0,"
               "zscale=t=bt709:m=bt709:r=tv,format=yuv420p,") if c["hdr"] else ""
        x, y, w, h = areas[k]
        src = f"[{k}:v:0]setpts=PTS-STARTPTS,crop={w}:{h}:{x}:{y},{fix}fps={FPS}"
        fill = f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}"
        if w / h <= 0.8:
            f.append(f"{src},{fill}[s{k}]")
        else:
            f.append(f"{src},split[a{k}][b{k}]")
            f.append(f"[a{k}]scale=270:480:force_original_aspect_ratio=increase,crop=270:480,gblur=sigma=12,"
                     f"scale={W}:{H},eq=brightness=-0.06[bg{k}]")
            f.append(f"[b{k}]scale=-2:'min(1080,ih*1080/iw*1.35)',crop='min(iw,{W})':ih[fg{k}]")
            f.append(f"[bg{k}][fg{k}]overlay=(W-w)/2:(H-h)/2[s{k}]")
        f.append(f"[s{k}]trim=duration={length},setpts=PTS-STARTPTS,format=yuv420p,setsar=1,settb=AVTB[v{k}]")
        if c["sound"]:
            f.append(f"[{k}:a:0]aresample=44100,aformat=channel_layouts=stereo,apad,atrim=0:{length},"
                     f"asetpts=PTS-STARTPTS[o{k}]")
        else:
            f.append(f"anullsrc=r=44100:cl=stereo,atrim=0:{length}[o{k}]")
    v, a, at = "v0", "o0", parts[0][2]
    for k in range(1, len(parts)):
        move = TRANSITIONS[(seed + k) % len(TRANSITIONS)]
        f.append(f"[{v}][v{k}]xfade=transition={move}:duration={FADE}:offset={at - FADE:.2f}[x{k}]")
        f.append(f"[{a}][o{k}]acrossfade=d={FADE}[y{k}]")
        v, a, at = f"x{k}", f"y{k}", at + parts[k][2] - FADE
    idx = len(parts)
    try:
        for n, (img, t0, t1) in enumerate(layers(hook, line, total, text_at)):
            png = out.with_name(f"_layer{n}.png")
            img.save(png)
            tmp.append(png)
            cmd += ["-loop", "1", "-framerate", str(FPS), "-t", str(total), "-i", str(png)]
            fades = (f",fade=in:st={t0:.2f}:d=0.3:alpha=1" if t0 else "") + \
                    (f",fade=out:st={t1 - 0.3:.2f}:d=0.3:alpha=1" if t1 < total else "")
            f.append(f"[{idx}:v]format=rgba{fades}[l{n}]")
            f.append(f"[{v}][l{n}]overlay=0:0[w{n}]")
            v, idx = f"w{n}", idx + 1
        end = f"afade=t=out:st={total - 0.8:.2f}:d=0.8,atrim=0:{total}"
        if sound in ("both", "music"):
            track = out.with_name("_music.wav")
            tmp.append(track)
            music.make_track(track, total + 0.3, seed)
            cmd += ["-i", str(track)]
            level = 0 if sound == "music" else 1
            f.append(f"[{a}]volume={level}[own];[{idx}:a]volume={0.45 if level else 0.9}[song];"
                     f"[own][song]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.9,{end}[aud]")
        elif sound == "original":
            f.append(f"[{a}]alimiter=limit=0.9,{end}[aud]")
        else:
            f.append(f"[{a}]volume=0,{end}[aud]")
        cmd += ["-filter_complex", ";".join(f), "-map", f"[{v}]", "-map", "[aud]", "-c:v", "libx264", "-preset", "medium",
                "-crf", "20", "-maxrate", "9M", "-bufsize", "18M", "-pix_fmt", "yuv420p", "-r", str(FPS),
                "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
                "-c:a", "aac", "-b:a", "160k", "-ar", "44100", "-map_metadata", "-1", "-movflags", "+faststart",
                "-t", str(total), str(out)]
        subprocess.run(cmd, check=True)
    finally:
        for p in tmp:
            p.unlink(missing_ok=True)
    return {"seconds": total, "parts": [list(p) for p in parts]}


def contact_sheet(path, out: Path, count=12):
    """One picture with `count` moments and their times, to look at a clip before using it."""
    seconds = probe(path)["seconds"]
    sheet = Image.new("RGB", (6 * 240, ((count + 5) // 6) * 460), "white")
    d = ImageDraw.Draw(sheet)
    for k in range(count):
        t = seconds * (k + 0.3) / count
        png = out.with_name("_look.png")
        subprocess.run([render.ffmpeg(), "-y", "-loglevel", "error", "-ss", f"{t:.2f}", "-i", str(path), "-frames:v", "1",
                        "-vf", "scale=236:426:force_original_aspect_ratio=decrease", str(png)], check=True)
        x, y = (k % 6) * 240, (k // 6) * 460
        with Image.open(png) as im:
            sheet.paste(im.convert("RGB"), (x, y + 32))
        d.text((x + 6, y + 2), f"{t:.1f} s", font=render.font("bold", 24), fill="black")
        png.unlink()
    sheet.save(out, quality=88)
    return seconds
