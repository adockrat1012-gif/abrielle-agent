"""South African seasons, holidays and cat days."""
from datetime import date, timedelta


def season(d: date) -> str:
    return {12: "summer", 1: "summer", 2: "summer", 3: "autumn", 4: "autumn", 5: "autumn",
            6: "winter", 7: "winter", 8: "winter"}.get(d.month, "spring")


def easter_sunday(year: int) -> date:
    """Anonymous Gregorian algorithm."""
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month, day = divmod(h + l - 7 * m + 114, 31)
    return date(year, month, day + 1)


def _nth_sunday(year: int, month: int, n: int) -> date:
    d = date(year, month, 1)
    return d + timedelta(days=(6 - d.weekday()) % 7, weeks=n - 1)


def special_days(year: int) -> dict:
    return {
        date(year, 1, 1): "new_year",
        date(year, 2, 14): "valentines",
        easter_sunday(year): "easter",
        date(year, 4, 27): "freedom_day",
        date(year, 5, 1): "workers_day",
        _nth_sunday(year, 5, 2): "mothers_day",
        date(year, 6, 16): "youth_day",
        _nth_sunday(year, 6, 3): "fathers_day",
        date(year, 7, 18): "mandela_day",
        date(year, 8, 8): "cat_day",
        date(year, 8, 9): "womens_day",
        date(year, 9, 24): "heritage_day",
        date(year, 10, 4): "animal_day",
        date(year, 12, 24): "christmas_eve",
        date(year, 12, 25): "christmas",
        date(year, 12, 31): "new_years_eve",
    }
