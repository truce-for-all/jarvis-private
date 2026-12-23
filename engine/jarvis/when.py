"""Turn 'tomorrow at half past three' into an exact date and time, without guessing silently."""
import re
from datetime import datetime, timedelta

UNITS = dict(zip("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split(), range(20)))
TENS = dict(zip("twenty thirty forty fifty sixty seventy eighty ninety".split(), range(20, 100, 10)))
DAYS = "monday tuesday wednesday thursday friday saturday sunday".split()
MONTHS = "january february march april may june july august september october november december".split()
PARTS = {"morning": 9, "afternoon": 15, "evening": 18, "tonight": 20, "night": 20, "noon": 12, "midday": 12, "lunchtime": 12, "midnight": 0}


class WhenError(ValueError):
    pass


def digits(t):
    out, toks = [], re.sub(r"(?<=[a-z])-(?=[a-z])", " ", t).split()
    i = 0
    while i < len(toks):
        w = toks[i]
        if w in TENS:
            v = TENS[w]
            if i + 1 < len(toks) and 0 < UNITS.get(toks[i + 1], 0) < 10:
                v += UNITS[toks[i + 1]]; i += 1
            out.append(str(v))
        elif w in UNITS:
            out.append(str(UNITS[w]))
        else:
            out.append(w)
        i += 1
    return " ".join(out)


def clean(text):
    t = text.lower().strip().replace("’", "'").replace(",", " ")
    t = re.sub(r"\b([ap])\s*\.?\s*m\b\.?", r"\1m", t)
    t = re.sub(r"[.?!]+(\s|$)", " ", t)
    t = digits(t)
    t = re.sub(r"\bhalf an? hour\b", "30 minutes", t)
    t = re.sub(r"\b(?:a )?quarter of an hour\b", "15 minutes", t)
    t = re.sub(r"\b(an?|\d+) (hour|minute|day|week)s? and a half\b", lambda m: f"{1 if m[1] in ('a','an') else m[1]}.5 {m[2]}s", t)
    t = re.sub(r"\b(\d+) and a half (hour|minute|day)s?\b", r"\1.5 \2s", t)
    t = re.sub(r"\ban? (?=(second|minute|hour|day|week)\b)", "1 ", t)
    t = re.sub(r"\ba couple(?: of)?\b", "2", t)
    return re.sub(r"\s+", " ", t).strip()


DUR = re.compile(r"(\d+(?:\.\d+)?)\s*(seconds?|secs?|minutes?|mins?|hours?|hrs?|days?|weeks?)\b")
SEC = {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}


def duration(text):
    t = clean(text)
    hits = DUR.findall(t)
    if not hits:
        raise WhenError("I didn't catch how long")
    s = sum(float(n) * SEC[u[0]] for n, u in hits)
    if not 1 <= s <= 366 * 86400:
        raise WhenError("that length of time doesn't work")
    return int(round(s))


def _clock(t):
    """-> (hour, minute, certain) or None. 'certain' is False when am/pm wasn't said."""
    m = re.search(r"\bhalf past (\d{1,2})\s*(am|pm)?\b", t)
    if m: return _ap(int(m[1]), 30, m[2], t)
    m = re.search(r"\b(?:a )?quarter past (\d{1,2})\s*(am|pm)?\b", t)
    if m: return _ap(int(m[1]), 15, m[2], t)
    m = re.search(r"\b(?:a )?quarter to (\d{1,2})\s*(am|pm)?\b", t)
    if m: return _before(int(m[1]), 15, m[2], t)
    m = re.search(r"\b(\d{1,2})(?: minutes?)? past (\d{1,2})\s*(am|pm)?\b", t)
    if m: return _ap(int(m[2]), int(m[1]), m[3], t)
    m = re.search(r"\b(\d{1,2})(?: minutes?)? to (\d{1,2})\s*(am|pm)?\b", t)
    if m: return _before(int(m[2]), int(m[1]), m[3], t)
    m = re.search(r"\b(\d{1,2})[:.h](\d{2})(?::\d{2})?\s*(am|pm)?\b", t)
    if m: return _ap(int(m[1]), int(m[2]), m[3], t)
    m = re.search(r"\b(\d{1,2})\s*(am|pm)\b", t)
    if m: return _ap(int(m[1]), 0, m[2], t)
    m = re.search(r"\b(\d{1,2}) (\d{2})\s*(am|pm)\b", t)
    if m: return _ap(int(m[1]), int(m[2]), m[3], t)
    m = re.search(r"\b(?:at|by|for) (\d{1,2})(?: (\d{2}))?(?: o'?clock)?\b(?! ?(?:st|nd|rd|th|minute|hour|day|week|second))", t) or re.search(r"\b(\d{1,2})() o'?clock\b", t) or re.fullmatch(r"(\d{1,2})()", t)
    if m: return _ap(int(m[1]), int(m[2] or 0), None, t)
    return None


def _before(h, mins, ap, t):
    r = _ap(h, 0, ap, t)
    total = (r[0] * 60 - mins) % 1440
    return total // 60, total % 60, r[2]


def _ap(h, m, ap, t):
    if h > 23 or m > 59 or (ap and not 1 <= h <= 12):
        raise WhenError("that isn't a real time")
    if ap:
        return h % 12 + (12 if ap == "pm" else 0), m, True
    if h > 12 or h == 0:
        return h, m, True
    if "morning" in t:
        return h % 12, m, True
    if re.search(r"\b(afternoon|evening|tonight|night)\b", t):
        return (h % 12 + 12) if not (h == 12 and "night" in t) else 0, m, True
    if h == 12:
        return 12, m, True
    return h, m, False


def parse(text, now=None):
    """-> (datetime, repeat) where repeat is None, 'daily', 'weekdays' or 'weekly'."""
    now = now or datetime.now()
    t = clean(text)
    if not t:
        raise WhenError("I didn't catch when")
    repeat = None
    if re.search(r"\b(every ?day|daily|each day|every (morning|afternoon|evening|night))\b", t):
        repeat = "daily"
    elif re.search(r"\b(every weekday|weekdays)\b", t):
        repeat = "weekdays"
    elif re.search(r"\bevery (week|" + "|".join(DAYS) + r")\b|\bweekly\b", t):
        repeat = "weekly"
    elif re.search(r"\bevery\b", t):
        raise WhenError("I can only repeat daily, on weekdays, or weekly")

    m = re.search(r"\b(\d{4})-(\d{2})-(\d{2})(?:[t ](\d{2}):(\d{2}))?", t)
    if m:
        d = datetime(int(m[1]), int(m[2]), int(m[3]), int(m[4] or 9), int(m[5] or 0))
        return _future(d, now), repeat

    if not repeat and re.search(r"\b(in|from now|after)\b", t) and DUR.search(t) and not re.search(r"\bat \d", t):
        return now.replace(microsecond=0) + timedelta(seconds=duration(t)), None
    if not repeat and DUR.fullmatch(t):
        return now.replace(microsecond=0) + timedelta(seconds=duration(t)), None

    day, explicit = None, True
    m = re.search(r"\bin (\d+) (day|week)s?\b", t)
    if m:
        day = now.date() + timedelta(days=int(m[1]) * (7 if m[2] == "week" else 1))
        t = t.replace(m[0], " ")
    elif "day after tomorrow" in t: day = now.date() + timedelta(days=2)
    elif "tomorrow" in t: day = now.date() + timedelta(days=1)
    elif re.search(r"\b(today|tonight|this (morning|afternoon|evening))\b", t): day = now.date()
    else:
        for i, d in enumerate(DAYS):
            if re.search(rf"\b{d}s?\b", t):
                day = now.date() + timedelta(days=(i - now.weekday()) % 7)
                if day == now.date() and re.search(r"\bnext\b", t): day += timedelta(days=7)
                explicit = "weekday"
        mo = "|".join(x[:3] + r"(?:" + x[3:] + r")?" for x in MONTHS)
        m = re.search(rf"\b({mo}) (\d{{1,2}})(?:st|nd|rd|th)?\b", t)
        m2 = re.search(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?(?: of)? ({mo})\b", t)
        if m or m2:
            mon, dd = (m[1], m[2]) if m else (m2[2], m2[1])
            mi = [x[:3] for x in MONTHS].index(mon[:3]) + 1
            try:
                d = datetime(now.year, mi, int(dd)).date()
                day = d if d >= now.date() else d.replace(year=now.year + 1)
            except ValueError:
                raise WhenError("that isn't a real date")
            t = t.replace((m or m2)[0], " ")
        else:
            m = re.search(r"\b(?:on )?the (\d{1,2})(?:st|nd|rd|th)\b", t)
            if m:
                d = now.date()
                for _ in range(62):
                    if d.day == int(m[1]): break
                    d += timedelta(days=1)
                else:
                    raise WhenError("that isn't a real date")
                day = d
                t = t.replace(m[0], " ")

    c = _clock(t)
    if c is None:
        for w, h in PARTS.items():
            if re.search(rf"\b{w}\b", t):
                c = (h, 0, True)
                break
    if c is None and day is None and not repeat:
        raise WhenError("I didn't catch when")
    if c is None:
        if day == now.date():
            raise WhenError("I need a time for that")
        c = (9, 0, True)
    h, mi, sure = c
    base = day or now.date()
    options = [datetime(base.year, base.month, base.day, h, mi)]
    if not sure:
        options.append(options[0] + timedelta(hours=12))
        if day and day != now.date():                       # "tomorrow at 5" -> sensible waking hour
            options = [o for o in options if 7 <= o.hour <= 21] or options
        else:
            options = [o for o in options if o > now and o.hour >= 6] or [o for o in options if 7 <= o.hour <= 21] or options
    d = options[0]
    if d <= now:
        if h == 0 and mi == 0 and c[2] and day in (None, now.date()):
            d += timedelta(days=1)
        elif repeat == "weekly" or explicit == "weekday":
            d += timedelta(days=7)
        elif day is None:
            d += timedelta(days=1)
        else:
            raise WhenError("that time has already passed")
    if repeat == "weekdays":
        while d.weekday() > 4: d += timedelta(days=1)
    return d, repeat


def _future(d, now):
    if d <= now:
        raise WhenError("that time has already passed")
    return d


def next_repeat(d, repeat, now):
    while d <= now:
        d += timedelta(days=7 if repeat == "weekly" else 1)
        while repeat == "weekdays" and d.weekday() > 4: d += timedelta(days=1)
    return d


def say_time(d):
    h = d.hour % 12 or 12
    return ("midnight" if (d.hour, d.minute) == (0, 0) else "noon" if (d.hour, d.minute) == (12, 0)
            else f"{h}{'' if d.minute == 0 else f':{d.minute:02d}'} {'am' if d.hour < 12 else 'pm'}")


def say_when(d, now=None, repeat=None):
    now = now or datetime.now()
    if repeat == "daily": return f"every day at {say_time(d)}"
    if repeat == "weekdays": return f"every weekday at {say_time(d)}"
    if repeat == "weekly": return f"every {DAYS[d.weekday()].title()} at {say_time(d)}"
    n = (d.date() - now.date()).days
    day = "today" if n == 0 else "tomorrow" if n == 1 else f"on {DAYS[d.weekday()].title()}" if 1 < n < 7 else f"on {DAYS[d.weekday()].title()} {d.day} {MONTHS[d.month-1].title()}" + ("" if d.year == now.year else f" {d.year}")
    return f"{day} at {say_time(d)}"


def say_duration(s):
    out = []
    for name, k in (("day", 86400), ("hour", 3600), ("minute", 60), ("second", 1)):
        if s >= k:
            out.append(f"{s // k} {name}{'' if s // k == 1 else 's'}")
            s %= k
    return " and ".join(out[:2]) if out else "0 seconds"
