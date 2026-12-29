"""Keeps wording fresh (nothing is posted twice) and blocks words Abrielle never uses."""
import json
import random
import re
from datetime import date
from pathlib import Path

POSTS = Path(__file__).resolve().parent.parent / "posts"

# A post containing any of these is refused.
BANNED = [
    r"braai", r"charcoal", r"briquet", r"barbe[cq]ue", r"\bbbq\b",       # the owner's other business
    r"hypo-?allergenic", r"\bfor sale\b", r"\bon sale\b", r"\bavailable\b", r"\bavailability\b",
    r"\bdiscount", r"\bspecial offer", r"% off", r"\bprices?\b", r"\bR ?\d", r"\bguy fawkes\b",
    r"\blast one\b", r"\bbook now\b", r"%23",
]

def rng(*seed):
    return random.Random("|".join(map(str, seed)))


def load_history():
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(POSTS.glob("*/post.json"))]


def body(caption):
    """The caption without its hashtags."""
    return caption.split("\n\n#")[0]


def used_before(d: date, history=None):
    """Wording used by posts dated before `d`, oldest first."""
    past = [p for p in (load_history() if history is None else history) if p["date"] < d.isoformat()]
    past.sort(key=lambda p: p["date"])
    return {
        "heads": [tuple(p["headline"]) for p in past],
        "openers": [p["opener"] for p in past],
        "questions": [p["question"] for p in past],
        "ctas": [p["cta"] for p in past],
        "tips": [tuple(t) for p in past for t in p["tips"]],
        "topic_last": {p["topic"]: p["date"] for p in past},
        "recent_tags": [p["tag"] for p in past],
        "bodies": {body(p["caption"]) for p in past},
    }


def _staleness(item, used):
    """0 = never used; otherwise higher = used more often / more recently."""
    if item not in used:
        return (0, 0)
    return (used.count(item), len(used) - used[::-1].index(item))


def fresh(options, used, r):
    """An option never used before, or else the one used least and longest ago."""
    options = list(options)
    r.shuffle(options)
    return min(options, key=lambda o: _staleness(o, used))


def fresh_tips(tips, n, used, r):
    tips = [tuple(t) for t in tips]
    order = list(tips)
    r.shuffle(order)
    chosen = sorted(order, key=lambda t: _staleness(t, used))[:n]
    return [t for t in tips if t in chosen]  # keep their natural order


def check(post):
    text = "\n".join([post["caption"], *post["headline"], *(" ".join(t) for t in post["tips"]),
                      *(post.get("line") or [])])
    for pattern in BANNED:
        m = re.search(pattern, text, re.I)
        if m:
            raise ValueError(f"{post['date']}: caption uses a blocked word: {m.group(0)!r}")
    if len(post["caption"]) > 2200:
        raise ValueError(f"{post['date']}: caption too long for Instagram")
