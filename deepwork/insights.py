"""The maths behind the stats window, kept free of any window code so it can be tested on its own
and reused by other versions of the app (Mac, web). Inputs are plain data: sessions as
(start, focus s, tag, rating, id, pauses, note), day totals {date: seconds}, intervals [(start, end, tag)].
"""
import statistics
from collections import defaultdict
from datetime import date, timedelta

from .util import split, week_start

LENGTH_EDGES = [0, 15, 30, 45, 60, 90, 120, 10_000]
LENGTH_NAMES = ["<15m", "15–30m", "30–45m", "45–60m", "60–90m", "90–120m", "2h+"]


def length_bucket(minutes):
    """Index into LENGTH_EDGES / LENGTH_NAMES for a session of this many minutes."""
    return next(k for k in range(7) if LENGTH_EDGES[k] <= minutes < LENGTH_EDGES[k + 1])


def week_progress(by_day, today, goal=None):
    """This week so far: total, where this pace ends up by Sunday, and what the goal still needs."""
    ws = week_start(today)
    days_in = (today - ws).days + 1
    total = sum(by_day.get(ws + timedelta(days=i), 0) for i in range(days_in))
    out = dict(total=total, days_in=days_in, pace=total / days_in * 7, left=None, need_per_day=None, frac=None)
    if goal:
        left, days_left = max(0, goal - total), 7 - today.weekday()
        out.update(left=left, need_per_day=left / days_left, frac=total / goal)
    return out


def streaks(by_day, today, target):
    """(current streak, longest streak, last day of the longest) of days with at least target seconds.
    Today counts once it reaches the target; until then the streak runs to yesterday."""
    met = lambda d: by_day.get(d, 0) >= target
    d = today if met(today) else today - timedelta(days=1)
    cur = 0
    while met(d):
        cur, d = cur + 1, d - timedelta(days=1)
    best, best_end, run = 0, None, 0
    if by_day:
        d = min(by_day)
        while d <= today:
            run = run + 1 if met(d) else 0
            if run > best:
                best, best_end = run, d
            d += timedelta(days=1)
    return cur, best, best_end


def hour_totals(intervals, since):
    """Seconds of focus in each hour of the day (24 values) from `since` on."""
    hours = [0.0] * 24
    for a, b, _ in intervals:
        if b > since:
            for s0, sec in split(max(a, since), b, "hour"):
                hours[s0.hour] += sec
    return hours


def best_window(intervals, since):
    """(hour totals, start hour of the busiest two-hour window or None, that window's share of all focus)."""
    hours = hour_totals(intervals, since)
    tot = sum(hours)
    bh = max(range(23), key=lambda h: hours[h] + hours[h + 1]) if tot else None
    share = (hours[bh] + hours[bh + 1]) / tot if tot else 0
    return hours, bh, share


def weekly_rhythm(intervals, since, first_day, n_days):
    """(totals, averages) keyed by (weekday, hour): the average divides by how many of that weekday
    the period holds."""
    sums = defaultdict(float)
    for a, b, _ in intervals:
        if b > since:
            for s0, sec in split(max(a, since), b, "hour"):
                sums[(s0.weekday(), s0.hour)] += sec
    n_wd = [0] * 7
    for i in range(n_days):
        n_wd[(first_day + timedelta(days=i)).weekday()] += 1
    return sums, {key: v / max(1, n_wd[key[0]]) for key, v in sums.items()}


def rating_by_length(rated):
    """({length band: [ratings]}, best-rated band with at least two sessions, or None)."""
    groups = defaultdict(list)
    for x in rated:
        groups[length_bucket(x[1] / 60)].append(x[3])
    good = [b for b in groups if len(groups[b]) >= 2]
    best = max(good, key=lambda b: statistics.mean(groups[b])) if good else None
    return groups, best


def pauses_by_week(rows, first_day, today):
    """(week starts, {week start: [focus s, paused s, pauses]}) from Store.pause_rows rows."""
    first, weeks = week_start(first_day), []
    while first + timedelta(weeks=len(weeks)) <= today:
        weeks.append(first + timedelta(weeks=len(weeks)))
    agg = {w: [0.0, 0.0, 0] for w in weeks}
    for st, f, p, n in rows:
        w = week_start(st.date())
        if w in agg:
            agg[w][0] += f
            agg[w][1] += p
            agg[w][2] += n
    return weeks, agg


def first_starts(sessions, since):
    """{date: hour (with fraction) the first session of that day began}, from `since` on."""
    first = {}
    for x in sessions:
        if x[0] >= since:
            d, h = x[0].date(), x[0].hour + x[0].minute / 60
            if d not in first or h < first[d]:
                first[d] = h
    return first


def personal_records(sessions, by_day):
    """Raw personal bests. by_day should hold only days with focus."""
    out = dict(longest=max(sessions, key=lambda x: x[1]), longest_clean=None)
    clean = [x for x in sessions if not x[5]]
    if clean:
        out["longest_clean"] = max(clean, key=lambda x: x[1])
    d = max(by_day, key=by_day.get)
    out["best_day"] = (d, by_day[d])
    wk, mo = defaultdict(float), defaultdict(float)
    for dd, v in by_day.items():
        wk[week_start(dd)] += v
        mo[(dd.year, dd.month)] += v
    w = max(wk, key=wk.get)
    out["best_week"] = (w, wk[w])
    m = max(mo, key=mo.get)
    out["best_month"] = (date(m[0], m[1], 1), mo[m])
    cnt = defaultdict(int)
    for x in sessions:
        cnt[x[0].date()] += 1
    dc = max(cnt, key=cnt.get)
    out["most_sessions"] = (dc, cnt[dc])
    out["earliest"] = min(sessions, key=lambda x: (x[0].hour, x[0].minute))
    return out


def interruption_summary(rows):
    """Counts and times of pauses and breaks from Store.interruptions rows, plus breaks that ran over."""
    pauses = [r for r in rows if r[1] == "pause"]
    breaks = [r for r in rows if r[1] == "break"]
    over = [r[3] - r[2] for r in breaks if r[2] and r[3] > r[2] + 30]
    return dict(pauses=len(pauses), pause_s=sum(r[3] for r in pauses), breaks=len(breaks),
                break_s=sum(r[3] for r in breaks), over=len(over), over_s=sum(over))
