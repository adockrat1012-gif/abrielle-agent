"""Which days get something, and what: photo-post days and reel days take turns, never both on one day."""
from datetime import date

from .calendar_sa import special_days


def is_posting_day(d: date, cfg) -> bool:
    s = cfg["schedule"]
    if d.isoformat() in {str(x) for x in s.get("extra_dates") or []}:
        return True
    start = date.fromisoformat(str(s["start_date"]))
    if d < start:
        return False
    if s.get("post_on_holidays") and d in special_days(d.year):
        return True
    return (d - start).days % int(s.get("every_n_days", 2)) == 0


def kind(d: date, cfg) -> str:
    """"post" (photo + story) or "reel" (video + story). Holidays and extra dates are photo posts."""
    s = cfg["schedule"]
    if d in special_days(d.year) or d.isoformat() in {str(x) for x in s.get("extra_dates") or []}:
        return "post"
    turn = (d - date.fromisoformat(str(s["start_date"]))).days // int(s.get("every_n_days", 2))
    return "reel" if turn % 2 else "post"
