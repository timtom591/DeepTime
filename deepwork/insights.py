"""The maths behind the stats window, kept free of any window code so it can be tested on its own
and reused by other versions of the app (Mac, web). Inputs are plain data: sessions as
(start, focus s, tag, rating, id, pauses, note), day totals {date: seconds}, intervals [(start, end, tag)].
"""
import statistics
from collections import defaultdict
from datetime import date, datetime, time, timedelta

from .util import project_week, split, week_start, dur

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
    out = dict(total=total, days_in=days_in, pace=project_week(total, by_day.get(today, 0), today.weekday()),
               left=None, need_per_day=None, frac=None)
    if goal:
        left, days_left = max(0, goal - total), 7 - today.weekday()
        out.update(left=left, need_per_day=left / days_left, frac=total / goal)
    return out


def goal_on(history, day):
    """The goal in effect on `day` from a goal history [(since or None, target)]; the first entry also
    covers the days before it. None = no goal that day."""
    target = history[0][1] if history else 0
    for since, t in history:
        if since is None or since <= day:
            target = t
        else:
            break
    return target or None


def streaks(by_day, today, target, rest=()):
    """(current streak, longest streak, last day of the longest) of days that met the target.
    target: seconds, or a function day -> seconds (e.g. the daily goal in effect that day).
    rest: weekdays (0 = Monday) you take off: missing one doesn't break a streak (studying on one still counts).
    Today counts once it reaches the target; until then the streak runs to yesterday."""
    goal = target if callable(target) else (lambda d: target)
    met = lambda d: by_day.get(d, 0) >= goal(d)
    rest = set(rest)
    first = min(by_day) if by_day else today
    d = today if met(today) else today - timedelta(days=1)
    cur = 0
    while d >= first:
        if met(d):
            cur += 1
        elif d.weekday() not in rest:
            break
        d -= timedelta(days=1)
    best, best_end, run = 0, None, 0
    if by_day:
        d = first
        while d <= today:
            if met(d):
                run += 1
            elif d.weekday() not in rest:
                run = 0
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


def weekly_rhythm(intervals, since, first_day, n_days, today=None):
    """(totals, averages) keyed by (weekday, hour): the average divides by how many of that weekday
    the period holds. An unfinished today is left out entirely (its later hours haven't happened)."""
    end = datetime.combine(today, time.min) if today else None
    sums = defaultdict(float)
    for a, b, _ in intervals:
        b2 = min(b, end) if end else b
        if b2 > since and (end is None or a < end):
            for s0, sec in split(max(a, since), b2, "hour"):
                sums[(s0.weekday(), s0.hour)] += sec
    n_wd = [0] * 7
    for i in range(n_days):
        d = first_day + timedelta(days=i)
        if today is None or d < today:
            n_wd[d.weekday()] += 1
    return sums, {key: v / max(1, n_wd[key[0]]) for key, v in sums.items()}


def rating_by_length(rated):
    """({length band: [ratings]}, best-rated band with at least four sessions, or None: fewer is luck)."""
    groups = defaultdict(list)
    for x in rated:
        groups[length_bucket(x[1] / 60)].append(x[3])
    good = [b for b in groups if len(groups[b]) >= 4]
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


def cumulative_curve(intervals, day, step_min=5, until=None):
    """Running total of focus (seconds) every step_min minutes through `day`, 00:00 to 24:00
    (24*60/step_min + 1 values). Points after `until` are None (the future).
    One pass: spans are sorted once; each is added to the finished total once it has ended."""
    d0 = datetime.combine(day, time.min)
    d1 = d0 + timedelta(days=1)
    spans = sorted((max(a, d0), min(b, d1)) for a, b, _ in intervals if b > d0 and a < d1)
    out, done, active, nxt = [], 0.0, [], 0
    horizon = until + timedelta(minutes=step_min) if until is not None else None
    for k in range(24 * 60 // step_min + 1):
        edge = d0 + timedelta(minutes=step_min * k)
        if horizon is not None and edge > horizon:
            out.append(None)
            continue
        cut = min(edge, until) if until is not None else edge
        while nxt < len(spans) and spans[nxt][0] < cut:          # spans that have started by now
            active.append(spans[nxt])
            nxt += 1
        still = []
        for a, b in active:
            if b <= cut:
                done += (b - a).total_seconds()                   # finished: counted once, for good
            else:
                still.append((a, b))
        active = still
        out.append(done + sum((cut - a).total_seconds() for a, _ in active))
    return out


def usual_curve(intervals, days, step_min=5):
    """(average running total through the day over the given days that had any focus, how many such days)."""
    curves = [cumulative_curve(intervals, d, step_min) for d in days]
    curves = [cv for cv in curves if cv[-1] > 0]
    if not curves:
        return None, 0
    return [sum(cv[i] for cv in curves) / len(curves) for i in range(len(curves[0]))], len(curves)


def pace_verdict(today_s, usual_s, tolerance_s=600):
    """('above' | 'below' | 'on', difference in seconds): within tolerance counts as on your usual pace."""
    diff = today_s - usual_s
    if abs(diff) < tolerance_s:
        return "on", diff
    return ("above" if diff > 0 else "below"), diff



def finished_days(days, today):
    """The days that are over. Today joins only when it is the only day there is."""
    done = [d for d in days if d < today]
    return done or [d for d in days if d <= today][:1] or list(days)[:1]


def studied_denominator(days, by_day, today, threshold=60):
    """How many days count as 'could have studied': today only once you have studied today."""
    return sum(1 for d in days if d < today or (d == today and by_day.get(d, 0) >= threshold))


def so_far_on(intervals, day, until):
    """Focus on `day` up to the clock time of `until` (e.g. last Tuesday up to the time it is now)."""
    d0 = datetime.combine(day, time.min)
    cut = datetime.combine(day, until.time())
    return sum(max(0.0, (min(b, cut) - max(a, d0)).total_seconds()) for a, b, _ in intervals if a < cut and b > d0)



def session_segments(events, until=None):
    """[(kind, start s, end s)] from 0 = session start; kind is focus, pause, break or sleep.
    events: [(timestamp iso or datetime, kind, value)] in order (a pause's value = planned break, None = pause;
    a gap's value = seconds asleep). until: end for a session still running."""
    def t(x):
        return x if isinstance(x, datetime) else datetime.fromisoformat(x)
    if not events:
        return []
    t0 = t(events[0][0])
    segs, state, since = [], "focus", t0

    def close(at, kind=None):
        nonlocal since
        if at > since:
            segs.append((kind or state, (since - t0).total_seconds(), (at - t0).total_seconds()))
        since = max(since, at)
    for ts, kind, value in events:
        at = t(ts)
        if kind == "start":
            state, since = "focus", at
        elif kind == "gap" and state:                      # slept (while focusing, or in a pause or break)
            g0 = max(since, at - timedelta(seconds=value or 0))
            close(g0)
            close(at, "sleep")
        elif kind == "pause":
            close(at)
            state = "break" if value is not None else "pause"
        elif kind == "resume":
            close(at)
            state = "focus"
        elif kind == "stop":
            close(at)
            state = None
    if state and until is not None:
        close(until)
    return segs


def segment_counts(segs):
    """(pauses, pause s, breaks, break s, sleep s) from session_segments."""
    p = [b - a for k, a, b in segs if k == "pause"]
    br = [b - a for k, a, b in segs if k == "break"]
    return len(p), sum(p), len(br), sum(br), sum(b - a for k, a, b in segs if k == "sleep")


# ---------------------------------------------------------------- what stands out, in words
def findings(timed, by_day, today, rest=()):
    """What the numbers say, as [(mood, headline, detail)], most useful first. mood: "watch" (worth changing), "note" or
    "good". Each one needs enough data to mean something and says what it rests on; no data, no claim.
    timed: store.timed() rows of the last eight weeks; by_day: {date: focus s}, all of it;
    rest: weekdays (0 = Monday) you've set as days off, which are meant to be quiet."""
    out = []
    day = lambda n: today - timedelta(days=n)
    rate = lambda rows: sum(r[2] for r in rows) / (sum(r[1] for r in rows) / 3600)
    enough = lambda rows, n, hours: len(rows) >= n and sum(r[1] for r in rows) >= hours * 3600
    began = min(by_day, default=today)

    # pausing more or less than before
    new, old = [r for r in timed if r[0].date() > day(14)], [r for r in timed if r[0].date() <= day(14)]
    if enough(new, 6, 5) and enough(old, 6, 5):
        a, b = rate(old), rate(new)
        if b >= a * 1.25 and b >= 2:
            out.append(("watch", f"You're pausing more: {b:.1f} times an hour",
                        f"Over the last two weeks, against {a:.1f} in the weeks before. A strict countdown (Settings > Timer) "
                        "runs without a pause button."))
        elif b <= a * 0.8:
            out.append(("good", f"You're pausing less: {b:.1f} times an hour", f"Over the last two weeks, down from {a:.1f} in the weeks before."))

    # how long until the first pause
    firsts = [r[4] / 60 for r in timed if r[4]][-30:]
    if len(firsts) >= 10:
        med = statistics.median(firsts)
        if med < 20:
            goal = next(g for g in (10, 15, 20, 25) if g > med + 1)
            out.append(("watch", f"Your first pause usually comes after {med:.0f} minutes",
                        f"Half of your last {len(firsts)} sessions stopped sooner. Aim for {goal} before the first one."))

    # do early starts make better days?
    starts = {}
    for r in timed:
        d = r[0].date()
        starts[d] = min(starts.get(d, r[0]), r[0])
    days = [(s.hour + s.minute / 60, by_day.get(d, 0)) for d, s in starts.items() if d != today and by_day.get(d, 0) >= 60]
    if len(days) >= 14:
        mid = statistics.median(h for h, _ in days)
        early, late = [v for h, v in days if h < mid], [v for h, v in days if h >= mid]
        if early and late:
            a, b = statistics.mean(early), statistics.mean(late)
            if a >= b * 1.2:
                out.append(("note", f"Early starts make longer days: {dur(a)} against {dur(b)}",
                            f"Comparing days you started before {int(mid):02d}:{int(mid % 1 * 60):02d} with the rest ({len(days)} days)."))

    # when you're steadiest
    parts = {"morning": [r for r in timed if r[0].hour < 12], "afternoon": [r for r in timed if 12 <= r[0].hour < 17],
             "evening": [r for r in timed if r[0].hour >= 17]}
    parts = {k: rate(v) for k, v in parts.items() if enough(v, 6, 4)}
    if len(parts) >= 2:
        best, worst = min(parts, key=parts.get), max(parts, key=parts.get)
        if parts[worst] >= parts[best] * 1.3 and parts[worst] >= 1:
            out.append(("note", f"You're steadiest in the {best}: {parts[best]:.1f} pauses an hour",
                        f"In the {worst} it's {parts[worst]:.1f}. Keep the hardest work for the {best}."))

    # a weak day of the week
    span = [day(n) for n in range(1, 57) if day(n) >= began]
    week = {w: [by_day.get(d, 0) for d in span if d.weekday() == w] for w in range(7) if w not in rest}
    if len(week) > 1 and all(len(v) >= 3 for v in week.values()):
        avg = {w: statistics.mean(v) for w, v in week.items()}
        low = min(avg, key=avg.get)
        others = statistics.mean(v for w, v in avg.items() if w != low)
        if avg[low] <= others * 0.6:
            names = ("Mondays", "Tuesdays", "Wednesdays", "Thursdays", "Fridays", "Saturdays", "Sundays")
            out.append(("note", f"{names[low]} are your quietest: {dur(avg[low])} on average", f"The other days average {dur(others)}."))

    # more or less work than before (whole weeks only)
    monday = today - timedelta(days=today.weekday())
    weeks = [sum(by_day.get(monday - timedelta(days=7 * k - i), 0) for i in range(7)) for k in range(1, 9)
             if monday - timedelta(days=7 * k) >= began]
    half = len(weeks) // 2
    if half >= 2:
        a, b = statistics.mean(weeks[half:2 * half]), statistics.mean(weeks[:half])
        if a and abs(b / a - 1) >= 0.2:
            up = b > a
            out.append(("good" if up else "watch", f"You're doing {'more' if up else 'less'}: {dur(b)} a week",
                        f"Over the last {half} full weeks, {'up' if up else 'down'} from {dur(a)} in the {half} before."))

    # what length suits you (from your own ratings)
    rated = [r for r in timed if r[3]]
    longer, shorter = [r[3] for r in rated if r[1] >= 2700], [r[3] for r in rated if r[1] < 2700]
    if len(longer) >= 6 and len(shorter) >= 6 and abs(statistics.mean(longer) - statistics.mean(shorter)) >= 0.4:
        a, b = statistics.mean(longer), statistics.mean(shorter)
        out.append(("note", f"You rate {'longer' if a > b else 'shorter'} sessions higher: {max(a, b):.1f} stars against {min(a, b):.1f}",
                    f"Longer means 45 minutes or more. From {len(rated)} sessions you rated."))

    # showing up
    if (today - began).days >= 14:
        n = sum(by_day.get(day(i), 0) >= 60 for i in range(1, 15))
        if n >= 11:
            out.append(("good", f"You showed up {n} of the last 14 days", "Days with at least a minute of focus."))
    order = {"watch": 0, "note": 1, "good": 2}
    return sorted(out, key=lambda f: order[f[0]])
