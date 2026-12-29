"""Abrielle social media agent.

  python -m abrielle_agent generate [--date 2026-12-31] [--force]   make a post in posts/<date>/
  python -m abrielle_agent look clip.mov                            contact sheet of a clip, with times
  python -m abrielle_agent reel clip.mov --hook "A dumpling?" "No, a kitten." --opener "First line of the caption"
  python -m abrielle_agent add-photo cat.jpg --group adult --face 0.5 0.4 0.3
  python -m abrielle_agent today                                    is today a posting day? post or reel?
  python -m abrielle_agent plan --days 60                           what is coming up
"""
import argparse
import json
import os
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

from . import content, images, render, schedule, video, wording

ROOT = Path(__file__).resolve().parent.parent
POSTS = ROOT / "posts"


def load_config():
    return yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))


def today_sa():
    return datetime.now(ZoneInfo("Africa/Johannesburg")).date()


def set_output(**kw):
    if os.getenv("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.writelines(f"{k}={v}\n" for k, v in kw.items())


MADE = ["feed.jpg", "story.jpg", "reel.mp4"]


def save(post, out, **extra):
    """Writes post.json and caption.txt, and removes files left from an earlier version of this post."""
    post.update(extra)
    keep = MADE[2:] if post["kind"] == "reel" else MADE[:2]
    for name in MADE:
        if name not in keep:
            (out / name).unlink(missing_ok=True)
    (out / "post.json").write_text(json.dumps(post, indent=2, ensure_ascii=False), encoding="utf-8")
    (out / "caption.txt").write_text(post["caption"], encoding="utf-8")
    print(f"  made posts/{out.name}/ {' '.join(keep)}")


def generate(d, cfg, force=False):
    """The post for day `d`. Reel days use free Siberian clips here; the owner's own videos come in
    through the `reel` command. Without enough clips a reel day becomes a photo post, never a slideshow."""
    out = POSTS / d.isoformat()
    if (out / "published.json").exists():
        print(f"{d}: already published, nothing to do.")
    elif not force and not schedule.is_posting_day(d, cfg):
        print(f"{d}: not a posting day.")
    elif not force and (out / "post.json").exists():
        print(f"{d}: already made (use --force to remake it with other pictures).")
    else:
        out.mkdir(parents=True, exist_ok=True)
        post = content.build_post(d)
        print(f"{d}: {post['topic']} - {' '.join(post['headline'])}")
        used, blocked = POSTS / "used_photos.json", POSTS / "blocked_photos.json"
        clips = []
        if schedule.kind(d, cfg) == "reel" and cfg["photos"].get("pixabay_clips"):
            clips = images.pick_clips(post, 3, used, blocked, out)
        if clips:
            post["kind"] = "reel"
            try:
                video.make_reel([c["path"] for c in clips], post["headline"], out / "reel.mp4", d.toordinal(),
                                line=post["tips"][0], sound="music")
            finally:
                for c in clips:
                    c["path"].unlink(missing_ok=True)
            save(post, out, clips=[c["id"] for c in clips], credits=sorted({c["credit"] for c in clips}))
        else:
            post["kind"] = "post"
            photos = images.pick_photos(post, 2, used, blocked, extra=int(cfg["photos"].get("pixabay_per_post", 0)))
            render.render_post(post, photos, out)
            save(post, out, photos=dict(zip(["feed", "story"], [p["id"] for p in photos])),
                 credits=sorted({p["credit"] for p in photos if p["credit"]}))
        set_output(should_post="true", post_dir=f"posts/{d}")
        return
    set_output(should_post="false")


def own_reel(a):
    """A reel from the owner's own video(s), replacing whatever was prepared for that day."""
    d = a.date or today_sa()
    out = POSTS / d.isoformat()
    if (out / "published.json").exists():
        raise SystemExit(f"{d}: already published, nothing to do.")
    post = content.build_reel(d, a.hook, a.opener, a.line, a.tags)
    out.mkdir(parents=True, exist_ok=True)
    made = video.make_reel(a.clips, post["headline"], out / "reel.mp4", d.toordinal(), post["line"], a.start, a.sound, a.text)
    save(post, out, sound=a.sound, **made)


def plan(start, days, cfg, history=None):
    """The posts for the coming days, each one aware of the ones before it."""
    history = list(wording.load_history() if history is None else history)
    for i in range(days):
        d = start + timedelta(days=i)
        if schedule.is_posting_day(d, cfg):
            p = content.build_post(d, history)
            history.append(p)
            yield p


def main():
    ap = argparse.ArgumentParser(prog="abrielle_agent")
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("generate")
    g.add_argument("--date", type=date.fromisoformat)
    g.add_argument("--force", action="store_true")
    v = sub.add_parser("reel")
    v.add_argument("clips", nargs="+", type=Path)
    v.add_argument("--date", type=date.fromisoformat)
    v.add_argument("--hook", nargs="+", required=True, help="one or two short lines on the first seconds")
    v.add_argument("--opener", required=True, help="first line of the caption")
    v.add_argument("--line", nargs="+", help="optional short text in the middle: title, and a small line")
    v.add_argument("--tags", nargs="*", default=[])
    v.add_argument("--start", nargs="+", type=float, help="seconds where the good moments start")
    v.add_argument("--sound", choices=["both", "music", "original", "none"], default="both")
    v.add_argument("--text", choices=["top", "bottom"], default="top", help="where there is no cat")
    k = sub.add_parser("look")
    k.add_argument("clip", type=Path)
    f = sub.add_parser("add-photo")
    f.add_argument("photo", type=Path)
    f.add_argument("--group", required=True)
    f.add_argument("--face", nargs=3, type=float)
    f.add_argument("--cat")
    sub.add_parser("today")
    p = sub.add_parser("plan")
    p.add_argument("--date", type=date.fromisoformat)
    p.add_argument("--days", type=int, default=30)
    a = ap.parse_args()
    cfg = load_config()
    if a.cmd == "generate":
        generate(a.date or today_sa(), cfg, a.force)
    elif a.cmd == "today":
        d = today_sa()
        print(schedule.kind(d, cfg) if schedule.is_posting_day(d, cfg) else "nothing")
    elif a.cmd == "reel":
        own_reel(a)
    elif a.cmd == "look":
        sheet = a.clip.with_suffix(".look.jpg")
        print(f"{video.contact_sheet(a.clip, sheet):.1f} s, see {sheet}")
    elif a.cmd == "add-photo":
        print("added", images.add_photo(a.photo, a.group, a.face, a.cat))
    else:
        for post in plan(a.date or today_sa(), a.days, cfg):
            print(f"{date.fromisoformat(post['date']):%a %d %b %Y}  {schedule.kind(date.fromisoformat(post['date']), cfg):5} {post['tag']:22} {' '.join(post['headline'])}")


if __name__ == "__main__":
    main()
